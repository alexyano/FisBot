from __future__ import annotations

"""Reusable UI widgets (Phase 1).

Adds:
1) StatusLamp (grayscale indicator)
2) TelemetryField (label + value with unit or text)

No business logic (video/network/control) lives here.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Optional

from PySide6 import QtCore, QtGui, QtWidgets


class LampState(str, Enum):
    UNKNOWN = "UNKNOWN"
    OK = "OK"
    WARN = "WARN"
    FAIL = "FAIL"


_LAMP_FILL = {
    LampState.UNKNOWN: QtGui.QColor("#2B2B2B"),
    LampState.OK: QtGui.QColor("#DADADA"),
    LampState.WARN: QtGui.QColor("#8C8C8C"),
    LampState.FAIL: QtGui.QColor("#5A5A5A"),
}
_LAMP_OUTLINE = QtGui.QColor("#3A3A3A")


class StatusLamp(QtWidgets.QWidget):
    def __init__(self, diameter_px: int = 14, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        self._state: LampState = LampState.UNKNOWN
        self._diam = max(10, int(diameter_px))
        self.setFixedSize(self._diam, self._diam)

    def state(self) -> LampState:
        return self._state

    def set_state(self, state: LampState) -> None:
        if state == self._state:
            return
        self._state = state
        self.update()

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:  # noqa: N802
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        rect = QtCore.QRectF(1, 1, self._diam - 2, self._diam - 2)
        p.setPen(QtGui.QPen(_LAMP_OUTLINE, 1))
        p.setBrush(QtGui.QBrush(_LAMP_FILL[self._state]))
        p.drawEllipse(rect)


@dataclass
class TelemetrySpec:
    key: str
    label: str
    unit: str


class TelemetryField(QtWidgets.QWidget):
    def __init__(self, spec: TelemetrySpec, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        self.spec = spec

        self._label = QtWidgets.QLabel(spec.label)
        self._value = QtWidgets.QLabel(f"-- {spec.unit}".strip())
        self._value.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)

        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._label, stretch=1)
        layout.addWidget(self._value, stretch=0)

    def set_value(self, value_text: str) -> None:
        self._value.setText(value_text)

    def set_numeric(self, value: float, decimals: int = 2) -> None:
        fmt = f"{{:.{decimals}f}}"
        self._value.setText(f"{fmt.format(value)} {self.spec.unit}".strip())
