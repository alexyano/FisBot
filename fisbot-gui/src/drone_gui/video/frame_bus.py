from __future__ import annotations
import threading, time
from typing import Optional, Tuple
import numpy as np

class FrameBus:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._frame: Optional[np.ndarray] = None
        self._ts: float = 0.0

    def push(self, frame: np.ndarray) -> None:
        with self._lock:
            self._frame = frame
            self._ts = time.time()

    def pull(self) -> Tuple[Optional[np.ndarray], float]:
        with self._lock:
            return self._frame, self._ts
