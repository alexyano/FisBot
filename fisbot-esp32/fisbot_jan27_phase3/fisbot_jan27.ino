#include <WiFi.h>
#include <ArduinoJson.h>

// ===================== WiFi (AP mode) =====================
static const char* SSID = "Firebot-ESP32";
static const char* PASS = "Firebot";

// ===================== TCP server =========================
// You said “ports acceptable but configurable later”.
// Keep this constant for now; laptop YAML will match it.
static const uint16_t TCP_PORT = 9000;

// ===================== Telemetry rate =====================
static const uint32_t TELEMETRY_HZ = 20;
static const uint32_t TELEMETRY_PERIOD_MS = 1000 / TELEMETRY_HZ;

// ===================== Flashlight PWM =====================
// Change pin if your hardware uses a different GPIO.
static const int FLASH_PIN = 4;
static const int LEDC_FREQ = 5000;
static const int LEDC_RES_BITS = 8; // 0..255

// Old core (v2.x) uses channel-based API.
// New core (v3.x) uses ledcAttach(...).
static const int LEDC_CH = 0;

// ===================== Tank control =======================
// These are the values you will forward to the Nano over UART later.
static float g_left = 0.0f;
static float g_right = 0.0f;

// Example sensor stubs (replace later)
static float read_battery_v() { return 11.7f; }
static float read_co_ppm()    { return 3.0f; }
static bool  read_flame()     { return false; }

WiFiServer server(TCP_PORT);
WiFiClient client;

static uint32_t g_seq = 0;
static uint8_t g_flash = 0;

static float clampf(float x, float lo, float hi) {
  if (x < lo) return lo;
  if (x > hi) return hi;
  return x;
}

// ---------------- PWM compatibility layer -----------------
static void pwm_init() {
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
  // Arduino-ESP32 v3.x
  // ledcAttach(pin, freq, resolution_bits) sets up PWM on that pin.
  ledcAttach(FLASH_PIN, LEDC_FREQ, LEDC_RES_BITS);
  ledcWrite(FLASH_PIN, 0);
#else
  // Arduino-ESP32 v2.x
  ledcSetup(LEDC_CH, LEDC_FREQ, LEDC_RES_BITS);
  ledcAttachPin(FLASH_PIN, LEDC_CH);
  ledcWrite(LEDC_CH, 0);
#endif
}

static void set_flash(uint8_t value) {
  g_flash = value;
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
  ledcWrite(FLASH_PIN, g_flash);
#else
  ledcWrite(LEDC_CH, g_flash);
#endif
}

// ---------------- JSON send helpers -----------------------
static void send_json_line(WiFiClient& c, const JsonDocument& doc) {
  // Newline-delimited JSON framing for TCP: each line = one message.
  String out;
  serializeJson(doc, out);
  c.print(out);
  c.print("\n");
}

static void send_telemetry(WiFiClient& c) {
  StaticJsonDocument<256> doc;
  doc["type"] = "telemetry";
  doc["seq"] = g_seq++;
  doc["ts_ms"] = (uint32_t)millis();
  doc["battery_v"] = read_battery_v();
  doc["co_ppm"] = read_co_ppm();
  doc["flame"] = read_flame();
  // Optional debug fields
  doc["left"] = g_left;
  doc["right"] = g_right;
  doc["flash"] = g_flash;

  send_json_line(c, doc);
}

static void send_pong(WiFiClient& c, uint32_t seq_in) {
  StaticJsonDocument<128> doc;
  doc["type"] = "pong";
  doc["seq"] = seq_in;
  doc["ts_ms"] = (uint32_t)millis();
  send_json_line(c, doc);
}

// ---------------- TCP receive (newline framed) -------------
static bool read_line(WiFiClient& c, String& line_out) {
  // Reads up to '\n'. Returns true if a full line is available.
  if (!c.connected()) return false;
  if (!c.available()) return false;

  line_out = c.readStringUntil('\n');
  line_out.trim();
  return line_out.length() > 0;
}

static void handle_message(WiFiClient& c, const String& msg) {
  // Accept plain strings for quick testing
  if (msg == "LED_ON")  { set_flash(255); return; }
  if (msg == "LED_OFF") { set_flash(0);   return; }

  StaticJsonDocument<256> doc;
  DeserializationError err = deserializeJson(doc, msg);
  if (err) return;

  const char* type = doc["type"] | "";

  if (strcmp(type, "ping") == 0) {
    uint32_t seq_in = doc["seq"] | 0;
    send_pong(c, seq_in);
    return;
  }

  if (strcmp(type, "control") == 0) {
    // Planned model: left/right in [-1,1]
    float left = doc["left"] | 0.0f;
    float right = doc["right"] | 0.0f;
    g_left = clampf(left, -1.0f, 1.0f);
    g_right = clampf(right, -1.0f, 1.0f);

    // Optional: flashlight in same packet
    if (doc.containsKey("flash")) {
      int v = doc["flash"];
      if (v < 0) v = 0;
      if (v > 255) v = 255;
      set_flash((uint8_t)v);
    }

    // Minimal ack
    StaticJsonDocument<128> ack;
    ack["type"] = "ack";
    ack["left"] = g_left;
    ack["right"] = g_right;
    ack["flash"] = g_flash;
    send_json_line(c, ack);
    return;
  }

  // If you later add "telemetry_request" or other message types, handle here.
}

void setup() {
  Serial.begin(115200);

  pwm_init();
  set_flash(0);

  WiFi.softAP(SSID, PASS);
  Serial.print("AP IP: ");
  Serial.println(WiFi.softAPIP());

  server.begin();
  server.setNoDelay(true);

  Serial.print("TCP server port: ");
  Serial.println(TCP_PORT);
}

void loop() {
  // Accept a client if we don't have one.
  if (!client || !client.connected()) {
    client = server.available();
    if (client && client.connected()) {
      client.setNoDelay(true);

      StaticJsonDocument<128> hello;
      hello["type"] = "hello";
      hello["ip"] = WiFi.softAPIP().toString();
      hello["port"] = TCP_PORT;
      send_json_line(client, hello);
    }
  }

  // Handle inbound messages (if connected).
  if (client && client.connected()) {
    String line;
    while (read_line(client, line)) {
      handle_message(client, line);
    }
  }

  // Send telemetry at fixed rate while connected.
  static uint32_t last_tel_ms = 0;
  uint32_t now = millis();
  if (client && client.connected() && (now - last_tel_ms >= TELEMETRY_PERIOD_MS)) {
    last_tel_ms = now;
    send_telemetry(client);
  }
}
