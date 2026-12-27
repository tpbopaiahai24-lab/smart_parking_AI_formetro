from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4
from pydantic import AwareDatetime
import logging
import shutil

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from app.api.v1 import require
from app.db import models as m
from app.db.recordings import Recording, RecordingFrame
from app.db.session import get_db
from app.db.base import utc_now
from app.services.recorded_video import recording_config, inspect_video, worker
from app.services.parking_diagnostics import enabled as diagnostics_enabled, jobs as diagnostic_jobs
import json
from app.schemas.recordings import RecordingRead, FrameRead, RecordingPage, FramePage, CaptureTimeUpdate

router = APIRouter(prefix="/api/v1/recordings", tags=["recorded video"])
DB = Annotated[Session, Depends(get_db)]
log = logging.getLogger(__name__)
MEDIA = {".mp4": "video/mp4", ".avi": "video/x-msvideo", ".mov": "video/quicktime"}


def get_recording(db, recording_id):
    row = db.get(Recording, str(recording_id))
    if row is None:
        raise HTTPException(404, "Recording not found.")
    return row


@router.post("", response_model=RecordingRead, status_code=201)
async def upload(request: Request, db: DB, facility_id: Annotated[int, Query(gt=0)],
                 filename: Annotated[str, Query(min_length=1, max_length=200)],
                 camera_id: Annotated[int | None, Query(gt=0)] = None,
                 capture_started_at: Annotated[AwareDatetime | None, Query()] = None,
                 x_privacy_consent: Annotated[str | None, Header()] = None):
    if x_privacy_consent != "true":
        raise HTTPException(400, "Confirm authority and consent before uploading CCTV video.")
    if capture_started_at and capture_started_at > utc_now():
        raise HTTPException(422, "Capture time cannot be in the future.")
    await run_in_threadpool(require, db, m.Facility, facility_id)
    if camera_id is not None:
        camera = await run_in_threadpool(require, db, m.Camera, camera_id)
        if camera.facility_id != facility_id:
            raise HTTPException(422, "Camera does not belong to the selected facility.")
    name = filename.replace("\\", "/").split("/")[-1]
    ext = Path(name).suffix.lower()
    if ext not in MEDIA or not name:
        raise HTTPException(422, "Choose an MP4, AVI or MOV file.")
    content_type = request.headers.get("content-type", "").split(";")[0].lower()
    if not (content_type.startswith("video/") or content_type == "application/octet-stream"):
        raise HTTPException(415, "Send a video or octet-stream body.")
    config = recording_config()
    rid = str(uuid4())
    folder = config.root / rid
    folder.mkdir(parents=True, exist_ok=False)
    committed = False
    try:
        path = folder / ("source" + ext)
        size = 0
        with path.open("xb") as out:
            async for chunk in request.stream():
                size += len(chunk)
                if size > config.max_bytes:
                    raise HTTPException(413, "Video exceeds the configured upload limit.")
                await run_in_threadpool(out.write, chunk)
        if not size:
            raise HTTPException(422, "Video is empty.")
        try:
            metadata = await run_in_threadpool(inspect_video, path, ext)
        except (ValueError, OSError):
            raise HTTPException(422, "Video could not be decoded or its format is invalid.") from None
        row = Recording(id=rid, facility_id=facility_id, camera_id=camera_id,
                        filename=name, extension=ext, size_bytes=size,
                        capture_started_at=capture_started_at, **metadata)
        db.add(row)
        await run_in_threadpool(db.commit)
        committed = True
        return row
    finally:
        if not committed:
            shutil.rmtree(folder, ignore_errors=True)


