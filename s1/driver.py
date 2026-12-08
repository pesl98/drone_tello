"""RoboMaster S1 command layer, wrapping DJI's `robomaster` Python SDK.

Same spirit as tello/driver.py: a small, blocking API the agent loop can call.
The S1 is a ground robot, so the verbs differ from the Tello:

  drive(forward_cm, right_cm)   mecanum translation (any direction, no turn)
  turn(degrees)                 rotate the chassis in place (+ = clockwise)
  gimbal(pitch, yaw)            aim the camera without moving the body
  recenter()                    gimbal back to straight ahead
  fire()                        blaster, OFF unless explicitly enabled

NOTE ON THE PACKAGE NAME: this package is `s1`, not `robomaster`, on purpose.
The pip SDK is itself named `robomaster`; a local package of that name would
shadow it and `import robomaster` inside here would import ourselves.

Connection types (DJI access-methods page):
  ap    = laptop joined to the S1's own Wi-Fi (robot at 192.168.2.1)
  sta   = S1 and laptop both on the home Wi-Fi (robot found by broadcast)
  rndis = USB cable to the intelligent controller (robot at 192.168.42.2)
"""
import threading
import time

from robomaster import robot as rm_robot
from robomaster import blaster as rm_blaster
from robomaster import conn as rm_conn

# The SDK compares conn_type with `is`, so it only works with its own interned
# constants: a plain string from sys.argv or a file is equal but not identical
# and silently matches no branch. Map to the SDK's constants to stay immune.
_CONN = {
    "ap": rm_conn.CONNECTION_WIFI_AP,
    "sta": rm_conn.CONNECTION_WIFI_STA,
    "rndis": rm_conn.CONNECTION_USB_RNDIS,
}
_PROTO = {"udp": rm_conn.CONNECTION_PROTO_UDP, "tcp": rm_conn.CONNECTION_PROTO_TCP}

# Ground-robot movement limits (metres / degrees / m-s^-1). The guard clamps
# again per step; these are the hard driver ceilings.
MAX_STEP_M = 1.0          # longest single translate
MAX_TURN_DEG = 180
DEFAULT_XY_SPEED = 0.5    # m/s
DEFAULT_Z_SPEED = 45      # deg/s
GIMBAL_PITCH_MIN, GIMBAL_PITCH_MAX = -20, 35   # S1 gimbal pitch range
GIMBAL_SPEED = 120        # deg/s


class S1Error(RuntimeError):
    pass


