from __future__ import annotations

"""Application wiring (Phase 1).

Adds:
- QSS loading (assets/ui.qss)
- Global WASD capture (Policy A) via a QApplication event filter
- Control readout updates in the UI (debug-only)

Still not implemented:
- Video service
- UDP networking
- Control transmission
"""

from dataclasses import dataclass
from pathlib import Path

from PySide6 import QtCore, QtWidgets

from drone_gui.logging.event_log import EventLog
from drone_gui.ui.keybinds import Keybinds
from drone_gui.ui.main_window import MainWindow


@dataclass(frozen=True)
class AppConfig:
    esp32_host: str
    esp32_port: int
    control_send_hz: int
    video_source: object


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
        self.window = MainWindow()

        self._load_stylesheet()

        self.event_log.subscribe(self._on_event)

        self.keybinds = Keybinds()
        self._key_filter = _GlobalKeyFilter(self.keybinds)
        self.qt_app.installEventFilter(self._key_filter)

        self._control_ui_timer = QtCore.QTimer(self)
        self._control_ui_timer.setInterval(25)
        self._control_ui_timer.timeout.connect(self._update_control_readout)
        self._control_ui_timer.start()

        self.event_log.info("fisbot-gui started (Phase 1)")
        self.event_log.info("Transport: UDP, Encoding: JSON")
        self.event_log.info("WASD capture: global (Policy A)")

    def show(self) -> None:
        self.window.show()

    def _load_stylesheet(self) -> None:
        qss_path = Path("assets/ui.qss")
        if not qss_path.exists():
            return
        self.qt_app.setStyleSheet(qss_path.read_text(encoding="utf-8"))

    def _on_event(self, entry) -> None:
        ts = entry.ts.strftime("%H:%M:%S")
        self.window.append_event_line(f"{ts} {entry.level}: {entry.message}")

    def _update_control_readout(self) -> None:
        cmd = self.keybinds.command()
        self.window.set_control_readout(cmd.left, cmd.right)
