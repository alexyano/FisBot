from __future__ import annotations

import time
from datetime import datetime
from dataclasses import dataclass
from pathlib import Path

from PySide6 import QtCore, QtWidgets

from drone_gui.logging.event_log import EventLog
from drone_gui.net.tcp_client import ESPTcpClient
from drone_gui.ui.keybinds import Keybinds
from drone_gui.ui.main_window import MainWindow
from drone_gui.ui.widgets import LampState
from drone_gui.video.frame_bus import FrameBus
from drone_gui.video.video_health import VideoHealth
from drone_gui.video.video_receiver import VideoReceiver


@dataclass(frozen=True)
class AppConfig:
    esp_host: str
    esp_tcp_port: int
    ping_interval_ms: int
    link_dead_after_ms: int
    telemetry_expected_hz: int
    video_source: int
    control_send_hz: int


class _GlobalKeyFilter(QtCore.QObject):
    def __init__(self, keybinds: Keybinds) -> None:
        super().__init__()
        self.keybinds = keybinds

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if event.type() == QtCore.QEvent.Type.KeyPress:
            if self.keybinds.on_key_event(event, is_press=True):
                return True
        elif event.type() == QtCore.QEvent.Type.KeyRelease:
            if self.keybinds.on_key_event(event, is_press=False):
                return True
        return False


class App(QtCore.QObject):
    def __init__(self, cfg: AppConfig, qt_app: QtWidgets.QApplication) -> None:
        super().__init__()
        self.cfg = cfg
        self.qt_app = qt_app

        self.event_log = EventLog(capacity=200)
        self.qt_app.aboutToQuit.connect(self._on_exit)

        self.window = MainWindow()
        self.event_log.subscribe(self._on_event)

        qss_path = Path("assets/ui.qss")
        if qss_path.exists():
            self.qt_app.setStyleSheet(qss_path.read_text(encoding="utf-8"))

        # ---------- Keybinds (WASD + F + T) ----------
        self.keybinds = Keybinds()
        self._key_filter = _GlobalKeyFilter(self.keybinds)
        self.qt_app.installEventFilter(self._key_filter)

        self.keybinds.flashlight_toggled.connect(self._on_flashlight_toggle)
        self.keybinds.thermal_toggled.connect(self._on_thermal_toggle)

        # UI control readout
        self._control_ui_timer = QtCore.QTimer(self)
        self._control_ui_timer.setInterval(25)
        self._control_ui_timer.timeout.connect(self._update_control_readout)
        self._control_ui_timer.start()

        # ---------- Video ----------
        self.frame_bus = FrameBus()
        self.video_health = VideoHealth(live_threshold_ms=500)
        self.video_rx = VideoReceiver(cfg.video_source, self.frame_bus, retry_seconds=10)
        self.video_rx.start()

        self._video_ui_timer = QtCore.QTimer(self)
        self._video_ui_timer.setInterval(33)
        self._video_ui_timer.timeout.connect(self._update_video_ui)
        self._video_ui_timer.start()

        # ---------- ESP TCP ----------
        self.esp = ESPTcpClient(cfg.esp_host, cfg.esp_tcp_port, cfg.ping_interval_ms, cfg.link_dead_after_ms)
        self.esp.start()

        self._esp_ui_timer = QtCore.QTimer(self)
        self._esp_ui_timer.setInterval(50)
        self._esp_ui_timer.timeout.connect(self._update_esp_ui)
        self._esp_ui_timer.start()

        # ---------- Control TX (40 Hz) ----------
        self._control_tx_timer = QtCore.QTimer(self)
        self._control_tx_timer.setInterval(max(1, int(1000 / max(1, cfg.control_send_hz))))
        self._control_tx_timer.timeout.connect(self._send_control)
        self._control_tx_timer.start()

        self.event_log.info("fisbot-gui started")
        self.event_log.info(f"ESP TCP target: {cfg.esp_host}:{cfg.esp_tcp_port}")
        self.event_log.info(f"Control TX: {cfg.control_send_hz} Hz")
        self.event_log.info("Keys: WASD=drive  F=flashlight  T=thermal overlay")

    def show(self) -> None:
        self.window.show()

    # ── Slots ─────────────────────────────────────────────────────────

    def _on_event(self, entry) -> None:
        ts = entry.ts.strftime("%H:%M:%S")
        self.window.append_event_line(f"{ts} {entry.level}: {entry.message}")

    def _on_exit(self) -> None:
        ts = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        log_path = Path("logs") / f"fisbot-gui_{ts}.log"
        self.event_log.dump_to_file(log_path)

    def _on_flashlight_toggle(self, state: bool) -> None:
        self.esp.send_flashlight(state)
        self.window.set_flashlight_status(state)
        self.event_log.info(f"Flashlight {'ON' if state else 'OFF'}")

    def _on_thermal_toggle(self, state: bool) -> None:
        self.window.set_thermal_overlay(state)
        self.event_log.info(f"Thermal overlay {'ON' if state else 'OFF'}")

    # ── Timers ────────────────────────────────────────────────────────

    def _update_control_readout(self) -> None:
        cmd = self.keybinds.command()
        self.window.set_control_readout(cmd.left, cmd.right)

    def _send_control(self) -> None:
        cmd = self.keybinds.command()
        self.esp.send_control(cmd.left, cmd.right)

    def _update_video_ui(self) -> None:
        frame, ts = self.frame_bus.pull()
        live = self.video_health.is_live(ts)
        self.window.set_video_status(live)
        if frame is not None:
            self.window.set_video_frame(frame)

    def _update_esp_ui(self) -> None:
        tx_lines, rx_lines = self.esp.consume_io_logs()
        for line in tx_lines:
            self.event_log.info(f"TX {line}")
        for line in rx_lines:
            self.event_log.info(f"RX {line}")

        link, tel = self.esp.get_state()

        if not link.connected:
            self.window.set_esp_status(LampState.FAIL, "DISCONNECTED")
            if link.last_error:
                self.event_log.error(f"ESP socket: {link.last_error}")
            return

        if link.last_pong_ts <= 0:
            self.window.set_esp_status(LampState.UNKNOWN, "NO PONG YET")
        else:
            age_ms = (time.time() - link.last_pong_ts) * 1000.0
            if age_ms < self.cfg.link_dead_after_ms:
                self.window.set_esp_status(LampState.OK, "OK")
            else:
                self.window.set_esp_status(LampState.FAIL, "STALE")

        if tel is not None:
            self.window.set_telemetry(tel)
