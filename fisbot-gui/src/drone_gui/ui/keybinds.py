from __future__ import annotations

from dataclasses import dataclass
from typing import Set

from PySide6 import QtCore, QtGui


@dataclass(frozen=True)
class TankCommand:
    left: float
    right: float


def _clamp(x: float, lo: float = -1.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


class Keybinds(QtCore.QObject):
    # Emitted once per toggle press with the new state
    flashlight_toggled = QtCore.Signal(bool)
    thermal_toggled = QtCore.Signal(bool)

    def __init__(self) -> None:
        super().__init__()
        self._pressed: Set[int] = set()
        self._flashlight_on: bool = False
        self._thermal_on: bool = False

    def on_key_event(self, ev: QtGui.QKeyEvent, is_press: bool) -> bool:
        if ev.isAutoRepeat():
            return False

        k = ev.key()

        # F and T are toggle-on-press — do not track held state
        if is_press:
            if k == QtCore.Qt.Key.Key_F:
                self._flashlight_on = not self._flashlight_on
                self.flashlight_toggled.emit(self._flashlight_on)
                return True
            if k == QtCore.Qt.Key.Key_T:
                self._thermal_on = not self._thermal_on
                self.thermal_toggled.emit(self._thermal_on)
                return True

        # WASD — track held state for continuous drive commands
        if k not in (
            QtCore.Qt.Key.Key_W,
            QtCore.Qt.Key.Key_A,
            QtCore.Qt.Key.Key_S,
            QtCore.Qt.Key.Key_D,
        ):
            return False

        if is_press:
            self._pressed.add(k)
        else:
            self._pressed.discard(k)

        return True

    def command(self) -> TankCommand:
        forward = 0.0
        turn = 0.0

        if QtCore.Qt.Key.Key_W in self._pressed:
            forward += 1.0
        if QtCore.Qt.Key.Key_S in self._pressed:
            forward -= 1.0
        if QtCore.Qt.Key.Key_A in self._pressed:
            turn += 1.0
        if QtCore.Qt.Key.Key_D in self._pressed:
            turn -= 1.0

        forward = _clamp(forward)
        turn = _clamp(turn)

        left = _clamp(forward - turn)
        right = _clamp(forward + turn)

        return TankCommand(left=left, right=right)

    def flashlight_state(self) -> bool:
        return self._flashlight_on

    def thermal_state(self) -> bool:
        return self._thermal_on
