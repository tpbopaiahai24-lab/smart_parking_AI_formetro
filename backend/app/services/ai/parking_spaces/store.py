from uuid import uuid4
from sqlalchemy import select
from app.db import models as m
from app.db.base import utc_now
from app.db.session import session_factory
from app.services.ai.parking_spaces.geometry import validate_polygon
import logging

logger = logging.getLogger(__name__)


class SpaceStore:
    def known(self, camera_id):
        with session_factory()() as db:
            rows = db.scalars(select(m.DetectedParkingSpace).where(m.DetectedParkingSpace.camera_id == camera_id))
            return {row.id: validate_polygon(row.polygon) for row in rows}

    def save(self, camera_id, run_id, video_time, observations):
        observed = observations[0].observed_at if observations else utc_now()
        result_id = str(uuid4())
        with session_factory()() as db:
            db.add(m.ParkingSpaceResult(id=result_id, camera_id=camera_id, run_id=run_id,
                                       video_time_seconds=video_time, observed_at=observed))
            db.flush()
            for item in observations:
                polygon = [list(p) for p in validate_polygon(item.polygon)]
                space = db.get(m.DetectedParkingSpace, item.space_id)
                if space is not None and space.camera_id != camera_id:
                    raise ValueError("Space belongs to another camera")
                if space is None:
                    space = m.DetectedParkingSpace(id=item.space_id, camera_id=camera_id)
                    db.add(space)
                space.polygon = polygon
                space.status = item.status.value
                space.detection_confidence = item.detection_confidence
                space.occupancy_confidence = item.occupancy_confidence
                space.last_observed_at = item.observed_at
                db.flush()
                db.add(m.ParkingSpaceHistory(result_id=result_id, space_id=item.space_id, polygon=polygon,
                       status=item.status.value, detection_confidence=item.detection_confidence,
                       occupancy_confidence=item.occupancy_confidence, observed_at=item.observed_at))
            db.commit()
        logger.debug("Saved parking result camera=%s run=%s video_time=%s spaces=%d result=%s",
                     camera_id, run_id, video_time, len(observations), result_id)
        return result_id
