from __future__ import annotations

"""Logging setup for fisbot-gui.

Goals:
- Consistent formatting across the app.
- Log to BOTH:
  1) console (useful during dev),
  2) rotating log file (useful for debugging field issues).

Design:
- Call `setup_logging()` once at process start (main.py).
- After that, modules use `logging.getLogger(__name__)`.
"""

import logging
import logging.handlers
from pathlib import Path


def setup_logging(app_name: str = "fisbot-gui", log_level: int = logging.INFO) -> None:
    """Configure root logging."""
    logs_dir = Path("logs")
    logs_dir.mkdir(parents=True, exist_ok=True)

    log_path = logs_dir / f"{app_name}.log"

    root = logging.getLogger()
    root.setLevel(log_level)

    # Avoid duplicate handlers if called twice.
    if root.handlers:
        return

    fmt = logging.Formatter(
        fmt="%(asctime)s.%(msecs)03d %(levelname)s [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    ch = logging.StreamHandler()
    ch.setLevel(log_level)
    ch.setFormatter(fmt)

    fh = logging.handlers.RotatingFileHandler(
        filename=str(log_path),
        maxBytes=2_000_000,
        backupCount=5,
        encoding="utf-8",
    )
    fh.setLevel(log_level)
    fh.setFormatter(fmt)

    root.addHandler(ch)
    root.addHandler(fh)
