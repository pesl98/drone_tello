"""S1 camera: keep only the newest frame, same interface as tello.VideoFeed.

  .frame        newest BGR numpy frame (or None)
  .frame_time   time.time() of that frame
  .wait_frame() block until the first frame
  .save_jpeg()

Shares the connected robomaster Robot with the driver; pass driver._robot in.
The SDK decodes H.264 for us; we poll read_cv2_image(strategy="newest").
"""
import threading
import time


class S1Video:
    def __init__(self, rm_robot):
        self._robot = rm_robot
        self.frame = None
        self.frame_time = 0.0
        self.error = None
        self._on = True
        self._robot.camera.start_video_stream(display=False)
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self):
        try:
            while self._on:
                img = self._robot.camera.read_cv2_image(timeout=2, strategy="newest")
                if img is not None:
                    self.frame = img
                    self.frame_time = time.time()
        except Exception as e:  # report instead of dying silently
            self.error = e

    def wait_frame(self, timeout=10.0):
        end = time.time() + timeout
        while self.frame is None and time.time() < end:
            if self.error:
                raise RuntimeError(f"video failed: {self.error}")
            time.sleep(0.1)
        return self.frame

    def save_jpeg(self, path, quality=85):
        import cv2
        if self.frame is None:
            return False
        return cv2.imwrite(str(path), self.frame, [cv2.IMWRITE_JPEG_QUALITY, quality])

    def close(self):
        self._on = False
        try:
            self._robot.camera.stop_video_stream()
        except Exception:
            pass
