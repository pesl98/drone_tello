"""A fake S1 with the same interface as S1, S1Telemetry and S1Video.

Lets the GUI, the tests and the agent loop run with no hardware (FAKE_S1=1).
The 'camera' is a synthetic room; turning the chassis OR panning the gimbal
pans across it, so gimbal-only scanning works just like the real robot.
"""
import time

import cv2
import numpy as np

from .driver import (GIMBAL_PITCH_MAX, GIMBAL_PITCH_MIN, MAX_STEP_M,
                     MAX_TURN_DEG, S1Error)


class FakeS1World:
    """A 360-degree panorama; the camera sees a 960x720 window into it.

    The window centre follows body_yaw + gimbal_yaw, so the gimbal can look
    around while the body stays still.
    """

    def __init__(self, target_bgr=None, target_yaw=135):
        self.body_yaw = 0.0        # chassis heading, degrees
        self.gimbal_yaw = 0.0      # gimbal yaw relative to the body
        self.gimbal_pitch = 0.0
        self.x = 0.0               # metres, +forward
        self.y = 0.0               # metres, +right
        self.state = {"bat": 95, "yaw": 0.0, "pitch": 0.0, "roll": 0.0, "x": 0.0, "y": 0.0}
        w = 960 * 360 // 60        # 60-degree field of view
        rng = np.random.default_rng(1)
        pano = np.full((720, w, 3), 200, np.uint8)
        for _ in range(120):       # furniture-ish blocks
            px, py = int(rng.integers(0, w - 80)), int(rng.integers(300, 680))
            c = tuple(int(v) for v in rng.integers(60, 180, 3))
            cv2.rectangle(pano, (px, py), (px + int(rng.integers(30, 160)),
                          py + int(rng.integers(20, 120))), c, -1)
        if target_bgr is not None:
            t = cv2.resize(target_bgr, (240, 180))
            cx = int(target_yaw / 360 * w)
            pano[270:450, cx - 120:cx + 120] = t
        self.pano = pano

    def _sync(self):
        yaw = (self.body_yaw + self.gimbal_yaw) % 360
        self.state.update(yaw=round(self.body_yaw % 360, 1),
                          pitch=round(self.gimbal_pitch, 1),
                          x=round(self.x, 2), y=round(self.y, 2))
        return yaw

    def view(self):
        yaw = self._sync()
        w = self.pano.shape[1]
        cx = int(yaw / 360 * w)
        cols = [(cx - 480 + i) % w for i in range(960)]
        return self.pano[:, cols].copy()


class FakeS1:
    def __init__(self, world, fire_enabled=False):
        self.world = world
        self.fire_enabled = fire_enabled
        self.log = []

    def _note(self, action, note=""):
        self.log.append((time.time(), action, note))
        time.sleep(0.2)

    def connect(self): self._note("connect", "fake")
    def close(self): self._note("close")
    def get_sn(self): return "FAKE-S1-0001"
    def get_version(self): return "fake-00.00.0000"
    def battery(self): return self.world.state["bat"]

    def drive(self, forward_cm, right_cm=0, speed=0.5):
        self.world.x += max(-MAX_STEP_M, min(MAX_STEP_M, forward_cm / 100.0))
        self.world.y += max(-MAX_STEP_M, min(MAX_STEP_M, right_cm / 100.0))
        self._note("drive", f"{forward_cm},{right_cm}")

    def turn(self, degrees, speed=45):
        z = max(-MAX_TURN_DEG, min(MAX_TURN_DEG, int(degrees)))
        self.world.body_yaw = (self.world.body_yaw + z) % 360
        self._note("turn", str(z))

    def stop(self): self._note("stop")

    def gimbal(self, pitch=0, yaw=0, pitch_speed=120, yaw_speed=120):
        p = max(GIMBAL_PITCH_MIN, min(GIMBAL_PITCH_MAX, int(pitch)))
        self.world.gimbal_pitch = max(GIMBAL_PITCH_MIN, min(GIMBAL_PITCH_MAX,
                                      self.world.gimbal_pitch + p))
        self.world.gimbal_yaw += int(yaw)
        self._note("gimbal", f"{pitch},{yaw}")

    def recenter(self):
        self.world.gimbal_yaw = 0.0
        self.world.gimbal_pitch = 0.0
        self._note("recenter")

    def play_sound(self, sound_id, times=1): self._note("play_sound", str(sound_id))

    def fire(self, times=1, fire_type="ir"):
        if not self.fire_enabled:
            raise S1Error("blaster is disabled (fire_enabled=False)")
        self._note("fire", f"{fire_type} x{times}")


class FakeS1Telemetry:
    def __init__(self, world):
        self.world = world
        self.updated = time.time()

    @property
    def state(self):
        self.world._sync()
        return dict(self.world.state)

    def summary(self):
        s = self.state
        return {"battery_pct": s["bat"], "yaw_deg": s["yaw"], "pitch_deg": s["pitch"],
                "pos_m": (s["x"], s["y"]), "age_s": 0.0}

    def close(self): pass


class FakeS1Video:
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
