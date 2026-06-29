# FISBOT Report — Draft Sections
# Cole Section & Alex Section + Appendix Contributions
# Paste into main report document and apply existing formatting template.
# -----------------------------------------------------------------------

---

# Alex Section

## Mechanical Design Module (Alex)

The mechanical design of FISBOT encompasses the physical chassis, enclosures,
and mounting hardware that house all electronic and sensor components. The
design was produced entirely in Fusion 360 and exported for 3D printing.

The robot is built around a metal side-rail chassis that provides structural
rigidity for tank-drive operation over uneven terrain. Two custom 3D-printed
shells — a bottom platform and a top enclosure — mount inside and above the
metal frame respectively, providing flat surfaces for electronics mounting and
sensor placement. The following table summarises the printed components:

| Part | Description |
|---|---|
| Bottom Platform | Mounts to inner metal frame. Provides mounting surface for Arduino Mega, L298N motor driver, and main wiring harness. |
| Top Shell | Removable enclosure cover. Provides mounting positions for the flashlight, status LED, and upper sensors. |
| Water Level Sensor Bracket | Positions the water level sensor at the correct depth relative to the chassis floor. |
| Custom Fastener (Bolt Part) | Bespoke standoff/fastener designed to secure printed parts to the metal chassis without modification to the frame. |

The top shell underwent an iterative revision in which material was selectively
removed to reduce total weight and improve internal airflow for the exhaust fan
mounted at the rear of the enclosure.

The metal chassis side rails were modelled in 3D as reference geometry to
validate part fitment before printing, ensuring all printed components interface
correctly with the existing frame without requiring post-print modification.

---

## Power System Module (Alex)

FISBOT is powered by a 12V battery pack that supplies the drive system and
main electronics. The power architecture is designed to isolate high-current
motor loads from the microcontroller and communication subsystems to prevent
voltage sag from disrupting WiFi operation or sensor readings.

The power distribution is as follows:

- **12V rail:** Directly supplies the L298N motor driver (`VS` terminal) and
  the 4-pin exhaust fan.
- **5V regulated rail:** The L298N onboard 5V regulator (enabled via the
  onboard jumper) supplies the Arduino Mega via the `VIN` pin. This rail can
  source up to 1A, sufficient for the Mega and its directly powered sensors.
- **ESP32:** Powered from a dedicated USB battery pack entirely separate from
  the 12V system. This isolation was necessary because the ESP32's WiFi radio
  draws up to 250mA peak during initialisation, causing voltage sag on shared
  5V rails sufficient to prevent WiFi from initialising correctly.
- **Sensors (3.3V):** The AMG8833 thermal sensor is powered from the ESP32's
  onboard 3.3V regulator. All other sensors (DHT22, MQ-2, HC-SR04, water level)
  are powered from the Mega's 5V pin.

The separation of the ESP32 onto its own supply was determined empirically
during testing: when powered from the shared 5V rail, the WiFi access point
would initialise and then immediately drop, a symptom consistent with a
brownout during the WiFi radio power-up sequence.

---

## Motor Driver Module (Alex)

Motor drive is provided by an L298N dual H-bridge motor driver rated at 2A
per channel and up to 46V supply voltage. The driver receives direction and
speed signals from the Arduino Mega and independently controls the left and
right drive motors for tank-style differential steering.

The L298N is wired to the Arduino Mega as follows:

| L298N Terminal | Arduino Mega Pin | Function |
|---|---|---|
| ENA | 5 (PWM) | Left motor speed (PWM) |
| IN1 | 22 | Left motor direction A |
| IN2 | 23 | Left motor direction B |
| ENB | 6 (PWM) | Right motor speed (PWM) |
| IN3 | 24 | Right motor direction A |
| IN4 | 25 | Right motor direction B |
| VS | 12V battery | Motor power supply |
| VSS | 5V (Mega) | Logic supply |
| GND | GND | Common ground |

The enable pins (ENA, ENB) receive PWM signals from the Mega's hardware PWM
outputs at a maximum duty-cycle value of 180 out of 255, limiting peak motor
speed to approximately 70% of the supply voltage to protect the drive system.
Direction is set by asserting the corresponding IN pins HIGH or LOW prior to
writing the PWM value.

