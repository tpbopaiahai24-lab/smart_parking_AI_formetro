from math import isfinite


def combined_confidence(detection: float, visual: float | None, quality: float) -> float | None:
    """Conservative heuristic score, not a calibrated probability."""
    if visual is None or any(not isfinite(v) or not 0 <= v <= 1 for v in (detection, visual, quality)):
        return None
    return max(0.0, min(1.0, detection, visual, quality))


def image_quality(frame, box) -> float:
    """Flag dark, blurred, or clipped crops. Angle and occlusion still need validation."""
    import cv2
    import numpy as np
    height, width = frame.shape[:2]
    x1, y1, x2, y2 = box
    crop = frame[int(y1 * height):int(y2 * height), int(x1 * width):int(x2 * width)]
    if crop.size == 0:
        return 0.0
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    brightness = float(np.mean(gray))
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    edge = 0.55 if min(x1, y1, 1 - x2, 1 - y2) < 0.005 else 1.0
    light = min(1.0, brightness / 55, (255 - brightness) / 35)
    sharp = min(1.0, sharpness / 60)
    return max(0.0, min(edge, light, sharp))
