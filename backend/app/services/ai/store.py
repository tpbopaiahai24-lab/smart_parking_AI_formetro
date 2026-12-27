from app.db import models as m
from app.db.session import session_factory
from app.db.base import utc_now


class EstimateStore:
    """Short independent transactions, never a request-scoped session."""
    def set_camera_status(self, camera_id: int, status: m.CameraStatus):
        with session_factory()() as db:
            camera = db.get(m.Camera, camera_id)
            if camera is None:
                raise RuntimeError("Camera no longer exists")
            camera.status = status
            db.commit()

    def save(self, snapshot: dict):
        with session_factory()() as db:
            db.add(m.CameraOccupancyEstimate(
                camera_id=snapshot["camera_id"], run_id=snapshot["run_id"],
                source_kind=snapshot["source_kind"], capacity=snapshot["capacity"],
                parked_count=snapshot["parked_count"], raw_parked_count=snapshot["raw_parked_count"],
                video_time_seconds=snapshot["video_time_seconds"], observed_at=snapshot["observed_at"],
            ))
            db.commit()


def estimate_snapshot(camera_id, run_id, kind, timestamp, estimate):
    return {"camera_id": camera_id, "run_id": run_id, "source_kind": kind,
            "capacity": estimate.capacity, "parked_count": estimate.parked_count,
            "raw_parked_count": estimate.raw_parked_count,
            "available_estimate": estimate.available_estimate,
            "video_time_seconds": timestamp, "observed_at": utc_now()}


def stored_snapshot(row):
    return {"camera_id": row.camera_id, "run_id": row.run_id, "source_kind": row.source_kind,
            "capacity": row.capacity, "parked_count": row.parked_count,
            "raw_parked_count": row.raw_parked_count,
            "available_estimate": max(0, row.capacity - row.parked_count),
            "video_time_seconds": row.video_time_seconds, "observed_at": row.observed_at}
