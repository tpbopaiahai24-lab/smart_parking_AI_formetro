"""YOLO vehicle detection (Ultralytics YOLOv8). Weights download automatically on first use."""
from dataclasses import dataclass

import numpy as np

VEHICLE_CLASSES = {2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}   # COCO ids


@dataclass
class Detection:
    box: tuple          # x1, y1, x2, y2
    cls: str
    conf: float

    @property
    def footprint(self):
        """Ground-contact area: the lower part of the box. In a CCTV view this is what sits inside the bay."""
        x1, y1, x2, y2 = self.box
        top = y1 + 0.55 * (y2 - y1)
        return np.array([[x1, top], [x2, top], [x2, y2], [x1, y2]], dtype=np.int32)

    @property
    def ground_point(self):
        x1, _, x2, y2 = self.box
        return ((x1 + x2) / 2, y2)


class VehicleDetector:
    def __init__(self, weights="yolov8n.pt", conf=0.25, imgsz=960, device=None):
        from ultralytics import YOLO
        self.model = YOLO(weights)
        self.conf, self.imgsz, self.device = conf, imgsz, device

    def detect(self, frame):
        r = self.model.predict(frame, conf=self.conf, imgsz=self.imgsz, classes=list(VEHICLE_CLASSES),
                               device=self.device, agnostic_nms=True, verbose=False)[0]
        return [Detection(tuple(map(float, b.xyxy[0])), VEHICLE_CLASSES[int(b.cls)], float(b.conf)) for b in r.boxes]
