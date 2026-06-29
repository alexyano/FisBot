#include <Arduino.h>
#include <ArduinoJson.h>
#include "esp32-com.h"
#include "motor.h"
#include "flashlight.h"
#include "timing.h"

char jsonData[1024];

// ---------------- Helpers ----------------
static int char_to_cmd(char c) {
    if (c == '+') return  1;
    if (c == '-') return -1;
    return 0;
}

// ---------------- UART RX ----------------
// Reads Serial1 non-blocking. Handles two command types:
//   Control:    "C,+,-\n"  → fills outL/outR, returns true
//   Flashlight: "F,1\n"    → calls setFlashlight(), returns false
bool read_frame_nonblocking(int& outL, int& outR) {
    static char buf[32];
    static int  idx = 0;

    while (Serial1.available() > 0) {
        char c = (char)Serial1.read();
        if (c == '\r') continue;

        if (c == '\n') {
            buf[idx] = '\0';
            idx = 0;

            if (buf[0] == 'C' && buf[1] == ',' && buf[3] == ',') {
                outL = char_to_cmd(buf[2]);
                outR = char_to_cmd(buf[4]);
                return true;
            }

            if (buf[0] == 'F' && buf[1] == ',') {
                setFlashlight(buf[2] == '1');
            }

            return false;
        }

        if (idx < (int)sizeof(buf) - 1) {
            buf[idx++] = c;
        } else {
            idx = 0;  // overrun — discard and reset
        }
    }

    return false;
}

// ---------------- Telemetry TX ----------------
void sendSerialData();
Task sendSerialDataTask = { sendSerialData, 1000UL / send_data_hz, 0 };

void initEspCom() {
    Serial.println("Initializing ESP Serial communication...");
    Serial1.begin(UART_BAUD);
    sendSerialDataTask.lastRun = millis();
}

void serializeData() {
    StaticJsonDocument<1024> doc;

    doc["type"]                = "telemetry";
    doc["fisbot_temp"]         = sensorData.fisbot_temp;
    doc["amg_temp"]            = sensorData.amg_temp;
    doc["water_level"]         = sensorData.water_level;
    doc["gas"]                 = sensorData.gas;
    doc["ambient_temp"]        = sensorData.ambient_temp;
    doc["humidity"]            = sensorData.humidity;
    doc["ultrasonic_distance"] = sensorData.ultrasonic_distance;

    JsonArray heatmap = doc.createNestedArray("amg_heatmap");
    for (int i = 0; i < AMG88xx_PIXEL_ARRAY_SIZE; i++) {
        heatmap.add(sensorData.amg_heatmap[i]);
    }

    JsonArray motor_state = doc.createNestedArray("motor_state");
    motor_state.add(targetLeft);
    motor_state.add(targetRight);

    serializeJson(doc, jsonData, sizeof(jsonData));
}

void sendSerialData() {
    serializeData();
    Serial1.println(jsonData);
}

void espComm() {
    runTask(sendSerialDataTask);
}