@router.get("", response_model=RecordingPage)
def list_recordings(db: DB, limit: Annotated[int, Query(ge=1, le=100)] = 50,
                    offset: Annotated[int, Query(ge=0)] = 0,
                    facility_id: Annotated[int | None, Query(gt=0)] = None):
    filters = [Recording.facility_id == facility_id] if facility_id else []
    total = db.scalar(select(func.count()).select_from(Recording).where(*filters))
    rows = db.scalars(select(Recording).where(*filters).order_by(Recording.created_at.desc(),
                      Recording.id).offset(offset).limit(limit)).all()
    return dict(items=rows, total=total, limit=limit, offset=offset)


@router.get("/{recording_id}", response_model=RecordingRead)
def detail(recording_id: UUID, db: DB):
    return get_recording(db, recording_id)


@router.patch("/{recording_id}/capture-time", response_model=RecordingRead)
def update_capture_time(recording_id: UUID, payload: CaptureTimeUpdate, db: DB):
    if payload.capture_started_at > utc_now():
        raise HTTPException(422, "Capture time cannot be in the future.")
    row = get_recording(db, recording_id)
    if payload.camera_id is not None:
        camera = require(db, m.Camera, payload.camera_id)
        if camera.facility_id != row.facility_id:
            raise HTTPException(422, "Camera does not belong to the selected facility.")
        row.camera_id = camera.id
    row.capture_started_at = payload.capture_started_at
    db.commit()
    return row


@router.post("/{recording_id}/start", response_model=RecordingRead, status_code=202)
def start(recording_id: UUID, db: DB, x_privacy_consent: Annotated[str | None, Header()] = None):
    if x_privacy_consent != "true":
        raise HTTPException(400, "Confirm authority and consent before processing this recording.")
    row = get_recording(db, recording_id)
    changed = db.execute(update(Recording).where(Recording.id == row.id,
        Recording.status == "uploaded").values(status="queued"))
    if changed.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Only uploaded recordings can be started.")
    db.commit()
    try:
        accepted = worker.start(row.id, recording_config())
    except Exception:
        db.execute(update(Recording).where(Recording.id == row.id, Recording.status == "queued").values(status="uploaded"))
        db.commit()
        raise HTTPException(503, "Could not start processing.") from None
    if not accepted:
        db.execute(update(Recording).where(Recording.id == row.id, Recording.status == "queued").values(status="uploaded"))
        db.commit()
        raise HTTPException(429, "Processing capacity reached. Try again later.")
    db.refresh(row)
    return row


@router.get("/{recording_id}/frames", response_model=FramePage)
def frames(recording_id: UUID, db: DB, limit: Annotated[int, Query(ge=1, le=100)] = 50,
           offset: Annotated[int, Query(ge=0)] = 0):
    row = get_recording(db, recording_id)
    condition = RecordingFrame.recording_id == row.id
    total = db.scalar(select(func.count()).select_from(RecordingFrame).where(condition))
    items = db.scalars(select(RecordingFrame).where(condition).order_by(
        RecordingFrame.frame_number).offset(offset).limit(limit)).all()
    return dict(items=items, total=total, limit=limit, offset=offset)


@router.get("/{recording_id}/source")
def source(recording_id: UUID, db: DB):
    row = get_recording(db, recording_id)
    path = recording_config().root / row.id / ("source" + row.extension)
    if not path.is_file():
        raise HTTPException(404, "Video file is unavailable.")
    return FileResponse(path, media_type=MEDIA[row.extension])


@router.get("/{recording_id}/frames/{frame_number}/image")
def image(recording_id: UUID, frame_number: int, db: DB):
    row = get_recording(db, recording_id)
    if frame_number < 0 or db.get(RecordingFrame, (row.id, frame_number)) is None:
        raise HTTPException(404, "Frame not found.")
    path = recording_config().root / row.id / "frames" / (str(frame_number) + ".jpg")
    if not path.is_file():
        raise HTTPException(404, "Frame image is unavailable.")
    return FileResponse(path, media_type="image/jpeg")


