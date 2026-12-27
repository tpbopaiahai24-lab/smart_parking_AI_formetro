from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.api.v1 import require
from app.db import models as m
from app.db.session import get_db
from app.schemas import parking_spaces as s
from app.services.ai.manager import ProcessingManager, get_manager
from app.services.ai.parking_spaces.config import space_settings, readiness
from app.services.ai.parking_spaces.geometry import bounding_box, validate_polygon

router = APIRouter(prefix="/api/v1", tags=["parking spaces"])
DB = Annotated[Session, Depends(get_db)]
Manager = Annotated[ProcessingManager, Depends(get_manager)]


def read_space(row, space_id):
    polygon = validate_polygon(row.polygon)
    return {"space_id": space_id, "polygon": polygon, "box": bounding_box(polygon),
            "detection_confidence": row.detection_confidence, "status": row.status,
            "occupancy_confidence": row.occupancy_confidence, "observed_at": row.observed_at}


def latest_result(db, camera_id):
    require(db, m.Camera, camera_id)
    return db.scalar(select(m.ParkingSpaceResult).where(m.ParkingSpaceResult.camera_id == camera_id)
                     .order_by(m.ParkingSpaceResult.observed_at.desc(),
                               m.ParkingSpaceResult.video_time_seconds.desc(), m.ParkingSpaceResult.id.desc()).limit(1))


def result_spaces(db, result_id):
    rows = db.scalars(select(m.ParkingSpaceHistory).where(m.ParkingSpaceHistory.result_id == result_id)
                      .order_by(m.ParkingSpaceHistory.space_id))
    return [read_space(row, row.space_id) for row in rows]


@router.get("/parking-spaces/model-status", response_model=s.ModelReadiness)
def model_status(manager: Manager):
    # Verification means an inference call completed, not measured accuracy.
    return {**readiness(space_settings()), "inference_verified": manager.parking_inference_verified()}


@router.get("/cameras/{camera_id}/parking-spaces/status", response_model=s.SpaceProcessingStatus)
def inference_status(camera_id: int, db: DB, manager: Manager):
    require(db, m.Camera, camera_id)
    return manager.parking_status(camera_id)


@router.get("/cameras/{camera_id}/parking-spaces/latest", response_model=s.SpaceResultRead)
def latest_spaces(camera_id: int, db: DB):
    result = latest_result(db, camera_id)
    if result is None:
        raise HTTPException(404, "No parking-space detection result has been saved.")
    return {"result_id": result.id, "camera_id": camera_id, "run_id": result.run_id,
            "video_time_seconds": result.video_time_seconds, "observed_at": result.observed_at,
            "spaces": result_spaces(db, result.id)}


@router.get("/cameras/{camera_id}/parking-spaces", response_model=list[s.SpaceRead])
def list_spaces(camera_id: int, db: DB):
    result = latest_result(db, camera_id)
    return result_spaces(db, result.id) if result else []


@router.get("/cameras/{camera_id}/parking-spaces/{space_id}/occupancy", response_model=s.SpaceRead)
def space_occupancy(camera_id: int, space_id: str, db: DB):
    row = require(db, m.DetectedParkingSpace, space_id)
    if row.camera_id != camera_id:
        raise HTTPException(404, "Parking space not found for this camera.")
    return {"space_id": row.id, "polygon": validate_polygon(row.polygon),
            "box": bounding_box(validate_polygon(row.polygon)), "status": row.status,
            "detection_confidence": row.detection_confidence, "occupancy_confidence": row.occupancy_confidence,
            "observed_at": row.last_observed_at}


@router.get("/cameras/{camera_id}/parking-spaces/{space_id}/history", response_model=s.SpaceHistoryPage)
def space_history(camera_id: int, space_id: str, db: DB,
                  limit: Annotated[int, Query(ge=1, le=100)] = 50,
                  offset: Annotated[int, Query(ge=0)] = 0):
    row = require(db, m.DetectedParkingSpace, space_id)
    if row.camera_id != camera_id:
        raise HTTPException(404, "Parking space not found for this camera.")
    where = m.ParkingSpaceHistory.space_id == space_id
    total = db.scalar(select(func.count()).select_from(m.ParkingSpaceHistory).where(where))
    rows = db.scalars(select(m.ParkingSpaceHistory).where(where).order_by(
        m.ParkingSpaceHistory.observed_at.desc(), m.ParkingSpaceHistory.id.desc()).offset(offset).limit(limit))
    return {"items": [read_space(item, space_id) for item in rows], "total": total, "limit": limit, "offset": offset}
