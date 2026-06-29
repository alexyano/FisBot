from __future__ import annotations
import threading, time
from typing import Optional
import cv2
from drone_gui.video.frame_bus import FrameBus

class VideoReceiver:
    def __init__(self, source: int, bus: FrameBus, retry_seconds: int = 10) -> None:
        self.source = int(source)
        self.bus = bus
        self.retry_seconds = retry_seconds
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        cap = None
        while not self._stop.is_set():
            if cap is None or not cap.isOpened():
                cap = cv2.VideoCapture(self.source, cv2.CAP_DSHOW)
                if not cap.isOpened():
                    time.sleep(self.retry_seconds)
                    continue
            ok, frame = cap.read()
            if not ok:
                cap.release()
                cap = None
                continue
            self.bus.push(frame)
        if cap is not None:
            cap.release()
