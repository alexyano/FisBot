from __future__ import annotations

import json
import socket
import threading
import time
from dataclasses import dataclass
from typing import Deque, Optional, Tuple, List
from collections import deque

from drone_gui.net.protocol import Telemetry, parse_message, parse_telemetry


@dataclass
class LinkState:
    connected: bool = False
    last_pong_ts: float = 0.0
    last_rx_ts: float = 0.0
    last_error: str = ""


class ESPTcpClient:
    """
    Background TCP client to the ESP32 (newline-delimited JSON).

    Packet logging:
      - Records every TX JSON line and every RX JSON line into bounded buffers.
      - App can periodically consume buffers and mirror them into the UI Event Log.
    """

    def __init__(
        self,
        host: str,
        port: int,
        ping_interval_ms: int = 500,
        link_dead_after_ms: int = 1500,
        reconnect_delay_s: float = 2.0,
        io_log_capacity: int = 400,
    ) -> None:
        self.host = host
        self.port = int(port)
        self.ping_interval_ms = int(ping_interval_ms)
        self.link_dead_after_ms = int(link_dead_after_ms)
        self.reconnect_delay_s = float(reconnect_delay_s)

        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

        self._lock = threading.Lock()
        self._link = LinkState()
        self._telemetry: Optional[Telemetry] = None

        self._seq = 0

        # Outgoing control state (written by UI thread, read by network thread).
        self._ctrl_lock = threading.Lock()
        self._ctrl_left: float = 0.0
        self._ctrl_right: float = 0.0
        self._ctrl_dirty: bool = False
        self._flashlight_state: bool = False
        self._flashlight_dirty: bool = False

        # IO packet logs (thread-safe)
        self._io_lock = threading.Lock()
        self._tx_log: Deque[str] = deque(maxlen=int(io_log_capacity))
        self._rx_log: Deque[str] = deque(maxlen=int(io_log_capacity))

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def get_state(self) -> Tuple[LinkState, Optional[Telemetry]]:
        with self._lock:
            link = LinkState(
                connected=self._link.connected,
                last_pong_ts=self._link.last_pong_ts,
                last_rx_ts=self._link.last_rx_ts,
                last_error=self._link.last_error,
            )
            tel = self._telemetry
        return link, tel

    def consume_io_logs(self) -> Tuple[List[str], List[str]]:
        """Return (tx_lines, rx_lines) and clear buffers."""
        with self._io_lock:
            tx = list(self._tx_log)
            rx = list(self._rx_log)
            self._tx_log.clear()
            self._rx_log.clear()
        return tx, rx

    def send_control(self, left: float, right: float) -> None:
        with self._ctrl_lock:
            self._ctrl_left = float(left)
            self._ctrl_right = float(right)
            self._ctrl_dirty = True

    def send_flashlight(self, on: bool) -> None:
        with self._ctrl_lock:
            self._flashlight_state = bool(on)
            self._flashlight_dirty = True

    def _set_connected(self, v: bool) -> None:
        with self._lock:
            self._link.connected = v
            if not v:
                self._link.last_rx_ts = 0.0
                self._link.last_pong_ts = 0.0

    def _set_error(self, msg: str) -> None:
        with self._lock:
            self._link.last_error = msg

    def _update_rx(self) -> None:
        with self._lock:
            self._link.last_rx_ts = time.time()

    def _update_pong(self) -> None:
        with self._lock:
            now = time.time()
            self._link.last_pong_ts = now
            self._link.last_rx_ts = now

    def _update_telemetry(self, tel: Telemetry) -> None:
        with self._lock:
            self._telemetry = tel
            self._link.last_rx_ts = time.time()

    def _log_tx(self, line: str) -> None:
        with self._io_lock:
            self._tx_log.append(line)

    def _log_rx(self, line: str) -> None:
        with self._io_lock:
            self._rx_log.append(line)

    def _send_line(self, sock: socket.socket, line: str) -> None:
        self._log_tx(line)
        sock.sendall((line + "\n").encode("utf-8"))

    def _send_ping(self, sock: socket.socket) -> None:
        self._seq += 1
        msg = {"type": "ping", "seq": self._seq, "ts_ms": int(time.time() * 1000)}
        self._send_line(sock, json.dumps(msg, separators=(",", ":")))

    def _maybe_send_control(self, sock: socket.socket) -> None:
        with self._ctrl_lock:
            if not self._ctrl_dirty:
                return
            left = self._ctrl_left
            right = self._ctrl_right
            self._ctrl_dirty = False

        msg = {
            "type": "control",
            "seq": self._seq,
            "ts_ms": int(time.time() * 1000),
            "left": left,
            "right": right,
        }
        self._send_line(sock, json.dumps(msg, separators=(",", ":")))

    def _maybe_send_flashlight(self, sock: socket.socket) -> None:
        with self._ctrl_lock:
            if not self._flashlight_dirty:
                return
            state = self._flashlight_state
            self._flashlight_dirty = False

        msg = {"type": "flashlight", "state": 1 if state else 0}
        self._send_line(sock, json.dumps(msg, separators=(",", ":")))

    def _run(self) -> None:
        while not self._stop.is_set():
            sock = None
            try:
                sock = socket.create_connection((self.host, self.port), timeout=3.0)
                sock.settimeout(0.5)
                self._set_connected(True)
                self._set_error("")

                last_ping = 0.0
                buf = b""

                while not self._stop.is_set():
                    now = time.time()

                    if (now - last_ping) * 1000.0 >= self.ping_interval_ms:
                        self._send_ping(sock)
                        last_ping = now

                    self._maybe_send_control(sock)
                    self._maybe_send_flashlight(sock)

                    try:
                        chunk = sock.recv(4096)
                        if not chunk:
                            raise RuntimeError("socket closed")
                        buf += chunk
                    except socket.timeout:
                        continue

                    while b"\n" in buf:
                        raw, buf = buf.split(b"\n", 1)
                        raw = raw.strip()
                        if not raw:
                            continue

                        raw_s = raw.decode("utf-8", errors="replace")
                        self._log_rx(raw_s)

                        try:
                            obj = json.loads(raw_s)
                        except Exception:
                            continue

                        t, payload = parse_message(obj)
                        self._update_rx()

                        if t == "pong":
                            self._update_pong()
                        elif t == "telemetry":
                            self._update_telemetry(parse_telemetry(payload))

            except Exception as e:
                self._set_error(str(e))
                self._set_connected(False)
                time.sleep(self.reconnect_delay_s)
            finally:
                try:
                    if sock:
                        sock.close()
                except Exception:
                    pass
                self._set_connected(False)
