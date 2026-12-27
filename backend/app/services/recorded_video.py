"""Recorded-video processing. Files stay outside PostgreSQL."""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from threading import Lock, Thread, BoundedSemaphore
from uuid import uuid4
import logging
import os
import math

from sqlalchemy import select, update, delete
from app.db.base import utc_now
from app.db.recordings import Recording, RecordingFrame
from app.db.session import session_factory
from app.services.ai.config import BACKEND
from app.services.ai.parking_spaces.config import space_settings
from app.services.ai.parking_spaces.pipeline import ParkingSpacePipeline
from app.services.ai.parking_spaces.detection import ParkingSpaceDetector
from app.services.ai.parking_spaces.classification import BayVisualClassifier
from app.services.ai.parking_spaces.checkpoints import ParkingModelError

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class RecordingConfig:
    root: Path
    max_bytes: int
    sample_seconds: float
    max_jobs: int


@lru_cache
def recording_config() -> RecordingConfig:
    root = Path(os.getenv("RECORDING_STORAGE_DIR", "recording_storage"))
    if not root.is_absolute():
        root = BACKEND / root
    size = int(os.getenv("RECORDING_MAX_UPLOAD_MB", "256"))
    interval = float(os.getenv("RECORDING_SAMPLE_SECONDS", "1"))
    jobs = int(os.getenv("RECORDING_MAX_JOBS", "2"))
    if not 1 <= size <= 2048 or not math.isfinite(interval) or interval <= 0 or not 1 <= jobs <= 8:
        raise ValueError("Invalid recording configuration")
    return RecordingConfig(root.resolve(), size * 1024 * 1024, interval, jobs)


def inspect_video(path: Path, extension: str) -> dict:
    import cv2
    with path.open("rb") as f:
        header = f.read(32)
    valid = ((extension == ".avi" and header[:4] == b"RIFF" and header[8:12] == b"AVI ")
             or (extension in (".mp4", ".mov") and len(header) >= 12
                 and header[4:8] in (b"ftyp", b"moov", b"mdat", b"wide", b"free")))
    if not valid:
        raise ValueError("Video container does not match the filename.")
    cap = cv2.VideoCapture(str(path))
    try:
        ok, frame = cap.read()
        fps = cap.get(cv2.CAP_PROP_FPS)
        count = cap.get(cv2.CAP_PROP_FRAME_COUNT)
        if not ok or frame is None or not math.isfinite(fps) or fps <= 0 or not math.isfinite(count) or count < 1:
            raise ValueError("Video cannot be decoded or has invalid timing.")
        height, width = frame.shape[:2]
        return dict(fps=fps, frame_count=int(count), width=width, height=height)
    finally:
        cap.release()


def summarize(spaces):
    # Counts describe detected bays only. Unknowns stay in the denominator.
    unique = {s.space_id: s.status.value for s in spaces}
    total = len(unique)
    available = sum(s == "available" for s in unique.values())
    occupied = sum(s == "occupied" for s in unique.values())
    return dict(total_spaces=total, available=available, occupied=occupied,
                uncertain=total - available - occupied,
                occupancy_percentage=100 * occupied / total if total else None)


def serialize_spaces(spaces):
    return [dict(space_id=s.space_id, polygon=[list(p) for p in s.polygon],
                 status=s.status.value, detection_confidence=s.detection_confidence,
                 occupancy_confidence=s.occupancy_confidence) for s in spaces]