---
---

# Cole Section

## Motor Control Module (Cole)

The motor control firmware runs on the Arduino Mega and is responsible for
translating directional commands received from the ESP32 into smooth, safe
PWM drive signals for the L298N motor driver. The module is implemented in
`motor.cpp` and scheduled by the task scheduler at 40 Hz.

### Command Reception

Commands arrive from the ESP32 via UART (Serial1, 115200 baud) in the
format `C,<L>,<R>\n`, where `<L>` and `<R>` are single characters: `+`
(forward), `-` (reverse), or `0` (stop). These are parsed non-blocking,
character by character, using a static buffer so that UART reading never
blocks the control loop:

```cpp
bool read_frame_nonblocking(int& outL, int& outR) {
    static char buf[32];
    static int  idx = 0;
    while (Serial1.available() > 0) {
        char c = (char)Serial1.read();
        if (c == '\n') {
            // parse buf for C,+,- format
            ...
            return true;
        }
        buf[idx++] = c;
    }
    return false;
}
```

### PWM Ramping

To prevent abrupt torque spikes on motor startup, the firmware ramps the
PWM value toward the commanded target incrementally each control cycle.
The ramp step is 4 PWM counts per 25ms cycle (40 Hz), producing a ramp
time of approximately 1.1 seconds from stop to full speed. Maximum PWM
is capped at 180 (out of 255), limiting peak motor voltage.

### Deadman Safety Brake

If no valid command is received within 250ms, the firmware applies a hard
brake to both motors regardless of current state. This ensures the robot
stops if the WiFi link drops, the laptop is closed, or the control loop
stalls for any reason. The brake state sets both direction pins HIGH and
asserts full PWM on the enable pin, which engages the L298N's internal
braking mode.

---

## ESP32 Communication Module (Cole)

The ESP32 acts as a wireless bridge between the laptop GUI and the Arduino
Mega. It operates as a WiFi access point and TCP server, forwarding motor
commands and peripheral control messages to the Mega over UART, and
forwarding telemetry JSON from the Mega back to the connected GUI client.

### WiFi Access Point

The ESP32 creates an access point with SSID `Firebot-ESP32`. The laptop
connects to this network and opens a TCP socket to `192.168.4.1:9000`. Only
one client is supported at a time.

### TCP Protocol

All messages are newline-delimited JSON. The GUI sends the following
message types:

| Type | Direction | Purpose |
|---|---|---|
| `ping` | GUI → ESP32 | Heartbeat. ESP32 replies with `pong`. |
| `control` | GUI → ESP32 | Motor command with `left` and `right` float values (-1, 0, +1). |
| `flashlight` | GUI → ESP32 | Toggle flashlight. `state`: 1 = on, 0 = off. |

The ESP32 sends the following message types back to the GUI:

| Type | Direction | Purpose |
|---|---|---|
| `pong` | ESP32 → GUI | Heartbeat reply. |
| `telemetry` | ESP32 → GUI | Full sensor JSON forwarded directly from Mega. |

### UART Forwarding

Motor control commands received over TCP are discretised (values ≥ 0.5
become +1, ≤ -0.5 become -1, otherwise 0) and transmitted to the Mega
as `C,<L>,<R>\n`. Flashlight commands are transmitted as `F,<0|1>\n`.

Telemetry JSON arriving from the Mega on UART is accumulated
character-by-character into a static 1200-byte buffer. When a complete
newline-terminated line is received, it is forwarded directly to the TCP
client without parsing. This avoids the 1-second blocking timeout that
the standard `readStringUntil()` function would impose when waiting for
a newline that had not yet arrived.

The UART receive buffer was increased from the ESP32 default of 256 bytes
to 2048 bytes via `Serial2.setRxBufferSize(2048)` to accommodate the
approximately 500-byte telemetry JSON packets sent at 10 Hz.

---

## Telemetry Module (Cole)

