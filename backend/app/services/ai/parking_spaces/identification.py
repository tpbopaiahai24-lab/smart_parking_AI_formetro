from uuid import uuid4
from app.services.ai.parking_spaces.geometry import polygon_iou
from app.services.ai.parking_spaces.types import SpaceDetection


class SpaceIdentifier:
    def __init__(self, known=None, threshold=0.55):
        self.known = dict(known or {})
        self.threshold = threshold

    def assign(self, detections: list[SpaceDetection]):
        # Greedy one-to-one matching, highest overlap first.
        candidates = sorted(((polygon_iou(d.polygon, poly), i, sid)
                             for i, d in enumerate(detections) for sid, poly in self.known.items()), key=lambda item: item[0], reverse=True)
        assigned, used = {}, set()
        for score, index, sid in candidates:
            if score >= self.threshold and index not in assigned and sid not in used:
                assigned[index] = sid
                used.add(sid)
        result = []
        for i, detection in enumerate(detections):
            sid = assigned.get(i) or str(uuid4())
            self.known[sid] = detection.polygon
            result.append((sid, detection))
        return result
