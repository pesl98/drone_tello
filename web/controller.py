"""Holds the drone connection and the running mission for the web app."""
import threading
import time
from dataclasses import replace

import cv2
import numpy as np

from agent.config import Settings, key_status
from agent.guard import Guard
from agent.mission import Mission
from agent.providers import make_provider


class Controller:
    def __init__(self, settings=None):
        self.settings = settings or Settings()
        self.drone = self.telem = self.video = None
        self.fake = False
        self.airborne = False
        self.depth = None
        self.depth_status = "off"
        self.mission = None
        self.mission_thread = None
        self.events = []          # step records for the UI
        self.lock = threading.Lock()
        self.message = ""

    # ---------------------------------------------------------- connect
    def connect(self, fake=None):
        if self.drone is not None:
            return "already connected"
        fake = self.settings.fake_drone if fake is None else fake
        try:
            if fake:
                from tello.fake import FakeTello, FakeTelemetry, FakeVideo, FakeWorld
                world = FakeWorld(target_bgr=_demo_target())
                self.drone, self.telem, self.video = FakeTello(world), FakeTelemetry(world), FakeVideo(world)
                msg = "connected (fake drone)"
            else:
                from tello import Tello, Telemetry, VideoFeed
                try:
                    self.drone = Tello()
                    self.telem = Telemetry()
                except OSError as e:
                    raise RuntimeError(f"UDP port busy ({e}). Close other drone scripts or apps "
                                       "(manual_test.py, the Tello app) and try again.")
                self.drone.connect()
                bat = self.drone.battery()
                self.drone.stream_on()
                self.video = VideoFeed()
                msg = f"connected, battery {bat}%"
        except Exception:
            self._close_parts()   # free the UDP ports so the next try can bind them
            raise
        self.fake = fake
        if self.settings.use_depth and self.depth is None:
            threading.Thread(target=self._load_depth, daemon=True).start()
        return msg

    def _close_parts(self):
        for part in (self.video, self.telem, self.drone):
            try:
                part and part.close()
            except Exception:
                pass
        self.drone = self.telem = self.video = None

    def _load_depth(self):
        self.depth_status = "loading"
        try:
            from agent.depth import DepthEstimator
            self.depth = DepthEstimator()
            self.depth_status = "on"
        except Exception as e:
            self.depth_status = f"unavailable ({type(e).__name__})"

    def disconnect(self):
        self.stop_mission()
        self._close_parts()
        return "disconnected"

    # ---------------------------------------------------------- manual
    def manual(self, action, value=None):
        if self.drone is None:
            raise RuntimeError("not connected")
        if action == "emergency":
            self.stop_mission()
            self.drone.emergency()
            self.airborne = False
            return "EMERGENCY: motors stopped"
        if action == "land":
            self.stop_mission()
            self.drone.land()
            self.airborne = False
            return "landed"
        if self.mission_running():
            raise RuntimeError("a mission is running; stop it first")
        state = dict(self.telem.state or {})
        guard = Guard(self.settings, self.depth)
        frame = self.video.frame
        if action == "takeoff":
            ok, why, _ = guard.check("takeoff", {}, state, frame, self.airborne)
            if not ok: raise RuntimeError(why)
            self.drone.takeoff(); self.airborne = True
            return "took off"
        if action == "rotate":
            ok, why, args = guard.check("rotate", {"degrees": int(value)}, state, frame, self.airborne)
            if not ok: raise RuntimeError(why)
            self.drone.rotate(args["degrees"])
            return f"rotated {args['degrees']}"
        if action in ("forward", "back", "left", "right", "up", "down"):
            ok, why, args = guard.check("move", {"direction": action, "cm": int(value or 30)},
                                        state, frame, self.airborne)
            if not ok: raise RuntimeError(why)
            self.drone.move(args["direction"], args["cm"])
            return f"{action} {args['cm']} cm"
        raise RuntimeError(f"unknown action {action}")

    # ---------------------------------------------------------- mission
    def mission_running(self):
        return self.mission_thread is not None and self.mission_thread.is_alive()

    def start_mission(self, goal, reference_bgr=None, **overrides):
        if self.drone is None:
            raise RuntimeError("not connected")
        if self.mission_running():
            raise RuntimeError("a mission is already running")
        s = replace(self.settings, **{k: v for k, v in overrides.items() if v not in (None, "")})
        provider = make_provider(s)
        guard = Guard(s, self.depth)
        self.events = []
        self.mission = Mission(self.drone, self.telem, self.video, provider, guard, s,
                               goal, reference_bgr, on_step=self._on_step)
        self.mission.airborne = self.airborne
        self.mission_thread = threading.Thread(target=self._run_mission, daemon=True)
        self.mission_thread.start()
        return f"mission started ({s.provider} / {s.model_name()}{', dry run' if s.dry_run else ''})"

    def _run_mission(self):
        self.mission.run()
        self.airborne = self.mission.airborne

    def _on_step(self, rec):
        with self.lock:
            self.events.append(rec)
        if self.mission:
            self.airborne = self.mission.airborne

    def stop_mission(self):
        if self.mission_running():
            self.mission.stop()
            self.mission_thread.join(timeout=30)
            return "mission stopped (landed)"
        return "no mission running"

    # ---------------------------------------------------------- status
    def status(self):
        m = self.mission
        return {
            "connected": self.drone is not None,
            "fake": self.fake,
            "airborne": self.airborne,
            "telemetry": self.telem.summary() if self.telem else None,
            "depth": self.depth_status,
            "keys": key_status(),
            "mission": {"running": self.mission_running(),
                        "result": m.result if m else None,
                        "log_dir": str(m.log_dir) if m else None},
        }

    def jpeg_frame(self):
        f = self.video.frame if self.video else None
        if f is None:
            f = np.zeros((360, 480, 3), np.uint8)
            cv2.putText(f, "no video", (150, 190), cv2.FONT_HERSHEY_SIMPLEX, 1, (200, 200, 200), 2)
        ok, buf = cv2.imencode(".jpg", f, [cv2.IMWRITE_JPEG_QUALITY, 70])
        return buf.tobytes()


def _demo_target():
    """A textured 'painting' for the fake world, so the matcher has features."""
    rng = np.random.default_rng(7)
    img = np.full((300, 400, 3), 240, np.uint8)
    for _ in range(60):
        c = tuple(int(v) for v in rng.integers(0, 255, 3))
        p = (int(rng.integers(0, 400)), int(rng.integers(0, 300)))
        cv2.circle(img, p, int(rng.integers(5, 40)), c, -1)
    cv2.putText(img, "TARGET", (90, 170), cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 0, 0), 4)
    return img


def demo_target_jpeg():
    ok, buf = cv2.imencode(".jpg", _demo_target())
    return buf.tobytes()
