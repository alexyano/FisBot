from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple


@dataclass(frozen=True)
class Telemetry:
    # Sensor fields from Mega JSON
    fisbot_temp: float = 0.0
    amg_temp: float = 0.0
    ambient_temp: float = 0.0
    humidity: float = 0.0
    gas: float = 0.0
    water_level: float = 0.0
    ultrasonic_distance: float = 0.0
    # 8x8 thermal pixel array (64 floats) from AMG8833
    amg_heatmap: Tuple[float, ...] = ()
    # What the Mega reports it's actually commanding [left, right]
    motor_state: Tuple[int, int] = (0, 0)
    seq: Optional[int] = None
    ts_ms: Optional[int] = None


def parse_message(obj: Dict[str, Any]) -> tuple[str, Dict[str, Any]]:
    return str(obj.get("type", "")), obj


def parse_telemetry(obj: Dict[str, Any]) -> Telemetry:
    def _f(key: str) -> float:
        try:
            return float(obj.get(key, 0.0))
        except Exception:
            return 0.0

    heatmap_raw = obj.get("amg_heatmap") or []
    try:
        amg_heatmap: Tuple[float, ...] = tuple(float(x) for x in heatmap_raw)
    except Exception:
        amg_heatmap = ()

    motor_raw = obj.get("motor_state") or [0, 0]
    try:
        motor_state: Tuple[int, int] = (
            int(motor_raw[0]) if len(motor_raw) > 0 else 0,
            int(motor_raw[1]) if len(motor_raw) > 1 else 0,
        )
    except Exception:
        motor_state = (0, 0)

    seq = obj.get("seq")
    ts_ms = obj.get("ts_ms")
    try:
        seq = int(seq) if seq is not None else None
    except Exception:
        seq = None
    try:
        ts_ms = int(ts_ms) if ts_ms is not None else None
    except Exception:
        ts_ms = None

    return Telemetry(
        fisbot_temp=_f("fisbot_temp"),
        amg_temp=_f("amg_temp"),
        ambient_temp=_f("ambient_temp"),
        humidity=_f("humidity"),
        gas=_f("gas"),
        water_level=_f("water_level"),
        ultrasonic_distance=_f("ultrasonic_distance"),
        amg_heatmap=amg_heatmap,
        motor_state=motor_state,
        seq=seq,
        ts_ms=ts_ms,
    )
