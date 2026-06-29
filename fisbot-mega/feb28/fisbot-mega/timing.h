#ifndef TIMING_H
#define TIMING_H

struct Task {
    void (*func)(); 
    unsigned long interval;
    unsigned long lastRun;
};

void runTask(Task &task);

//Sensor sampling times
const unsigned long dht_sample = 1000; // 1 Hz
const unsigned long ds18_sample = 188; //10-bit resolution
const unsigned long ds18_resolution = 10;
const unsigned long amg_sample = 100;  // 10 Hz
const unsigned long mq2_sample = 1000; // 1 Hz
const unsigned long water_level_sample = 100; // 10 Hz
const unsigned long ultrasonic_sample = 100; // 10 Hz

//Motor driver
static const unsigned long CONTROL_HZ = 40;        // 40 Hz control update
static const unsigned int CMD_TIMEOUT_MS = 250;   // hard brake if stale

//ESP32 Comm
static const unsigned int send_data_hz = 10;        // 10 Hz — was 40, caused ~71ms blocking per cycle
static const unsigned long esp_baud_rate = 115200;

//LED timing
const unsigned long led_flash = 1000; // 1 Hz

#endif