from __future__ import annotations

"""In-app event log (operator-facing), separate from file/console logging."""

from dataclasses import dataclass
from pathlib import Path
from datetime import datetime
from typing import Callable, Deque, List
from collections import deque


@dataclass(frozen=True)
class EventEntry:
    ts: datetime
    level: str
    message: str


Subscriber = Callable[[EventEntry], None]


class EventLog:
    def __init__(self, capacity: int = 200) -> None:
        self._buf: Deque[EventEntry] = deque(maxlen=capacity)
        self._subs: List[Subscriber] = []

    def subscribe(self, fn: Subscriber) -> None:
        self._subs.append(fn)

    def entries(self) -> List[EventEntry]:
        return list(self._buf)

    def _push(self, level: str, message: str) -> None:
        entry = EventEntry(ts=datetime.now(), level=level, message=message)
        self._buf.append(entry)
        for fn in self._subs:
            fn(entry)

    def info(self, message: str) -> None:
        self._push("INFO", message)

    def warn(self, message: str) -> None:
        self._push("WARN", message)

    def error(self, message: str) -> None:
        self._push("ERROR", message)
    
    def dump_to_file(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            for entry in self.entries():  # uses the public snapshot method
                ts = entry.ts.strftime("%Y-%m-%d %H:%M:%S")
                f.write(f"{ts} {entry.level}: {entry.message}\n")
