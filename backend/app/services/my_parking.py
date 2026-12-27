from datetime import datetime
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.db.base import utc_now
from app.db.models import Facility, ParkingZone, ParkingSlot
from app.db.my_parking import PersonalParkingSession as Record
from app.schemas.my_parking import PersonalSessionCreate


class ParkingError(Exception):
    def __init__(self, status: int, detail: str):
        self.status = status
        self.detail = detail


def create_session(db: Session, owner: str, data: PersonalSessionCreate) -> Record:
    if not db.get(Facility, data.facility_id):
        raise ParkingError(404, "Facility not found")
    zone = db.get(ParkingZone, data.zone_id) if data.zone_id else None
    if data.zone_id and (not zone or zone.facility_id != data.facility_id):
        raise ParkingError(422, "Zone does not belong to the selected facility")
    slot = db.get(ParkingSlot, data.slot_id) if data.slot_id else None
    if data.slot_id:
        slot_zone = db.get(ParkingZone, slot.zone_id) if slot else None
        if not slot_zone or slot_zone.facility_id != data.facility_id or (zone and zone.id != slot_zone.id):
            raise ParkingError(422, "Slot does not belong to the selected location")
        zone = slot_zone
    if data.started_at > utc_now():
        raise ParkingError(422, "Start time cannot be in the future")
    nickname = data.nickname.strip() if data.nickname else None
    record = Record(owner_ref=owner, facility_id=data.facility_id, zone_id=zone.id if zone else None,
                    slot_id=data.slot_id, nickname=nickname, vehicle_key=(nickname or "").casefold(),
                    notes=data.notes or None, started_at=data.started_at, status="active")
    db.add(record)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ParkingError(409, "An active session already exists for this vehicle or the location changed") from None
    db.refresh(record)
    return record


def get_session(db: Session, owner: str, session_id: int, *, lock: bool = False) -> Record:
    query = select(Record).where(Record.id == session_id, Record.owner_ref == owner)
    if lock:
        query = query.with_for_update()
    record = db.scalar(query)
    if record is None:
        raise ParkingError(404, "Parking session not found")
    return record


def list_sessions(db: Session, owner: str, *, limit: int, offset: int, status: str | None = None,
                  nickname: str | None = None, start: datetime | None = None, end: datetime | None = None,
                  facility_id: int | None = None):
    conditions = [Record.owner_ref == owner]
    if status:
        conditions.append(Record.status == status)
    if nickname:
        conditions.append(func.lower(Record.nickname).contains(nickname.strip().lower(), autoescape=True))
    if start:
        conditions.append(Record.started_at >= start)
    if end:
        conditions.append(Record.started_at < end)
    if facility_id:
        conditions.append(Record.facility_id == facility_id)
    if start and end and start >= end:
        raise ParkingError(422, "End of date range must follow its start")
    total = db.scalar(select(func.count()).select_from(Record).where(*conditions))
    items = db.scalars(select(Record).where(*conditions).order_by(Record.started_at.desc(), Record.id.desc())
                       .limit(limit).offset(offset)).all()
    return {"items": items, "total": total, "limit": limit, "offset": offset}


def complete_session(db: Session, owner: str, session_id: int, ended_at: datetime | None) -> Record:
    record = get_session(db, owner, session_id, lock=True)
    if record.status != "active":
        raise ParkingError(409, "Parking session is already completed")
    ended_at = ended_at or utc_now()
    if ended_at < record.started_at or ended_at > utc_now():
        raise ParkingError(422, "End time must be between the start time and now")
    record.ended_at = ended_at
    record.status = "completed"
    db.commit()
    db.refresh(record)
    return record


def delete_session(db: Session, owner: str, session_id: int):
    record = get_session(db, owner, session_id, lock=True)
    db.delete(record)
    db.commit()
