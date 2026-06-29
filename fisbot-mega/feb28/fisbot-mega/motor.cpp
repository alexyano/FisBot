#include <Arduino.h>
#include "esp32-com.h"
#include "timing.h"
#include "motor.h"

// ---------------- L298N pin mapping ----------------
// Matches sketch_mar8a (the verified working wiring)
static const int L_EN  = 5;    // PWM
static const int L_IN1 = 22;
static const int L_IN2 = 23;

static const int R_EN  = 6;    // PWM
static const int R_IN3 = 24;
static const int R_IN4 = 25;

// ---------------- Timing / control ----------------
static const unsigned int MAX_PWM  = 180;
static const unsigned int RAMP_STEP = 4;

// ---------------- State ----------------
// Non-static so esp32-com.cpp can read them for telemetry (extern'd in motor.h)
int targetLeft  = 0;
int targetRight = 0;

static long int pwmLeft  = 0;
static long int pwmRight = 0;

static unsigned long lastCmdMs = 0;

// ---------------- Helpers ----------------
static long int ramp_toward(long int current, long int target, int step) {
    long int diff = target - current;
    if (diff >  step) return current + step;
    if (diff < -step) return current - step;
    return target;
}

static void motor_drive_left(long int signedPwm) {
    int mag = abs(signedPwm);
    if (mag > 255) mag = 255;

    if (signedPwm > 0) {
        digitalWrite(L_IN1, HIGH);
        digitalWrite(L_IN2, LOW);
        analogWrite(L_EN, mag);
    } else if (signedPwm < 0) {
        digitalWrite(L_IN1, LOW);
        digitalWrite(L_IN2, HIGH);
        analogWrite(L_EN, mag);
    } else {
        digitalWrite(L_IN1, HIGH);
        digitalWrite(L_IN2, HIGH);
        analogWrite(L_EN, 255);
    }
}

static void motor_drive_right(long int signedPwm) {
    int mag = abs(signedPwm);
    if (mag > 255) mag = 255;

    if (signedPwm > 0) {
        digitalWrite(R_IN3, HIGH);
        digitalWrite(R_IN4, LOW);
        analogWrite(R_EN, mag);
    } else if (signedPwm < 0) {
        digitalWrite(R_IN3, LOW);
        digitalWrite(R_IN4, HIGH);
        analogWrite(R_EN, mag);
    } else {
        digitalWrite(R_IN3, HIGH);
        digitalWrite(R_IN4, HIGH);
        analogWrite(R_EN, 255);
    }
}

static void hard_brake_all() {
    pwmLeft  = 0;
    pwmRight = 0;
    targetLeft  = 0;
    targetRight = 0;

    digitalWrite(L_IN1, HIGH);
    digitalWrite(L_IN2, HIGH);
    analogWrite(L_EN, 255);

    digitalWrite(R_IN3, HIGH);
    digitalWrite(R_IN4, HIGH);
    analogWrite(R_EN, 255);
}

// ---------------- Task function (called by scheduler at 40 Hz) ----------------
void motorDriver() {
    long int targetPwmL = (long int)targetLeft  * MAX_PWM;
    long int targetPwmR = (long int)targetRight * MAX_PWM;

    pwmLeft  = ramp_toward(pwmLeft,  targetPwmL, RAMP_STEP);
    pwmRight = ramp_toward(pwmRight, targetPwmR, RAMP_STEP);

    if (targetLeft == 0 && targetRight == 0) {
        hard_brake_all();
    } else {
        motor_drive_left(pwmLeft);
        motor_drive_right(pwmRight);
    }
}

Task motorTask = { motorDriver, 1000UL / CONTROL_HZ, 0 };

// ---------------- Public API ----------------
void initMotors() {
    Serial.println("Initializing motors...");
    pinMode(L_EN,  OUTPUT);
    pinMode(L_IN1, OUTPUT);
    pinMode(L_IN2, OUTPUT);
    pinMode(R_EN,  OUTPUT);
    pinMode(R_IN3, OUTPUT);
    pinMode(R_IN4, OUTPUT);

    hard_brake_all();
    unsigned long now = millis();
    lastCmdMs = now;
    motorTask.lastRun = now;
}

void motorControl() {
    int l, r;
    if (read_frame_nonblocking(l, r)) {
        targetLeft  = l;
        targetRight = r;
        lastCmdMs   = millis();
    }

    unsigned long now = millis();
    if ((now - lastCmdMs) > CMD_TIMEOUT_MS) {
        hard_brake_all();
    } else {
        runTask(motorTask);
    }
}
