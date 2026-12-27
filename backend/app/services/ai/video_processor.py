import math
import time
from pathlib import Path
from threading import Event
from app.services.ai.config import AISettings
from app.services.ai.detector import VehicleDetector, render_jpeg
from app.services.ai.occupancy import OccupancyEstimator
from app.services.ai.types import ProcessingError


class VideoReader:
    def __init__(self, source: str, kind: str):
        import cv2
        self.kind = kind
        if kind == "rtsp":
            # FFmpeg timeouts bound most network waits where supported.
            params = [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 5000, cv2.CAP_PROP_READ_TIMEOUT_MSEC, 5000]
            self.capture = cv2.VideoCapture(source, cv2.CAP_FFMPEG, params)
        else:
            self.capture = cv2.VideoCapture(str(Path(source)))
        if not self.capture.isOpened():
            self.capture.release()
            raise ProcessingError("Could not open video source.")
        self.fps = self.capture.get(cv2.CAP_PROP_FPS)
        if kind == "upload" and (not math.isfinite(self.fps) or self.fps <= 0):
            self.capture.release()
            raise ProcessingError("Video frame rate is unavailable.")

    def read(self):
        return self.capture.read()

    def close(self):
        self.capture.release()


class VideoProcessor:
    def __init__(self, config: AISettings, reader_factory=VideoReader, detector_factory=VehicleDetector,
                 renderer=render_jpeg, clock=time.monotonic):
        self.config = config
        self.reader_factory = reader_factory
        self.detector_factory = detector_factory
        self.renderer = renderer
        self.clock = clock
        self.space_context = None

    def configure_spaces(self, load_known, on_spaces, on_state):
        self.space_context = (load_known, on_spaces, on_state)

    def run(self, source: str, kind: str, capacity: int, stop: Event, on_frame):
        detector = self.detector_factory(self.config)
        if stop.is_set():
            return
        reader = self.reader_factory(source, kind)
        estimator = OccupancyEstimator(self.config, capacity)
        index = 0
        next_time = 0.0
        started = self.clock()
        processed = 0
        spaces = None
        space_running = False
        space_warning = None
        try:
            if self.space_context:
                from app.services.ai.parking_spaces.config import space_settings
                from app.services.ai.parking_spaces.pipeline import create_pipeline
                from app.services.ai.parking_spaces.checkpoints import ParkingModelError
                from app.services.ai.parking_spaces.errors import ParkingPersistenceError
                load_known, on_spaces, on_state = self.space_context
                try:
                    if space_settings().model_path:
                        on_state("starting", None)
                        try:
                            known = load_known()
                        except Exception:
                            on_state("error", "Parking-space database unavailable. Check migration 0003 and connectivity.")
                        else:
                            spaces = create_pipeline(known)
                            space_running = spaces is not None
                            space_warning = getattr(spaces, "warning", None)
                            on_state("degraded" if space_warning else "running", space_warning)
                    else:
                        on_state("unconfigured", None)
                except ParkingModelError as exc:
                    on_state("error", str(exc))
                except Exception:
                    on_state("error", "Parking-space initialization failed.")
            while not stop.is_set():
                ok, frame = reader.read()
                if not ok:
                    if kind == "rtsp" and not stop.is_set():
                        raise ProcessingError("Camera stream disconnected.")
                    if not processed and not stop.is_set():
                        raise ProcessingError("Video contained no readable frames.")
                    break
                timestamp = index / reader.fps if kind == "upload" else self.clock() - started
                frame_index = index
                index += 1
                if frame_index % self.config.frame_skip or timestamp + 1e-9 < next_time:
                    continue
                next_time = timestamp + 1 / self.config.processing_fps
                detections, estimate = estimator.update(detector.track(frame), timestamp)
                jpeg = self.renderer(frame, detections) if self.config.render_preview else None
                processed += 1
                on_frame(timestamp, detections, estimate, jpeg)
                if spaces is not None:
                    try:
                        observations = spaces.process(frame, detections)
                        on_spaces(timestamp, observations)
                    except ParkingPersistenceError:
                        spaces = None
                        space_running = False
                        on_state("error", "Parking-space results could not be saved. Check migration 0003 and connectivity.")
                    except Exception:
                        spaces = None
                        space_running = False
                        on_state("error", "Parking-space inference or persistence failed.")
        finally:
            reader.close()
            if space_running:
                on_state("finished", space_warning)
