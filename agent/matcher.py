"""Checks that the target picture is really in view (and roughly centred).

ORB features + ratio test + RANSAC homography. No model, runs in milliseconds.
"""
import cv2
import numpy as np


class TargetMatcher:
    def __init__(self, reference_bgr, min_inliers=15):
        self.orb = cv2.ORB_create(1500)
        self.bf = cv2.BFMatcher(cv2.NORM_HAMMING)
        self.min_inliers = min_inliers
        g = cv2.cvtColor(reference_bgr, cv2.COLOR_BGR2GRAY)
        self.ref_shape = g.shape
        self.kp_ref, self.des_ref = self.orb.detectAndCompute(g, None)

    def match(self, frame_bgr):
        """Returns dict(found, inliers, center_offset) with offset in -1..1 per axis."""
        res = {"found": False, "inliers": 0, "center_offset": None}
        if self.des_ref is None or frame_bgr is None:
            return res
        g = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        kp, des = self.orb.detectAndCompute(g, None)
        if des is None or len(kp) < 8:
            return res
        pairs = self.bf.knnMatch(self.des_ref, des, k=2)
        good = [m for m, *n in pairs if n and m.distance < 0.75 * n[0].distance]
        if len(good) < 8:
            res["inliers"] = len(good)
            return res
        src = np.float32([self.kp_ref[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
        dst = np.float32([kp[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
        H, mask = cv2.findHomography(src, dst, cv2.RANSAC, 5.0)
        inliers = int(mask.sum()) if mask is not None else 0
        res["inliers"] = inliers
        if H is None or inliers < self.min_inliers:
            return res
        h, w = self.ref_shape
        corners = cv2.perspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]).reshape(-1, 1, 2), H)
        cx, cy = corners.reshape(-1, 2).mean(axis=0)
        fh, fw = g.shape
        res["found"] = True
        res["center_offset"] = (round(float((cx - fw / 2) / (fw / 2)), 2), round(float((cy - fh / 2) / (fh / 2)), 2))
        return res

    @staticmethod
    def is_centered(res, tol=0.25):
        off = res.get("center_offset")
        return bool(res.get("found") and off and abs(off[0]) <= tol and abs(off[1]) <= tol)
