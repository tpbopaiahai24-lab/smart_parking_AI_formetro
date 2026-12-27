from app.services.ai.parking_spaces.segmentation import parse_segments
from app.services.ai.parking_spaces.checkpoints import load_yolo, ParkingModelError
import logging

logger = logging.getLogger(__name__)


class ParkingSpaceDetector:
    def __init__(self, config):
        self.model = load_yolo(config.path(config.model_path), "segmentation")
        if self.model.task != "segment":
            raise ParkingModelError("Parking model must be an instance segmentation model.")
        names = self.model.names
        pairs = names.items() if isinstance(names, dict) else enumerate(names)
        matches = [int(i) for i, name in pairs if name == config.class_name]
        if len(matches) != 1:
            raise ParkingModelError("Parking model does not contain the configured bay class.")
        self.class_id = matches[0]
        self.threshold = config.detection_threshold

    def detect(self, frame):
        result = self.model.predict(frame, classes=[self.class_id], conf=self.threshold, verbose=False, save=False)[0]
        diagnostics = {} if logger.isEnabledFor(logging.DEBUG) else None
        detections = parse_segments(result, self.class_id, self.threshold, diagnostics)
        if diagnostics is not None:
            logger.debug("Parking segmentation frame=%s class_id=%s threshold=%s imgsz=%s diagnostics=%s",
                         frame.shape[:2], self.class_id, self.threshold,
                         getattr(getattr(self.model, "predictor", None), "imgsz", None), diagnostics)
        return detections
