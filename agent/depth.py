"""Metric depth from one camera frame with Depth Anything V2 (indoor, small).

Optional: needs `pip install -r requirements-depth.txt` (PyTorch + transformers).
First use downloads the model (about 100 MB).
"""
import numpy as np

MODEL_ID = "depth-anything/Depth-Anything-V2-Metric-Indoor-Small-hf"


class DepthEstimator:
    def __init__(self, model_id=MODEL_ID):
        import torch
        from transformers import pipeline
        if torch.cuda.is_available():
            device = 0
        elif getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
            device = "mps"
        else:
            device = -1
        self.pipe = pipeline("depth-estimation", model=model_id, device=device)

    def depth_map(self, bgr):
        """Returns an HxW array of distances in metres."""
        from PIL import Image
        rgb = Image.fromarray(bgr[:, :, ::-1])
        out = self.pipe(rgb)
        d = out["predicted_depth"]
        d = d.squeeze().detach().cpu().numpy() if hasattr(d, "detach") else np.asarray(d)
        return d.astype(np.float32)


def ahead_clearance_m(depth, box=(0.3, 0.7, 0.25, 0.75), pct=5):
    """Near distance in the middle of the view (the path of a forward move)."""
    h, w = depth.shape[:2]
    x0, x1, y0, y1 = int(box[0] * w), int(box[1] * w), int(box[2] * h), int(box[3] * h)
    return float(np.percentile(depth[y0:y1, x0:x1], pct))
