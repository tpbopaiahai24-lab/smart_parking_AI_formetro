"""Classical OpenCV occupancy: compare each slot with a reference image of the EMPTY lot.

Works without a neural network (useful on a Raspberry Pi) and as a cross-check for YOLO.
Per-slot brightness is matched to the reference first, so a change of lighting is not read as a car.
"""
import cv2
import numpy as np


class ReferenceDiffClassifier:
    def __init__(self, empty_frame, slots, pixel_thresh=28, occupied_fraction=0.28):
        self.slots, self.pt, self.frac = slots, pixel_thresh, occupied_fraction
        self.ref = self._prep(empty_frame)

    @staticmethod
    def _prep(frame):
        g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        return cv2.GaussianBlur(g, (7, 7), 0).astype(np.float32)

    def fractions(self, frame):
        cur = self._prep(frame)
        out = []
        k = np.ones((5, 5), np.uint8)
        for m in self.slots.masks:
            r, c = self.ref[m], cur[m]
            c = c + (np.median(r) - np.median(c))                  # lighting normalisation
            d = np.zeros(self.ref.shape, np.uint8)
            d[m] = (np.abs(c - r) > self.pt).astype(np.uint8)
            d = cv2.morphologyEx(d, cv2.MORPH_OPEN, k)             # drop speckle noise
            out.append(float(d[m].mean()))
        return out

    def occupied(self, frame):
        f = self.fractions(frame)
        return [x >= self.frac for x in f], f
