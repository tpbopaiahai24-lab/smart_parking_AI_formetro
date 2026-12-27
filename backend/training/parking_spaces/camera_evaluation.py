"""Evaluate frozen parking checkpoints on reviewed camera annotations. No training or DB writes."""
import argparse
from collections import Counter
from functools import lru_cache
import json
from pathlib import Path
from statistics import mean, median

from app.services.ai.parking_spaces.geometry import bounding_box, polygon_iou
from app.services.ai.parking_spaces.config import SpaceSettings
from app.services.ai.parking_spaces.detection import ParkingSpaceDetector
from app.services.ai.parking_spaces.classification import BayVisualClassifier
from app.services.ai.parking_spaces.segmentation import parse_segments
from .camera_dataset import load_dataset, verify_split, read_json, write_json, image_path
from .camera_frames import fingerprint
from .reporting import classification_metrics

PRODUCTION_CONFIDENCE = 0.65
IOU_THRESHOLDS = tuple(round(.50 + .05 * i, 2) for i in range(10))

@lru_cache(maxsize=200000)
def cached_iou(a, b):
    return polygon_iou(a, b)


def match_predictions(ground_truth, predictions, threshold, confidence=0):
    """Confidence-ordered, one-to-one polygon matching within each image."""
    ranked = sorted(((p["confidence"], image, i) for image, items in predictions.items()
                     for i, p in enumerate(items) if p["confidence"] >= confidence), reverse=True)
    used, matches, flags = set(), [], []
    for _, image, i in ranked:
        candidates = [(cached_iou(predictions[image][i]["polygon"], poly), j)
                      for j, poly in enumerate(ground_truth.get(image, [])) if (image, j) not in used]
        score, j = max(candidates, default=(0, -1))
        hit = j >= 0 and score >= threshold
        flags.append(int(hit))
        if hit:
            used.add((image, j))
            matches.append((image, i, j, score))
    return matches, flags


def interpolated_ap(flags, total_gt):
    """101-point interpolated AP for one class; undefined without ground truth."""
    if not total_gt:
        return None
    tp = 0
    points = []
    for rank, hit in enumerate(flags, 1):
        tp += hit
        points.append((tp / total_gt, tp / rank))
    return sum(max((p for r, p in points if r >= i / 100), default=0.0) for i in range(101)) / 101


def segmentation_metrics(ground_truth, predictions, confidence=PRODUCTION_CONFIDENCE):
    total_gt = sum(len(items) for items in ground_truth.values())
    total_pred = sum(p["confidence"] >= confidence for items in predictions.values() for p in items)
    matches, flags = match_predictions(ground_truth, predictions, .5, confidence)
    tp = len(matches)
    ap = {}
    for threshold in IOU_THRESHOLDS:
        _, ranked_flags = match_predictions(ground_truth, predictions, threshold, confidence)
        ap[f"{threshold:.2f}"] = interpolated_ap(ranked_flags, total_gt)
    return {"confidence": confidence, "matching_iou": .5, "ground_truth_bays": total_gt,
            "predictions": total_pred, "true_positives": tp, "false_positives": total_pred - tp,
            "missed_bays": total_gt - tp, "precision": tp / total_pred if total_pred else 0.0 if total_gt else None,
            "recall": tp / total_gt if total_gt else None,
            "mean_matched_polygon_iou": mean(m[3] for m in matches) if matches else None,
            "polygon_ap50": ap["0.50"],
            "polygon_map50_95": mean(ap.values()) if total_gt else None, "ap_by_iou": ap}


def distribution(scores):
    bins = [0] * 10
    for score in scores:
        bins[min(9, max(0, int(score * 10)))] += 1
    return {"count": len(scores), "min": min(scores) if scores else None,
            "median": median(scores) if scores else None, "max": max(scores) if scores else None,
            "bins_0_to_1_step_0_1": bins}


def predict_frame(detector, frame, floor):
    result = detector.model.predict(frame, classes=[detector.class_id], conf=floor,
                                    verbose=False, save=False)[0]
    stats = {}
    detections = parse_segments(result, detector.class_id, floor, stats)
    return [{"polygon": d.polygon, "confidence": d.confidence} for d in detections], stats


