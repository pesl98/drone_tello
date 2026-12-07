"""Safety guard: checks every action before the drone flies it.

Returns (ok, reason, args) where args may be clamped to safe values.
"""
from .depth import ahead_clearance_m

MOVE_MIN, MOVE_MAX = 20, 100
ROT_MAX = 90
NO_DEPTH_FORWARD_MAX = 40  # cm, when no depth model is loaded


class Guard:
    def __init__(self, settings, depth=None):
        self.s = settings
        self.depth = depth          # DepthEstimator or None
        self.last_clearance = None

    def check(self, tool, args, state, frame, airborne):
        bat = state.get("bat")
        h = state.get("h")
        tof = state.get("tof")

        if tool in ("land", "report_found", "give_up", "hover"):
            return True, "ok", args
        if tool == "takeoff":
            if airborne:
                return False, "already flying", args
            if bat is not None and bat < self.s.min_battery + 10:
                return False, f"battery {bat}% too low to take off", args
            return True, "ok", args
        if not airborne:
            return False, "not flying: call takeoff first", args
        if bat is not None and bat < self.s.min_battery:
            return False, f"battery {bat}%: landing required", args

        if tool == "rotate":
            deg = int(args.get("degrees", 0))
            deg = max(-ROT_MAX, min(ROT_MAX, deg))
            if deg == 0:
                return False, "rotate 0 does nothing", args
            return True, "ok", {"degrees": deg}

        if tool == "move":
            d = args.get("direction")
            cm = int(max(MOVE_MIN, min(MOVE_MAX, int(args.get("cm", MOVE_MIN)))))
            if d not in {"forward", "back", "left", "right", "up", "down"}:
                return False, f"bad direction {d}", args
            if d == "up" and h is not None and h + cm > self.s.max_height_cm:
                return False, f"would pass max height {self.s.max_height_cm} cm (now {h})", args
            if d == "down":
                floor = tof if tof is not None else h
                if floor is not None and floor - cm < 30:
                    return False, f"too close to the floor ({floor} cm)", args
            if d == "forward":
                if self.depth is not None and frame is not None:
                    try:
                        clear = ahead_clearance_m(self.depth.depth_map(frame))
                    except Exception as e:
                        return False, f"depth check failed: {e}", args
                    self.last_clearance = round(clear, 2)
                    if clear - cm / 100 < self.s.min_clearance_m:
                        return False, (f"blocked: nearest surface ahead {clear:.2f} m, "
                                       f"moving {cm} cm leaves under {self.s.min_clearance_m} m"), args
                else:
                    cm = min(cm, NO_DEPTH_FORWARD_MAX)
            if d in ("back", "left", "right"):
                cm = min(cm, 50)  # no camera that way: small steps only
            return True, "ok", {"direction": d, "cm": cm}

        return False, f"unknown tool {tool}", args
