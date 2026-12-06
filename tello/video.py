"""Tello video (UDP 11111, H.264 960x720). Keeps only the newest frame."""
import threading
import time

VIDEO_URL = "udp://0.0.0.0:11111"


class VideoFeed:
    def __init__(self, url=VIDEO_URL):
        self.url = url
        self.frame = None  # newest frame, BGR numpy array
        self.frame_time = 0.0
        self.error = None
        self._on = True
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        import av  # PyAV ships its own FFmpeg
        try:
            container = av.open(self.url, options={"fifo_size": "50000000",
                                                   "overrun_nonfatal": "1"},
                                timeout=(10, 5))
            for frame in container.decode(video=0):
                if not self._on:
                    break
                self.frame = frame.to_ndarray(format="bgr24")
                self.frame_time = time.time()
        except Exception as e:  # report to caller instead of dying silently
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
