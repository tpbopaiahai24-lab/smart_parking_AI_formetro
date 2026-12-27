from math import isfinite
from collections import Counter
from app.services.ai.parking_spaces.geometry import validate_polygon, polygon_iou, simplify_polygon
from app.services.ai.parking_spaces.types import SpaceDetection


def parse_segments(result, class_id: int, threshold: float, diagnostics=None) -> list[SpaceDetection]:
    """Ultralytics masks.xyn is normalized to the original image size."""
    reasons = Counter()
    invalid_details = Counter()
    scores = result.boxes.conf.cpu().tolist() if result.boxes is not None else []
    if diagnostics is not None:
        diagnostics.update(box_count=len(scores), confidence_scores=[float(v) for v in scores if isfinite(float(v))],
                           mask_count=0, accepted=0, rejection_reasons={})
    if result.masks is None or result.boxes is None:
        if diagnostics is not None:
            diagnostics["rejection_reasons"] = {"missing_masks_or_boxes": 1} if scores else {}
        return []
    masks = result.masks.xyn
    classes = result.boxes.cls.cpu().tolist()
    if diagnostics is not None:
        diagnostics["mask_count"] = len(masks)
    if len(masks) != len(scores) or len(classes) != len(scores):
        reasons["output_length_mismatch"] += 1
    found = []
    for points, confidence, cls in sorted(zip(masks, scores, classes), key=lambda x: x[1], reverse=True):
        if not isfinite(float(cls)) or not isfinite(float(confidence)):
            reasons["nonfinite_score_or_class"] += 1
            continue
        if int(cls) != class_id:
            reasons["wrong_class"] += 1
            continue
        if not threshold <= confidence <= 1:
            reasons["confidence_threshold"] += 1
            continue
        try:
            # Tolerate small numerical excursions from model rescaling.
            raw = [(float(x), float(y)) for x, y in points]
            if any(not isfinite(v) or v < -1e-5 or v > 1.00001 for p in raw for v in p):
                reasons["invalid_coordinates"] += 1
                continue
            polygon = validate_polygon([(max(0, min(1, x)), max(0, min(1, y))) for x, y in simplify_polygon(raw)])
            if any(polygon_iou(polygon, d.polygon) > 0.7 for d in found):
                reasons["duplicate_polygon"] += 1
                continue
        except (ValueError, TypeError) as exc:
            reasons["invalid_polygon"] += 1
            invalid_details[str(exc)] += 1
            continue
        found.append(SpaceDetection(polygon, float(confidence)))
    if diagnostics is not None:
        diagnostics.update(accepted=len(found), rejection_reasons=dict(reasons),
                           invalid_polygon_details=dict(invalid_details))
    return found


def crop_bay(image, box):
    """PIL image crop with context, shared by training and inference."""
    width, height = image.size
    x1, y1, x2, y2 = box
    dx, dy = (x2 - x1) * .1, (y2 - y1) * .1
    bounds = (max(0, int((x1 - dx) * width)), max(0, int((y1 - dy) * height)),
              min(width, int((x2 + dx) * width)), min(height, int((y2 + dy) * height)))
    if bounds[2] <= bounds[0] or bounds[3] <= bounds[1]:
        raise ValueError("Empty bay crop")
    return image.crop(bounds)