def annotate_frame(frame, spaces):
    import cv2
    import numpy as np
    out = frame.copy()
    h, w = out.shape[:2]
    colors = {"available": (70, 210, 70), "occupied": (40, 40, 235), "uncertain": (0, 220, 255)}
    for space in spaces:
        pts = np.array([(round(x * (w - 1)), round(y * (h - 1))) for x, y in space.polygon], dtype=np.int32)
        color = colors[space.status.value]
        cv2.polylines(out, [pts], True, color, max(2, w // 800))
        x, y = pts.min(axis=0)
        cv2.putText(out, space.status.value.upper(), (int(x), max(20, int(y))),
                    cv2.FONT_HERSHEY_SIMPLEX, max(.6, w / 1600), color, 2)
    return out


class ModelPool:
    """Share immutable weights; serialize Ultralytics predictor access across jobs."""
    def __init__(self):
        self.lock = Lock()
        self.models = None

    def pipeline(self):
        with self.lock:
            if self.models is None:
                config = space_settings()
                segmenter = ParkingSpaceDetector(config)
                classifier = BayVisualClassifier(config)
                self.models = (config, segmenter, classifier)
            config, segmenter, classifier = self.models
        return ParkingSpacePipeline(config, segmenter=segmenter, classifier=classifier)

    def process(self, pipeline, frame):
        with self.lock:
            return pipeline.process(frame, [])


class RecordingWorker:
    def __init__(self):
        self.models = ModelPool()
        self.lock = Lock()
        self.slots = None

    def start(self, recording_id: str, config: RecordingConfig):
        with self.lock:
            if self.slots is None:
                self.slots = BoundedSemaphore(config.max_jobs)
            if not self.slots.acquire(blocking=False):
                return False
            try:
                Thread(target=self.run, args=(recording_id, config), daemon=True).start()
            except Exception:
                self.slots.release()
                raise
        return True

    def run(self, recording_id: str, config: RecordingConfig):
        folder = config.root / recording_id
        cap = None
        try:
            import cv2
            factory = session_factory()
            with factory() as db:
                claimed = db.execute(update(Recording).where(Recording.id == recording_id,
                    Recording.status == "queued").values(status="running", started_at=utc_now()))
                db.commit()
                if claimed.rowcount != 1:
                    return
                row = db.get(Recording, recording_id)
                extension, fps = row.extension, row.fps
            pipeline = self.models.pipeline()
            cap = cv2.VideoCapture(str(folder / ("source" + extension)))
            if not cap.isOpened():
                raise ValueError("Video could not be opened.")
            (folder / "frames").mkdir(parents=True, exist_ok=True)
            index = 0
            next_time = 0.0
            samples = 0
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                timestamp = index / fps
                if timestamp + 1e-9 >= next_time:
                    next_time = timestamp + config.sample_seconds
                    spaces = self.models.process(pipeline, frame)
                    image = annotate_frame(frame, spaces)
                    ok, encoded = cv2.imencode(".jpg", image)
                    if not ok:
                        raise ValueError("Annotated frame could not be encoded.")
                    target = folder / "frames" / (str(index) + ".jpg")
                    target.write_bytes(encoded.tobytes())
                    with factory() as db:
                        db.add(RecordingFrame(recording_id=recording_id, frame_number=index,
                            video_time_seconds=timestamp, spaces=serialize_spaces(spaces)))
                        db.execute(update(Recording).where(Recording.id == recording_id).values(
                            sampled_frames=samples + 1, **summarize(spaces)))
                        db.commit()
                    samples += 1
                index += 1
            if not samples:
                raise ValueError("Video contained no readable frames.")
            with factory() as db:
                db.execute(update(Recording).where(Recording.id == recording_id).values(
                    status="completed", finished_at=utc_now()))
                db.commit()
        except Exception as exc:
            message = str(exc) if isinstance(exc, ParkingModelError) else "Video processing failed. Check video, storage and model configuration."
            log.exception("Recorded video processing failed for %s", recording_id)
            try:
                with session_factory()() as db:
                    db.execute(update(Recording).where(Recording.id == recording_id).values(
                        status="error", error=message, finished_at=utc_now()))
                    db.commit()
            except Exception:
                log.exception("Could not persist recording failure")
        finally:
            if cap is not None:
                cap.release()
            if self.slots:
                self.slots.release()


worker = RecordingWorker()