@router.delete("/{recording_id}", status_code=204)
def remove(recording_id: UUID, db: DB):
    row = get_recording(db, recording_id)
    rid = row.id
    if diagnostic_jobs.is_active(rid):
        raise HTTPException(409, "Cannot delete a recording during diagnostics.")
    result = db.execute(delete(Recording).where(Recording.id == rid,
        Recording.status.in_(["uploaded", "completed", "error"])))
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Cannot delete an active recording.")
    db.commit()
    try:
        shutil.rmtree(recording_config().root / rid)
    except FileNotFoundError:
        pass
    except OSError:
        log.warning("Recording storage cleanup required for %s", rid)


@router.get("/diagnostics/settings")
def diagnostic_settings():
    return {"enabled": diagnostics_enabled()}


def diagnostic_folder(db, recording_id):
    if not diagnostics_enabled():
        raise HTTPException(404, "Diagnostics are disabled.")
    row = get_recording(db, recording_id)
    return row, recording_config().root / row.id


@router.post("/{recording_id}/diagnostics", status_code=202)
def start_diagnostics(recording_id: UUID, db: DB,
                      interval: Annotated[float, Query(ge=0.1, le=60)] = 1):
    row, folder = diagnostic_folder(db, recording_id)
    if row.status in ("queued", "running"):
        raise HTTPException(409, "Wait for video processing to finish.")
    if not diagnostic_jobs.start(row.id, folder, interval):
        raise HTTPException(429, "A diagnostic run is already active.")
    return {"status": "running"}


def diagnostic_state(folder):
    latest = folder / "diagnostics" / "latest.json"
    if not latest.is_file():
        return {"status": "idle", "error": None}
    return json.loads(latest.read_text(encoding="utf-8"))


@router.get("/{recording_id}/diagnostics")
def get_diagnostics(recording_id: UUID, db: DB):
    row, folder = diagnostic_folder(db, recording_id)
    state = diagnostic_state(folder)
    if state["status"] == "running" and not diagnostic_jobs.is_active(row.id):
        return {"status": "error", "error": "Diagnostic job was interrupted. Run it again."}
    if state["status"] != "completed":
        return {"status": state["status"], "error": state.get("error")}
    report = json.loads((folder / "diagnostics" / str(UUID(state["run_id"])) / "report.json").read_text(encoding="utf-8"))
    return {"status": "completed", "error": None, "sampled_frames": report["sampled_frames"],
            "totals": report["totals"], "probe_confidence_bins": report["probe_confidence_bins"],
            "model": report["model"], "classifier": report["classifier"],
            "frames": [{"frame_number": f["frame_number"], "seconds": f["seconds"],
                        "variants": {name: {"boxes": v["stats"]["box_count"],
                                           "accepted": v["stats"]["accepted"],
                                           "rejections": v["stats"]["rejection_reasons"]}
                                     for name, v in f["variants"].items()}} for f in report["frames"]]}


@router.get("/{recording_id}/diagnostics/images/{frame_number}")
def diagnostic_image(recording_id: UUID, frame_number: int, db: DB):
    _, folder = diagnostic_folder(db, recording_id)
    state = diagnostic_state(folder)
    if frame_number < 0 or state["status"] != "completed":
        raise HTTPException(404, "Diagnostic image unavailable.")
    path = folder / "diagnostics" / str(UUID(state["run_id"])) / f"frame_{frame_number}.jpg"
    if not path.is_file():
        raise HTTPException(404, "Diagnostic image unavailable.")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.get("/{recording_id}/diagnostics/report")
def diagnostic_report(recording_id: UUID, db: DB):
    _, folder = diagnostic_folder(db, recording_id)
    state = diagnostic_state(folder)
    if state["status"] != "completed":
        raise HTTPException(404, "Diagnostic report unavailable.")
    path = folder / "diagnostics" / str(UUID(state["run_id"])) / "report.json"
    if not path.is_file():
        raise HTTPException(404, "Diagnostic report unavailable.")
    return FileResponse(path, media_type="application/json", filename="parking-diagnostics.json")
