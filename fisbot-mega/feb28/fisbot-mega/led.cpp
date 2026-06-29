#include <Arduino.h>
#include "timing.h"

#define RED_PIN 8
#define GREEN_PIN 9
#define BLUE_PIN 10
#define RED_FLASH_PIN 36
#define WHITE_FLASH_PIN 37

static bool flashPin = true;

void setStatusLED(int red, int green, int blue){
    analogWrite(RED_PIN, red);
    analogWrite(GREEN_PIN, green);
    analogWrite(BLUE_PIN, blue);
}

void flashLED(){
    if (flashPin){
        digitalWrite(WHITE_FLASH_PIN, HIGH);
        digitalWrite(RED_FLASH_PIN, LOW);
    }
    else{
        digitalWrite(WHITE_FLASH_PIN, LOW);
        digitalWrite(RED_FLASH_PIN, HIGH);
    }
    flashPin = !flashPin;
}

Task flashLEDTask = {flashLED, led_flash, 0};

void ledSetup(){
    pinMode(RED_PIN, OUTPUT);
    pinMode(GREEN_PIN, OUTPUT);
    pinMode(BLUE_PIN, OUTPUT);
    pinMode(RED_FLASH_PIN, OUTPUT);
    pinMode(WHITE_FLASH_PIN, OUTPUT);

    flashLEDTask.lastRun = millis();
}

void ledLoop(){
    runTask(flashLEDTask);

}