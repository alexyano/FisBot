# FisBot — Technical Reference

> ELEC 3907 · Group 1F · Winter 2026

FisBot is a remotely operated ground vehicle designed for firefighting reconnaissance. A laptop operator drives the robot using keyboard controls while receiving live video and sensor telemetry. The system is built on a three-tier embedded architecture: a Python GUI on the laptop, an ESP32 WiFi bridge, and an Arduino Mega doing all low-level hardware control.

---

## Table of Contents

1. [System Architecture](#1-system-architecture)
2. [The Full Control Loop](#2-the-full-control-loop)
3. [Physical Wiring](#3-physical-wiring)
4. [Arduino Mega Firmware](#4-arduino-mega-firmware)
   - 4.1 [Main Loop Structure](#41-main-loop-structure)
   - 4.2 [Motor Control & PWM](#42-motor-control--pwm)
   - 4.3 [PWM Ramping](#43-pwm-ramping)
   - 4.4 [Command Timeout & Safety Brake](#44-command-timeout--safety-brake)
   - 4.5 [Task Scheduler](#45-task-scheduler)
   - 4.6 [Sensor Modules](#46-sensor-modules)
   - 4.7 [Telemetry Serialization](#47-telemetry-serialization)
5. [ESP32 Firmware](#5-esp32-firmware)
   - 5.1 [WiFi Access Point](#51-wifi-access-point)
   - 5.2 [TCP Message Handling](#52-tcp-message-handling)
   - 5.3 [UART Bridge](#53-uart-bridge)
6. [Python GUI](#6-python-gui)
   - 6.1 [Application Architecture](#61-application-architecture)
   - 6.2 [WASD Drive Control](#62-wasd-drive-control)
   - 6.3 [Flashlight & Thermal Keys](#63-flashlight--thermal-keys)
   - 6.4 [Thermal Heatmap Overlay](#64-thermal-heatmap-overlay)
   - 6.5 [Telemetry Display](#65-telemetry-display)
7. [Packet Reference](#7-packet-reference)
   - 7.1 [GUI → ESP32 Packets](#71-gui--esp32-packets)
   - 7.2 [ESP32 → GUI Packets](#72-esp32--gui-packets)
   - 7.3 [ESP32 → Mega UART Commands](#73-esp32--mega-uart-commands)
   - 7.4 [Mega → ESP32 Telemetry JSON](#74-mega--esp32-telemetry-json)
8. [Timing Reference](#8-timing-reference)
9. [Control Loop Timing Diagram](#9-control-loop-timing-diagram)
10. [Telemetry Return Path Timing](#10-telemetry-return-path-timing)

---

## 1. System Architecture

FisBot has three tiers of hardware, each with a distinct responsibility:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                            TIER 1 — LAPTOP                                 │
│                                                                             │
│   fisbot-gui  (Python / PySide6)                                            │
│                                                                             │
│   ┌───────────┐  ┌───────────┐  ┌──────────────┐  ┌──────────────────────┐ │
│   │  Keybinds │  │  Video    │  │  ESP TCP     │  │  Main Window         │ │
│   │  WASD F T │  │  Receiver │  │  Client      │  │  Video + Telemetry   │ │
│   └─────┬─────┘  └─────┬─────┘  └──────┬───────┘  └──────────────────────┘ │
│         │              │               │                                    │
└─────────┼──────────────┼───────────────┼────────────────────────────────────┘
          │              │               │  TCP/IP over WiFi
          │         USB webcam     ┌─────▼──────────────────────────────────┐
          │                        │         TIER 2 — ESP32                 │
          │                        │                                        │
          │                        │   WiFi AP: "Firebot-ESP32"             │
          │                        │   TCP Port: 9000                       │
          │                        │                                        │
          │                        │   Routes TCP ↔ UART                   │
          │                        └─────┬──────────────────────────────────┘
          │                              │  UART Serial1 @ 115200 baud
          │                        ┌─────▼──────────────────────────────────┐
          │                        │         TIER 3 — ARDUINO MEGA          │
          │                        │                                        │
          │                        │   Motor control  (40 Hz)               │
          │                        │   Sensor reading (1–10 Hz per sensor)  │
          │                        │   Telemetry TX   (10 Hz)               │
          │                        └─────┬──────────────────────────────────┘
          │                              │  GPIO / PWM
          │                        ┌─────▼──────────────────────────────────┐
          │                        │   HARDWARE                             │
          │                        │   L298N motor driver → Left + Right    │
          │                        │   AMG8833 thermal camera (8×8)         │
          │                        │   DHT11 ambient temp/humidity          │
          │                        │   DS18B20 robot internal temp          │
          │                        │   MQ2 gas sensor                       │
          │                        │   Water level sensor                   │
          │                        │   HC-SR04 ultrasonic distance          │
          │                        │   LED flashlight (pin 7)               │
          └────────────────────────┴────────────────────────────────────────┘
                              USB webcam
```

**Data flows in two directions simultaneously:**

| Direction | Purpose | Path |
|---|---|---|
| **Forward (control)** | Drive commands + flashlight | Laptop → TCP → ESP32 → UART → Mega → motors/LED |
| **Return (telemetry)** | Sensor data + motor state | Mega → UART → ESP32 → TCP → Laptop → GUI display |

---

## 2. The Full Control Loop

This section traces a single W keypress from the moment the operator's finger hits the key to the moment the wheels spin, and back.

```
OPERATOR PRESSES W
        │
        ▼
┌───────────────────────────────────────────────────────────────┐
│  GUI — Keybinds (_pressed set updated immediately)            │
│  W added to _pressed                                          │
│  command() returns TankCommand(left=1.0, right=1.0)           │
└───────────────────────────────┬───────────────────────────────┘
                                │
                    25ms later (40 Hz UI timer fires)
                                │
                                ▼
┌───────────────────────────────────────────────────────────────┐
│  GUI — _send_control() called                                 │
│  Calls esp.send_control(1.0, 1.0)                             │
│  Sets _ctrl_dirty = True  (non-blocking)                      │
└───────────────────────────────┬───────────────────────────────┘
                                │
                    Network thread picks up dirty flag
                                │
                                ▼
┌───────────────────────────────────────────────────────────────┐
│  TCP — JSON packet sent to ESP32                              │
│  {"type":"control","left":1.0,"right":1.0,"seq":N}            │
│  Over WiFi: ~1–5 ms latency                                   │
└───────────────────────────────┬───────────────────────────────┘
                                │
                                ▼
┌───────────────────────────────────────────────────────────────┐
│  ESP32 — handle_tcp_message()                                 │
│  Parses JSON, discretizes floats:                             │
│    1.0  → +1  (threshold ±0.5)                                │
│    1.0  → +1                                                  │
│  Sends UART frame: "C,+,+\n"  (7 bytes @ 115200 baud ≈ 0.5ms)│
└───────────────────────────────┬───────────────────────────────┘
                                │
                                ▼
┌───────────────────────────────────────────────────────────────┐
│  MEGA — Serial1 RX buffer                                     │
│  read_frame_nonblocking() drains buffer each loop pass        │
│  Sets targetLeft=1, targetRight=1                             │
│  Resets lastCmdMs = millis()                                  │
└───────────────────────────────┬───────────────────────────────┘
                                │
                    25ms later (40 Hz motor task fires)
                                │
                                ▼
┌───────────────────────────────────────────────────────────────┐
│  MEGA — motorDriver() called by task scheduler                │
│  targetPwmL = 1 × 180 = 180                                   │
│  pwmLeft = ramp_toward(0, 180, step=4) = 4   (tick 1)         │
│  pwmLeft = ramp_toward(4, 180, step=4) = 8   (tick 2)         │
│  ...                                                          │
│  pwmLeft = 180                                (tick 45)       │
│  analogWrite(L_EN, 4)  → 4/255 duty cycle                     │
└───────────────────────────────┬───────────────────────────────┘
                                │
                                ▼
┌───────────────────────────────────────────────────────────────┐
│  L298N — EN_A pin receives PWM signal                         │
│  IN1=HIGH, IN2=LOW → forward direction                        │
│  Motor spins proportional to PWM duty cycle                   │
└───────────────────────────────────────────────────────────────┘

                    ── RETURN PATH ──

┌───────────────────────────────────────────────────────────────┐
│  MEGA — sendSerialData() fires every 100ms (10 Hz)            │
│  serializeData() builds JSON with all sensor readings         │
│  + motor_state: [targetLeft, targetRight]                     │
│  Serial1.println(jsonData)  → sent to ESP32                   │
└───────────────────────────────┬───────────────────────────────┘
                                │
                                ▼
┌───────────────────────────────────────────────────────────────┐
│  ESP32 — forward_uart_to_gui()                                │
│  Detects line starts with '{'                                 │
│  Forwards directly to TCP client (no re-parse needed)         │
│  JSON already contains "type":"telemetry"                     │
└───────────────────────────────┬───────────────────────────────┘
                                │
                    TCP over WiFi ~1–5 ms
                                │
                                ▼
┌───────────────────────────────────────────────────────────────┐
│  GUI — tcp_client._run() receives line                        │
│  Parses JSON, type=="telemetry"                               │
│  Calls parse_telemetry() → Telemetry dataclass                │
│  Stores in self._telemetry                                    │
└───────────────────────────────┬───────────────────────────────┘
                                │
                    50ms later (UI timer fires)
                                │
                                ▼
┌───────────────────────────────────────────────────────────────┐
│  GUI — set_telemetry(tel)                                     │
│  Updates all sensor labels in Telemetry panel                 │
│  Stores amg_heatmap for thermal overlay rendering             │
└───────────────────────────────────────────────────────────────┘
```

---

## 3. Physical Wiring

### 3.1 L298N Motor Driver → Arduino Mega

The L298N is a dual H-bridge motor driver. It takes direction signals (IN1–IN4) and a PWM enable signal (ENA/ENB) and drives two DC motors.

```
Arduino Mega                  L298N Motor Driver
(Sensor Shield)
                              ┌─────────────────┐
Pin 5  (PWM) ────────────────►│ ENA             │──► Left Motor +/−
Pin 22       ────────────────►│ IN1             │
Pin 23       ────────────────►│ IN2             │
                              │                 │
Pin 6  (PWM) ────────────────►│ ENB             │──► Right Motor +/−
Pin 24       ────────────────►│ IN3             │
Pin 25       ────────────────►│ IN4             │
                              │                 │
GND          ────────────────►│ GND             │◄── Motor PSU GND
                              │ VCC             │◄── Motor PSU 7–12V
                              └─────────────────┘
```

**Motor direction truth table (left motor example):**

| IN1 | IN2 | ENA PWM | Motor |
|:---:|:---:|:---:|---|
| HIGH | LOW | 0–255 | Forward (speed ∝ PWM) |
| LOW | HIGH | 0–255 | Reverse (speed ∝ PWM) |
| HIGH | HIGH | 255 | Hard brake (short-circuit braking) |
| LOW | LOW | 0 | Coast (free spin) |

FisBot uses **active braking** (IN1=IN2=HIGH, ENA=255) rather than coasting, which gives sharper stops.

### 3.2 ESP32 ↔ Arduino Mega UART

The ESP32 uses 3.3V logic. The Arduino Mega uses 5V logic. The TX line from the Mega must be divided down before reaching the ESP32's RX pin.

```
MEGA TX1 (Pin 18, 5V logic)
        │
       [1kΩ]
        │
        ├──────────────► ESP32 GPIO16 (RX2, 3.3V max)
        │
       [2kΩ]
        │
       GND

Voltage at ESP32 RX = 5V × (2kΩ / (1kΩ + 2kΩ)) = 3.33V  ✓


ESP32 GPIO17 (TX2, 3.3V logic)
        │
        └──────────────► MEGA RX1 (Pin 19)   (direct, no divider)
                         3.3V reads as HIGH on 5V Mega  ✓

Common GND between Mega and ESP32 is REQUIRED.
```

> **Why no divider on ESP32→Mega?**
> The Mega's input threshold for logic HIGH is ~2.0V. The ESP32 outputs 3.3V, which is above that threshold. The Mega reads it correctly without any level shifting.

### 3.3 Flashlight LED → Mega

```
Mega Pin 7 ──[220Ω]── LED(+) ── LED(−) ── GND
```

The 220Ω resistor limits current to ~(5V − 2V) / 220Ω ≈ 14mA, within the Mega's 40mA per-pin limit.

### 3.4 Full Pin Summary

| Pin | Type | Connected To |
|---|---|---|
| 5 | PWM output | L298N ENA (left motor speed) |
| 6 | PWM output | L298N ENB (right motor speed) |
| 7 | Digital output | Flashlight LED (via 220Ω) |
| 8 | PWM output | Status RGB LED Red |
| 9 | PWM output | Status RGB LED Green |
| 10 | PWM output | Status RGB LED Blue |
| 18 (TX1) | UART TX | ESP32 GPIO16 via 1k/2k divider |
| 19 (RX1) | UART RX | ESP32 GPIO17 direct |
| 22 | Digital output | L298N IN1 (left direction) |
| 23 | Digital output | L298N IN2 (left direction) |
| 24 | Digital output | L298N IN3 (right direction) |
| 25 | Digital output | L298N IN4 (right direction) |
| 36 | Digital output | Red flashing LED |
| 37 | Digital output | White flashing LED |
| 39 | 1-Wire | DS18B20 temperature IC |
| 40 | Digital output | HC-SR04 TRIG |
| 41 | Digital input | HC-SR04 ECHO |
| 45 | Digital I/O | DHT11 data |
| A0 | Analog input | MQ2 gas sensor |
| A2 | Analog input | Water level sensor |
| SDA/SCL (20/21) | I2C | AMG8833 thermal camera |

---

## 4. Arduino Mega Firmware

The Mega firmware lives in `fisbot-mega/feb28/fisbot-mega/` and is split into modules compiled as a single Arduino sketch.

```
fisbot-mega.ino      ← entry point (setup + loop)
motor.cpp / .h       ← L298N drive, PWM ramping, command parsing
esp32-com.cpp / .h   ← UART RX/TX, JSON telemetry serialization
sensors.cpp / .h     ← all sensor read functions
flashlight.cpp / .h  ← LED toggle
timing.cpp / .h      ← task scheduler (runTask)
```

### 4.1 Main Loop Structure

```cpp
void loop() {
    readSensors();    // runs sensor tasks at their individual rates (non-blocking)
    motorControl();   // reads UART commands + runs 40 Hz motor task
    espComm();        // sends telemetry JSON at 10 Hz
}
```

**There are no `delay()` calls or `Serial.println()` calls in `loop()`.**
Every function uses the task scheduler to gate work behind time checks, so `loop()` runs as fast as possible — typically thousands of iterations per second. The actual work rate is controlled by the task intervals, not by blocking.

### 4.2 Motor Control & PWM

#### H-Bridge Operation

The L298N ENA/ENB pins are driven with PWM (Pulse Width Modulation). PWM works by switching the output rapidly between fully on (5V) and fully off (0V). The **duty cycle** — the fraction of time spent ON — determines how much average voltage reaches the motor:

```
PWM = 255 (100% duty cycle)       PWM = 128 (50% duty cycle)

 ┌──────────────────┐              ┌─────────┐         ┌──
 │                  │              │         │         │
─┘                  └─────         ┘         └─────────┘
 ◄────── 1 period ─────►           ◄── 50% ──►◄─ 50% ─►

 Full voltage → full speed         Half voltage → ~half speed
```

The Mega uses `analogWrite(pin, value)` where value 0–255 maps to 0–100% duty cycle.

#### Pin Control Logic

```
FORWARD:            REVERSE:            BRAKE:
IN1=HIGH IN2=LOW    IN1=LOW  IN2=HIGH   IN1=HIGH IN2=HIGH
ENA=PWM             ENA=PWM             ENA=255
```

#### Motor Constants

| Constant | Value | Meaning |
|---|---|---|
| `MAX_PWM` | 180 | Top speed (180/255 = 70% duty cycle) |
| `RAMP_STEP` | 4 | PWM change per motor tick |
| `CONTROL_HZ` | 40 | Motor task rate (ticks per second) |
| `CMD_TIMEOUT_MS` | 250 | Hard brake if no command for this long |

`MAX_PWM = 180` rather than 255 is intentional — it keeps the robot at a manageable speed and reduces current draw.

### 4.3 PWM Ramping

FisBot does **not** jump directly to the target PWM. Instead it steps toward the target by `RAMP_STEP` each motor tick. This prevents mechanical shock and large current surges on startup.

```
ramp_toward(current, target, step):
    diff = target - current
    if diff >  step: return current + step
    if diff < -step: return current - step
    return target                           ← reached target exactly
```

**Ramp profile — W key held (forward command):**

```
PWM
180 │                                               ●●●●●●●
    │                                          ●●●●●
    │                                     ●●●●●
    │                                ●●●●●
    │                           ●●●●●
 90 │                      ●●●●●
    │                 ●●●●●
    │            ●●●●●
    │       ●●●●●
    │  ●●●●●
  0 └─────────────────────────────────────────────────────► time
    0        250ms      500ms      750ms     1000ms   1125ms
    │                                                   ▲
    W pressed                              Full speed reached
```

**Numbers:**
Target PWM = 180. Step = 4. Ticks to reach target = ceil(180 / 4) = **45 ticks**.
At 40 Hz, that is 45 × 25ms = **1.125 seconds** from key press to full speed.

**Ramp profile — W released (stop command):**

```
PWM
180 │●●●●
    │    ●●●●
    │        ●●●●
    │            ●●●●
 90 │                ●●●●
    │                    ●●●●
    │                        ●●●●
    │                            ●●●●
    │                                ●●●●
  0 └──────────────────────────────────────► time
    │                                  ▲
    W released                  Hard brake applied
                                (target==0 → brake_all())
```

When the target is 0, FisBot applies a **hard brake** rather than coasting to zero — IN1=IN2=HIGH. This gives much sharper stops than letting PWM ramp to 0.

### 4.4 Command Timeout & Safety Brake

```
lastCmdMs updated here
        │
        ▼
────────●──────────────────────────────────────────────►  time
  command received                          250ms later
                                                │
                                                ▼
                                        hard_brake_all() fires
                                        targetLeft  = 0
                                        targetRight = 0
                                        Motors stop immediately
```

The timeout exists as a **deadman switch**: if WiFi drops, the GUI crashes, or the cable is unplugged, the robot stops within 250ms rather than driving into a wall indefinitely.

Recovery is automatic — the next valid `C,+,-\n` frame resets `lastCmdMs` and motors respond normally again.

**Why 250ms?**
The GUI sends at 40 Hz → a command arrives every 25ms → 10 packets fit in the 250ms window. Even if 9 consecutive packets are lost (very unlikely on a local WiFi AP), the robot keeps running. Only a full 250ms blackout triggers the brake.

### 4.5 Task Scheduler

All time-sensitive work is managed by a minimal cooperative task scheduler defined in `timing.h`:

```cpp
struct Task {
    void (*func)();       // function to call
    unsigned long interval;  // minimum ms between calls
    unsigned long lastRun;   // timestamp of last execution
};

void runTask(Task& task) {
    unsigned long now = millis();
    if (now - task.lastRun >= task.interval) {
        task.lastRun = now;
        task.func();
    }
}
```

`runTask()` is **non-blocking** — if it's not time yet, it returns immediately. This means all tasks can coexist in the same `loop()` without any one task starving the others.

**Registered tasks and their rates:**

| Task | Rate | Interval | Purpose |
|---|---|---|---|
| `motorTask` | 40 Hz | 25 ms | Update PWM ramp + write to L298N |
| `sendSerialDataTask` | 10 Hz | 100 ms | Serialize + send telemetry JSON |
| `amgTask` | 10 Hz | 100 ms | Read AMG8833 8×8 thermal array |
| `dhtTask` | 1 Hz | 1000 ms | Read DHT11 temperature + humidity |
| `mq2Task` | 1 Hz | 1000 ms | Read MQ2 gas analog value |
| `waterLevelTask` | 10 Hz | 100 ms | Read water level analog value |
| `ultrasonicTask` | 10 Hz | 100 ms | Trigger HC-SR04, measure echo |
| 'flashLEDTask' | 1 Hz | 1000 ms | Flashes white and red LEDs |

**Why not use interrupts or RTOS?**
For FisBot's workload, cooperative scheduling is sufficient. The most time-sensitive task (motor at 40 Hz) has 25ms of slack per tick. As long as no individual task blocks for more than ~15ms, timing holds. The most potentially blocking task — telemetry JSON serialization and UART TX — is rate-limited to 10 Hz precisely to give motor control room to breathe.

### 4.6 Sensor Modules

#### AMG8833 Thermal Camera (I2C, 10 Hz)

The AMG8833 is an 8×8 grid of infrared thermopile sensors. It reads 64 independent surface temperatures in a ~60° field of view, no contact required.

```
8×8 pixel grid (64 readings):

  Col:  0    1    2    3    4    5    6    7
Row 0: [T00][T01][T02][T03][T04][T05][T06][T07]
Row 1: [T10][T11][T12][T13][T14][T15][T16][T17]
Row 2: [T20][T21][T22][T23][T24][T25][T26][T27]
Row 3: [T30][T31][T32][T33][T34][T35][T36][T37]
Row 4: [T40][T41][T42][T43][T44][T45][T46][T47]
Row 5: [T50][T51][T52][T53][T54][T55][T56][T57]
Row 6: [T60][T61][T62][T63][T64][T65][T66][T67]
Row 7: [T70][T71][T72][T73][T74][T75][T76][T77]

Each value: temperature in °C (float, ~0.25°C resolution)
Serialized into JSON as: "amg_heatmap": [T00, T01, ..., T77]  (64 floats)
```

The sensor communicates over I2C. The Mega tries address `0x69` first, then `0x68` as fallback.

#### DHT11 (GPIO, 1 Hz)

Capacitive humidity + NTC temperature sensor on a single-wire protocol. Slow (1 Hz max) but simple. Provides `ambient_temp` (°C) and `humidity` (%).

#### DS18B20 (1-Wire, ~5 Hz)

Digital thermometer IC on a single wire. Mounted inside the robot chassis to measure the robot's internal temperature (`fisbot_temp`). Uses 10-bit resolution (~0.25°C steps). The async conversion mode is used (`setWaitForConversion(false)`) to avoid the 188ms blocking conversion wait.

#### MQ2 Gas Sensor (Analog, 1 Hz)

Electrochemical sensor sensitive to smoke, LPG, CO, and other combustible gases. Returns a 10-bit ADC value (0–1023) on pin A0. Higher = more gas detected. Requires a 24-hour burn-in for accurate calibration.

#### Water Level Sensor (Analog, 10 Hz)

Resistive strip sensor submerged in water. Returns a 10-bit ADC value proportional to depth. Used to detect if the robot is in contact with water.

#### HC-SR04 Ultrasonic Distance (GPIO, 10 Hz)

```
        TRIG pulse (10µs)
Mega ──────────────────►  HC-SR04  ──►  40kHz burst (8 pulses)
                                    ◄── echo off surface
Mega ◄─────────────────  ECHO pin high for duration of round-trip

Distance = (echo_duration_µs × 0.0343) / 2  cm
```

The `pulseIn(ECHO_PIN, HIGH, 30000)` call has a 30ms timeout, so if no echo returns (open space), it does not block indefinitely.

### 4.7 Telemetry Serialization

Every 100ms (`sendSerialDataTask` at 10 Hz), the Mega serializes all sensor data into a single JSON string and sends it over Serial1:

```cpp
void serializeData() {
    StaticJsonDocument<1024> doc;
    doc["type"]                = "telemetry";   // ← ESP32 uses this to forward
    doc["fisbot_temp"]         = sensorData.fisbot_temp;
    doc["amg_temp"]            = sensorData.amg_temp;
    doc["ambient_temp"]        = sensorData.ambient_temp;
    doc["humidity"]            = sensorData.humidity;
    doc["gas"]                 = sensorData.gas;
    doc["water_level"]         = sensorData.water_level;
    doc["ultrasonic_distance"] = sensorData.ultrasonic_distance;

    JsonArray heatmap = doc.createNestedArray("amg_heatmap");
    for (int i = 0; i < 64; i++) heatmap.add(sensorData.amg_heatmap[i]);

    JsonArray motor = doc.createNestedArray("motor_state");
    motor.add(targetLeft);     // -1, 0, or +1
    motor.add(targetRight);    // -1, 0, or +1

    serializeJson(doc, jsonData, sizeof(jsonData));
}
```

**Why 10 Hz and not faster?**
At 115200 baud, one byte takes 8/115200 ≈ **69 µs**. A 1KB JSON packet (1024 bytes) takes 1024 × 69µs ≈ **71ms** to clock out over UART. `Serial1.println()` is **blocking** — the Mega sits and waits for every byte to shift out.

If we ran this at 40 Hz (every 25ms), the 71ms TX would overlap the next call before it finished, and more importantly it would consume 71ms of CPU time in a 25ms window — impossible. At 10 Hz (every 100ms), the 71ms TX fits within the 100ms window with 29ms of margin for motor ticks and sensor reads.

```
Timeline at 10 Hz telemetry:

ms:  0         25        50        75        100       125
     │         │         │         │         │         │
     [motor][──JSON TX 71ms──────────────][motor][motor][JSON TX...]
     [motor]   [motor]   [motor]   [motor]          ▲
                                                     │
                                          Motor misses at most 1–2 ticks
                                          during JSON TX (acceptable)
```

---

## 5. ESP32 Firmware

The ESP32 firmware lives in `ESP32/ESP-32 Sketchs/fisbo_sketch_jan27a_phase4/`.

### 5.1 WiFi Access Point

The ESP32 runs as a **WiFi Access Point**, not a client. The laptop connects to the ESP32's network directly — no router required.

| Setting | Value |
|---|---|
| SSID | `Firebot-ESP32` |
| Password | `Firebot` |
| ESP32 IP | `192.168.4.1` (default SoftAP address) |
| TCP port | `9000` |
| Protocol | TCP, newline-delimited JSON |

The laptop GUI connects to `192.168.4.1:9000` and exchanges JSON messages separated by `\n`.

### 5.2 TCP Message Handling

The ESP32 handles three types of messages from the GUI:

#### Ping
```json
{"type":"ping","seq":42,"ts_ms":1234567}
```
Response:
```json
{"type":"pong","seq":42,"ts_ms":5678}
```
Used by the GUI to detect link health. If no pong arrives for 1500ms, the link is marked STALE.

#### Control
```json
{"type":"control","left":1.0,"right":1.0,"seq":139}
```
The ESP32 **discretizes** the float values before forwarding:

```
discretize_cmd(x):
    if x >=  0.5 → return  1
    if x <= -0.5 → return -1
    else         → return  0

left=1.0   → +1
left=0.3   → 0   ← below threshold, treated as STOP
left=-0.8  → -1
```

This means FisBot has three speeds per motor: **full forward**, **stop**, **full reverse**. No intermediate throttle.

After discretization, sent to Mega via UART: `C,+,+\n`

The ESP32 also sends an ACK back to the GUI:
```json
{"type":"ack","left_raw":1.0,"right_raw":1.0,"left":1,"right":1}
```

#### Flashlight
```json
{"type":"flashlight","state":1}
```
Sent to Mega via UART: `F,1\n` or `F,0\n`

### 5.3 UART Bridge

The ESP32's `loop()` runs at ~1 kHz (1ms `delay()` at end). Each iteration it:

1. Accepts a new TCP client if none is connected
2. Drains the TCP RX buffer and dispatches messages to `handle_tcp_message()`
3. Drains the UART2 RX buffer and forwards lines to `forward_uart_to_gui()`

```cpp
static void forward_uart_to_gui(const String& line) {
    if (!client || !client.connected()) return;

    if (line.startsWith("{")) {
        // JSON telemetry from Mega — forward directly (already has "type":"telemetry")
        client.print(line);
        client.print('\n');
        return;
    }

    if (line.startsWith("STATE,") && line.length() >= 9) {
        // Legacy format — wrap in JSON for GUI
        ...
    }
}
```

The Mega's telemetry JSON already includes `"type":"telemetry"`, so the ESP32 forwards it **without parsing** — just a raw string copy to the TCP socket. This is intentional: parsing a 1KB JSON on the ESP32 to add one field would waste ~50µs and risk heap fragmentation.

---

## 6. Python GUI

The GUI lives in `fisbot-gui/src/drone_gui/` and is built with **PySide6** (Qt6 for Python).

### 6.1 Application Architecture

```
main.py
  └── App (QObject)
        ├── Keybinds            ← keyboard input (WASD + F + T)
        ├── ESPTcpClient        ← background thread: TCP socket to ESP32
        ├── VideoReceiver       ← background thread: USB webcam frames
        ├── FrameBus            ← thread-safe frame handoff
        ├── VideoHealth         ← detects stale/dead video feed
        ├── EventLog            ← rolling 200-entry in-memory log
        └── MainWindow          ← Qt UI
              ├── video_label   ← video + optional thermal overlay
              ├── status group  ← lamps for Video, ESP, Thermal, Flashlight
              ├── telem group   ← 7 sensor readout fields
              ├── controls      ← Direction / Left / Right
              └── events list   ← live event log scrollback
```

**Three Qt timers drive the UI:**

| Timer | Interval | Purpose |
|---|---|---|
| `_control_ui_timer` | 25ms (40 Hz) | Refresh direction/L/R labels from keybinds |
| `_control_tx_timer` | 25ms (40 Hz) | Send current drive command to ESP32 |
| `_video_ui_timer` | 33ms (~30 Hz) | Pull latest frame from FrameBus, render to QLabel |
| `_esp_ui_timer` | 50ms (20 Hz) | Check link state, drain log buffers, update telemetry display |

All timers run on the Qt main thread. Network and video I/O run on separate daemon threads.

### 6.2 WASD Drive Control

Keys are captured via a **global Qt event filter** — they work regardless of which widget has focus:

```
W → forward  += 1.0
S → forward  -= 1.0
A → turn     += 1.0   (left turn: spin left motor backward)
D → turn     -= 1.0   (right turn: spin right motor backward)

left  = clamp(forward - turn)
right = clamp(forward + turn)
```

**Direction mapping:**

| Keys held | forward | turn | left | right | Direction |
|---|---|---|---|---|---|
| W | +1 | 0 | +1.0 | +1.0 | FORWARD |
| S | -1 | 0 | -1.0 | -1.0 | BACKWARD |
| A | 0 | +1 | -1.0 | +1.0 | LEFT (pivot) |
| D | 0 | -1 | +1.0 | -1.0 | RIGHT (pivot) |
| W+A | +1 | +1 | 0.0 | +1.0 | CURVE LEFT |
| W+D | +1 | -1 | +1.0 | 0.0 | CURVE RIGHT |
| none | 0 | 0 | 0.0 | 0.0 | STOP |

**Tank drive geometry** — FisBot uses tank/skid steering:

```
            FORWARD
               ▲
    Left   ┌───┴───┐   Right
    wheel  │       │   wheel
    ──►    │  Bot  │    ──►
           │       │
           └───────┘

Turn LEFT: left wheel stops/reverses, right wheel drives forward
Turn RIGHT: right wheel stops/reverses, left wheel drives forward
```

### 6.3 Flashlight & Thermal Keys

`F` and `T` are **toggle keys**, not hold keys. Each press flips the state and emits a Qt signal:

```python
# In Keybinds.on_key_event():
if k == Qt.Key.Key_F:
    self._flashlight_on = not self._flashlight_on
    self.flashlight_toggled.emit(self._flashlight_on)   # → App._on_flashlight_toggle()

if k == Qt.Key.Key_T:
    self._thermal_on = not self._thermal_on
    self.thermal_toggled.emit(self._thermal_on)          # → App._on_thermal_toggle()
```

**F key signal chain:**
```
F pressed → flashlight_toggled(True)
          → App._on_flashlight_toggle(True)
          → esp.send_flashlight(True)          ← queues message for network thread
          → window.set_flashlight_status(True) ← updates lamp indicator in UI
          → event_log.info("Flashlight ON")

Network thread picks up dirty flag:
          → sends {"type":"flashlight","state":1} to ESP32 via TCP
          → ESP32 receives, sends "F,1\n" to Mega via UART
          → Mega read_frame_nonblocking() catches "F," prefix
          → setFlashlight(true) → digitalWrite(7, HIGH)
```

**T key** only affects the GUI — no network message is sent. It toggles `_thermal_on` in `MainWindow`, which controls whether `set_video_frame()` blends the heatmap.

### 6.4 Thermal Heatmap Overlay

When the AMG8833 sensor is connected and thermal overlay is active (`T` pressed), each video frame is composited with a false-colour heat map.

#### How It Works

```python
def _apply_heatmap_overlay(self, frame):
    # 1. Reshape the 64-float list into an 8×8 numpy array
    arr = np.array(self._heatmap, dtype=np.float32).reshape(8, 8)

    # 2. Normalize to 0–255 based on min/max in this frame
    mn, mx = arr.min(), arr.max()
    if mx > mn:
        arr = (arr - mn) / (mx - mn) * 255.0
    arr = arr.astype(np.uint8)

    # 3. Apply JET colormap (cold=blue, warm=green, hot=red)
    colored = cv2.applyColorMap(arr, cv2.COLORMAP_JET)

    # 4. Scale 8×8 → video resolution using bilinear interpolation
    colored = cv2.resize(colored, (w, h), interpolation=cv2.INTER_LINEAR)

    # 5. Alpha-blend: 60% video + 40% thermal
    return cv2.addWeighted(frame, 0.6, colored, 0.4, 0)
```

#### Colormap Reference (JET)

```
Temperature (relative, normalized 0→1):

  0.0       0.25      0.5       0.75      1.0
   │         │         │         │         │
   ▼         ▼         ▼         ▼         ▼
 BLUE      CYAN      GREEN    YELLOW      RED

Cold ◄──────────────────────────────────► Hot
```

The normalization is **per-frame relative** — the coldest pixel in each frame maps to blue, the hottest to red, regardless of absolute temperature. This maximizes contrast in whatever temperature range is present.

**With no sensor connected:** all 64 values are 0.0. min == max → else branch → arr = all zeros → COLORMAP_JET at 0 → dark blue. Blended 40% over video → purple tint. This is expected behaviour.

**With sensor connected:** you will see the robot's thermal signature overlaid on the camera view. Heat sources (fire, motors, people) appear red/orange; ambient background appears blue/green.

#### Spatial Resolution

The 8×8 sensor is interpolated to fill the video frame using bilinear interpolation (`INTER_LINEAR`). Each thermal "pixel" covers approximately 640/8 = 80 video pixels wide and 360/8 = 45 video pixels tall — a soft, smooth overlay rather than sharp blocks.

```
AMG pixel grid (8×8)          After cv2.resize to 640×360

 ┌──┬──┬──┬──┬──┬──┬──┬──┐    ┌────────────────────────────┐
 │  │  │  │  │  │  │  │  │    │                            │
 ├──┼──┼──┼──┼──┼──┼──┼──┤    │  Smooth bilinear           │
 │  │  │  │██│██│  │  │  │    │  gradient — hot spot       │
 ├──┼──┼──┼──┼──┼──┼──┼──┤    │  becomes a soft red        │
 │  │  │  │██│██│  │  │  │    │  blob on screen            │
 └──┴──┴──┴──┴──┴──┴──┴──┘    └────────────────────────────┘
  ██ = hot pixel                bilinear fills the gaps
```

### 6.5 Telemetry Display

Telemetry arrives at 10 Hz from the Mega (via ESP32). The GUI's 20 Hz ESP UI timer polls for the latest `Telemetry` object and calls `window.set_telemetry(tel)`.

The `Telemetry` dataclass maps directly to the Mega's JSON fields:

```python
@dataclass(frozen=True)
class Telemetry:
    fisbot_temp: float        # DS18B20 — robot internal (°C)
    amg_temp: float           # AMG8833 thermistor — board temp (°C)
    ambient_temp: float       # DHT11 — room temperature (°C)
    humidity: float           # DHT11 — relative humidity (%)
    gas: float                # MQ2 — combustible gas (ADC 0–1023)
    water_level: float        # Resistive sensor (ADC 0–1023)
    ultrasonic_distance: float  # HC-SR04 echo duration (µs)
    amg_heatmap: tuple        # 64 floats — 8×8 thermal pixels (°C)
    motor_state: tuple        # (left, right) — what Mega is commanding
```

---

## 7. Packet Reference

### 7.1 GUI → ESP32 Packets

All packets are newline-terminated JSON over TCP.

#### Ping (every 500ms)
```json
{
  "type": "ping",
  "seq": 42,
  "ts_ms": 1711234567890
}
```

#### Drive Control (40 Hz)
```json
{
  "type": "control",
  "seq": 139,
  "ts_ms": 1711234567915,
  "left": 1.0,
  "right": 1.0
}
```
`left` and `right` are floats in `[-1.0, 1.0]`. The ESP32 discretizes them to `{-1, 0, +1}` before forwarding.

#### Flashlight Toggle (on key press only)
```json
{
  "type": "flashlight",
  "state": 1
}
```
`state` is `1` (on) or `0` (off).

### 7.2 ESP32 → GUI Packets

#### Pong
```json
{
  "type": "pong",
  "seq": 42,
  "ts_ms": 8765
}
```

#### Control ACK
```json
{
  "type": "ack",
  "left_raw": 1.0,
  "right_raw": 1.0,
  "left": 1,
  "right": 1,
  "ts_ms": 8766
}
```

#### Telemetry (forwarded from Mega, 10 Hz)
```json
{
  "type": "telemetry",
  "fisbot_temp": 24.5,
  "amg_temp": 25.1,
  "ambient_temp": 22.3,
  "humidity": 41.0,
  "gas": 87.0,
  "water_level": 0.0,
  "ultrasonic_distance": 1240.0,
  "amg_heatmap": [
    21.5, 21.5, 22.0, 22.0, 21.75, 21.5, 21.25, 21.0,
    21.5, 22.0, 22.5, 23.0, 22.75, 22.5, 22.0,  21.5,
    22.0, 22.5, 35.0, 36.5, 36.0,  23.0, 22.5,  22.0,
    22.0, 23.0, 36.5, 42.0, 41.5,  35.5, 23.0,  22.0,
    22.0, 23.0, 35.5, 41.5, 41.0,  35.0, 23.0,  22.0,
    22.0, 22.5, 35.0, 36.0, 35.5,  23.0, 22.5,  22.0,
    21.5, 22.0, 22.5, 23.0, 22.75, 22.5, 22.0,  21.5,
    21.0, 21.5, 21.5, 22.0, 21.75, 21.5, 21.25, 21.0
  ],
  "motor_state": [1, 1]
}
```

The `amg_heatmap` array is row-major, top-left to bottom-right. The centre pixels (rows 2–5, cols 2–5) show elevated temperatures — this is what a heat source in front of the robot looks like.

### 7.3 ESP32 → Mega UART Commands

Sent over Serial2 (GPIO17) at 115,200 baud. Each command is a short ASCII line terminated with `\n`.

| Format | Example | Meaning |
|---|---|---|
| `C,{L},{R}\n` | `C,+,+\n` | Drive: left=forward, right=forward |
| `C,{L},{R}\n` | `C,-,-\n` | Drive: left=reverse, right=reverse |
| `C,{L},{R}\n` | `C,-,+\n` | Drive: left=reverse, right=forward (pivot LEFT) |
| `C,{L},{R}\n` | `C,0,0\n` | Drive: stop both motors |
| `F,{S}\n` | `F,1\n` | Flashlight ON |
| `F,{S}\n` | `F,0\n` | Flashlight OFF |

Where `{L}` and `{R}` are one of: `+` (+1), `-` (-1), `0` (0).
Where `{S}` is `1` (on) or `0` (off).

The Mega's `read_frame_nonblocking()` handles both `C` and `F` prefixes on the same UART stream:

```
Incoming byte stream on Serial1:
C , + , + \n F , 1 \n C , - , + \n
│           │         │           │
└──control──┘└─light──┘└──control─┘
```

### 7.4 Mega → ESP32 Telemetry JSON

Sent over Serial1 (pin 18/TX1) at 115,200 baud, 10 Hz. The JSON is up to 1024 bytes. The ESP32 detects the `{` first character and forwards it directly to the TCP client without re-parsing.

```
Mega Serial1 TX stream (one line = one JSON packet, every 100ms):

{"type":"telemetry","fisbot_temp":24.5,"amg_temp":25.1,"ambient_temp":22.3,
"humidity":41.0,"gas":87.0,"water_level":0.0,"ultrasonic_distance":1240.0,
"amg_heatmap":[21.5,21.5,...,21.0],"motor_state":[1,1]}\n
```

---

## 8. Timing Reference

```
Component          Rate        Period      Notes
───────────────────────────────────────────────────────────────────────────
GUI control TX     40 Hz       25 ms       Timer-based, not event-based
GUI video render   ~30 Hz      33 ms       Limited by webcam frame rate
GUI ESP UI update  20 Hz       50 ms       Polls telemetry + link state
GUI control UI     40 Hz       25 ms       Updates direction display

WiFi TCP latency   —           1–5 ms      Local AP, no internet routing
ESP32 loop         ~1 kHz      ~1 ms       delay(1) floor

UART baud rate     115,200     —           7-byte frame ≈ 0.5 ms TX
UART C,+,+\n       40 Hz       25 ms       Driven by GUI TX rate

Mega loop          ~kHz        <1 ms       No blocking in loop()
Motor task         40 Hz       25 ms       runTask gated
Motor ramp         4 per tick  —           45 ticks = 1.125s full ramp
Motor timeout      —           250 ms      Hard brake after 10 missed cmds

Telemetry TX       10 Hz       100 ms      Rate-limited to fit UART TX time
Telemetry UART TX  —           ~71 ms      1024 bytes @ 115200 baud
AMG8833 read       10 Hz       100 ms
DHT11 read         1 Hz        1000 ms
MQ2 read           1 Hz        1000 ms
Water level read   10 Hz       100 ms
Ultrasonic read    10 Hz       100 ms
───────────────────────────────────────────────────────────────────────────
```

---

## 9. Control Loop Timing Diagram

End-to-end latency from keypress to first motor movement:

```
Time (ms)
    0 ──── W key pressed
    │
    │      [GUI: key captured immediately by Qt event filter]
    │      [_pressed set updated, command() now returns left=1.0 right=1.0]
    │
   25 ──── Control TX timer fires (40 Hz)
    │      send_control(1.0, 1.0) → sets _ctrl_dirty flag
    │
    │      [Network thread picks up dirty flag within ~1ms]
   26 ──── TCP packet sent: {"type":"control","left":1.0,"right":1.0}
    │
    │      [WiFi latency ~1–5ms]
   30 ──── ESP32 receives packet
    │      discretize: 1.0 → +1, 1.0 → +1
    │      uart_send_control(+1, +1)
   30.5 ── UART frame "C,+,+\n" fully transmitted (0.5ms @ 115200)
    │
    │      [Mega Serial1 RX buffer has new data]
   31 ──── Mega read_frame_nonblocking() returns true
    │      targetLeft=1, targetRight=1, lastCmdMs=31
    │
    │      [Motor task hasn't fired yet — waiting for 25ms tick]
   50 ──── Motor task fires (25ms after last tick)
    │      targetPwmL = 1 × 180 = 180
    │      pwmLeft = ramp_toward(0, 180, 4) = 4
    │      analogWrite(L_EN, 4)   ← MOTOR FIRST MOVES (faintly)
    │      analogWrite(R_EN, 4)
    │
   75 ──── Motor task tick 2: pwmLeft=8
  100 ──── Motor task tick 3: pwmLeft=12
   ...
 1175 ──── Motor task tick 45: pwmLeft=180  ← FULL SPEED

End-to-end first response: ~50ms  (keypress → first motor movement)
End-to-end full speed:    ~1175ms (keypress → maximum PWM)
```

---

## 10. Telemetry Return Path Timing

```
Time (ms)
    0 ──── Mega sendSerialDataTask fires (every 100ms)
    │      serializeData() builds 1024-byte JSON
    │      Serial1.println(jsonData) begins
    │
   71 ──── UART TX complete (1024 bytes @ 115200 baud)
    │
    │      [ESP32 Serial2 RX buffer accumulates the line]
   72 ──── ESP32 read_uart_line() returns complete line
    │      line.startsWith("{") → true
    │      client.print(line)  → TCP send to GUI
    │
    │      [WiFi latency ~1–5ms]
   76 ──── GUI tcp_client network thread receives line
    │      parse_message() → type="telemetry"
    │      parse_telemetry() → Telemetry dataclass
    │      self._telemetry = tel   (thread-safe via lock)
    │
    │      [GUI _esp_ui_timer fires every 50ms]
  ~100 ─── _update_esp_ui() runs
    │      tel = esp.get_state()[1]
    │      window.set_telemetry(tel) → updates all 7 sensor labels
    │      self._heatmap = tel.amg_heatmap  → available for overlay
    │
    │      [Next video frame render]
  ~133 ─── _update_video_ui() fires
    │      if thermal_on: frame = _apply_heatmap_overlay(frame)
    │      video_label.setPixmap(scaled)
    │
Total latency Mega→screen: ~57ms (UART) + ~50ms (UI poll) = ~107ms typical
```

---

*FisBot — ELEC 3907 Group 1F — Winter 2026*
