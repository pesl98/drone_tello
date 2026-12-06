"""Phase 1-3 check: connect, read telemetry, grab a camera frame, optional short flight.

  python scripts/manual_test.py           # no flight: battery, telemetry, one photo
  python scripts/manual_test.py --fly     # also: takeoff, hover, turn 90, land

Ctrl+C during flight sends 'land'. A second Ctrl+C sends 'emergency' (motors off).
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tello import Tello, Telemetry, VideoFeed  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "frames"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fly", action="store_true", help="do a short test flight")
    args = ap.parse_args()

    OUT.mkdir(exist_ok=True)
    drone = Tello()
    telem = Telemetry()

    print("Connecting (are you on the TELLO-xxxxxx Wi-Fi?) ...")
    drone.connect()
    bat = drone.battery()
    print(f"Battery: {bat}%")
    time.sleep(1)
    print("Telemetry:", telem.summary())

    print("Starting video ...")
    drone.stream_on()
    video = VideoFeed()
    if video.wait_frame(timeout=15) is None:
        print("No video frame after 15 s. Check the firewall (UDP 11111).")
    else:
        p = OUT / "test_frame.jpg"
        video.save_jpeg(p)
        print(f"Saved {p}")

    if args.fly:
        if bat < 30:
            print("Battery under 30%, not flying.")
        else:
            fly(drone, telem, video)

    drone.stream_off()
    video.close()
    telem.close()
    drone.close()
    print("Done.")


def fly(drone, telem, video):
    try:
        print("Taking off ...")
        drone.takeoff()
        time.sleep(3)
        print("Telemetry:", telem.summary())
        video.save_jpeg(OUT / "in_air_0.jpg")
        print("Turning 90 degrees ...")
        drone.rotate(90)
        time.sleep(2)
        video.save_jpeg(OUT / "in_air_90.jpg")
        print("Landing ...")
        drone.land()
    except KeyboardInterrupt:
        print("Ctrl+C: landing. Press Ctrl+C again for EMERGENCY motor stop.")
        try:
            drone.land()
        except KeyboardInterrupt:
            drone.emergency()
            print("EMERGENCY sent.")
    except Exception as e:
        print(f"Error: {e}. Landing.")
        drone.land()


if __name__ == "__main__":
    main()
