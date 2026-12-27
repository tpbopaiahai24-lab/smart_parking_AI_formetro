"""Parking-slot geometry for a fixed camera: polygons per slot, optional image->floor-plan homography."""
import json

import cv2
import numpy as np


class SlotMap:
    def __init__(self, size, slots, homography=None):
        self.size = tuple(size)                       # (width, height) of the camera frame
        self.labels = [s["label"] for s in slots]
        self.polys = [np.array(s["polygon"], dtype=np.int32) for s in slots]
        self.H = np.array(homography, dtype=np.float64) if homography is not None else None
        self.masks = []
        for p in self.polys:
            m = np.zeros((self.size[1], self.size[0]), np.uint8)
            cv2.fillPoly(m, [p], 1)
            self.masks.append(m.astype(bool))
        self.areas = np.array([m.sum() for m in self.masks], dtype=np.float64)

    def __len__(self):
        return len(self.labels)

    def to_floor(self, pt):
        """Image point -> floor-plan metres, if a homography was supplied (else None)."""
        if self.H is None:
            return None
        v = self.H @ np.array([pt[0], pt[1], 1.0])
        return float(v[0] / v[2]), float(v[1] / v[2])

    def centre(self, i):
        return self.polys[i].mean(axis=0)

    @classmethod
    def load(cls, path):
        d = json.load(open(path))
        return cls(d["frame_size"], d["slots"], d.get("homography"))

    def save(self, path):
        d = {"frame_size": list(self.size),
             "slots": [{"label": l, "polygon": p.tolist()} for l, p in zip(self.labels, self.polys)]}
        if self.H is not None:
            d["homography"] = self.H.tolist()
        json.dump(d, open(path, "w"), indent=2)


def grid_slots(size, rows, cols, x0, y0, w, h, gap_x, gap_y, prefix="F1-"):
    """Quick way to define a regular grid of rectangular bays. Labels match the database: F1-A1, F1-A2, ..."""
    slots = []
    for r in range(rows):
        for c in range(cols):
            x, y = x0 + c * (w + gap_x), y0 + r * (h + gap_y)
            slots.append({"label": f"{prefix}{'AB'[r % 2]}{c + 1}",
                          "polygon": [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]})
    return SlotMap(size, slots)


def annotate_with_mouse(image_path, out_json, labels):
    """Desktop helper: click the 4 corners of each slot in order. Press q to quit and save."""
    img = cv2.imread(image_path)
    slots, cur = [], []

    def on_click(ev, x, y, *_):
        nonlocal cur
        if ev == cv2.EVENT_LBUTTONDOWN:
            cur.append([x, y])
            if len(cur) == 4:
                slots.append({"label": labels[len(slots)], "polygon": cur})
                cur = []

    cv2.namedWindow("annotate")
    cv2.setMouseCallback("annotate", on_click)
    while len(slots) < len(labels):
        view = img.copy()
        for s in slots:
            cv2.polylines(view, [np.array(s["polygon"])], True, (0, 255, 0), 2)
        for p in cur:
            cv2.circle(view, tuple(p), 4, (0, 0, 255), -1)
        cv2.imshow("annotate", view)
        if cv2.waitKey(30) & 0xFF == ord("q"):
            break
    cv2.destroyAllWindows()
    SlotMap((img.shape[1], img.shape[0]), slots).save(out_json)
