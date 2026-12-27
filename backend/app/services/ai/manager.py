from dataclasses import asdict, dataclass, field
from pathlib import Path
from threading import Event, RLock, Thread
from uuid import uuid4
from app.db.models import CameraStatus
from app.services.ai.config import ai_settings
from app.services.ai.store import EstimateStore, estimate_snapshot
from app.services.ai.types import ProcessingError
from app.services.ai.video_processor import VideoProcessor

ACTIVE = {"starting", "running", "stopping"}


@dataclass
class Job:
    camera_id: int
    source_kind: str
    run_id: str = field(default_factory=lambda: str(uuid4()))
    status: str = "starting"
    connected: bool | None = None
    error: str | None = None
    video_time_seconds: float | None = None
    detections: list = field(default_factory=list)
    estimate: dict | None = None
    jpeg: bytes | None = None
    stop: Event = field(default_factory=Event)
    thread: Thread | None = None
    space_state: str = "idle"
    space_error: str | None = None
    space_video_time: float | None = None
    space_verified: bool = False


class ProcessingManager:
    """Process-local jobs. Run one API worker per manager."""
    def __init__(self, processor_factory=VideoProcessor, store=None, config_factory=ai_settings):
        self.processor_factory = processor_factory
        self.store = store if store is not None else EstimateStore()
        self.config_factory = config_factory
        self.lock = RLock()
        self.jobs: dict[int, Job] = {}

    def active(self, camera_id):
        with self.lock:
            job = self.jobs.get(camera_id)
            return bool(job and job.status in ACTIVE)

    def start(self, camera_id, source, kind, capacity):
        config = self.config_factory()
        with self.lock:
            if self.active(camera_id):
                raise ProcessingError("Processing is already active for this camera.")
            if sum(job.status in ACTIVE for job in self.jobs.values()) >= config.max_jobs:
                raise ProcessingError("Maximum concurrent processing jobs reached.")
            job = Job(camera_id, kind, connected=False if kind == "rtsp" else None)
            thread = Thread(target=self._run, args=(job, source, capacity, config), daemon=True)
            job.thread = thread
            previous = self.jobs.get(camera_id)
            self.jobs[camera_id] = job
            try:
                thread.start()
            except Exception:
                if previous is None:
                    self.jobs.pop(camera_id, None)
                else:
                    self.jobs[camera_id] = previous
                raise
            return self._status(job)

    @staticmethod
    def _status(job):
        return {"camera_id": job.camera_id, "run_id": job.run_id, "source_kind": job.source_kind,
                "status": job.status, "camera_connected": job.connected, "error": job.error,
                "video_time_seconds": job.video_time_seconds}

    def status(self, camera_id):
        with self.lock:
            job = self.jobs.get(camera_id)
            return self._status(job) if job else {"camera_id": camera_id, "run_id": None,
                "source_kind": None, "status": "idle", "camera_connected": None,
                "error": None, "video_time_seconds": None}

    def latest(self, camera_id):
        with self.lock:
            job = self.jobs.get(camera_id)
            if not job:
                return None
            return {"run_id": job.run_id, "video_time_seconds": job.video_time_seconds,
                    "detections": [asdict(d) for d in job.detections],
                    "estimate": dict(job.estimate) if job.estimate else None, "jpeg": job.jpeg}

    def parking_inference_verified(self):
        with self.lock:
            return any(job.space_verified for job in self.jobs.values())

    def parking_status(self, camera_id):
        with self.lock:
            job = self.jobs.get(camera_id)
            return {"camera_id": camera_id, "run_id": job.run_id if job else None,
                    "status": job.space_state if job else "idle",
                    "error": job.space_error if job else None,
                    "video_time_seconds": job.space_video_time if job else None}

    def stop(self, camera_id):
        with self.lock:
            job = self.jobs.get(camera_id)
            if job is None:
                return None
            if job.status in ACTIVE:
                job.status = "stopping"
                job.stop.set()
            return self._status(job)

    def shutdown(self):
        with self.lock:
            jobs = list(self.jobs.values())
            for job in jobs:
                if job.status in ACTIVE:
                    job.stop.set()
        for job in jobs:
            thread = job.thread
            if thread:
                thread.join(timeout=15)

    def _run(self, job, source, capacity, config):
        last_saved = None
        pending = None
        connected = False
        pending_spaces = None
        last_space_saved = None

        def space_state(status, error):
            with self.lock:
                job.space_state, job.space_error = status, error

        def on_spaces(timestamp, observations):
            nonlocal pending_spaces, last_space_saved
            from app.services.ai.parking_spaces.config import space_settings
            from app.services.ai.parking_spaces.errors import ParkingPersistenceError
            pending_spaces = (timestamp, observations)
            with self.lock:
                job.space_video_time = timestamp
                job.space_verified = True
            if last_space_saved is None or timestamp - last_space_saved >= space_settings().persist_seconds:
                try:
                    space_store.save(job.camera_id, job.run_id, timestamp, observations)
                except Exception:
                    raise ParkingPersistenceError() from None
                last_space_saved = timestamp

        from app.services.ai.parking_spaces.store import SpaceStore
        space_store = SpaceStore()

        def on_frame(timestamp, detections, estimate, jpeg):
            nonlocal last_saved, pending, connected
            if job.source_kind == "rtsp" and not connected:
                self.store.set_camera_status(job.camera_id, CameraStatus.online)
                connected = True
            snapshot = estimate_snapshot(job.camera_id, job.run_id, job.source_kind, timestamp, estimate) if estimate else None
            with self.lock:
                if not job.stop.is_set():
                    job.status = "running"
                job.connected = connected if job.source_kind == "rtsp" else None
                job.video_time_seconds = timestamp
                job.detections = detections
                job.jpeg = jpeg
                job.estimate = snapshot
            if snapshot:
                pending = snapshot
                if last_saved is None or timestamp - last_saved >= config.persist_seconds:
                    self.store.save(snapshot)
                    last_saved = timestamp

        error = None
        try:
            if job.source_kind == "rtsp":
                self.store.set_camera_status(job.camera_id, CameraStatus.offline)
            processor = self.processor_factory(config)
            if hasattr(processor, "configure_spaces"):
                processor.configure_spaces(lambda: space_store.known(job.camera_id), on_spaces, space_state)
            processor.run(source, job.source_kind, capacity, job.stop, on_frame)
            if pending_spaces and pending_spaces[0] != last_space_saved and job.space_state != "error":
                try:
                    space_store.save(job.camera_id, job.run_id, *pending_spaces)
                except Exception:
                    space_state("error", "Parking-space persistence failed.")
            if pending and pending["video_time_seconds"] != last_saved:
                self.store.save(pending)
        except ProcessingError as exc:
            error = str(exc)
        except Exception:
            error = "Video processing or database persistence failed. Check configuration and source."
        finally:
            if job.source_kind == "rtsp":
                try:
                    self.store.set_camera_status(job.camera_id, CameraStatus.error if error else CameraStatus.offline)
                except Exception:
                    error = error or "Could not update camera connection status."
            if job.source_kind == "upload":
                try:
                    Path(source).unlink(missing_ok=True)
                except OSError:
                    error = error or "Could not remove temporary video."
            with self.lock:
                job.connected = False if job.source_kind == "rtsp" else None
                job.error = error
                job.status = "error" if error else "stopped" if job.stop.is_set() else "completed"
                if job.source_kind == "rtsp":
                    job.jpeg = None
                job.thread = None


manager = ProcessingManager()


def get_manager():
    return manager
