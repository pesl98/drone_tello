"""A fake drone with the same interface as Tello, Telemetry and VideoFeed.

Lets you try the GUI and the agent loop without hardware (FAKE_DRONE=1).
The 'camera' is a synthetic room; rotating pans across it.
"""
import time

import cv2
import numpy as np


class FakeTello:
    def __init__(self, world):
        self.world = world
        self.log = []

    def _ok(self, cmd):
        self.log.append((time.time(), cmd, "ok"))
        time.sleep(0.3)

    def connect(self): self._ok("command")
    def battery(self): return self.world.state["bat"]
    def stream_on(self): self._ok("streamon")
    def stream_off(self): self._ok("streamoff")
    def close(self): pass
    def emergency(self): self.world.state["h"] = 0; self._ok("emergency")

    def takeoff(self):
        self.world.state["h"] = 80; self.world.state["tof"] = 80; self._ok("takeoff")

    def land(self):
        self.world.state["h"] = 0; self.world.state["tof"] = 10; self._ok("land")

    def move(self, direction, cm):
        if direction == "up": self.world.state["h"] += cm
        if direction == "down": self.world.state["h"] = max(0, self.world.state["h"] - cm)
        self.world.state["tof"] = self.world.state["h"]
        self._ok(f"{direction} {cm}")

    def rotate(self, degrees):
        self.world.yaw = (self.world.yaw + int(degrees)) % 360
        self.world.state["yaw"] = self.world.yaw
        self._ok(("cw " if degrees > 0 else "ccw ") + str(abs(int(degrees))))


class FakeWorld:
    """A 360-degree panorama; the view is a 960x720 window into it."""

    def __init__(self, target_bgr=None, target_yaw=135):
        self.yaw = 0
        self.state = {"bat": 90, "h": 0, "tof": 10, "yaw": 0, "templ": 40, "temph": 42}
        w = 960 * 360 // 60  # 60 degree field of view
        rng = np.random.default_rng(1)
        pano = np.full((720, w, 3), 200, np.uint8)
        for _ in range(120):  # some furniture-ish blocks
            x, y = int(rng.integers(0, w - 80)), int(rng.integers(300, 680))
            c = tuple(int(v) for v in rng.integers(60, 180, 3))
            cv2.rectangle(pano, (x, y), (x + int(rng.integers(30, 160)), y + int(rng.integers(20, 120))), c, -1)
        if target_bgr is not None:
            t = cv2.resize(target_bgr, (240, 180))
            cx = int(target_yaw / 360 * w)
            pano[270:450, cx - 120:cx + 120] = t
        self.pano = pano

    def view(self):
        w = self.pano.shape[1]
        cx = int(self.yaw / 360 * w)
        cols = [(cx - 480 + i) % w for i in range(960)]
        return self.pano[:, cols].copy()


class FakeTelemetry:
    def __init__(self, world):
        self.world = world
        self.updated = time.time()

    @property
    def state(self):
        return dict(self.world.state)

    def summary(self):
        s = self.world.state
        return {"height_cm": s["h"], "tof_cm": s["tof"], "battery_pct": s["bat"],
                "yaw_deg": s["yaw"], "temp_c": (s["templ"], s["temph"]), "age_s": 0.0}

    def close(self): pass


class FakeVideo:
    def __init__(self, world):
        self.world = world
        self.error = None

    @property
    def frame(self):
        return self.world.view()

    @property
    def frame_time(self):
        return time.time()

    def wait_frame(self, timeout=1):
        return self.frame

    def save_jpeg(self, path, quality=85):
        return cv2.imwrite(str(path), self.frame, [cv2.IMWRITE_JPEG_QUALITY, quality])

    def close(self): pass
