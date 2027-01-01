"""Uploaded photo and video processing. Files stay outside the database."""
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
from app.services.bay_occupancy import BayOccupancyModel, MarkedBayPipeline
from app.services import media, vehicle_finder

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class RecordingConfig:
    root: Path
    max_bytes: int
    sample_seconds: float
    max_jobs: int
    max_samples: int = 600      # longer videos are sampled less often instead of taking hours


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
    """Check that the content really is this format and can be decoded, and read its size and timing."""
    if media.identify(path) != extension:
        raise ValueError("Video container does not match the filename.")
    return inspect_media(path, extension)[0]


def inspect_media(path: Path, extension: str):
    """Metadata for the database, plus the first picture."""
    if media.is_image(extension):
        frame = media.load_image(path)          # for an animated GIF, its first picture
        info = dict(fps=1.0, frame_count=1, width=frame.shape[1], height=frame.shape[0])
    else:
        video = media.probe_video(path)
        frame = video.first
        info = dict(fps=video.fps, frame_count=video.frame_count, width=video.width, height=video.height)
    if min(info["width"], info["height"]) < 32:
        raise ValueError("Picture is too small to analyse.")
    return info, frame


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


def annotate_frame(frame, spaces, vehicles=()):
    import cv2
    import numpy as np
    out = media.shrink(frame).copy()
    h, w = out.shape[:2]
    colors = {"available": (70, 210, 70), "occupied": (40, 40, 235), "uncertain": (0, 220, 255)}
    for vehicle in vehicles or ():
        x1, y1, x2, y2 = (round(v * side) for v, side in zip(vehicle["box"], (w, h, w, h)))
        cv2.rectangle(out, (x1, y1), (x2, y2), (255, 170, 60), max(1, w // 900))
    for space in spaces:
        pts = np.array([(round(x * (w - 1)), round(y * (h - 1))) for x, y in space.polygon], dtype=np.int32)
        color = colors[space.status.value]
        cv2.polylines(out, [pts], True, color, max(2, w // 800))
        # Marked bays carry a short label; model-detected bays have a long generated id.
        text = space.space_id if len(space.space_id) < 16 else space.status.value.upper()
        (x1, y1), (x2, y2) = pts.min(axis=0), pts.max(axis=0)
        (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 1, 2)
        size = min(1.2, max(.32, .8 * (x2 - x1) / max(tw, 1)))
        at = (int((x1 + x2 - tw * size) / 2), int((y1 + y2 + th * size) / 2))
        cv2.putText(out, text, at, cv2.FONT_HERSHEY_SIMPLEX, size, (20, 20, 20), 3, cv2.LINE_AA)
        cv2.putText(out, text, at, cv2.FONT_HERSHEY_SIMPLEX, size, (255, 255, 255), 1, cv2.LINE_AA)
    return out


class ModelPool:
    """Share immutable weights; serialize Ultralytics predictor access across jobs."""
    def __init__(self):
        self.lock = Lock()
        self.models = None
        self.bay_model = None
        self.finder = None

    def marked_bays(self, bays):
        with self.lock:
            if self.bay_model is None:
                self.bay_model = BayOccupancyModel()
        return MarkedBayPipeline(bays, self.bay_model)

    def vehicles(self, frame):
        """Vehicles in the picture, or None when the optional vehicle model is not installed."""
        if not vehicle_finder.available():
            return None
        with self.lock:
            if self.finder is None:
                self.finder = vehicle_finder.VehicleFinder()
            return self.finder.find(frame)

    def pipeline(self):
        """For media without marked bays: the configured bay-detection model, otherwise vehicle counting."""
        if not space_settings().model_path:
            if not vehicle_finder.available():
                raise ParkingModelError("Mark the parking bays on the picture first, then start the analysis.")
            return None
        with self.lock:
            if self.models is None:
                config = space_settings()
                segmenter = ParkingSpaceDetector(config)
                classifier = BayVisualClassifier(config)
                self.models = (config, segmenter, classifier)
            config, segmenter, classifier = self.models
        return ParkingSpacePipeline(config, segmenter=segmenter, classifier=classifier)

    def process(self, pipeline, frame):
        if pipeline is None:
            return []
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
        try:
            factory = session_factory()
            with factory() as db:
                claimed = db.execute(update(Recording).where(Recording.id == recording_id,
                    Recording.status == "queued").values(status="running", started_at=utc_now()))
                db.commit()
                if claimed.rowcount != 1:
                    return
                row = db.get(Recording, recording_id)
                extension, fps, count, bays = row.extension, row.fps, row.frame_count, row.bays
            pipeline = self.models.marked_bays(bays) if bays else self.models.pipeline()
            source = folder / ("source" + extension)
            (folder / "frames").mkdir(parents=True, exist_ok=True)
            photo = media.is_image(extension)
            if photo:
                pictures = [(0, 0.0, media.load_image(source))]
            else:
                interval = max(config.sample_seconds, count / fps / config.max_samples)
                pictures = media.sample_video(source, fps, count, interval)
            samples = 0
            for index, timestamp, frame in pictures:
                spaces = self.models.process(pipeline, frame)
                # Counting vehicles is the slow step, so video with marked bays skips it.
                vehicles = self.models.vehicles(frame) if photo or pipeline is None else None
                media.write_jpeg(annotate_frame(frame, spaces, vehicles), folder / "frames" / (str(index) + ".jpg"))
                samples += 1
                with factory() as db:
                    db.add(RecordingFrame(recording_id=recording_id, frame_number=index, vehicles=vehicles,
                        video_time_seconds=timestamp, spaces=serialize_spaces(spaces)))
                    db.execute(update(Recording).where(Recording.id == recording_id).values(
                        sampled_frames=samples, vehicle_count=None if vehicles is None else len(vehicles),
                        **summarize(spaces)))
                    db.commit()
            if not samples:
                raise ValueError("The file contained no readable pictures.")
            with factory() as db:
                db.execute(update(Recording).where(Recording.id == recording_id).values(
                    status="completed", finished_at=utc_now()))
                db.commit()
        except Exception as exc:
            message = str(exc) if isinstance(exc, ParkingModelError) else "Processing failed. Check the file, storage and model configuration."
            log.exception("Recorded video processing failed for %s", recording_id)
            try:
                with session_factory()() as db:
                    db.execute(update(Recording).where(Recording.id == recording_id).values(
                        status="error", error=message, finished_at=utc_now()))
                    db.commit()
            except Exception:
                log.exception("Could not persist recording failure")
        finally:
            if self.slots:
                self.slots.release()


worker = RecordingWorker()
