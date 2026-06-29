from __future__ import annotations
import cv2, numpy as np
from PySide6 import QtCore, QtGui, QtWidgets
from drone_gui.net.protocol import Telemetry
from drone_gui.ui.widgets import LampState, StatusLamp, TelemetryField, TelemetrySpec


def _direction_text(left: float, right: float) -> str:
    l = 1 if left >= 0.5 else (-1 if left <= -0.5 else 0)
    r = 1 if right >= 0.5 else (-1 if right <= -0.5 else 0)
    if l == 1  and r == 1:  return "FORWARD"
    if l == -1 and r == -1: return "BACKWARD"
    if l == -1 and r == 1:  return "LEFT"
    if l == 1  and r == -1: return "RIGHT"
    return "STOP"


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("fisbot-gui")

        self._heatmap: tuple = ()
        self._thermal_on: bool = False

        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        root = QtWidgets.QGridLayout(central)
        root.setContentsMargins(12, 12, 12, 12)
        root.setHorizontalSpacing(12)
        root.setVerticalSpacing(12)

        # ── Video ─────────────────────────────────────────────────────
        self.video_label = QtWidgets.QLabel("NO VIDEO")
        self.video_label.setMinimumSize(640, 360)
        self.video_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.video_label.setStyleSheet("border: 2px solid #3A3A3A; border-radius: 6px;")

        # ── Status ────────────────────────────────────────────────────
        status_group = QtWidgets.QGroupBox("Status")
        status_layout = QtWidgets.QFormLayout(status_group)

        self.video_lamp = StatusLamp()
        self.video_text = QtWidgets.QLabel("FAIL")
        self.video_lamp.set_state(LampState.FAIL)

        self.esp_lamp = StatusLamp()
        self.esp_text = QtWidgets.QLabel("UNKNOWN")
        self.esp_lamp.set_state(LampState.UNKNOWN)

        self.thermal_lamp = StatusLamp()
        self.thermal_text = QtWidgets.QLabel("OFF")
        self.thermal_lamp.set_state(LampState.UNKNOWN)

        self.flashlight_lamp = StatusLamp()
        self.flashlight_text = QtWidgets.QLabel("OFF")
        self.flashlight_lamp.set_state(LampState.UNKNOWN)

        status_layout.addRow("Video:",       self._lamp_row(self.video_lamp,       self.video_text))
        status_layout.addRow("ESP Link:",    self._lamp_row(self.esp_lamp,         self.esp_text))
        status_layout.addRow("Thermal [T]:", self._lamp_row(self.thermal_lamp,     self.thermal_text))
        status_layout.addRow("Light [F]:",   self._lamp_row(self.flashlight_lamp,  self.flashlight_text))

        # ── Telemetry ─────────────────────────────────────────────────
        telem_group = QtWidgets.QGroupBox("Telemetry")
        telem_layout = QtWidgets.QVBoxLayout(telem_group)

        self.telem_ambient  = TelemetryField(TelemetrySpec("ambient_temp",        "Ambient Temp",  "°C"))
        self.telem_humidity = TelemetryField(TelemetrySpec("humidity",            "Humidity",      "%"))
        self.telem_fisbot   = TelemetryField(TelemetrySpec("fisbot_temp",         "FisBot Temp",   "°C"))
        self.telem_amg      = TelemetryField(TelemetrySpec("amg_temp",            "AMG Temp",      "°C"))
        self.telem_gas      = TelemetryField(TelemetrySpec("gas",                 "Gas",           "ADC"))
        self.telem_water    = TelemetryField(TelemetrySpec("water_level",         "Water Level",   "ADC"))
        self.telem_dist     = TelemetryField(TelemetrySpec("ultrasonic_distance", "Distance",      "µs"))

        for w in (self.telem_ambient, self.telem_humidity, self.telem_fisbot,
                  self.telem_amg, self.telem_gas, self.telem_water, self.telem_dist):
            telem_layout.addWidget(w)
        telem_layout.addStretch(1)

        # ── Controls ──────────────────────────────────────────────────
        controls_group = QtWidgets.QGroupBox("Controls")
        controls_layout = QtWidgets.QFormLayout(controls_group)

        self.direction_label = QtWidgets.QLabel("STOP")
        self.direction_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
        self.left_cmd  = QtWidgets.QLabel("0.00")
        self.right_cmd = QtWidgets.QLabel("0.00")
        self.left_cmd.setAlignment( QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
        self.right_cmd.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)

        controls_layout.addRow("Direction:", self.direction_label)
        controls_layout.addRow("Left:",      self.left_cmd)
        controls_layout.addRow("Right:",     self.right_cmd)

        # ── Event Log ─────────────────────────────────────────────────
        events_group = QtWidgets.QGroupBox("Event Log")
        events_layout = QtWidgets.QVBoxLayout(events_group)
        self.events_list = QtWidgets.QListWidget()
        self.events_list.setUniformItemSizes(True)
        events_layout.addWidget(self.events_list)

        # ── Assemble right column ──────────────────────────────────────
        right_col = QtWidgets.QVBoxLayout()
        right_col.addWidget(status_group)
        right_col.addWidget(telem_group)
        right_col.addWidget(controls_group)
        right_col.addWidget(events_group, stretch=1)
        right = QtWidgets.QWidget()
        right.setLayout(right_col)

        root.addWidget(self.video_label, 0, 0)
        root.addWidget(right, 0, 1)
        self.resize(1160, 700)

    # ── Helpers ───────────────────────────────────────────────────────

    @staticmethod
    def _lamp_row(lamp: StatusLamp, label: QtWidgets.QLabel) -> QtWidgets.QWidget:
        row = QtWidgets.QWidget()
        lay = QtWidgets.QHBoxLayout(row)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        lay.addWidget(lamp,  stretch=0)
        lay.addWidget(label, stretch=1)
        return row

    def _apply_heatmap_overlay(self, frame: np.ndarray) -> np.ndarray:
        if len(self._heatmap) != 64:
            return frame
        h, w = frame.shape[:2]
        arr = np.array(self._heatmap, dtype=np.float32).reshape(8, 8)
        mn, mx = arr.min(), arr.max()
        if mx > mn:
            arr = (arr - mn) / (mx - mn) * 255.0
        arr = arr.astype(np.uint8)
        colored = cv2.applyColorMap(arr, cv2.COLORMAP_JET)
        colored = cv2.resize(colored, (w, h), interpolation=cv2.INTER_LINEAR)
        return cv2.addWeighted(frame, 0.6, colored, 0.4, 0)

    # ── Public API ────────────────────────────────────────────────────

    def append_event_line(self, text: str) -> None:
        self.events_list.addItem(text)
        self.events_list.scrollToBottom()

    def set_video_status(self, live: bool) -> None:
        self.video_lamp.set_state(LampState.OK if live else LampState.FAIL)
        self.video_text.setText("LIVE" if live else "FAIL")

    def set_video_frame(self, frame: np.ndarray) -> None:
        if self._thermal_on:
            frame = self._apply_heatmap_overlay(frame)
        h, w, _ = frame.shape
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        img = QtGui.QImage(rgb.data, w, h, QtGui.QImage.Format.Format_RGB888)
        pix = QtGui.QPixmap.fromImage(img)
        scaled = pix.scaled(self.video_label.size(),
                            QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                            QtCore.Qt.TransformationMode.SmoothTransformation)
        self.video_label.setPixmap(scaled)

    def set_control_readout(self, left: float, right: float) -> None:
        self.direction_label.setText(_direction_text(left, right))
        self.left_cmd.setText(f"{left:.2f}")
        self.right_cmd.setText(f"{right:.2f}")

    def set_esp_status(self, state: LampState, text: str) -> None:
        self.esp_lamp.set_state(state)
        self.esp_text.setText(text)

    def set_telemetry(self, tel: Telemetry) -> None:
        self._heatmap = tel.amg_heatmap
        self.telem_ambient.set_numeric(tel.ambient_temp,        decimals=1)
        self.telem_humidity.set_numeric(tel.humidity,           decimals=1)
        self.telem_fisbot.set_numeric(tel.fisbot_temp,          decimals=1)
        self.telem_amg.set_numeric(tel.amg_temp,                decimals=1)
        self.telem_gas.set_numeric(tel.gas,                     decimals=0)
        self.telem_water.set_numeric(tel.water_level,           decimals=0)
        self.telem_dist.set_numeric(tel.ultrasonic_distance,    decimals=0)

    def set_thermal_overlay(self, enabled: bool) -> None:
        self._thermal_on = enabled
        self.thermal_lamp.set_state(LampState.OK if enabled else LampState.UNKNOWN)
        self.thermal_text.setText("ON" if enabled else "OFF")

    def set_flashlight_status(self, on: bool) -> None:
        self.flashlight_lamp.set_state(LampState.OK if on else LampState.UNKNOWN)
        self.flashlight_text.setText("ON" if on else "OFF")
