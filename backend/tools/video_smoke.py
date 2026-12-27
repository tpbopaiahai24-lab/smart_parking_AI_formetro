"""Read-only local video inference smoke check. No database persistence."""
import argparse
from pathlib import Path
from threading import Event
from app.core.config import settings  # Load backend environment settings.
from app.services.ai.config import ai_settings
from app.services.ai.parking_spaces.config import space_settings
from app.services.ai.video_processor import VideoProcessor


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("--fps", type=float, default=0.4, help="Sample rate for this smoke check")
    args = parser.parse_args()
    if not 0 < args.fps <= 60:
        parser.error("fps must be between 0 and 60")
    if not args.video.is_file():
        parser.error("Video file not found")
    import torch
    torch.set_num_threads(2)
    frames, spaces, states = [], [], []
    processor = VideoProcessor(ai_settings().model_copy(update={"processing_fps": args.fps, "render_preview": False}))
    processor.configure_spaces(lambda: {}, lambda t, rows: spaces.append((round(t, 3), len(rows))),
                               lambda *state: states.append(state))
    processor.run(str(args.video), "upload", 1, Event(),
                  lambda t, detections, estimate, jpeg: frames.append((round(t, 3), len(detections))))
    print("Samples (seconds, vehicle detections):", frames)
    print("Parking samples (seconds, bay detections):", spaces)
    print("Parking states:", states)
    return 0 if frames and spaces and states and states[-1][0] == "finished" else 1


if __name__ == "__main__":
    raise SystemExit(main())
