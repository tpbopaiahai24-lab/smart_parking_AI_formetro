"""Read-only, diagnostic-only comparison of parking segmentation settings."""
from collections import Counter
from pathlib import Path
import json
import math
import os
from threading import Lock, Thread
from uuid import uuid4

from app.services.ai.parking_spaces.config import space_settings
from app.services.ai.parking_spaces.detection import ParkingSpaceDetector
from app.services.ai.parking_spaces.classification import BayVisualClassifier
from app.services.ai.parking_spaces.checkpoints import ParkingModelError
from app.services.ai.parking_spaces.segmentation import crop_bay
from app.services.ai.parking_spaces.geometry import bounding_box, validate_polygon, simplify_polygon
from app.services.ai.parking_spaces.segmentation import parse_segments


def enabled():
    return os.getenv("RECORDING_DIAGNOSTICS_ENABLED", "false").lower() in ("true", "1", "yes")


def histogram(scores):
    bins = [0] * 10
    for score in scores:
        bins[min(9, max(0, int(score * 10)))] += 1
    return bins


def raw_head(detector, frame, threshold):
    """Inspect standard YOLO segment head after predictor preprocessing, before NMS."""
    import torch
    predictor = detector.model.predictor
    with torch.inference_mode():
        tensor = predictor.preprocess([frame])
        output = predictor.inference(tensor)
    while isinstance(output, (list, tuple)) and output:
        output = output[0]
    if not hasattr(output, "shape"):
        return {"supported": False}
    shape = list(output.shape)
    nc = len(detector.model.names)
    if len(shape) != 3 or shape[1] < 4 + nc or shape[1] >= shape[2]:
        return {"supported": False, "shape": shape}
    scores = output[0, 4 + detector.class_id].float()
    finite = scores[torch.isfinite(scores)]
    indices = torch.where(torch.isfinite(scores) & (scores >= threshold))[0]
    from ultralytics.utils import ops
    boxes = ops.xywh2xyxy(output[0, :4, :][:, indices].T.float())
    boxes = ops.scale_boxes(tensor.shape[2:], boxes, frame.shape[:2])
    candidates = [{"box_xyxy_pixels": box, "confidence": score, "class_id": detector.class_id}
                  for box, score in zip(boxes.cpu().tolist(), scores[indices].cpu().tolist())]
    return {"supported": True, "shape": shape, "input_shape": list(tensor.shape),
            "max_class_score": float(finite.max()) if finite.numel() else None,
            "count_at_production_threshold": int((finite >= detector.threshold).sum()),
            "threshold": threshold, "pre_nms_candidates": candidates}


def candidate_rows(result, detector, confidence):
    """Record every post-NMS candidate, including parser rejection reasons."""
    accepted_stats = {}
    accepted = parse_segments(result, detector.class_id, confidence, accepted_stats)
    accepted_keys = {(d.polygon, d.confidence) for d in accepted}
    rows = []
    if result.boxes is None:
        return rows, accepted_stats
    boxes = result.boxes.xyxy.cpu().tolist()
    scores = result.boxes.conf.cpu().tolist()
    classes = result.boxes.cls.cpu().tolist()
    masks = result.masks.xyn if result.masks is not None else []
    for i, (box, score, cls) in enumerate(zip(boxes, scores, classes)):
        single_stats = {}
        single = parse_segments(result[i], detector.class_id, confidence, single_stats)
        key = (single[0].polygon, single[0].confidence) if single else None
        is_accepted = key in accepted_keys if key else False
        if is_accepted:
            accepted_keys.remove(key)
        reasons = [] if is_accepted else list(single_stats.get("rejection_reasons", {})) or ["duplicate_polygon"]
        mask = [[float(x), float(y)] for x, y in masks[i]] if i < len(masks) else []
        rows.append({"box_xyxy_pixels": box, "confidence": score, "class_id": int(cls),
                     "mask_xy_normalized": mask, "accepted": is_accepted, "reasons": reasons})
    return rows, accepted_stats


