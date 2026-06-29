from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict

import yaml
from PySide6 import QtWidgets

from drone_gui.app import App, AppConfig
from drone_gui.logging.log_setup import setup_logging


def _deep_merge(a: Dict[str, Any], b: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(a)
    for k, v in b.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def _app_base_dir() -> Path:
    import sys
    if getattr(sys, "_MEIPASS", None):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parents[2]


def load_config() -> Dict[str, Any]:
    base = _app_base_dir()
    default_path = base / "config" / "default.yaml"
    dev_path = base / "config" / "dev.yaml"
    with default_path.open("r", encoding="utf-8") as f:
        default_cfg = yaml.safe_load(f) or {}
    if dev_path.exists():
        with dev_path.open("r", encoding="utf-8") as f:
            dev_cfg = yaml.safe_load(f) or {}
        return _deep_merge(default_cfg, dev_cfg)
    return default_cfg


def parse_app_config(cfg: Dict[str, Any]) -> AppConfig:
    net = cfg.get("network", {})
    hb = cfg.get("heartbeat", {})
    tel = cfg.get("telemetry", {})
    video = cfg.get("video", {})
    control = cfg.get("control", {})

    return AppConfig(
        esp_host=str(net.get("esp_host", "192.168.4.1")),
        esp_tcp_port=int(net.get("esp_tcp_port", 9000)),
        ping_interval_ms=int(hb.get("ping_interval_ms", 500)),
        link_dead_after_ms=int(hb.get("link_dead_after_ms", 1500)),
        telemetry_expected_hz=int(tel.get("expected_hz", 20)),
        video_source=int(video.get("source", 0)),
        control_send_hz=int(control.get("send_hz", 40)),
    )


def main() -> int:
    setup_logging(log_level=logging.INFO)
    cfg = load_config()
    app_cfg = parse_app_config(cfg)
    qt = QtWidgets.QApplication([])
    app = App(app_cfg, qt)
    app.show()
    return qt.exec()


if __name__ == "__main__":
    raise SystemExit(main())
