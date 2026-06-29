# Protocol contract (ESP32 ↔ Laptop)

Decisions:
- Transport: UDP
- Encoding: JSON (UTF-8)
- Drive model: tank tracks (left/right)

## Control (Laptop → ESP32)
Example:
```json
{"type":"control","seq":12,"ts_ms":1700000000000,"left":0.7,"right":0.7}
```

Fields:
- type: "control"
- seq: int
- ts_ms: int
- left: float [-1.0, 1.0]
- right: float [-1.0, 1.0]

Failsafe requirement:
- If no control received for >250 ms, force neutral outputs.

## Telemetry (ESP32 → Laptop)
Example:
```json
{"type":"telemetry","seq":91,"ts_ms":1700000000123,"battery_v":11.6,"co_ppm":5.0,"flame":1023}
```

Minimum fields displayed:
- battery_v
- co_ppm
- flame

## Heartbeat
Laptop sends:
```json
{"type":"ping","seq":1,"ts_ms":...}
```

ESP replies:
```json
{"type":"pong","seq":1,"ts_ms":...}
```
