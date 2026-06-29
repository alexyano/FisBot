#ifndef SENSORS_H
#define SENSORS_H

// Uncomment when AMG8833 sensor is connected and Adafruit AMG88xx library is installed:
// #include <Adafruit_AMG88xx.h>
#ifndef AMG88xx_PIXEL_ARRAY_SIZE
#define AMG88xx_PIXEL_ARRAY_SIZE 64
#endif

struct SensorData {
    float fisbot_temp;
    float amg_heatmap[AMG88xx_PIXEL_ARRAY_SIZE];
    float amg_temp;
    float water_level; //Analog
    float gas; //Analog
    float humidity;
    float ambient_temp;
    long ultrasonic_distance; //Analog
};

void initSensors();
void readSensors();

extern SensorData sensorData;
#endif