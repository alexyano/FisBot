# fisbot-gui

Laptop-side GUI for a tracked tank-like drone.

## Purpose
- Display a live video feed on a laptop.
- Show "video live" and "ESP link" status indicators.
- Receive telemetry from an ESP32 over WiFi (e.g., CO ppm) and display it.
- Transmit control commands to the ESP32 using keyboard input (W/A/S/D).

This repository contains only the **laptop application**. ESP32 ↔ Arduino Nano firmware is out of scope here.

## Proposed runtime stack
- Python + PySide6 (Qt) for GUI
- OpenCV for video capture/decoding
- asyncio networking (UDP or TCP) for ESP32 comms
- PyInstaller for building a Windows `.exe`

## Folder map
- `src/drone_gui/ui/`      Qt UI (window, widgets, keybinds)
- `src/drone_gui/video/`   Video receiver + frame buffering + live detection
- `src/drone_gui/net/`     ESP32 client + transports + protocol + heartbeat
- `src/drone_gui/telemetry/` Models, parsing, storage, alarms
- `src/drone_gui/control/` WASD mapping -> control model -> rate-limited sending + failsafes
- `src/drone_gui/logging/` Logging and event log plumbing
- `config/`               Default/dev configuration (ports, URLs, rates)
- `scripts/`              Windows build/run helpers
- `docs/`                 Protocol contract + operator notes

## Build order (high level)
1. UI shell (placeholders)
2. Video service (render frames + "live" lamp)
3. Networking (receive telemetry + link lamp)
4. Controls (WASD -> control packets at fixed rate)
5. Packaging (PyInstaller -> `.exe`)

## Notes
- All non-README files are currently blank placeholders by design.
- Fill in `docs/protocol_contract.md` first to lock the ESP32 message formats.

Phase 0 — Project skeleton (no hardware)
Create repo with the folder tree above.
Add requirements.txt:
PySide6, opencv-python, PyYAML
Implement logging/log_setup.py and ensure logs write to:
console + logs/app.log
Create config/default.yaml with:
esp_host, esp_port, transport: udp|tcp
video_url (RTSP/UDP/http)
control_send_hz
video_live_threshold_ms (e.g., 500)

Phase 1 — GUI shell
Build ui/main_window.py:
Video panel area (placeholder)
“VIDEO LIVE” lamp (gray/red/green)
Telemetry fields grid (CO ppm, temp, humidity, battery, RSSI)
Connection status (ESP link lamp)
Event log pane (last N events)
Implement ui/widgets.py:
StatusLamp widget with states: OFF/OK/WARN/FAIL
TelemetryCard widget

Phase 2 — Video feed plumbing
Implement video/frame_bus.py:
thread-safe latest frame + last frame timestamp
Implement video/video_receiver.py:
OpenCV VideoCapture(video_url)
Loop in background thread
Push frames into FrameBus
Implement video/video_health.py:
is_live = (now - last_frame_time) < threshold
Wire video into GUI:
Qt timer (e.g., 30 fps) pulls latest frame and renders
Lamp turns green when live, red when stale, gray when not started

Phase 3 — ESP32 networking (no Arduino details)
Implement net/protocol.py:
message schema
encode/decode for chosen transport
Implement one transport first:
transport_udp.py (asyncio datagrams) or
transport_tcp.py (asyncio streams)
Implement net/esp_client.py:
connect/start
send control
receive telemetry
heartbeat ping/pong
callbacks/events to the UI layer
Add telemetry/store.py:
latest snapshot
optional history ring buffer for plotting later
Update GUI:
connection lamp green when link_alive
telemetry fields update on each message

Phase 4 — Control (WASD → control packets)
Implement control/control_model.py:
canonical state: throttle/yaw/pitch/roll
Implement ui/keybinds.py:
capture key press/release in Qt
maintain pressed-set
map:
W/S → pitch forward/back
A/D → yaw left/right (or roll; your choice)
optional arrows for roll, Space for throttle up, Ctrl throttle down
Implement control/mixer.py:
pressed-set → axis values
smoothing (optional)
Implement control/rate_limit.py:
send at fixed Hz (timer-driven), not on every key event
Implement control/failsafe.py:
if link_alive false → stop sending and set axes neutral
if video not live (optional policy) → neutral
on app close → send disarm / neutral burst for 200 ms then exit

Phase 5 — Packaging to formal .exe
Add scripts/build_windows.ps1:
clean build dirs
run PyInstaller spec
Create a PyInstaller spec (or command) that bundles:
assets/icon.ico
config defaults
Produce:
dist/DroneGUI/DroneGUI.exe
Smoke test on a clean Windows machine:
launches
shows UI
connects to ESP32 on LAN
shows video
WASD sends packets (verify with ESP32 echo or Wireshark)

