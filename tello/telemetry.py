"""Tello state channel (UDP 8890), about 10 packets a second.

A packet looks like: "pitch:0;roll:0;yaw:0;...;h:0;bat:87;...;\r\n"
"""
import socket
import threading
import time

STATE_PORT = 8890


def parse_state(text):
    out = {}
    for part in text.strip().split(";"):
        if ":" not in part:
            continue
        k, v = part.split(":", 1)
        try:
            out[k] = float(v) if "." in v else int(v)
        except ValueError:
            out[k] = v
    return out


class Telemetry:
    def __init__(self, port=STATE_PORT):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("", port))
        self.sock.settimeout(1.0)
        self.state = {}
        self.updated = 0.0
        self._on = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self):
        try:
            while self._on:
                try:
                    data, _ = self.sock.recvfrom(2048)
                except (socket.timeout, OSError):
                    continue
                self.state = parse_state(data.decode(errors="replace"))
                self.updated = time.time()
        finally:
            self.sock.close()

    def summary(self):
        s = self.state
        return {
            "height_cm": s.get("h"),
            "tof_cm": s.get("tof"),
            "battery_pct": s.get("bat"),
            "yaw_deg": s.get("yaw"),
            "temp_c": (s.get("templ"), s.get("temph")),
            "age_s": round(time.time() - self.updated, 2) if self.updated else None,
        }

    def close(self):
        # The reader thread closes the socket, so the port is really free afterwards.
        self._on = False
        self._thread.join(timeout=2)