def render(frame, variants, target):
    import cv2
    import numpy as np
    h, w = frame.shape[:2]
    scale = min(1280 / w, 720 / h, 1)
    base = cv2.resize(frame, (round(w * scale), round(h * scale)))
    panels = []
    for name, data in variants.items():
        view = base.copy()
        for row in data["candidates"]:
            color = (220, 180, 40) if row["accepted"] else (50, 70, 235)
            pts = np.array([(round(x * view.shape[1]), round(y * view.shape[0]))
                            for x, y in row["mask_xy_normalized"]
                            if math.isfinite(x) and math.isfinite(y)], dtype=np.int32)
            if len(pts) >= 3:
                overlay = view.copy()
                cv2.fillPoly(overlay, [pts], color)
                view = cv2.addWeighted(overlay, .24, view, .76, 0)
                cv2.polylines(view, [pts], True, color, 2)
            x1, y1, x2, y2 = [round(v * scale) for v in row["box_xyxy_pixels"]]
            cv2.rectangle(view, (x1, y1), (x2, y2), color, 2)
            cv2.putText(view, f'{row["confidence"]:.2f}', (x1, max(14, y1)),
                        cv2.FONT_HERSHEY_SIMPLEX, .5, color, 1)
        header = np.zeros((32, view.shape[1], 3), dtype=np.uint8)
        cv2.putText(header, f'{name} | {len(data["candidates"])} candidates | '
                    f'{data["stats"]["accepted"]} accepted (cyan) | red rejected',
                    (8, 22), cv2.FONT_HERSHEY_SIMPLEX, .55, (255, 255, 255), 1)
        panels.append(np.vstack((header, view)))
    if not cv2.imwrite(str(target), np.vstack(panels)):
        raise OSError("Could not save diagnostic image")


def inspect_frame(detector, frame, confidence, size=None):
    options = dict(classes=[detector.class_id], conf=confidence, verbose=False, save=False)
    if size is not None:
        options["imgsz"] = size
    result = detector.model.predict(frame, **options)[0]
    candidates, stats = candidate_rows(result, detector, confidence)
    return {"confidence": confidence, "requested_imgsz": size,
            "predictor_imgsz": list(detector.model.predictor.imgsz),
            "nms_iou": float(detector.model.predictor.args.iou),
            "original_shape": list(result.orig_shape), "stats": stats,
            "candidates": candidates, "raw_head": raw_head(detector, frame, confidence)}


