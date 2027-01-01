"""Facility-level counts saved over time."""
from sqlalchemy import delete, func, select
from app.db import models as m
from app.db.base import utc_now
from app.db.layouts import OccupancySnapshot


def save_operator_snapshot(db, facility_id, at=None):
    """Record the current map totals, at most one per minute. The caller commits."""
    counts = dict(db.execute(select(m.ParkingSlot.status, func.count()).join(m.ParkingZone).where(
        m.ParkingZone.facility_id == facility_id).group_by(m.ParkingSlot.status)).all())
    at = (at or utc_now()).replace(second=0, microsecond=0)
    db.execute(delete(OccupancySnapshot).where(OccupancySnapshot.facility_id == facility_id, OccupancySnapshot.observed_at == at))
    db.add(OccupancySnapshot(facility_id=facility_id, observed_at=at, available=counts.get(m.SlotStatus.available, 0),
        occupied=counts.get(m.SlotStatus.occupied, 0), uncertain=counts.get(m.SlotStatus.unknown, 0), source="operator"))
