from typing import Annotated
from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.db import models as m
from app.db.base import utc_now
from app.db.session import get_db
from app.services.occupancy_snapshots import save_operator_snapshot
from app.schemas import domain as s

router = APIRouter(prefix="/api/v1")
DB = Annotated[Session, Depends(get_db)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]


def require(db: Session, model, key: int):
    item = db.get(model, key)
    if item is None:
        raise HTTPException(404, f"{model.__name__} not found")
    return item


def save(db: Session, item):
    try:
        db.add(item)
        db.commit()
        db.refresh(item)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Duplicate or conflicting record") from None
    return item


def register_resource(path, model, create_schema, read_schema, references=()):
    def list_items(db: DB, limit: Limit = 50, offset: Offset = 0):
        total = db.scalar(select(func.count()).select_from(model))
        items = db.scalars(select(model).order_by(model.id).offset(offset).limit(limit)).all()
        return {"items": items, "total": total, "limit": limit, "offset": offset}

    def retrieve(item_id: int, db: DB):
        return require(db, model, item_id)

    def create(payload, db: DB):
        values = payload.model_dump(exclude_none=True)
        for field, target in references:
            if field in values:
                require(db, target, values[field])
        return save(db, model(**values))

    create.__annotations__["payload"] = create_schema
    router.add_api_route(path, list_items, methods=["GET"], response_model=s.Page[read_schema], tags=[path.strip("/")], name=f"list_{model.__name__}")
    router.add_api_route(path + "/{item_id}", retrieve, methods=["GET"], response_model=read_schema, tags=[path.strip("/")], name=f"get_{model.__name__}")
    router.add_api_route(path, create, methods=["POST"], response_model=read_schema, status_code=201, tags=[path.strip("/")], name=f"create_{model.__name__}")


register_resource("/facilities", m.Facility, s.FacilityCreate, s.FacilityRead)
register_resource("/zones", m.ParkingZone, s.ZoneCreate, s.ZoneRead, (("facility_id", m.Facility),))
register_resource("/slots", m.ParkingSlot, s.SlotCreate, s.SlotRead, (("zone_id", m.ParkingZone),))
register_resource("/cameras", m.Camera, s.CameraCreate, s.CameraRead, (("facility_id", m.Facility),))
register_resource("/vehicles", m.Vehicle, s.VehicleCreate, s.VehicleRead)


@router.patch("/facilities/{item_id}/suitability", response_model=s.FacilityRead, tags=["facilities"])
def update_suitability(item_id: int, payload: s.FacilitySuitabilityUpdate, db: DB):
    item = require(db, m.Facility, item_id)
    for key, value in payload.model_dump().items():
        setattr(item, key, value)
    return save(db, item)


@router.delete("/facilities/{item_id}", status_code=204, tags=["facilities"])
def delete_facility(item_id: int, db: DB):
    item = require(db, m.Facility, item_id)
    try:
        db.delete(item)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Facility has related records") from None


@router.patch("/slots/{item_id}/status", response_model=s.SlotRead, tags=["slots"])
def update_slot_status(item_id: int, payload: s.SlotStatusUpdate, db: DB):
    item = require(db, m.ParkingSlot, item_id)
    if item.status != payload.status:
        item.status = payload.status
        db.flush()
        save_operator_snapshot(db, item.zone.facility_id)      # so that map changes appear in analytics
    return save(db, item)


@router.patch("/cameras/{item_id}/status", response_model=s.CameraRead, tags=["cameras"])
def update_camera_status(item_id: int, payload: s.CameraStatusUpdate, db: DB):
    item = require(db, m.Camera, item_id)
    item.status = payload.status
    return save(db, item)


@router.get("/parking-sessions", response_model=s.Page[s.SessionRead], tags=["parking sessions"])
def list_sessions(db: DB, limit: Limit = 50, offset: Offset = 0):
    total = db.scalar(select(func.count()).select_from(m.ParkingSession))
    items = db.scalars(select(m.ParkingSession).order_by(m.ParkingSession.id).offset(offset).limit(limit)).all()
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@router.post("/parking-sessions", response_model=s.SessionRead, status_code=201, tags=["parking sessions"])
def create_session(payload: s.SessionCreate, db: DB):
    require(db, m.Vehicle, payload.vehicle_id)
    if payload.slot_id is not None:
        require(db, m.ParkingSlot, payload.slot_id)
    values = payload.model_dump(exclude_none=True)
    return save(db, m.ParkingSession(**values))


