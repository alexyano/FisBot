#include <Arduino.h>
#include <Wire.h>
#include "sensors.h"
#include "DHT.h"
#include <DallasTemperature.h>
#include "timing.h"

#define GAS_PIN           A0
#define WATER_PIN         A2
#define AMBIENT_TEMP_PIN  45
#define FISBOT_TEMP_PIN   39
#define TRIG_PIN          40
#define ECHO_PIN          41

SensorData sensorData;

Adafruit_AMG88xx amg;
static bool amgFound = false;

#define DHTTYPE DHT22
DHT dht(AMBIENT_TEMP_PIN, DHTTYPE);

DeviceAddress thermometerAddress;
OneWire oneWire(FISBOT_TEMP_PIN);
DallasTemperature fisbot_temp_sensor(&oneWire);

// ---------------- Forward declarations ----------------
void initAmg();
void initDht();
void initDs180();
void initMq2();
void initWaterLevel();
void initUltraSonic();
void printAddress(DeviceAddress deviceAddress);

// ---------------- Read functions ----------------
void readAmg() {
    if (!amgFound) return;
    sensorData.amg_temp = amg.readThermistor();
    amg.readPixels(sensorData.amg_heatmap);
}

void readDht() {
    sensorData.ambient_temp = dht.readTemperature();
    sensorData.humidity     = dht.readHumidity();
}

void readDs18() {
    fisbot_temp_sensor.requestTemperatures();
    sensorData.fisbot_temp = fisbot_temp_sensor.getTempC(thermometerAddress);
}

void readMq2() {
    sensorData.gas = analogRead(GAS_PIN);
}

void readWaterLevel() {
    sensorData.water_level = analogRead(WATER_PIN);
}

void readUltrasonic() {
    digitalWrite(TRIG_PIN, LOW);
    delayMicroseconds(2);
    digitalWrite(TRIG_PIN, HIGH);
    delayMicroseconds(10);
    digitalWrite(TRIG_PIN, LOW);
    sensorData.ultrasonic_distance = pulseIn(ECHO_PIN, HIGH, 30000);
}

// ---------------- Tasks ----------------
Task amgTask        = { readAmg,        amg_sample,        0 };
Task dhtTask        = { readDht,        dht_sample,        0 };
Task ds18Task       = { readDs18,       ds18_sample,       0 };
Task mq2Task        = { readMq2,        mq2_sample,        0 };
Task waterLevelTask = { readWaterLevel, water_level_sample, 0 };
Task ultrasonicTask = { readUltrasonic, ultrasonic_sample, 0 };

// ---------------- Init functions ----------------
void initAmg() {
    Serial.println("Initializing AMG8833...");
    Wire.begin();
    if (!amg.begin(0x69)) {
        Serial.println("AMG not found at 0x69, trying 0x68...");
        if (!amg.begin(0x68)) {
            Serial.println("WARNING: AMG8833 not found — heatmap will be zeroed");
            amgFound = false;
            return;
        }
    }
    amgFound = true;
    Serial.println("AMG8833 found!");
    delay(500);
}

void initDht() {
    Serial.println("DHT11 initialization");
    dht.begin();
}

void initDs180() {
    Serial.println("DS18B20 initialization");
    fisbot_temp_sensor.begin();
    if (!fisbot_temp_sensor.getAddress(thermometerAddress, 0)) {
        Serial.println("DS18B20: device not found");
    } else {
        Serial.print("DS18B20 address: ");
        printAddress(thermometerAddress);
        Serial.println();
    }
    fisbot_temp_sensor.setResolution(thermometerAddress, ds18_resolution);
    fisbot_temp_sensor.setWaitForConversion(false);
}

void initMq2() {
    Serial.println("MQ2 initialization");
    pinMode(GAS_PIN, INPUT);
}

void initWaterLevel() {
    Serial.println("Water level sensor initialization");
    pinMode(WATER_PIN, INPUT);
}

void initUltraSonic() {
    Serial.println("Ultrasonic sensor initialization");
    pinMode(TRIG_PIN, OUTPUT);
    pinMode(ECHO_PIN, INPUT);
    digitalWrite(TRIG_PIN, LOW);
}

// ---------------- Public API ----------------
void initSensors() {
    Serial.println("Initializing sensors...");
    initAmg();
    initDht();
    initDs180();
    initMq2();
    initWaterLevel();
    initUltraSonic();

    unsigned long now = millis();
    amgTask.lastRun        = now;
    dhtTask.lastRun        = now;
    ds18Task.lastRun       = now;
    mq2Task.lastRun        = now;
    waterLevelTask.lastRun = now;
    ultrasonicTask.lastRun = now;
}

void readSensors() {
    runTask(amgTask);
    runTask(dhtTask);
    // runTask(ds18Task);   // uncomment when DS18B20 is wired and confirmed
    runTask(mq2Task);
    runTask(waterLevelTask);
    runTask(ultrasonicTask);
}

// ---------------- Helpers ----------------
void printAddress(DeviceAddress deviceAddress) {
    for (uint8_t i = 0; i < 8; i++) {
        if (deviceAddress[i] < 16) Serial.print("0");
        Serial.print(deviceAddress[i], HEX);
    }
}