class S1:
    """Blocking control of one S1. Movement calls wait for the robot to finish."""

    def __init__(self, conn_type="rndis", proto_type="udp", fire_enabled=False):
        if conn_type not in _CONN:
            raise S1Error(f"conn_type must be one of {sorted(_CONN)}, got {conn_type!r}")
        if proto_type not in _PROTO:
            raise S1Error(f"proto_type must be one of {sorted(_PROTO)}, got {proto_type!r}")
        self.conn_type = _CONN[conn_type]        # SDK's own interned constant
        self.proto_type = _PROTO[proto_type]
        self.fire_enabled = fire_enabled          # blaster stays off until set True
        self._robot = None
        self._lock = threading.Lock()             # one command at a time
        self.log = []                             # (time, action, note)

    # ---- session ------------------------------------------------------------
    def connect(self):
        """Open the SDK link and put the robot in free mode (gimbal + chassis)."""
        self._robot = rm_robot.Robot()
        try:
            self._robot.initialize(conn_type=self.conn_type, proto_type=self.proto_type)
        except Exception as e:
            self._robot = None
            raise S1Error(
                f"could not reach the S1 over {self.conn_type}: {e}. "
                "Is the robot on, SDK-enabled, and on the same link as this PC?"
            )
        # FREE mode lets the gimbal and chassis be aimed independently.
        self._robot.set_robot_mode(mode=rm_robot.FREE)
        self._note("connect", f"{self.conn_type}/{self.proto_type}")

    def close(self):
        if self._robot is not None:
            try:
                self._robot.chassis.drive_speed(0, 0, 0)   # make sure we are stopped
            except Exception:
                pass
            try:
                self._robot.close()
            finally:
                self._robot = None

    def _need(self):
        if self._robot is None:
            raise S1Error("not connected: call connect() first")
        return self._robot

    def _note(self, action, note=""):
        self.log.append((time.time(), action, note))

    # ---- queries ------------------------------------------------------------
    def get_sn(self):
        return self._need().get_sn()

    def get_version(self):
        return self._need().get_version()

    def battery(self):
        """Battery percent. The gauge pushes a stale 0 for the first packet or
        two, so collect briefly and return the last real reading."""
        r = self._need()
        vals = []
        r.battery.sub_battery_info(freq=5, callback=vals.append)
        try:
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                time.sleep(0.2)
                nonzero = [v for v in vals if v]
                if nonzero and len(vals) >= 3:    # settled on a real value
                    return int(nonzero[-1])
            if not vals:
                raise S1Error("no battery reading from the robot")
            return int(vals[-1])                  # may legitimately be 0
        finally:
            r.battery.unsub_battery_info()

    # ---- movement -----------------------------------------------------------
    def drive(self, forward_cm, right_cm=0, speed=DEFAULT_XY_SPEED):
        """Translate: +forward = ahead, +right = to the robot's right. Blocks."""
        x = _clamp_m(forward_cm / 100.0)
        y = _clamp_m(right_cm / 100.0)
        with self._lock:
            self._need().chassis.move(x=x, y=y, z=0, xy_speed=speed).wait_for_completed()
        self._note("drive", f"x={x:.2f} y={y:.2f}")

    def turn(self, degrees, speed=DEFAULT_Z_SPEED):
        """Rotate the chassis in place. + = clockwise (right). Blocks."""
        z = max(-MAX_TURN_DEG, min(MAX_TURN_DEG, int(degrees)))
        if z == 0:
            return
        with self._lock:
            self._need().chassis.move(x=0, y=0, z=z, z_speed=speed).wait_for_completed()
        self._note("turn", f"z={z}")

    def stop(self):
        """Cut chassis motion at once (manual panic stop)."""
        try:
            self._need().chassis.drive_speed(0, 0, 0)
        finally:
            self._note("stop")

    # ---- gimbal -------------------------------------------------------------
    def gimbal(self, pitch=0, yaw=0, pitch_speed=GIMBAL_SPEED, yaw_speed=GIMBAL_SPEED):
        """Move the gimbal by a relative pitch/yaw (degrees). Blocks."""
        pitch = max(GIMBAL_PITCH_MIN, min(GIMBAL_PITCH_MAX, int(pitch)))
        with self._lock:
            self._need().gimbal.move(pitch=pitch, yaw=int(yaw),
                                     pitch_speed=pitch_speed, yaw_speed=yaw_speed).wait_for_completed()
        self._note("gimbal", f"pitch={pitch} yaw={yaw}")

    def recenter(self):
        with self._lock:
            self._need().gimbal.recenter().wait_for_completed()
        self._note("recenter")

    # ---- sound & blaster ----------------------------------------------------
    def play_sound(self, sound_id, times=1):
        with self._lock:
            self._need().play_sound(sound_id=sound_id, times=times).wait_for_completed()
        self._note("play_sound", str(sound_id))

    def fire(self, times=1, fire_type=rm_blaster.INFRARED_FIRE):
        """Fire the blaster. Refused unless fire_enabled was set True.

        Infrared is the safe indoor default: it scores hits without gel beads.
        """
        if not self.fire_enabled:
            raise S1Error("blaster is disabled (fire_enabled=False)")
        with self._lock:
            self._need().blaster.fire(fire_type=fire_type, times=int(times))
        self._note("fire", f"{fire_type} x{times}")


def _clamp_m(metres):
    return max(-MAX_STEP_M, min(MAX_STEP_M, float(metres)))
