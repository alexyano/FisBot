#include <Arduino.h>
#include "fan.h"

static const int FAN_PWM_PIN  = 11;  // Blue wire  — PWM control
static const int FAN_TACH_PIN = 43;  // Green wire — tach feedback (future use)

void initFan() {
    pinMode(FAN_PWM_PIN, OUTPUT);
    pinMode(FAN_TACH_PIN, INPUT_PULLUP);
    analogWrite(FAN_PWM_PIN, 0);
}

void setFan(int speed) {
    analogWrite(FAN_PWM_PIN, constrain(speed, 0, 255));
}
