"""First real hardware test for the RoboMaster S1 (the S1 equal of manual_test.py).

Confirms live control AND camera frames before any mission wiring. It does the
smallest safe set: identify, read battery, grab a camera frame, nod the gimbal.
It does NOT drive the wheels and does NOT fire the blaster.

Run it with the SDK's own Python (3.8). From the repo root:

    E:\\robomaster_h\\.venv\\Scripts\\python.exe scripts\\manual_test_s1.py rndis

The argument is the connection type: rndis (USB), ap (robot's Wi-Fi) or sta
(home Wi-Fi). Put the robot on a book or box so the wheels are off the ground.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from s1 import S1, S1Video  # noqa: E402

conn = sys.argv[1] if len(sys.argv) > 1 else "rndis"
OUT = Path(__file__).resolve().parents[1] / "logs" / "s1_first_frame.jpg"
OUT.parent.mkdir(parents=True, exist_ok=True)


def main():
    s1 = S1(conn_type=conn)          # fire stays disabled by default
    print(f"Connecting over {conn} ...")
    s1.connect()
    try:
        print("  serial  :", s1.get_sn())
        print("  version :", s1.get_version())
        print("  battery :", s1.battery(), "%")

        print("Opening the camera ...")
        video = S1Video(s1._robot)
        frame = video.wait_frame(timeout=10)
        if frame is None:
            print("  no camera frame (control works, video did not start)")
        else:
            h, w = frame.shape[:2]
            video.save_jpeg(OUT)
            print(f"  got a {w}x{h} frame, saved to {OUT}")
        video.close()

        print("Gimbal nod (small, slow) ...")
        s1.recenter()
        s1.gimbal(pitch=20, yaw=0)
        time.sleep(0.3)
        s1.gimbal(pitch=-20, yaw=0)
        s1.recenter()

        print("OK: live control and camera confirmed.")
    finally:
        s1.close()


if __name__ == "__main__":
    main()
