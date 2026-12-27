"""Standalone OpenCV polygon editor for camera evaluation datasets."""
import argparse
from pathlib import Path

from app.services.ai.parking_spaces.geometry import area, bounding_box, validate_polygon
from .camera_dataset import LABELS, load_dataset, read_json, write_json


class AnnotationEditor:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.manifest = read_json(self.root / "frames.json")
        self.frames = {f["id"]: f for f in self.manifest["frames"]}
        self.polygons = {fid: [] for fid in self.frames}
        self.reviewed = set()
        if (self.root / "annotations.json").exists():
            data = load_dataset(self.root, require_reviewed=False)
            self.reviewed = set(data["reviewed"])
            for fid, items in data["annotations"].items():
                self.polygons[fid] = [{"polygon": a["polygon"], "label": a["occupancy"]} for a in items]

    def put(self, fid, points, label, index=None):
        if fid not in self.frames or label not in LABELS:
            raise ValueError("Invalid frame or occupancy label")
        poly = validate_polygon(points)
        item = {"polygon": poly, "label": label}
        if index is None:
            self.polygons[fid].append(item)
        else:
            self.polygons[fid][index] = item
        self.reviewed.discard(fid)

    def delete(self, fid, index):
        self.polygons[fid].pop(index)
        self.reviewed.discard(fid)

    def mark_reviewed(self, fid):
        """Persist an explicit review, even when the frame has no polygons."""
        if fid not in self.frames:
            raise ValueError("Unknown frame")
        was_reviewed = fid in self.reviewed
        self.reviewed.add(fid)
        try:
            self.save()
        except Exception:
            if not was_reviewed:
                self.reviewed.discard(fid)
            raise

    def export(self):
        annotations = []
        for fid, frame in self.frames.items():
            w, h = frame["width"], frame["height"]
            for item in self.polygons[fid]:
                poly = validate_polygon(item["polygon"])
                if item["label"] not in LABELS:
                    raise ValueError("Invalid occupancy label")
                x1, y1, x2, y2 = bounding_box(poly)
                annotations.append({"id": len(annotations) + 1, "image_id": fid, "category_id": 1,
                    "segmentation": [[v for x, y in poly for v in (x * w, y * h)]],
                    "bbox": [x1 * w, y1 * h, (x2 - x1) * w, (y2 - y1) * h],
                    "area": area(poly) * w * h, "iscrowd": 0, "occupancy": item["label"]})
        return {"images": list(self.frames.values()), "annotations": annotations,
                "categories": [{"id": 1, "name": "parking_space"}],
                "reviewed_image_ids": sorted(self.reviewed)}

    def save(self):
        temporary = self.root / "annotations.json.tmp"
        write_json(temporary, self.export())
        temporary.replace(self.root / "annotations.json")


