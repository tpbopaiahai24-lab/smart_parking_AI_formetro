"""Find vehicles in any photo or frame with YOLOX (Apache-2.0) on OpenCV. Optional: run tools/get_models.py once."""
from app.services.ai.config import BACKEND
from app.services.media import read_network

MODEL = BACKEND / "models" / "yolox_s.onnx"
CLASSES = {2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}
SIDE = 640


def available():
    return MODEL.is_file()


class VehicleFinder:
    def __init__(self, path=MODEL, confidence=.3):
        import numpy as np
        self.net, self.confidence = read_network(path), confidence
        grids, strides = [], []
        for stride in (8, 16, 32):
            n = SIDE // stride
            ys, xs = np.mgrid[:n, :n]
            grids.append(np.stack([xs, ys], 2).reshape(-1, 2))
            strides.append(np.full((n * n, 1), stride))
        self.grid, self.stride = np.concatenate(grids), np.concatenate(strides)

    def _tile(self, image, left, top):
        import cv2
        import numpy as np
        scale = min(SIDE / image.shape[0], SIDE / image.shape[1])
        resized = cv2.resize(image, (round(image.shape[1] * scale), round(image.shape[0] * scale)))
        canvas = np.full((SIDE, SIDE, 3), 114, np.float32)
        canvas[:resized.shape[0], :resized.shape[1]] = resized
        self.net.setInput(canvas.transpose(2, 0, 1)[None])
        out = self.net.forward()[0]
        ids = np.array(list(CLASSES))
        scores = out[:, 4:5] * out[:, 5 + ids]
        best = scores.max(1)
        keep = best >= self.confidence
        centre = (out[keep, :2] + self.grid[keep]) * self.stride[keep] / scale
        size = np.exp(out[keep, 2:4]) * self.stride[keep] / scale
        corner = centre - size / 2 + (left, top)
        return [(*c, *s, float(b), CLASSES[int(ids[k])]) for c, s, b, k in zip(corner, size, best[keep], scores[keep].argmax(1))]

    def find(self, frame):
        """Whole image, plus four overlapping quarters so that small, distant vehicles are seen too."""
        import cv2
        height, width = frame.shape[:2]
        found = self._tile(frame, 0, 0)
        if max(height, width) >= 900:
            th, tw = int(height * .6), int(width * .6)
            for top in (0, height - th):
                for left in (0, width - tw):
                    for box in self._tile(frame[top:top + th, left:left + tw], left, top):
                        x, y, w, h = box[:4]
                        # A vehicle cut by an inner tile edge is seen whole in another tile.
                        cut = (left > 0 and x < left + 3) or (left == 0 and x + w > tw - 3) or \
                              (top > 0 and y < top + 3) or (top == 0 and y + h > th - 3)
                        if not cut:
                            found.append(box)
        if not found:
            return []
        keep = cv2.dnn.NMSBoxes([[float(v) for v in f[:4]] for f in found], [f[4] for f in found], self.confidence, .5)
        kept = [found[int(i)] for i in keep]
        def part_of(a, b):                              # a box drawn around part of a larger one
            if a is b or a[2] * a[3] >= b[2] * b[3]:
                return False
            wide = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
            high = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
            return wide > 0 and high > 0 and wide * high > .9 * a[2] * a[3]
        result = []
        for x, y, w, h, score, label in (a for a in kept if not any(part_of(a, b) for b in kept)):
            box = [max(0., x / width), max(0., y / height), min(1., (x + w) / width), min(1., (y + h) / height)]
            if box[2] - box[0] > .002 and box[3] - box[1] > .002:
                result.append({"box": [round(float(v), 5) for v in box], "label": label, "confidence": round(score, 3)})
        return result


class VehiclesOnly:
    """Used when no bays are marked: vehicles can be counted, but free bays cannot."""
    def __init__(self, finder):
        self.finder, self.vehicles = finder, None

    def process(self, frame, _vehicles=()):
        self.vehicles = self.finder.find(frame)
        return []
