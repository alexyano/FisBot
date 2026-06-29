#include <Arduino.h>
#include "flashlight.h"

static const int FLASHLIGHT_PIN = 7;

void initFlashlight() {
    pinMode(FLASHLIGHT_PIN, OUTPUT);
    digitalWrite(FLASHLIGHT_PIN, LOW);
}

void setFlashlight(bool on) {
    digitalWrite(FLASHLIGHT_PIN, on ? HIGH : LOW);
}