def annotate(root):
    import cv2
    import numpy as np
    editor = AnnotationEditor(root)
    ids = sorted(editor.frames, key=lambda fid: editor.frames[fid]["frame_number"])
    pos, selected, dragging = 0, None, None
    draft, label, drawing = [], "uncertain", False
    message = "Select a bay or press N to draw"
    window, header = "Camera polygon annotation", 88
    cv2.namedWindow(window, cv2.WINDOW_AUTOSIZE)
    frame_image = None
    scale = 1

    def load_image():
        nonlocal frame_image, scale
        f = editor.frames[ids[pos]]
        frame_image = cv2.imread(str(editor.root / f["file_name"]))
        if frame_image is None:
            raise ValueError("Cannot read frame")
        h, w = frame_image.shape[:2]
        scale = min(1280 / w, 740 / h, 1)

    def screen_point(p):
        h, w = frame_image.shape[:2]
        return round(p[0] * w * scale), round(p[1] * h * scale)

    def normalized(x, y):
        h, w = frame_image.shape[:2]
        return min(1, max(0, x / (w * scale))), min(1, max(0, (y - header) / (h * scale)))

    def mouse(event, x, y, flags, _):
        nonlocal selected, dragging, message, label
        if y < header and dragging is None:
            return
        fid = ids[pos]
        point = normalized(x, y)
        if event == cv2.EVENT_LBUTTONDOWN:
            if drawing:
                draft.append(point)
                return
            items = editor.polygons[fid]
            if selected is not None:
                vertices = [screen_point(p) for p in items[selected]["polygon"]]
                for j, (vx, vy) in enumerate(vertices):
                    if (vx - x) ** 2 + (vy - (y - header)) ** 2 <= 15 ** 2:
                        dragging = [j, list(items[selected]["polygon"])]
                        return
            selected = None
            for i, item in enumerate(items):
                points = np.array([screen_point(p) for p in item["polygon"]], dtype=np.int32)
                if cv2.pointPolygonTest(points, (x, y - header), False) >= 0:
                    selected, label = i, item["label"]
                    break
        elif event == cv2.EVENT_MOUSEMOVE and dragging is not None:
            dragging[1][dragging[0]] = point
        elif event == cv2.EVENT_LBUTTONUP and dragging is not None:
            try:
                editor.put(fid, dragging[1], editor.polygons[fid][selected]["label"], selected)
            except ValueError as exc:
                message = str(exc)
            dragging = None

    load_image()
    cv2.setMouseCallback(window, mouse)
    while True:
        fid = ids[pos]
        h, w = frame_image.shape[:2]
        view = cv2.resize(frame_image, (round(w * scale), round(h * scale)))
        colors = {"available": (80, 220, 80), "occupied": (30, 160, 255), "uncertain": (200, 200, 200)}
        for i, item in enumerate(editor.polygons[fid]):
            points = dragging[1] if dragging is not None and i == selected else item["polygon"]
            pts = np.array([screen_point(p) for p in points], dtype=np.int32)
            color = colors[item["label"]]
            cv2.polylines(view, [pts], True, color, 2)
            cv2.putText(view, item["label"], tuple(pts[0]), cv2.FONT_HERSHEY_SIMPLEX, .45, color, 1)
            if i == selected:
                for pt in pts:
                    cv2.circle(view, tuple(pt), 5, color, -1)
        for pt in draft:
            cv2.circle(view, screen_point(pt), 4, colors[label], -1)
        if len(draft) > 1:
            cv2.polylines(view, [np.array([screen_point(p) for p in draft], dtype=np.int32)],
                          False, colors[label], 2)
        bar = np.zeros((header, view.shape[1], 3), dtype=np.uint8)
        lines = [f"Frame {pos+1}/{len(ids)}  {'REVIEWED' if fid in editor.reviewed else 'UNREVIEWED'}  "
                 f"Reviewed {len(editor.reviewed)}/{len(ids)}  "
                 f"{'DRAW' if drawing else 'EDIT'}  {label}",
                 editor.frames[fid]["file_name"],
                 "N new | Enter commit | 1/2/3 label | X delete | [ ] frame | R mark reviewed + save | S save | Q quit",
                 message]
        for i, line in enumerate(lines):
            color = (80, 220, 80) if i == 0 and fid in editor.reviewed else (230, 230, 230)
            cv2.putText(bar, line, (5, 16 + i * 21), cv2.FONT_HERSHEY_SIMPLEX, .43, color, 1)
        cv2.imshow(window, np.vstack((bar, view)))
        key = cv2.waitKey(20) & 0xff
        if key == ord("n") and not drawing:
            draft, drawing, selected, label = [], True, None, "uncertain"
        elif key in (ord("1"), ord("2"), ord("3")):
            label = {ord("1"): "available", ord("2"): "occupied", ord("3"): "uncertain"}[key]
            if not drawing and selected is not None:
                editor.put(fid, editor.polygons[fid][selected]["polygon"], label, selected)
        elif key in (10, 13) and drawing:
            try:
                editor.put(fid, draft, label)
                draft, drawing = [], False
                message = "Polygon added"
            except ValueError as exc:
                message = str(exc)
        elif key == 27:
            draft, drawing, selected, dragging = [], False, None, None
        elif key == 8 and drawing and draft:
            draft.pop()
        elif key == ord("x") and selected is not None and not drawing:
            editor.delete(fid, selected)
            selected = None
        elif key in (ord("["), ord("]")) and not drawing:
            pos = max(0, min(len(ids) - 1, pos + (1 if key == ord("]") else -1)))
            selected, dragging = None, None
            load_image()
        elif key == ord("r") and not drawing and dragging is None:
            try:
                editor.mark_reviewed(fid)
                message = "Review saved to annotations.json"
            except OSError as exc:
                message = "Could not save review: " + str(exc)
        elif key == ord("s") and not drawing and dragging is None:
            editor.save()
            message = "Saved annotations.json"
        elif key == ord("q"):
            if drawing or dragging is not None:
                message = "Commit or cancel the current edit first"
            else:
                editor.save()
                break
    cv2.destroyWindow(window)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset", required=True, help="Directory containing frames.json")
    annotate(p.parse_args().dataset)


if __name__ == "__main__":
    main()
