#include "timing.h"
#include <Arduino.h>

void runTask(Task &task){
    unsigned long now = millis();
    if (now - task.lastRun >= task.interval) {
        task.lastRun = now;
        task.func();
    }
}