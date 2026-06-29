#include <WiFi.h>
#include <ESPAsyncWebServer.h>

#define FLASH_PIN 4  // Flashlight pin

const char *ssid = "Fisbot-ESP32";
const char *password = "elec3907";

AsyncWebServer server(80);
AsyncWebSocket ws("/ws");

// Function to control the flashlight
void controlFlashlight(int brightness) {
  ledcWrite(FLASH_PIN, brightness);
}

void onWsEvent(AsyncWebSocket *server, AsyncWebSocketClient *client,
               AwsEventType type, void *arg, uint8_t *data, size_t len) {
  if (type == WS_EVT_DATA) {
    String msg;
    for (size_t i = 0; i < len; i++) msg += (char) data[i];
    msg.trim();

    // Optionally broadcast status to all clients
    ws.textAll("LED is now " + msg);
    Serial.println(msg);
  }
}


void setup() {
  Serial.begin(115200);

  // Setup LEDC for flashlight control
  ledcAttach(FLASH_PIN, 5000, 8);

  // Start WiFi in AP mode
  WiFi.softAP(ssid, password);
  

  // Attach WebSocket events
  ws.onEvent(onWsEvent);
  server.addHandler(&ws);

  server.begin();
  delay(100);
  Serial.print("AP IP Address: ");
  Serial.println(WiFi.softAPIP());
}

void loop() {
  // Capture and send frames if a client is connected
}