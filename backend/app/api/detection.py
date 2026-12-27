from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Annotated
from urllib.parse import urlsplit
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from starlette.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.db import models as m
from app.db.session import get_db
from app.api.v1 import require, save
from app.schemas import detection as s
from app.services.ai.config import ai_settings
from app.services.ai.manager import ProcessingManager, get_manager
from app.services.ai.store import stored_snapshot
from app.services.ai.types import ProcessingError

router = APIRouter(prefix="/api/v1/cameras", tags=["vehicle detection"])
DB = Annotated[Session, Depends(get_db)]
Manager = Annotated[ProcessingManager, Depends(get_manager)]


def camera_input(db, camera_id):
    camera = require(db, m.Camera, camera_id)
    return camera.parking_capacity, camera.stream_url


def start_job(manager, camera_id, source, kind, capacity):
    if capacity is None:
        raise HTTPException(422, "Configure camera parking capacity before processing.")
    try:
        return manager.start(camera_id, source, kind, capacity)
    except ProcessingError as exc:
        raise HTTPException(409, str(exc)) from None
    except ValueError:
        raise HTTPException(503, "Invalid AI configuration.") from None


@router.patch("/{camera_id}/capacity")
def set_capacity(camera_id: int, payload: s.CapacityUpdate, db: DB, manager: Manager):
    camera = require(db, m.Camera, camera_id)
    if manager.active(camera_id):
        raise HTTPException(409, "Stop processing before changing capacity.")
    camera.parking_capacity = payload.parking_capacity
    save(db, camera)
    return {"camera_id": camera_id, "parking_capacity": camera.parking_capacity}


@router.post("/{camera_id}/processing/rtsp", response_model=s.ProcessingStatus, status_code=202)
def start_rtsp(camera_id: int, db: DB, manager: Manager,
               x_privacy_consent: Annotated[str | None, Header()] = None):
    if x_privacy_consent != "true":
        raise HTTPException(400, "Confirm authority and consent before processing this camera feed.")
    capacity, source = camera_input(db, camera_id)
    try:
        parsed = urlsplit(source or "")
        valid = parsed.scheme.lower() in ("rtsp", "rtsps") and bool(parsed.hostname)
    except ValueError:
        valid = False
    if not valid:
        raise HTTPException(422, "Camera requires an RTSP stream URL.")
    return start_job(manager, camera_id, source, "rtsp", capacity)


@router.post("/{camera_id}/processing/upload", response_model=s.ProcessingStatus, status_code=202)
async def start_upload(camera_id: int, request: Request, db: DB, manager: Manager,
                       filename: Annotated[str, Query(max_length=200)] = "video.mp4",
                       x_privacy_consent: Annotated[str | None, Header()] = None):
    if x_privacy_consent != "true":
        raise HTTPException(400, "Confirm authority and consent before processing this video.")
    capacity, _ = await run_in_threadpool(camera_input, db, camera_id)
    await run_in_threadpool(db.rollback)
    if capacity is None:
        raise HTTPException(422, "Configure camera parking capacity before processing.")
    if manager.active(camera_id):
        raise HTTPException(409, "Processing is already active for this camera.")
    suffix = Path(filename).suffix.lower()
    if suffix not in (".mp4", ".avi", ".mov", ".mkv"):
        raise HTTPException(422, "Supported filename extensions are mp4, avi, mov and mkv.")
    content_type = request.headers.get("content-type", "").split(";")[0].lower()
    if not (content_type.startswith("video/") or content_type == "application/octet-stream"):
        raise HTTPException(415, "Send the video as a raw video or octet-stream body.")
    try:
        max_bytes = ai_settings().max_upload_mb * 1024 * 1024
    except ValueError:
        raise HTTPException(503, "Invalid AI configuration.") from None
    path = None
    transferred = False
    try:
        with NamedTemporaryFile(suffix=suffix, delete=False) as file:
            path = file.name
            size = 0
            async for chunk in request.stream():
                size += len(chunk)
                if size > max_bytes:
                    raise HTTPException(413, "Video exceeds configured upload limit.")
                await run_in_threadpool(file.write, chunk)
        if not size:
            raise HTTPException(422, "Video body is empty.")
        # Transfer ownership only after the file has been closed.
        result = start_job(manager, camera_id, path, "upload", capacity)
        transferred = True
        return result
    finally:
        if path and not transferred:
            Path(path).unlink(missing_ok=True)


@router.post("/{camera_id}/processing/stop", response_model=s.ProcessingStatus)
def stop_processing(camera_id: int, db: DB, manager: Manager):
    require(db, m.Camera, camera_id)
    status = manager.stop(camera_id)
    if status is None:
        raise HTTPException(404, "No processing run for this camera.")
    return status


@router.get("/{camera_id}/processing", response_model=s.ProcessingStatus)
def processing_status(camera_id: int, db: DB, manager: Manager):
    require(db, m.Camera, camera_id)
    return manager.status(camera_id)


@router.get("/{camera_id}/connection", response_model=s.ConnectionStatus)
def connection_status(camera_id: int, db: DB, manager: Manager):
    camera = require(db, m.Camera, camera_id)
    return {"camera_id": camera_id, "stored_status": camera.status.value,
            "camera_connected": manager.status(camera_id)["camera_connected"]}


@router.get("/{camera_id}/detections/latest", response_model=s.DetectionSnapshot)
def latest_detections(camera_id: int, db: DB, manager: Manager):
    require(db, m.Camera, camera_id)
    snapshot = manager.latest(camera_id)
    if not snapshot or snapshot["video_time_seconds"] is None:
        raise HTTPException(404, "No processed frame available.")
    return {k: snapshot[k] for k in ("run_id", "video_time_seconds", "detections")}


@router.get("/{camera_id}/preview")
def preview(camera_id: int, db: DB, manager: Manager):
    require(db, m.Camera, camera_id)
    snapshot = manager.latest(camera_id)
    if not snapshot or snapshot["jpeg"] is None:
        raise HTTPException(404, "No annotated preview available.")
    return Response(content=snapshot["jpeg"], media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.get("/{camera_id}/occupancy/latest", response_model=s.EstimateSnapshot)
def latest_estimate(camera_id: int, db: DB, manager: Manager):
    require(db, m.Camera, camera_id)
    snapshot = manager.latest(camera_id)
    if snapshot is not None:
        if snapshot["estimate"] is None:
            raise HTTPException(404, "No occupancy estimate available for this run yet.")
        return snapshot["estimate"]
    row = db.scalar(select(m.CameraOccupancyEstimate).where(m.CameraOccupancyEstimate.camera_id == camera_id)
                    .order_by(m.CameraOccupancyEstimate.observed_at.desc(), m.CameraOccupancyEstimate.id.desc()).limit(1))
    if row is None:
        raise HTTPException(404, "No stored occupancy estimate available.")
    return stored_snapshot(row)
