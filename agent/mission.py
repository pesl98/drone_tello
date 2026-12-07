"""The agent loop: frame -> model -> guard -> drone, one step at a time, all logged."""
import json
import threading
import time
from pathlib import Path

import cv2

from .matcher import TargetMatcher
from .tools import SYSTEM_PROMPT, TOOLS, VERIFY_PROMPT, VERIFY_TOOL

LOG_ROOT = Path(__file__).resolve().parents[1] / "logs"


def jpeg(bgr, width=640, quality=80):
    h, w = bgr.shape[:2]
    if w > width:
        bgr = cv2.resize(bgr, (width, int(h * width / w)))
    ok, buf = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, quality])
    return buf.tobytes() if ok else None


class Mission:
    def __init__(self, drone, telem, video, provider, guard, settings,
                 goal, reference_bgr=None, on_step=None):
        self.drone, self.telem, self.video = drone, telem, video
        self.provider, self.guard, self.s = provider, guard, settings
        self.goal = goal
        self.reference = reference_bgr
        self.ref_jpeg = jpeg(reference_bgr, 480) if reference_bgr is not None else None
        self.matcher = TargetMatcher(reference_bgr) if reference_bgr is not None else None
        self.on_step = on_step or (lambda rec: None)
        self.stop_event = threading.Event()
        self.airborne = False
        self.history = []          # short text lines shown to the model
        self.records = []          # full step records
        self.result = None         # "found", "gave_up", "landed", "stopped", "max_steps", "error: ..."
        self.log_dir = LOG_ROOT / time.strftime("%Y%m%d-%H%M%S")
        self.log_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    def stop(self):
        self.stop_event.set()

    def _land(self, why):
        if self.airborne:
            try:
                if not self.s.dry_run:
                    self.drone.land()
            finally:
                self.airborne = False
        self.history.append(f"LANDED ({why})")

    def _prompt(self, step, state, match):
        lines = [f"Goal: {self.goal}",
                 f"Step {step} of {self.s.max_steps}. Airborne: {self.airborne}.",
                 f"Telemetry: height {state.get('h')} cm, distance to floor {state.get('tof')} cm, "
                 f"battery {state.get('bat')}%, heading {state.get('yaw')} deg."]
        if self.guard.last_clearance is not None:
            lines.append(f"Last measured clearance ahead: {self.guard.last_clearance} m.")
        if match is not None:
            if match["found"]:
                lines.append(f"Target detector: target visible, offset from centre x={match['center_offset'][0]}, "
                             f"y={match['center_offset'][1]} (-1 left/top, +1 right/bottom).")
            else:
                lines.append("Target detector: target not detected in this frame.")
        if self.history:
            lines.append("Earlier steps (oldest first):\n" + "\n".join(self.history[-10:]))
        lines.append("Choose the next action.")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    def run(self):
        try:
            self._run()
        except Exception as e:
            self.result = f"error: {e}"
            self._emit({"event": "error", "error": str(e)})
        finally:
            if self.airborne and self.result != "found":
                self._land("mission ended")
            self._emit({"event": "end", "result": self.result})

    def _run(self):
        for step in range(1, self.s.max_steps + 1):
            if self.stop_event.is_set():
                self.result = "stopped"
                return
            frame = self.video.frame
            state = dict(getattr(self.telem, "state", {}) or {})
            bat = state.get("bat")
            if self.airborne and bat is not None and bat < self.s.min_battery:
                self.result = "low battery"
                self._land(f"battery {bat}%")
                return

            match = self.matcher.match(frame) if (self.matcher is not None and frame is not None) else None
            img = jpeg(frame) if frame is not None else None
            if img:
                (self.log_dir / f"step{step:03d}.jpg").write_bytes(img)

            decision = self.provider.decide(SYSTEM_PROMPT, self._prompt(step, state, match),
                                            image=img, reference=self.ref_jpeg, tools=TOOLS)
            if self.stop_event.is_set():
                self.result = "stopped"
                return

            ok, reason, args = self.guard.check(decision.tool, decision.args, state, frame, self.airborne)
            rec = {"event": "step", "step": step, "time": time.time(), "tool": decision.tool,
                   "args": decision.args, "text": decision.text, "model_s": decision.latency_s,
                   "guard": reason, "allowed": ok, "telemetry": state, "match": match,
                   "dry_run": self.s.dry_run, "frame": f"step{step:03d}.jpg" if img else None}

            if decision.tool == "none":
                self.history.append(f"{step}: (no tool call) {decision.text[:120]}")
                self._emit(rec)
                continue
            if not ok:
                self.history.append(f"{step}: {decision.tool} {json.dumps(decision.args)} -> REFUSED: {reason}")
                self._emit(rec)
                continue

            done = self._execute(step, decision, args, match, rec)
            self._emit(rec)
            if done:
                return
        self.result = "max_steps"

    def _execute(self, step, decision, args, match, rec):
        t = decision.tool
        real = not self.s.dry_run
        t0 = time.time()
        if t == "takeoff":
            if real: self.drone.takeoff()
            self.airborne = True
        elif t == "move":
            if real: self.drone.move(args["direction"], args["cm"])
        elif t == "rotate":
            if real: self.drone.rotate(args["degrees"])
        elif t == "hover":
            time.sleep(0.5)
        elif t == "land":
            self.result = "landed"
            self._land("model chose to land")
            rec["drone_s"] = round(time.time() - t0, 2)
            return True
        elif t == "give_up":
            self.result = "gave_up"
            self._land(args.get("reason", ""))
            return True
        elif t == "report_found":
            ok, how = self._verify(match)
            rec["verify"] = how
            if not ok:
                rec["allowed"], rec["guard"] = False, f"report_found not verified: {how}"
                self.history.append(f"{step}: report_found -> NOT VERIFIED: {how}. Keep going.")
                return False
            self.result = "found"
            rec["guard"] = f"verified ({how})"
            self.history.append(f"{step}: report_found -> VERIFIED. Mission complete, hovering.")
            return True
        rec["drone_s"] = round(time.time() - t0, 2)
        self.history.append(f"{step}: {t} {json.dumps(args)} -> ok")
        if real and t in ("takeoff", "move", "rotate"):
            self._wait_fresh_frame(time.time() + 0.6)
        return False

    def _wait_fresh_frame(self, after, timeout=3.0):
        """The Tello video lags; wait for a frame taken after the move settled."""
        end = time.time() + timeout
        time.sleep(max(0.0, after - time.time()))
        while time.time() < end and getattr(self.video, "frame_time", after) < after:
            time.sleep(0.05)

    def _verify(self, match):
        """Is the target really in view and centred? Returns (ok, explanation)."""
        if self.reference is None:
            return True, "no reference photo to check against"
        mode = self.s.verify
        matcher_ok = TargetMatcher.is_centered(match or {})
        if matcher_ok and mode in ("matcher", "any"):
            return True, f"image matcher, offset {match['center_offset']}"
        if mode == "matcher":
            return False, ("image matcher does not see the target" if not (match and match["found"])
                           else f"target off centre {match['center_offset']}")
        frame = self.video.frame
        img = jpeg(frame) if frame is not None else None
        d = self.provider.decide(VERIFY_PROMPT, "Is the target visible and centred in the current frame?",
                                 image=img, reference=self.ref_jpeg, tools=[VERIFY_TOOL])
        a = d.args if d.tool == "verdict" else {}
        if a.get("target_visible") and a.get("centred"):
            return True, f"second model check: {a.get('reason', '')}"[:200]
        return False, f"second model check said no: {a.get('reason', d.text)}"[:200]

    def _emit(self, rec):
        self.records.append(rec)
        with open(self.log_dir / "steps.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, default=str) + "\n")
        self.on_step(rec)
