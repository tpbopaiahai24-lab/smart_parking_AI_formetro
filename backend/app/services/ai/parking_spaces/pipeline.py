from app.db.base import utc_now
from app.services.ai.parking_spaces.config import space_settings
from app.services.ai.parking_spaces.detection import ParkingSpaceDetector
from app.services.ai.parking_spaces.classification import BayVisualClassifier
from app.services.ai.parking_spaces.identification import SpaceIdentifier
from app.services.ai.parking_spaces.association import associated_vehicles
from app.services.ai.parking_spaces.classification import classify_occupancy
from app.services.ai.parking_spaces.confidence import image_quality
from app.services.ai.parking_spaces.smoothing import TemporalSmoother
from app.services.ai.parking_spaces.types import SpaceObservation
from app.services.ai.parking_spaces.geometry import area, polygon_iou
from app.services.ai.parking_spaces.checkpoints import ParkingModelError
import logging

logger = logging.getLogger(__name__)


class ParkingSpacePipeline:
    def __init__(self, config, known=None, segmenter=None, classifier=None, quality=image_quality,
                 load_classifier=True):
        self.config = config
        self.segmenter = segmenter if segmenter is not None else ParkingSpaceDetector(config)
        self.classifier = classifier if classifier is not None else (
            BayVisualClassifier(config) if load_classifier and config.classifier_path else None)
        self.warning = None
        self.identifier = SpaceIdentifier(known, config.match_iou)
        self.smoother = TemporalSmoother(config.stable_samples)
        self.quality = quality

    def process(self, frame, vehicles):
        height, width = frame.shape[:2]
        detections = self.segmenter.detect(frame)
        assigned = self.identifier.assign(detections)
        observed = utc_now()
        result = []
        for sid, detection in assigned:
            label, visual = self.classifier.classify(frame, detection.box) if self.classifier else (None, None)
            quality = self.quality(frame, detection.box) if self.classifier else 0
            # Strongly overlapping bay masks or highly foreshortened shapes are ambiguous.
            x1, y1, x2, y2 = detection.box
            fill = area(detection.polygon) / ((x2 - x1) * (y2 - y1))
            if fill < .30 or any(other_id != sid and polygon_iou(detection.polygon, other.polygon) > .35
                                 for other_id, other in assigned):
                quality = min(quality, .5)
            vehicles_here = associated_vehicles(detection.polygon, vehicles, width, height, self.config.association_coverage)
            status, score = classify_occupancy(detection.confidence, label, visual, quality, vehicles_here,
                                               self.config.occupancy_threshold)
            result.append(SpaceObservation(sid, detection.polygon, detection.confidence,
                                           self.smoother.update(sid, status), score, observed))
        self.smoother.retain({sid for sid, _ in assigned})
        if logger.isEnabledFor(logging.DEBUG):
            logger.debug("Parking inference accepted=%d classified=%d statuses=%s",
                         len(detections), len(result), [item.status.value for item in result])
        return result


def create_pipeline(known=None):
    config = space_settings()
    if not config.model_path:
        return None
    detector = ParkingSpaceDetector(config)
    classifier, warning = None, None
    if config.classifier_path:
        try:
            classifier = BayVisualClassifier(config)
        except ParkingModelError as exc:
            warning = str(exc)
    else:
        warning = "Parking occupancy classifier is not configured; occupancy remains uncertain."
    pipeline = ParkingSpacePipeline(config, known, detector, classifier, load_classifier=False)
    pipeline.warning = warning
    return pipeline
