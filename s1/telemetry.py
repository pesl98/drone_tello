"""S1 telemetry via the SDK push streams (battery, chassis attitude/position).

Exposes the same shape the agent loop and panel already use for the Tello:
  .state     -> dict with short keys (bat, yaw, pitch, roll, x, y)
  .summary() -> dict with the labelled fields the panel shows

It shares the already-connected robomaster Robot object with the driver, so
pass driver._robot in. It never opens its own connection.
"""
import threading
import time


class S1Telemetry:
    def __init__(self, rm_robot):
        self._robot = rm_robot
        self.state = {"bat": None, "yaw": None, "pitch": None, "roll": None,
                      "x": None, "y": None}
        self.updated = 0.0
        self._lock = threading.Lock()
        self._on = True
        self._subscribe()

    def _subscribe(self):
        r = self._robot

        def on_battery(pct):
            self._set(bat=int(pct))

        def on_attitude(att):
            yaw, pitch, roll = att
            self._set(yaw=round(yaw, 1), pitch=round(pitch, 1), roll=round(roll, 1))

        def on_position(pos):
            x, y, z = pos
            self._set(x=round(x, 2), y=round(y, 2))

        r.battery.sub_battery_info(freq=1, callback=on_battery)
        r.chassis.sub_attitude(freq=5, callback=on_attitude)
        r.chassis.sub_position(freq=5, callback=on_position)

    def _set(self, **kw):
        with self._lock:
            self.state.update(kw)
            self.updated = time.time()

    def summary(self):
        with self._lock:
            s = dict(self.state)
        return {
            "battery_pct": s["bat"],
            "yaw_deg": s["yaw"],
            "pitch_deg": s["pitch"],
            "pos_m": (s["x"], s["y"]),
            "age_s": round(time.time() - self.updated, 2) if self.updated else None,
        }

    def close(self):
        if not self._on:
            return
        self._on = False
        for unsub in (lambda: self._robot.battery.unsub_battery_info(),
                      lambda: self._robot.chassis.unsub_attitude(),
                      lambda: self._robot.chassis.unsub_position()):
            try:
                unsub()
            except Exception:
                pass
