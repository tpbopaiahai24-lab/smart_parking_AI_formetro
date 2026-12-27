from pathlib import Path
from app.services.ai.config import AISettings
from app.services.ai.types import Detection, ProcessingError


class VehicleDetector:
    """One model and persistent ByteTrack state per processing run."""
    def __init__(self, config: AISettings):
        if not Path(config.weights).is_file():
            raise ProcessingError("Model weights not found. Configure AI_MODEL_PATH.")
        try:
            from ultralytics import YOLO
        except ImportError:
            raise ProcessingError("Install requirements-ai.txt to enable detection.") from None
        self.model = YOLO(str(config.weights))
        names = self.model.names
        pairs = names.items() if isinstance(names, dict) else enumerate(names)
        wanted = {name.strip().lower() for name in config.vehicle_classes.split(",") if name.strip()}
        self.classes = [int(key) for key, name in pairs if str(name).lower() in wanted]
        if not self.classes:
            raise ProcessingError("Configured vehicle classes do not match the model.")
        self.names = names
        self.confidence = config.confidence

    def track(self, frame) -> list[Detection]:
        result = self.model.track(frame, persist=True, tracker="bytetrack.yaml", classes=self.classes,
                                  conf=self.confidence, verbose=False, save=False)[0]
        boxes = result.boxes
        if boxes is None or len(boxes) == 0:
            return []
        coords = boxes.xyxy.cpu().tolist()
        scores = boxes.conf.cpu().tolist()
        classes = boxes.cls.cpu().tolist()
        ids = boxes.id.cpu().tolist() if boxes.id is not None else [None] * len(coords)
        return [Detection(int(tid) if tid is not None else None, str(self.names[int(cls)]),
                          float(score), tuple(float(v) for v in box))
                for box, score, cls, tid in zip(coords, scores, classes, ids)]


def render_jpeg(frame, detections: list[Detection]) -> bytes:
    import cv2
    image = frame.copy()
    for d in detections:
        x1, y1, x2, y2 = map(int, d.box)
        color = (60, 190, 80) if d.parked else (240, 160, 40)
        cv2.rectangle(image, (x1, y1), (x2, y2), color, 2)
        label = f"{d.vehicle_class} #{d.track_id if d.track_id is not None else '-'} {d.confidence:.2f}"
        if d.parked:
            label += " stationary"
        cv2.putText(image, label, (x1, max(15, y1 - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1)
    ok, encoded = cv2.imencode(".jpg", image)
    if not ok:
        raise ProcessingError("Could not encode preview frame.")
    return encoded.tobytes()
