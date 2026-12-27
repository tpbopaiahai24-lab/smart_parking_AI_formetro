from typing import Annotated
from math import radians, sin, cos, asin, sqrt
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.v1 import require
from app.db import models as m
from app.db.base import utc_now
from app.db.session import get_db
from app.schemas import recommendations as s
from app.services import parking_recommendations as service
from app.services.parking_allocation import hungarian
from app.db.models import ParkingSlot, ParkingZone, ParkingSession, Vehicle, OccupancyRecord
from sqlalchemy.exc import IntegrityError

router = APIRouter(prefix="/api/v1/recommendations", tags=["parking recommendations"])
DB = Annotated[Session, Depends(get_db)]
TextFilter = Annotated[str | None, Query(min_length=1, max_length=50)]
RANKING = ("Eligible public facilities first, then preferred facility, confirmed compatible "
           "available slots descending, observed occupancy ascending, and newest observation.")

def visible_facility(db, facility_id):
    facility = require(db, m.Facility, facility_id)
    if facility.access_type in ("private", "permit_required"):
        raise HTTPException(404, "Facility is unavailable for public recommendations.")
    return facility


def evaluate_all(db, preferences):
    if preferences.preferred_facility_id:
        visible_facility(db, preferences.preferred_facility_id)
    facilities = db.scalars(select(m.Facility).where(m.Facility.access_type.in_(["public", "unknown"])))
    now = utc_now()
    try:
        age = service.freshness_minutes()
        from datetime import timedelta
        items = [service.evaluate_facility(db, f, preferences, now, timedelta(minutes=age)) for f in facilities]
    except ValueError:
        raise HTTPException(503, "Recommendation configuration or data is unavailable.") from None
    return {"items": service.rank(items, preferences.preferred_facility_id),
            "freshness_minutes": age, "ranking": RANKING}


@router.get("", response_model=s.Recommendations)
def list_recommendations(db: DB, vehicle_type: TextFilter = None,
                         preferred_facility_id: Annotated[int | None, Query(gt=0)] = None,
                         accessibility_required: bool = False, parking_category: TextFilter = None):
    if any(value is not None and not value.strip() for value in (vehicle_type, parking_category)):
        raise HTTPException(422, "Preference text cannot be blank.")
    preferences = s.Preferences(vehicle_type=vehicle_type, preferred_facility_id=preferred_facility_id,
                                accessibility_required=accessibility_required, parking_category=parking_category)
    return evaluate_all(db, preferences)


@router.post("/evaluate", response_model=s.Recommendations)
def evaluate_recommendations(payload: s.Preferences, db: DB):
    return evaluate_all(db, payload)


@router.post("/arrivals", response_model=s.Recommendations)
def arrival_recommendations(payload: s.ArrivalRequest, db: DB):
    """Rank currently eligible facilities using travel time and validated ETA forecasts."""
    evaluated = evaluate_all(db, payload)
    items = evaluated["items"]
    facilities = {f.id: f for f in db.scalars(select(m.Facility).where(
        m.Facility.id.in_([x["facility_id"] for x in items])))}
    for item in items:
        f = facilities[item["facility_id"]]
        if f.latitude is None or f.longitude is None:
            item.update(estimated_arrival_minutes=None, arrival_available_estimate=None,
                        arrival_horizon_minutes=None,
                        arrival_note="Add facility coordinates to estimate trip time.")
            continue
        lat1, lat2 = radians(f.latitude), radians(payload.destination_latitude)
        dlat, dlon = lat2-lat1, radians(payload.destination_longitude-f.longitude)
        a = sin(dlat/2)**2 + cos(lat1)*cos(lat2)*sin(dlon/2)**2
        road_adjusted_km = 6371 * 2 * asin(sqrt(a)) * 1.35
        eta = road_adjusted_km / payload.average_speed_kmh * 60
        horizon = min((30, 60, 120), key=lambda h: abs(h-eta))
        pred = next((p for p in item["forecasts"] if p["horizon_minutes"] == horizon), None)
        item.update(estimated_arrival_minutes=round(eta, 1),
                    arrival_available_estimate=pred["available_estimate"] if pred else None,
                    arrival_horizon_minutes=horizon if pred else None,
                    arrival_note=("Arrival estimate uses the nearest validated forecast horizon; route time is straight-line distance adjusted by 1.35 and assumed average speed."
                                  if pred else "No sufficiently validated occupancy forecast is available near the estimated arrival time."))
    return {**evaluated, "items": service.rank(items, payload.preferred_facility_id)}


@router.post("/allocate", response_model=s.BatchAllocation, status_code=201)
def allocate_batch(payload: s.BatchAllocationRequest, db: DB):
    """Match one fresh, manually confirmed free bay to each arriving vehicle atomically."""
    require_facility = visible_facility(db, payload.facility_id)
    now = utc_now()
    vehicles = db.scalars(select(Vehicle).where(Vehicle.id.in_(payload.vehicle_ids))).all()
    by_id = {v.id: v for v in vehicles}
    if len(by_id) != len(payload.vehicle_ids):
        raise HTTPException(404, "One or more vehicles were not found.")
    freshness = timedelta(minutes=service.freshness_minutes())
    current = service.current_slots(db, payload.facility_id, now)
    latest_by_slot = {record.slot_id: (record, slot_type) for record, slot_type in current}
    candidates = []
    for slot in db.scalars(select(ParkingSlot).join(ParkingZone).where(
            ParkingZone.facility_id == payload.facility_id).order_by(ParkingSlot.id).with_for_update()):
        row = latest_by_slot.get(slot.id)
        if row and row[0].source == m.RecordSource.manual and not row[0].occupied \
                and now - freshness <= row[0].recorded_at <= now:
            active = db.scalar(select(func.count()).select_from(ParkingSession).where(
                ParkingSession.slot_id == slot.id, ParkingSession.session_status == m.SessionStatus.active))
            if not active:
                candidates.append((slot, row[1]))
    if len(candidates) < len(payload.vehicle_ids):
        raise HTTPException(409, "Not enough fresh, confirmed, unassigned bays for this batch.")
    cost = [[(0 if v.vehicle_type.casefold() == slot_type.casefold() else 1_000_000) + j / 10000
             for j, (_, slot_type) in enumerate(candidates)] for v in (by_id[i] for i in payload.vehicle_ids)]
    chosen = hungarian(cost)
    if any(cost[i][j] >= 1_000_000 for i, j in enumerate(chosen)):
        raise HTTPException(409, "Available bays do not match every arriving vehicle type.")
    assignments = []
    try:
        for i, vehicle_id in enumerate(payload.vehicle_ids):
            slot, _ = candidates[chosen[i]]
            db.add(ParkingSession(vehicle_id=vehicle_id, slot_id=slot.id, entry_time=now))
            slot.status = m.SlotStatus.occupied
            db.add(OccupancyRecord(slot_id=slot.id, occupied=True, source=m.RecordSource.manual,
                                   recorded_at=now))
            assignments.append({"vehicle_id": vehicle_id, "slot_id": slot.id,
                                "slot_code": slot.slot_code, "floor": slot.zone.floor})
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A vehicle or bay was assigned concurrently; refresh availability and retry.") from None
    return {"facility_id": require_facility.id, "assignments": assignments}


@router.get("/{facility_id}", response_model=s.Recommendation)
def facility_recommendation(facility_id: int, db: DB):
    facility = visible_facility(db, facility_id)
    try:
        return service.evaluate_facility(db, facility, s.Preferences(), utc_now())
    except ValueError:
        raise HTTPException(503, "Recommendation configuration or data is unavailable.") from None
