"""Read-only video diagnostics. Does not write to the database or alter model settings."""
import argparse
import json
import math
from pathlib import Path

from app.services.ai.config import ai_settings
from app.services.ai.parking_spaces.config import space_settings
from app.services.ai.parking_spaces.detection import ParkingSpaceDetector
from app.services.ai.parking_spaces.segmentation import parse_segments


def predict_report(detector, frame, confidence, imgsz=None):
    options = {"classes": [detector.class_id], "conf": confidence, "verbose": False, "save": False}
    if imgsz is not None:
        options["imgsz"] = imgsz
    result = detector.model.predict(frame, **options)[0]
    stats = {}
    parse_segments(result, detector.class_id, confidence, stats)
    stats["original_shape"] = list(result.orig_shape)
    stats["inference_imgsz"] = list(detector.model.predictor.imgsz)
    stats["mask_tensor_shape"] = list(result.masks.data.shape) if result.masks is not None else None
    return stats


def raw_head_report(detector, frame, threshold, imgsz):
    """Inspect the standard YOLO segmentation head before confidence filtering/NMS."""
    import torch
    detector.model.predict(frame, classes=[detector.class_id], conf=threshold, imgsz=imgsz,
                           verbose=False, save=False)
    predictor = detector.model.predictor
    with torch.inference_mode():
        tensor_input = predictor.preprocess([frame])
        output = predictor.inference(tensor_input)
    tensor = output
    while isinstance(tensor, (tuple, list)) and tensor:
        tensor = tensor[0]
    if not hasattr(tensor, "shape"):
        return {"supported_layout": False, "output_type": type(tensor).__name__}
    shape = list(tensor.shape)
    if len(shape) != 3 or shape[1] >= shape[2] or shape[1] < 4 + len(detector.model.names):
        return {"tensor_shape": shape, "supported_layout": False}
    scores = tensor[0, 4 + detector.class_id]
    return {"tensor_shape": shape, "input_tensor_shape": list(tensor_input.shape),
            "supported_layout": True, "max_class_score": float(scores.max()),
            "candidates_at_threshold": int((scores >= threshold).sum())}


def main():
    import cv2
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", required=True)
    parser.add_argument("--probe-confidence", type=float)
    parser.add_argument("--probe-imgsz", type=int)
    parser.add_argument("--raw-head", action="store_true", help="Inspect pre-NMS scores on probe frames")
    args = parser.parse_args()
    if args.probe_confidence is not None and not 0 < args.probe_confidence <= 1:
        parser.error("probe confidence must be in (0, 1]")
    if args.probe_imgsz is not None and args.probe_imgsz < 32:
        parser.error("probe image size must be at least 32")
    if not Path(args.video).is_file():
        parser.error("video file not found")
    config, video_config = space_settings(), ai_settings()
    detector = ParkingSpaceDetector(config)
    probe = ParkingSpaceDetector(config) if args.probe_confidence is not None or args.probe_imgsz or args.raw_head else None
    cap = cv2.VideoCapture(args.video)
    if not cap.isOpened():
        raise ValueError("Cannot open video")
    fps = cap.get(cv2.CAP_PROP_FPS)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if not math.isfinite(fps) or fps <= 0:
        cap.release()
        raise ValueError("Video FPS unavailable")
    print(json.dumps({"model_names": detector.model.names, "class_id": detector.class_id,
                      "threshold": config.detection_threshold, "fps": fps, "frames": total,
                      "processing_fps": video_config.processing_fps, "frame_skip": video_config.frame_skip}), flush=True)
    targets = [0, total / fps / 2, max(0, total / fps - 1 / video_config.processing_fps)]
    probe_index = 0
    index, next_time, samples, boxes, accepted = 0, 0.0, 0, 0, 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            timestamp = index / fps
            frame_index = index
            index += 1
            if frame_index % video_config.frame_skip or timestamp + 1e-9 < next_time:
                continue
            next_time = timestamp + 1 / video_config.processing_fps
            stats = predict_report(detector, frame, config.detection_threshold)
            samples += 1
            boxes += stats["box_count"]
            accepted += stats["accepted"]
            entry = {"frame": frame_index, "seconds": round(timestamp, 3), "baseline": stats}
            if probe and probe_index < len(targets) and timestamp >= targets[probe_index]:
                if args.raw_head:
                    entry["raw_head"] = raw_head_report(probe, frame, config.detection_threshold,
                                                       stats["inference_imgsz"])
                if args.probe_confidence is not None:
                    entry["confidence_probe"] = predict_report(probe, frame, args.probe_confidence,
                                                               stats["inference_imgsz"])
                if args.probe_imgsz:
                    entry["size_probe"] = predict_report(probe, frame, config.detection_threshold, args.probe_imgsz)
                    if args.probe_confidence is not None:
                        entry["size_and_confidence_probe"] = predict_report(probe, frame, args.probe_confidence,
                                                                           args.probe_imgsz)
                probe_index += 1
            print(json.dumps(entry), flush=True)
    finally:
        cap.release()
    print(json.dumps({"summary": {"sampled_frames": samples, "ultralytics_boxes": boxes,
                                  "accepted_polygons": accepted}}), flush=True)


if __name__ == "__main__":
    main()
