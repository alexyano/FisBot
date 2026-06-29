from __future__ import annotations
import time

class VideoHealth:
    def __init__(self, live_threshold_ms: int = 500) -> None:
        self.live_threshold_ms = live_threshold_ms

    def is_live(self, last_ts: float) -> bool:
        if last_ts <= 0:
            return False
        age_ms = (time.time() - last_ts) * 1000.0
        return age_ms <= self.live_threshold_ms
