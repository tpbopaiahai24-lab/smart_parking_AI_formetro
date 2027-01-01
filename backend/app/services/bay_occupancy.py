"""Free/occupied decisions for operator-marked bays, using the small network bundled in app/assets.

It runs on OpenCV alone: no PyTorch, no GPU and no separate model download.
"""
from math import exp, log
from pathlib import Path
from app.db.base import utc_now
from app.services.ai.parking_spaces.geometry import bounding_box
from app.services.media import read_network
from app.services.ai.parking_spaces.types import SpaceObservation, SpaceStatus

MODEL = Path(__file__).resolve().parents[1] / "assets" / "bay_occupancy.onnx"
SIZE = 64
CERTAIN = .80            # below this the bay is reported as uncertain
MIN_PIXELS = 10


def crop(frame, polygon):
    """Square-ish crop around the bay, matching the training patches. None when there is too little to see."""
    height, width = frame.shape[:2]
    x1, y1, x2, y2 = bounding_box(polygon)
    cx, cy, w, h = (x1 + x2) / 2 * width, (y1 + y2) / 2 * height, (x2 - x1) * width, (y2 - y1) * height
    if min(w, h) < MIN_PIXELS:
        return None
    w, h = max(w, h / 1.5), max(h, w / 1.5)
    left, top = max(0, int(cx - w / 2)), max(0, int(cy - h / 2))
    return frame[top:min(height, int(cy + h / 2) + 1), left:min(width, int(cx + w / 2) + 1)]


class BayOccupancyModel:
    def __init__(self, path=MODEL):
        self.net = read_network(path)

    def probabilities(self, crops):
        """Calibrated chance that each crop shows a vehicle. All bays of a frame go through in one pass."""
        import cv2
        import numpy as np
        if not crops:
            return []
        batch = np.stack([cv2.resize(c, (SIZE, SIZE), interpolation=cv2.INTER_AREA) for c in crops])
        self.net.setInput(batch.transpose(0, 3, 1, 2).astype(np.float32) / 255)
        return [float(p) for p in self.net.forward().reshape(-1)]


class MarkedBayPipeline:
    """Classify the same marked bays in every sampled frame.

    For video, evidence is averaged over time in log-odds. A single odd frame cannot flip a bay, yet the first
    frame already gives an answer.
    """
    def __init__(self, bays, model, memory=.5):
        self.bays = [(b["label"], tuple(tuple(p) for p in b["polygon"])) for b in bays]
        self.model, self.memory, self.evidence = model, memory, {}

    def process(self, frame, _vehicles=()):
        observed = utc_now()
        crops = [crop(frame, polygon) for _, polygon in self.bays]
        usable = [i for i, c in enumerate(crops) if c is not None and c.size and c.mean() > 4]
        scores = dict(zip(usable, self.model.probabilities([crops[i] for i in usable])))
        result = []
        for i, (label, polygon) in enumerate(self.bays):
            if i not in scores:
                result.append(SpaceObservation(label, polygon, 1.0, SpaceStatus.uncertain, None, observed))
                continue
            p = min(max(scores[i], .001), .999)
            odds = log(p / (1 - p))
            before = self.evidence.get(label)
            odds = odds if before is None else self.memory * before + (1 - self.memory) * odds
            self.evidence[label] = odds
            p = 1 / (1 + exp(-odds))
            status = SpaceStatus.occupied if p >= CERTAIN else SpaceStatus.available if p <= 1 - CERTAIN else SpaceStatus.uncertain
            result.append(SpaceObservation(label, polygon, 1.0, status, max(p, 1 - p), observed))
        return result
