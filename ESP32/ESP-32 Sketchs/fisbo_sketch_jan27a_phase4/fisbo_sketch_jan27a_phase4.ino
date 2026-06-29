#include <WiFi.h>
#include <ArduinoJson.h>

/* ---------------- WiFi AP ---------------- */

static const char* SSID = "Firebot-ESP32";
static const char* PASS = "Firebot";
static const uint16_t TCP_PORT = 9000;

WiFiServer server(TCP_PORT);
WiFiClient client;

/* ---------------- UART to Arduino Mega ---------------- */

static const int UART_RX2 = 16;     // ESP32 RX2  <- Mega TX1 (through divider)
static const int UART_TX2 = 17;     // ESP32 TX2  -> Mega RX1
static const uint32_t UART_BAUD = 115200;

/* ---------------- Helpers ---------------- */

static char cmd_to_char(int v)
{
    if (v > 0) return '+';
    if (v < 0) return '-';
    return '0';
}

static int char_to_cmd(char c)
{
    if (c == '+') return 1;
    if (c == '-') return -1;
    return 0;
}

static int discretize_cmd(float x)
{
    if (x >= 0.5f) return 1;
    if (x <= -0.5f) return -1;
    return 0;
}

static void send_json_line(WiFiClient& c, JsonDocument& doc)
{
    String out;
    serializeJson(doc, out);
    c.print(out);
    c.print('\n');
}

/* ---------------- UART send ---------------- */

static void uart_send_control(int left, int right)
{
    char L = cmd_to_char(left);
    char R = cmd_to_char(right);

    Serial2.print("C,");
    Serial2.print(L);
    Serial2.print(",");
    Serial2.print(R);
    Serial2.print("\n");
}

/* ---------------- TCP helpers ---------------- */

static bool read_tcp_line(WiFiClient& c, String& line)
{
    line = c.readStringUntil('\n');
    line.trim();
    return line.length() > 0;
}

static bool read_uart_line(String& line)
{
    if (!Serial2.available()) return false;

    line = Serial2.readStringUntil('\n');
    line.trim();
    return line.length() > 0;
}

/* ---------------- Handle GUI messages ---------------- */

static void handle_tcp_message(const String& msg)
{
    StaticJsonDocument<256> doc;

    if (deserializeJson(doc, msg))
        return;

    const char* type = doc["type"] | "";

    /* ---------- Ping ---------- */

    if (strcmp(type, "ping") == 0)
    {
        uint32_t seq = doc["seq"] | 0;

        StaticJsonDocument<128> pong;
        pong["type"] = "pong";
        pong["seq"] = seq;
        pong["ts_ms"] = (uint32_t)millis();

        send_json_line(client, pong);
        return;
    }

    /* ---------- Flashlight ---------- */

    if (strcmp(type, "flashlight") == 0)
    {
        int state = doc["state"] | 0;
        Serial2.print("F,");
        Serial2.print(state ? '1' : '0');
        Serial2.print("\n");
        return;
    }

    /* ---------- Motor control ---------- */

    if (strcmp(type, "control") == 0)
    {
        float left_raw  = doc["left"]  | 0.0f;
        float right_raw = doc["right"] | 0.0f;

        int left  = discretize_cmd(left_raw);
        int right = discretize_cmd(right_raw);

        uart_send_control(left, right);

        StaticJsonDocument<192> ack;
        ack["type"] = "ack";
        ack["left_raw"] = left_raw;
        ack["right_raw"] = right_raw;
        ack["left"] = left;
        ack["right"] = right;
        ack["ts_ms"] = (uint32_t)millis();

        send_json_line(client, ack);
        return;
    }
}

/* ---------------- Forward Mega → GUI ---------------- */

static void forward_uart_to_gui(const String& line)
{
    if (!client || !client.connected()) return;

    // JSON telemetry blob from Mega — already has "type":"telemetry", forward directly
    if (line.startsWith("{"))
    {
        client.print(line);
        client.print('\n');
        return;
    }

    // Legacy STATE format kept for backwards compatibility: "STATE,+,-"
    if (line.startsWith("STATE,") && line.length() >= 9)
    {
        char lch = line.charAt(6);
        char rch = line.charAt(8);

        StaticJsonDocument<128> doc;
        doc["type"]  = "state";
        doc["left"]  = char_to_cmd(lch);
        doc["right"] = char_to_cmd(rch);
        doc["ts_ms"] = (uint32_t)millis();
        send_json_line(client, doc);
    }
}

/* ---------------- Setup ---------------- */

void setup()
{
    Serial.begin(115200);

    Serial2.begin(UART_BAUD, SERIAL_8N1, UART_RX2, UART_TX2);

    WiFi.mode(WIFI_AP);
    WiFi.softAP(SSID, PASS);

    server.begin();

    Serial.print("AP IP: ");
    Serial.println(WiFi.softAPIP());

    Serial.print("TCP port: ");
    Serial.println(TCP_PORT);
}

/* ---------------- Main loop ---------------- */

void loop()
{
    /* Accept GUI client */
    if (!client || !client.connected())
    {
        WiFiClient newClient = server.available();
        if (newClient)
        {
            client = newClient;
            client.setNoDelay(true);
        }
    }

    /* Handle GUI TCP */

    if (client && client.connected())
    {
        while (client.available())
        {
            String line;

            if (!read_tcp_line(client, line))
                break;

            handle_tcp_message(line);
        }
    }

    /* Handle UART from Mega */

    while (Serial2.available())
    {
        String line;

        if (!read_uart_line(line))
            break;

        forward_uart_to_gui(line);
    }

    delay(1);
}