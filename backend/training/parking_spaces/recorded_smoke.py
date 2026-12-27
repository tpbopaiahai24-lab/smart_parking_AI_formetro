"""Run frozen parking inference on a decoded video frame without DB writes."""
import argparse
from pathlib import Path
from app.services.ai.parking_spaces.config import SpaceSettings
from app.services.ai.parking_spaces.pipeline import ParkingSpacePipeline
from app.services.recorded_video import inspect_video, summarize


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--video", required=True)
    p.add_argument("--segment", required=True)
    p.add_argument("--classifier", required=True)
    args = p.parse_args()
    path = Path(args.video).resolve()
    metadata = inspect_video(path, path.suffix.lower())
    import cv2
    cap = cv2.VideoCapture(str(path))
    try:
        ok, frame = cap.read()
        if not ok:
            raise ValueError("Could not decode video frame")
    finally:
        cap.release()
    config = SpaceSettings(model_path=str(Path(args.segment).resolve()),
                           classifier_path=str(Path(args.classifier).resolve()))
    pipeline = ParkingSpacePipeline(config)
    spaces = pipeline.process(frame, [])
    print("Decoded:", metadata["width"], "x", metadata["height"])
    print("Frozen checkpoint inference completed:", summarize(spaces))
    print("Smoke test only. No accuracy was measured and no database was modified.")


if __name__ == "__main__":
    main()