@router.post("/parking-sessions/{item_id}/close", response_model=s.SessionRead, tags=["parking sessions"])
def close_session(item_id: int, db: DB, payload: s.SessionClose = Body(default=s.SessionClose())):
    item = db.scalar(select(m.ParkingSession).where(m.ParkingSession.id == item_id).with_for_update())
    if item is None:
        raise HTTPException(404, "ParkingSession not found")
    if item.session_status != m.SessionStatus.active:
        raise HTTPException(409, "Session is already closed")
    exit_time = payload.exit_time or utc_now()
    if exit_time < item.entry_time:
        raise HTTPException(422, "Exit time must be at or after entry time")
    item.exit_time = exit_time
    item.session_status = m.SessionStatus.closed
    return save(db, item)


@router.get("/occupancy/records", response_model=s.Page[s.OccupancyRead], tags=["occupancy"])
def occupancy_records(db: DB, limit: Limit = 50, offset: Offset = 0,
                      slot_id: Annotated[int | None, Query(gt=0)] = None,
                      camera_id: Annotated[int | None, Query(gt=0)] = None,
                      source: m.RecordSource | None = None):
    filters = []
    if slot_id is not None:
        filters.append(m.OccupancyRecord.slot_id == slot_id)
    if camera_id is not None:
        filters.append(m.OccupancyRecord.camera_id == camera_id)
    if source is not None:
        filters.append(m.OccupancyRecord.source == source)
    total = db.scalar(select(func.count()).select_from(m.OccupancyRecord).where(*filters))
    items = db.scalars(select(m.OccupancyRecord).where(*filters)
                       .order_by(m.OccupancyRecord.recorded_at.desc(), m.OccupancyRecord.id.desc())
                       .offset(offset).limit(limit)).all()
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@router.post("/occupancy/records", response_model=s.OccupancyRead, status_code=201, tags=["occupancy"])
def record_manual_occupancy(payload: s.ManualOccupancyCreate, db: DB):
    require(db, m.ParkingSlot, payload.slot_id)
    if payload.recorded_at > utc_now():
        raise HTTPException(422, "Observation time cannot be in the future.")
    return save(db, m.OccupancyRecord(**payload.model_dump(), source=m.RecordSource.manual))


@router.get("/occupancy/summary", response_model=s.OccupancySummary, tags=["occupancy"])
def occupancy_summary(db: DB, facility_id: Annotated[int | None, Query(gt=0)] = None):
    query = select(m.ParkingSlot.status, func.count()).select_from(m.ParkingSlot)
    if facility_id is not None:
        require(db, m.Facility, facility_id)
        query = query.join(m.ParkingZone).where(m.ParkingZone.facility_id == facility_id)
    counts = dict(db.execute(query.group_by(m.ParkingSlot.status)).all())
    return {"total_slots": sum(counts.values()), "available": counts.get(m.SlotStatus.available, 0),
            "occupied": counts.get(m.SlotStatus.occupied, 0), "unknown": counts.get(m.SlotStatus.unknown, 0)}


@router.get("/occupancy/by-facility", tags=["occupancy"])
def occupancy_by_facility(db: DB):
    """Bay totals for all facilities in one query, for the dashboard."""
    rows = db.execute(select(m.ParkingZone.facility_id, m.ParkingSlot.status, func.count()).select_from(m.ParkingSlot)
                      .join(m.ParkingZone).group_by(m.ParkingZone.facility_id, m.ParkingSlot.status)).all()
    counts = {}
    for facility_id, status, number in rows:
        counts.setdefault(facility_id, {})[status] = number
    return [{"facility_id": f.id, "name": f.name, "address": f.address,
             **{s.value: counts.get(f.id, {}).get(s, 0) for s in m.SlotStatus}}
            for f in db.scalars(select(m.Facility).order_by(m.Facility.id))]