The Arduino Mega serialises all sensor readings into a JSON document and
transmits it to the ESP32 at 10 Hz via Serial1. The telemetry task is
scheduled using the same `runTask` scheduler described in the Timing Module
section. The JSON document contains the following fields:

| Field | Source | Type |
|---|---|---|
| `fisbot_temp` | DS18B20 one-wire sensor | float (°C) |
| `amg_temp` | AMG8833 thermistor | float (°C) |
| `ambient_temp` | DHT22 | float (°C) |
| `humidity` | DHT22 | float (%) |
| `gas` | MQ-2 analog | float (ADC count) |
| `water_level` | Water level sensor analog | float (ADC count) |
| `ultrasonic_distance` | HC-SR04 | float (µs pulse width) |
| `amg_heatmap` | AMG8833 8×8 pixel array | array of 64 floats (°C) |
| `motor_state` | Internal firmware state | array of 2 ints [-1, 0, 1] |

The telemetry rate was reduced from an initial 40 Hz to 10 Hz after
identifying that serialising and transmitting the approximately 500-byte
JSON document via a 115200 baud UART requires approximately 43ms of
blocking time. At 40 Hz (25ms period) this exceeded the transmission
window, causing the control loop to stall. At 10 Hz (100ms period) the
43ms transmission fits within the period and motor control continues
uninterrupted.

---

## Graphical User Interface Module (Cole)

The operator GUI is a standalone desktop application built with Python and
the PySide6 (Qt) framework. It runs on the operator's laptop, connects to
the ESP32 over TCP, and provides real-time video, sensor telemetry, and
keyboard-based drive control.

### Architecture

The application is structured as three concurrent threads:

| Thread | Role |
|---|---|
| Qt main thread | Renders UI, handles keyboard input, updates displays at 20–40 Hz |
| TCP network thread | Manages socket connection, sends control/ping packets, receives telemetry/pong |
| Video thread | Captures webcam frames and publishes them to the UI via a thread-safe frame bus |

### Drive Control

The operator drives FISBOT using the keyboard:

| Key | Function |
|---|---|
| W | Forward |
| S | Reverse |
| A | Turn left |
| D | Turn right |
| W+A / W+D | Forward-left / Forward-right arc |
| F | Toggle flashlight |
| T | Toggle thermal overlay |

WASD keys are tracked as held-state (held = active, released = stop). F and T
are toggle keys that fire once per press. Motor commands are sent to the ESP32
at 40 Hz regardless of key state, ensuring the deadman timeout on the Mega
is continuously refreshed while keys are held.

### Telemetry Display

Incoming telemetry JSON is parsed and displayed in the GUI's status panel,
showing temperature, humidity, gas concentration, water level, and
ultrasonic distance readings updated at 10 Hz.

The motor state field is decoded into human-readable direction text
(FORWARD, REVERSE, LEFT, RIGHT, STOP) based on the reported left and right
motor values.

### Thermal Overlay

When the T key is pressed, the 8×8 AMG8833 pixel array (64 float values)
received in each telemetry packet is rendered as a thermal heatmap and
blended over the live video feed. The 8×8 array is resized to the full
video frame resolution using bicubic interpolation, normalised to the
observed temperature range, and colourised using the OpenCV JET colourmap.
The overlay is blended at 40% opacity so the video feed remains visible
beneath it.

### Link Health Monitoring

The GUI maintains a heartbeat with the ESP32 via ping/pong packets sent
every 500ms. If no pong is received within 1500ms, the link status
indicator changes to STALE. If the TCP socket closes for any reason, the
GUI automatically attempts to reconnect every 2 seconds without requiring
operator intervention.

### Packaging

The GUI is packaged as a standalone Windows executable using PyInstaller,
requiring no Python installation on the operator machine. The executable,
assets, and configuration files are self-contained in a single distributable
folder.

---
---

# 9 — Appendices (Cole & Alex Contributions)

## Appendix A — Full System Pinout (Cole & Alex)

### Arduino Mega 2560 Pin Assignment

**Motor Driver (L298N)**