def occupancy_report(pairs, threshold):
    """Classifier-only accuracy, with confidence abstentions reported separately."""
    names = ["available", "occupied"]
    matrix = [[0, 0], [0, 0]]
    accepted = correct = 0
    for truth, label, score in pairs:
        if truth not in names or label not in names or score is None:
            continue
        matrix[names.index(truth)][names.index(label)] += 1
        if score >= threshold:
            accepted += 1
            correct += truth == label
    count = sum(sum(row) for row in matrix)
    return {"labeled_predictions": count, "top1": classification_metrics(matrix, names) if count else None,
            "confidence_threshold": threshold, "accepted": accepted, "abstained": count - accepted,
            "accuracy_when_accepted": correct / accepted if accepted else None}


def evaluate(datasets, segment, classifier, floor, sweeps, output, split_file=None, split_name=None):
    import cv2
    if not 0 < floor <= min([PRODUCTION_CONFIDENCE, *sweeps]) or any(not 0 < x <= 1 for x in sweeps):
        raise ValueError("Evaluation floor must be positive and no greater than any requested threshold")
    loaded = [load_dataset(root) for root in datasets]
    if len({d["id"] for d in loaded}) != len(loaded):
        raise ValueError("Duplicate dataset")
    if bool(split_file) != bool(split_name):
        raise ValueError("Provide both --split-file and --split")
    if split_file:
        split = read_json(split_file)
        verify_split(loaded, split)
        selected = [d for d in loaded if split["splits"][d["id"]] == split_name]
    else:
        selected = loaded
    if not selected:
        raise ValueError("No datasets selected")
    out = Path(output).resolve()
    if out.exists() and any(out.iterdir()):
        raise ValueError("Report directory must be new or empty")
    segment_path = Path(segment).resolve()
    classifier_path = Path(classifier).resolve() if classifier else None
    config = SpaceSettings(model_path=str(segment_path),
                           classifier_path=str(classifier_path) if classifier_path else None)
    detector = ParkingSpaceDetector(config)
    classifier_model = BayVisualClassifier(config) if classifier_path else None
    hashes = {"segment": fingerprint(segment_path),
              "classifier": fingerprint(classifier_path) if classifier_path else None}
    gt, low, production, gt_labels = {}, {}, {}, {}
    counts, reasons = Counter(), Counter()
    scores, frame_rows, gt_pairs = [], [], []
    for data in selected:
        for fid, info in data["frames"].items():
            key = f"{data['id']}:{fid}"
            frame = cv2.imread(str(image_path(data["root"], info["file_name"])))
            if frame is None:
                raise ValueError("Could not decode frame " + key)
            annotations = data["annotations"].get(fid, [])
            gt[key] = [a["polygon"] for a in annotations]
            gt_labels[key] = [a["occupancy"] for a in annotations]
            low[key], low_stats = predict_frame(detector, frame, floor)
            production[key], prod_stats = predict_frame(detector, frame, PRODUCTION_CONFIDENCE)
            counts["frames"] += 1
            counts["diagnostic_boxes"] += low_stats["box_count"]
            counts["diagnostic_invalid_polygons"] += low_stats["rejection_reasons"].get("invalid_polygon", 0)
            counts["production_boxes"] += prod_stats["box_count"]
            counts["production_invalid_polygons"] += prod_stats["rejection_reasons"].get("invalid_polygon", 0)
            reasons.update(low_stats["rejection_reasons"])
            scores.extend(low_stats["confidence_scores"])
            frame_rows.append({"image": key, "ground_truth": len(annotations),
                               "diagnostic": low_stats, "production": prod_stats})
            if classifier_model:
                for a in annotations:
                    if a["occupancy"] in ("available", "occupied"):
                        label, score = classifier_model.classify(frame, bounding_box(a["polygon"]))
                        gt_pairs.append((a["occupancy"], label, score))
    occupancy = None
    if classifier_model:
        matches, _ = match_predictions(gt, production, .5, PRODUCTION_CONFIDENCE)
        by_image = {}
        for data in selected:
            for fid, info in data["frames"].items():
                by_image[f"{data['id']}:{fid}"] = (data, info)
        pred_pairs = []
        for key, i, j, _ in matches:
            truth = gt_labels[key][j]
            if truth not in ("available", "occupied"):
                continue
            data, info = by_image[key]
            frame = cv2.imread(str(image_path(data["root"], info["file_name"])))
            label, score = classifier_model.classify(frame, bounding_box(production[key][i]["polygon"]))
            pred_pairs.append((truth, label, score))
        occupancy = {"scope": "Classifier only; no vehicle evidence or temporal smoothing.",
                     "ground_truth_crops": occupancy_report(gt_pairs, config.occupancy_threshold),
                     "matched_production_crops": occupancy_report(pred_pairs, config.occupancy_threshold),
                     "uncertain_ground_truth_excluded": sum(v.count("uncertain") for v in gt_labels.values())}
    report = {"scope": "Labeled camera frames; results are conditional on the supplied annotations.",
              "split": split_name or "unsplit diagnostic", "checkpoint_sha256": hashes,
              "dataset_fingerprints": {d["id"]: d["fingerprint"] for d in selected},
              "production": segmentation_metrics(gt, production),
              "diagnostic_floor": floor,
              "diagnostic": segmentation_metrics(gt, low, floor),
              "confidence_sweep": {str(t): segmentation_metrics(gt, low, t) for t in sweeps},
              "confidence_distribution_after_ultralytics": distribution(scores),
              "counts": dict(counts), "diagnostic_rejections": dict(reasons), "occupancy": occupancy,
              "metric_note": "Single-class polygon IoU, confidence-ranked greedy matching and 101-point AP. "
                             "AP is truncated at the diagnostic floor and is not official COCO mask evaluation."}
    if hashes["segment"] != fingerprint(segment_path) or (classifier_path and hashes["classifier"] != fingerprint(classifier_path)):
        raise ValueError("Checkpoint changed during evaluation")
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "metrics.json", report)
    write_json(out / "frames.json", frame_rows)
    lines = ["# Camera-domain evaluation", "", f"Split: {report['split']}", "",
             f"Frames: {counts['frames']}", "", "## Production threshold 0.65", "",
             "```json", json.dumps(report["production"], indent=2), "```", "",
             "## Diagnostic evaluation", "", f"Floor: {floor}", "",
             report["metric_note"], "", "| Confidence | Precision | Recall | Polygon AP50 | Polygon mAP50–95 | Missed |",
             "|---|---|---|---|---|---|"]
    def fmt(value):
        return "—" if value is None else f"{value:.4f}"
    for m in [report["diagnostic"], *report["confidence_sweep"].values()]:
        lines.append(f"| {m['confidence']} | {fmt(m['precision'])} | {fmt(m['recall'])} | "
                     f"{fmt(m['polygon_ap50'])} | {fmt(m['polygon_map50_95'])} | {m['missed_bays']} |")
    lines.extend(["", "## Detection diagnostics", "", "```json",
                  json.dumps({"counts": report["counts"], "rejections": report["diagnostic_rejections"],
                              "confidence_distribution": report["confidence_distribution_after_ultralytics"]}, indent=2),
                  "```", "", "## Occupancy", "",
                  "```json", json.dumps(occupancy, indent=2), "```" if occupancy else "```", "",
                  "Only available/occupied ground truth is scored. Null means no classifier was requested.",
                  "Results describe these labeled frames, not general CCTV accuracy.",
                  "See metrics.json and frames.json for full details."])
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--datasets", nargs="+", required=True)
    p.add_argument("--segment", required=True)
    p.add_argument("--classifier")
    p.add_argument("--floor", type=float, default=.001, help="Evaluation-only ranking floor")
    p.add_argument("--sweep", nargs="+", type=float, default=[.01, .05, .1, .25, .5, .65])
    p.add_argument("--output", required=True)
    p.add_argument("--split-file")
    p.add_argument("--split", choices=["train", "val", "test"])
    a = p.parse_args()
    evaluate(a.datasets, a.segment, a.classifier, a.floor, a.sweep, a.output, a.split_file, a.split)
    print("Reports written to", a.output)


if __name__ == "__main__":
    main()