def run_diagnostics(video, output, interval=1.0, max_frames=12, probe_conf=.1, probe_size=1280):
    import cv2
    if not math.isfinite(interval) or interval <= 0 or not 1 <= max_frames <= 100:
        raise ValueError("Invalid sampling settings.")
    if not 0 < probe_conf <= 1 or not 32 <= probe_size <= 2048:
        raise ValueError("Invalid diagnostic settings.")
    out = Path(output)
    if out.exists() and any(out.iterdir()):
        raise ValueError("Diagnostic output must be new or empty.")
    out.mkdir(parents=True, exist_ok=True)
    config = space_settings()
    detector = ParkingSpaceDetector(config)
    baseline_size = detector.model.overrides.get("imgsz", 640)
    classifier = None
    classifier_info = {"available": False, "reason": "Classifier not configured"}
    if config.classifier_path:
        try:
            classifier = BayVisualClassifier(config)
            classifier_info = {"available": True, "names": classifier.names,
                               "training_imgsz": (getattr(classifier.model, "ckpt", {}) or {}).get("train_args", {}).get("imgsz")}
        except ParkingModelError as exc:
            classifier_info = {"available": False, "reason": str(exc)}
    ckpt = getattr(detector.model, "ckpt", {}) or {}
    metadata = {"task": detector.model.task, "names": detector.model.names,
                "head": type(detector.model.model.model[-1]).__name__,
                "training_imgsz": (ckpt.get("train_args") or {}).get("imgsz"),
                "training_epochs": (ckpt.get("train_args") or {}).get("epochs"),
                "production_threshold": config.detection_threshold}
    cap = cv2.VideoCapture(str(video))
    frames, scores = [], []
    totals = {name: Counter() for name in ("baseline", "size_probe", "confidence_probe")}
    try:
        fps = cap.get(cv2.CAP_PROP_FPS)
        count = cap.get(cv2.CAP_PROP_FRAME_COUNT)
        if not cap.isOpened() or not math.isfinite(fps) or fps <= 0:
            raise ValueError("Video cannot be opened or has invalid timing.")
        effective_interval = interval
        if max_frames > 1 and math.isfinite(count) and count > 0:
            effective_interval = max(interval, (count - 1) / fps / (max_frames - 1))
        index, next_time = 0, 0.0
        while len(frames) < max_frames:
            ok, frame = cap.read()
            if not ok:
                break
            timestamp = index / fps
            if timestamp + 1e-9 >= next_time:
                next_time = timestamp + effective_interval
                variants = {
                    "baseline": inspect_frame(detector, frame, config.detection_threshold, baseline_size),
                    "size_probe": inspect_frame(detector, frame, config.detection_threshold, probe_size),
                    "confidence_probe": inspect_frame(detector, frame, probe_conf, probe_size),
                }
                if classifier:
                    from PIL import Image
                    for candidate in variants["confidence_probe"]["candidates"]:
                        if not candidate["accepted"]:
                            continue
                        polygon = validate_polygon(simplify_polygon(candidate["mask_xy_normalized"]))
                        box = bounding_box(polygon)
                        crop = crop_bay(Image.fromarray(frame[:, :, ::-1]), box)
                        label, score = classifier.classify(frame, box)
                        candidate["classifier_probe"] = {"crop_size": list(crop.size), "top1": label,
                                                         "top1_confidence": score}
                    predictor = getattr(classifier.model, "predictor", None)
                    if predictor is not None:
                        classifier_info["inference_imgsz"] = list(predictor.imgsz)
                        classifier_info["transforms"] = str(predictor.transforms)
                for name, variant in variants.items():
                    stats = variant["stats"]
                    totals[name]["boxes"] += stats["box_count"]
                    totals[name]["accepted"] += stats["accepted"]
                    totals[name]["rejected"] += max(0, stats["box_count"] - stats["accepted"])
                    if name == "confidence_probe":
                        scores.extend(stats["confidence_scores"])
                image = f"frame_{index}.jpg"
                render(frame, variants, out / image)
                frames.append({"frame_number": index, "seconds": timestamp, "image": image, "variants": variants})
            index += 1
        if not frames:
            raise ValueError("Video contained no readable frames.")
    finally:
        cap.release()
    report = {"model": metadata, "classifier": classifier_info, "fps": fps, "video_frame_count": int(count) if math.isfinite(count) else None,
              "interval_seconds": interval, "effective_interval_seconds": effective_interval,
              "sampled_frames": len(frames), "max_frames": max_frames,
              "probe_confidence": probe_conf, "probe_imgsz": probe_size,
              "totals": {k: dict(v) for k, v in totals.items()},
              "probe_confidence_bins": histogram(scores), "frames": frames,
              "note": "Diagnostic candidates are not ground truth. No accuracy is measured."}
    (out / "report.json").write_text(json.dumps(report, allow_nan=False), encoding="utf-8")
    return report


class DiagnosticJobs:
    def __init__(self):
        self.lock = Lock()
        self.active = set()

    def start(self, recording_id, folder, interval):
        with self.lock:
            if self.active:
                return False
            self.active.add(recording_id)
        run_id = str(uuid4())
        root = folder / "diagnostics"
        root.mkdir(parents=True, exist_ok=True)
        output = root / run_id
        latest = root / "latest.json"
        def state(status, error=None):
            temp = root / "latest.tmp"
            temp.write_text(json.dumps({"run_id": run_id, "status": status, "error": error}), encoding="utf-8")
            temp.replace(latest)
        def work():
            try:
                source = next(folder.glob("source.*"))
                run_diagnostics(source, output, interval=interval)
                state("completed")
            except Exception:
                state("error", "Diagnostic processing failed. Check model and video configuration.")
            finally:
                with self.lock:
                    self.active.discard(recording_id)
        try:
            state("running")
            Thread(target=work, daemon=True).start()
        except Exception:
            with self.lock:
                self.active.discard(recording_id)
            raise
        return True

    def is_active(self, recording_id):
        with self.lock:
            return recording_id in self.active


jobs = DiagnosticJobs()