| Mega Pin | L298N Terminal | Function |
|---|---|---|
| 5 (PWM) | ENA | Left motor speed |
| 22 | IN1 | Left direction A |
| 23 | IN2 | Left direction B |
| 6 (PWM) | ENB | Right motor speed |
| 24 | IN3 | Right direction A |
| 25 | IN4 | Right direction B |

**Sensors**

| Mega Pin | Sensor | Notes |
|---|---|---|
| A0 | MQ-2 gas sensor | Analog |
| A2 | Water level sensor | Analog |
| 39 | DS18B20 body temperature | OneWire, 4.7kΩ pull-up to 5V |
| 40 | HC-SR04 TRIG | Digital output |
| 41 | HC-SR04 ECHO | Voltage divider required (5V → 3.3V) |
| 45 | DHT22 data | 10kΩ pull-up to 5V |
| SDA (20) | AMG8833 SDA | I2C, 4.7kΩ pull-up to 3.3V |
| SCL (21) | AMG8833 SCL | I2C, 4.7kΩ pull-up to 3.3V |

**LEDs**

| Mega Pin | Component | Notes |
|---|---|---|
| 7 | Flashlight relay | HIGH = on |
| 8 (PWM) | RGB LED — Red | 220Ω resistor |
| 9 (PWM) | RGB LED — Green | 220Ω resistor |
| 10 (PWM) | RGB LED — Blue | 220Ω resistor |
| 36 | Red flash LED | Alternates with white at 1 Hz |
| 37 | White flash LED | Alternates with red at 1 Hz |

**Fan**

| Mega Pin | Fan Wire | Function |
|---|---|---|
| 11 (PWM) | Blue | PWM speed control |
| 43 | Green | Tachometer feedback |
| GND | Black | Ground |
| 12V supply | Yellow | Fan power |

**ESP32 UART Bridge**

| Mega Pin | ESP32 Pin | Notes |
|---|---|---|
| TX1 (18) | RX2 (GPIO 16) | Voltage divider required (5V → 3.3V) |
| RX1 (19) | TX2 (GPIO 17) | Direct connection (3.3V → 5V tolerant) |
| GND | GND | Common ground |

---

## Appendix B — TCP Communication Protocol (Cole)

All messages between the GUI and ESP32 are UTF-8 encoded, newline-delimited
JSON transmitted over a single TCP connection to port 9000.

**GUI → ESP32 Message Formats**

```json
{"type":"ping","seq":1,"ts_ms":1234567890}

{"type":"control","seq":2,"ts_ms":1234567890,"left":1.0,"right":1.0}

{"type":"flashlight","state":1}
```

**ESP32 → GUI Message Formats**

```json
{"type":"pong","seq":1,"ts_ms":98765}

{"type":"telemetry","fisbot_temp":22.5,"amg_temp":24.1,
 "ambient_temp":21.0,"humidity":45.2,"gas":312.0,
 "water_level":0.0,"ultrasonic_distance":1450.0,
 "amg_heatmap":[22.1,22.3,...],
 "motor_state":[1,1]}
```

**ESP32 → Mega UART Formats (115200 baud)**

```
C,+,+\n   (both motors forward)
C,-,-\n   (both motors reverse)
C,+,-\n   (turn right)
C,-,+\n   (turn left)
C,0,0\n   (stop)
F,1\n     (flashlight on)
F,0\n     (flashlight off)
```

---

## Appendix C — CAD File Index (Alex)

All files located in `/Cadwork/`. Exported from Fusion 360 in `.3mf` format.

| File | Revision Date | Description |
|---|---|---|
| `Fisbot Bottom Platform Feb 18.3mf` | Feb 18 | Base electronics platform |
| `Fisbot Top Shell March 1.3mf` | Mar 1 | Final top enclosure |
| `Top Test removing stuff.3mf` | Mar (iterative) | Weight-reduced top shell test |
| `Metal Chassis Side 3D.3mf` | — | Reference model of metal side rail |
| `Bolt_Part_FISBOT.3mf` | — | Custom chassis fastener |
| `waterlevel sensor.3mf` | — | Water level sensor mounting bracket |
