"""Runs the driver against a fake drone on localhost. No hardware needed.

  python -m pytest tests
"""
import socket
import threading
import time

from tello import driver as drv
from tello.telemetry import parse_state


def fake_drone(port, replies):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", port))
    s.settimeout(3)
    seen = []

    def loop():
        try:
            while True:
                data, addr = s.recvfrom(1024)
                cmd = data.decode()
                seen.append(cmd)
                r = replies.get(cmd.split()[0], "ok")
                if r is not None:
                    s.sendto(r.encode(), addr)
        except OSError:
            pass

    threading.Thread(target=loop, daemon=True).start()
    return s, seen


def make(monkeypatch, replies, port):
    monkeypatch.setattr(drv, "CMD_PORT", port)
    fake, seen = fake_drone(port, replies)
    t = drv.Tello(ip="127.0.0.1", timeout=0.5, local_port=0)
    return t, fake, seen


def test_battery_and_moves(monkeypatch):
    t, fake, seen = make(monkeypatch, {"battery?": "87"}, 18889)
    t.cmd("command")
    assert t.battery() == 87
    t.move("forward", 5)      # clamped to 20
    t.rotate(-45)
    assert seen == ["command", "battery?", "forward 20", "ccw 45"]
    t.close(); fake.close()


def test_moves_not_retried(monkeypatch):
    t, fake, seen = make(monkeypatch, {"forward": None}, 18890)  # never answers
    try:
        t.move("forward", 50)
        assert False, "should time out"
    except drv.TelloError:
        pass
    time.sleep(0.1)
    assert seen == ["forward 50"]
    t.close(); fake.close()


def test_queries_retried(monkeypatch):
    t, fake, seen = make(monkeypatch, {"battery?": None}, 18891)
    try:
        t.battery()
    except drv.TelloError:
        pass
    assert seen.count("battery?") == 3
    t.close(); fake.close()


def test_parse_state():
    s = parse_state("pitch:0;roll:-1;yaw:12;h:80;bat:76;baro:12.34;\r\n")
    assert s["h"] == 80 and s["bat"] == 76 and s["baro"] == 12.34 and s["roll"] == -1


def test_binary_packets_skipped(monkeypatch):
    """Some firmware sends binary log packets (0xCC ... BUILD ...) on 8889. Skip them."""
    junk = bytes([0xCC, 0x58, 0x00, 0x7C]) + b"\x00\x01BUILD May 7 2019 12:02:11" + b"\xff\x55" * 20
    monkeypatch.setattr(drv, "CMD_PORT", 18892)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 18892))
    s.settimeout(3)

    def loop():
        try:
            while True:
                data, addr = s.recvfrom(1024)
                s.sendto(junk, addr)
                s.sendto(junk, addr)
                s.sendto(b"ok" if data != b"battery?" else b"91\r\n", addr)
        except OSError:
            pass

    threading.Thread(target=loop, daemon=True).start()
    t = drv.Tello(ip="127.0.0.1", timeout=1, local_port=0)
    t.cmd("command")
    assert t.battery() == 91
    assert t.skipped_binary >= 4
    t.close(); s.close()
