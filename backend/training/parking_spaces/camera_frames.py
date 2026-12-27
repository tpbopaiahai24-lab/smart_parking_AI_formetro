"""Extract lossless, full-resolution evaluation frames without changing the video."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path


def fingerprint(path):
    digest = sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def extract(video, output, session_id, camera_id, count=8):
    import cv2
    source, output = Path(video).resolve(), Path(output).resolve()
    if not source.is_file() or not session_id.strip() or not camera_id.strip() or count < 1:
        raise ValueError("A video, session ID, camera ID and positive count are required")
    if output.exists() and any(output.iterdir()):
        raise ValueError("Output directory must be new or empty")
    digest = fingerprint(source)
    cap = cv2.VideoCapture(str(source))
    if not cap.isOpened():
        raise ValueError("Cannot open source video")
    try:
        fps = cap.get(cv2.CAP_PROP_FPS)
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if not math.isfinite(fps) or fps <= 0 or total < 1:
            raise ValueError("Video frame rate or frame count unavailable")
        n = min(count, total)
        # Evenly spaced indices including both ends; these are samples of ONE session.
        indices = {round(i * (total - 1) / (n - 1)) for i in range(n)} if n > 1 else {total // 2}
        (output / "images").mkdir(parents=True, exist_ok=True)
        frames = []
        for index in range(max(indices) + 1):
            ok, frame = cap.read()
            if not ok:
                raise ValueError(f"Video ended before expected frame {index}")
            if index not in indices:
                continue
            relative = f"images/frame_{index:08d}.png"
            target = output / relative
            if not cv2.imwrite(str(target), frame):
                raise OSError("Could not write " + str(target))
            height, width = frame.shape[:2]
            frames.append({"id": index + 1, "file_name": relative, "frame_number": index,
                           "timestamp_seconds": index / fps, "width": width, "height": height,
                           "image_sha256": fingerprint(target)})
    finally:
        cap.release()
    manifest = {"schema_version": 1, "session_id": session_id, "camera_id": camera_id,
                "video_name": source.name, "video_sha256": digest, "fps": fps,
                "video_frame_count": total, "frames": frames}
    (output / "frames.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--video", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--session", required=True, help="Unique recording-session ID")
    p.add_argument("--camera", required=True, help="Stable camera ID")
    p.add_argument("--count", type=int, default=8)
    a = p.parse_args()
    result = extract(a.video, a.output, a.session, a.camera, a.count)
    print("Extracted", len(result["frames"]), "frames to", a.output)


if __name__ == "__main__":
    main()
