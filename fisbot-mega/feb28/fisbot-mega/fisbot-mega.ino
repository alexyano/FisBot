#include "sensors.h"
#include "esp32-com.h"
#include "motor.h"
#include "timing.h"
#include "flashlight.h"
#include "led.h"
#include "fan.h"

void setup(){
    Serial.begin(250000);
    Serial.println("Setting up Mega...");
    initFlashlight();
    initFan();
    setFan(255);
    initMotors();
    initEspCom();
    initSensors();
    delay(100);
    Serial.println("Mega ready.");

    setStatusLED(0, 255, 0);
}

void loop(){
    readSensors();
    motorControl();
    espComm();
    ledLoop();
}
