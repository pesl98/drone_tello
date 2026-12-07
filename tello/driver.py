"""Tello SDK command channel (UDP 8889).

Commands are plain text. The drone answers "ok", "error ..." or a value.
Move commands are never retried: they are not safe to repeat.
"""
import socket
import threading
import time

TELLO_IP = "192.168.10.1"
CMD_PORT = 8889

# Commands that change the drone's position. Never retried.
MOVE_CMDS = {"takeoff", "land", "up", "down", "left", "right", "forward",
             "back", "cw", "ccw", "flip", "go", "curve", "rc"}


class TelloError(RuntimeError):
    pass


def is_text_reply(data):
    """True for SDK replies like b'ok', b'error ...', b'87'. False for binary packets."""
    if not data or data[0] == 0xCC or len(data) > 200:
        return False
    return all(32 <= b < 127 or b in (9, 10, 13) for b in data)


class Tello:
    def __init__(self, ip=TELLO_IP, timeout=7.0, local_port=CMD_PORT):
        self.addr = (ip, CMD_PORT)
        self.timeout = timeout
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("", local_port))
        self._lock = threading.Lock()
        self._last_cmd = time.monotonic()
        self._keepalive_on = False
        self.log = []  # (time, command, reply)
        self.skipped_binary = 0

    # ---- low level -------------------------------------------------------
    def send(self, cmd, timeout=None, retries=None):
        """Send one command and return the reply text."""
        word = cmd.split()[0]
        if retries is None:
            retries = 0 if word in MOVE_CMDS else 2
        timeout = timeout or self.timeout
        with self._lock:
            for attempt in range(retries + 1):
                self._drain()
                self.sock.sendto(cmd.encode(), self.addr)
                self._last_cmd = time.monotonic()
                try:
                    reply = self._recv_text(timeout)
                    self.log.append((time.time(), cmd, reply))
                    return reply
                except (socket.timeout, ConnectionResetError) as e:
                    # Windows raises ConnectionResetError (WinError 10054) when the
                    # drone is unreachable, e.g. the laptop is not on the TELLO Wi-Fi.
                    self.log.append((time.time(), cmd, f"<{type(e).__name__}>"))
                    if attempt == retries:
                        raise TelloError(f"no reply to '{cmd}' (is the laptop on the TELLO Wi-Fi?)")

    def _recv_text(self, timeout):
        """Wait for a text reply. Skips the binary packets some Tello firmware
        also sends on this port (they start with 0xCC, e.g. the 'BUILD ...' log)."""
        deadline = time.monotonic() + timeout
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                raise socket.timeout()
            self.sock.settimeout(left)
            data, _ = self.sock.recvfrom(2048)
            if is_text_reply(data):
                return data.decode("ascii").strip()
            self.skipped_binary += 1

    def _drain(self):
        """Drop stale replies left over from earlier timeouts."""
        self.sock.settimeout(0)
        try:
            while True:
                self.sock.recvfrom(1024)
        except (BlockingIOError, socket.timeout, OSError):
            pass

    def cmd(self, cmd, timeout=None):
        """Send a command that must answer 'ok'."""
        reply = self.send(cmd, timeout=timeout)
        if reply.lower() != "ok":
            raise TelloError(f"'{cmd}' -> {reply}")
        return reply

    # ---- session -----------------------------------------------------------
    def connect(self):
        """Enter SDK mode and start the keep-alive."""
        self.cmd("command")
        self.start_keepalive()

    def start_keepalive(self, every=5.0):
        """The Tello lands itself after 15 s without a command."""
        if self._keepalive_on:
            return
        self._keepalive_on = True

        def loop():
            while self._keepalive_on:
                time.sleep(1)
                if time.monotonic() - self._last_cmd > every and not self._lock.locked():
                    try:
                        self.send("battery?", timeout=2, retries=0)
                    except TelloError:
                        pass

        threading.Thread(target=loop, daemon=True).start()

    def close(self):
        self._keepalive_on = False
        self.sock.close()

    # ---- queries -----------------------------------------------------------
    def battery(self):
        # A late 'ok' from an earlier command can arrive first: read until a number.
        for _ in range(3):
            reply = self.send("battery?")
            digits = "".join(ch for ch in reply if ch.isdigit())
            if digits and reply.strip().lower() not in ("ok", "error"):
                return int(digits)
        raise TelloError(f"battery? gave '{reply}'")

    # ---- flight --------------------------------------------------------------
    def takeoff(self):
        self.cmd("takeoff", timeout=20)

    def land(self):
        self.cmd("land", timeout=20)

    def emergency(self):
        """Stops the motors at once. The drone drops."""
        self.sock.sendto(b"emergency", self.addr)

    def move(self, direction, cm):
        assert direction in {"up", "down", "left", "right", "forward", "back"}
        cm = int(max(20, min(500, cm)))
        self.cmd(f"{direction} {cm}", timeout=15)

    def rotate(self, degrees):
        d = int(degrees)
        if d == 0:
            return
        word = "cw" if d > 0 else "ccw"
        self.cmd(f"{word} {min(abs(d), 360)}", timeout=15)

    def stream_on(self):
        self.cmd("streamon")

    def stream_off(self):
        self.cmd("streamoff")
