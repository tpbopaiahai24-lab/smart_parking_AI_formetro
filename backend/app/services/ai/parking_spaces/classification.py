from app.services.ai.parking_spaces.types import SpaceStatus
from app.services.ai.parking_spaces.confidence import combined_confidence
from app.services.ai.parking_spaces.checkpoints import load_yolo, ParkingModelError


def classify_occupancy(detection_confidence, visual_label, visual_confidence, quality, vehicles, threshold):
    score = combined_confidence(detection_confidence, visual_confidence, quality)
    if score is None or score < threshold or visual_label not in ("available", "occupied"):
        return SpaceStatus.uncertain, score
    # A moving overlap is ambiguous even when the visual classifier is confident.
    if any(not vehicle.parked for vehicle in vehicles):
        return SpaceStatus.uncertain, score
    if visual_label == "available" and vehicles:
        return SpaceStatus.uncertain, score
    # Visual evidence can identify an occupied bay when a vehicle is occluded.
    return SpaceStatus(visual_label), score


class BayVisualClassifier:
    def __init__(self, config):
        self.model = load_yolo(config.path(config.classifier_path), "occupancy classifier")
        if self.model.task != "classify":
            raise ParkingModelError("Occupancy model must be a classification model.")
        self.names = self.model.names
        names = self.names.values() if isinstance(self.names, dict) else self.names
        if set(names) != {"available", "occupied"}:
            raise ParkingModelError("Occupancy classifier must contain available and occupied classes.")

    def classify(self, frame, box):
        from app.services.ai.parking_spaces.segmentation import crop_bay
        from PIL import Image
        image = crop_bay(Image.fromarray(frame[:, :, ::-1]), box)
        result = self.model.predict(image, verbose=False, save=False)[0]
        if result.probs is None:
            return None, None
        index = int(result.probs.top1)
        return self.names[index], float(result.probs.top1conf)
