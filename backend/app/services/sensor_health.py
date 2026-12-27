"""Heuristic fault indicators for slot records and camera-detected bay histories."""
from collections import defaultdict
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import models as m
from app.db.base import utc_now


def facility_sensor_health(db: Session, facility_id: int, *, silent_after_hours: int = 2):
    now = utc_now()
    start = now - timedelta(days=7)
    slots = db.execute(select(m.ParkingSlot, m.ParkingZone).join(
        m.ParkingZone, m.ParkingSlot.zone_id == m.ParkingZone.id).where(
        m.ParkingZone.facility_id == facility_id).order_by(m.ParkingZone.floor, m.ParkingSlot.slot_code)).all()
    rows = db.execute(select(m.OccupancyRecord.slot_id, m.OccupancyRecord.occupied,
        m.OccupancyRecord.confidence, m.OccupancyRecord.recorded_at).join(
        m.ParkingSlot, m.OccupancyRecord.slot_id == m.ParkingSlot.id).join(
        m.ParkingZone, m.ParkingSlot.zone_id == m.ParkingZone.id).where(
        m.ParkingZone.facility_id == facility_id, m.OccupancyRecord.recorded_at >= start,
        m.OccupancyRecord.recorded_at <= now).order_by(m.OccupancyRecord.recorded_at).limit(100001)).all()
    if len(rows) > 100000:
        raise ValueError("Too many sensor records. Narrow the time window before checking health.")
    history = defaultdict(list)
    entities = []
    for slot_id, occupied, confidence, at in rows:
        key = f"slot:{slot_id}"
        history[key].append((at, bool(occupied), confidence))
    for slot, zone in slots:
        entities.append({"sensor_id": f"slot:{slot.id}", "slot_id": slot.id,
            "slot_code": slot.slot_code, "floor": zone.floor, "source_type": "slot_record",
            "status": slot.status.value})

    bay_rows = db.execute(select(m.ParkingSpaceHistory.space_id, m.ParkingSpaceHistory.status,
        m.ParkingSpaceHistory.detection_confidence, m.ParkingSpaceHistory.occupancy_confidence,
        m.ParkingSpaceHistory.observed_at, m.Camera.name).join(
        m.ParkingSpaceResult, m.ParkingSpaceHistory.result_id == m.ParkingSpaceResult.id).join(
        m.Camera, m.ParkingSpaceResult.camera_id == m.Camera.id).where(
        m.Camera.facility_id == facility_id, m.ParkingSpaceHistory.observed_at >= start,
        m.ParkingSpaceHistory.observed_at <= now).order_by(m.ParkingSpaceHistory.observed_at).limit(100001)).all()
    if len(bay_rows) > 100000:
        raise ValueError("Too many camera bay readings. Narrow the time window before checking health.")
    bay_names = {}
    for space_id, status, detect_confidence, occupy_confidence, at, camera_name in bay_rows:
        key = f"space:{space_id}"
        occupied = True if status == "occupied" else False if status == "available" else None
        confidence = min(detect_confidence, occupy_confidence) if occupy_confidence is not None else detect_confidence
        history[key].append((at, occupied, confidence))
        bay_names[key] = camera_name
    current_spaces = db.execute(select(m.DetectedParkingSpace.id, m.DetectedParkingSpace.status,
        m.DetectedParkingSpace.detection_confidence, m.DetectedParkingSpace.occupancy_confidence,
        m.DetectedParkingSpace.last_observed_at, m.Camera.name).join(
        m.Camera, m.DetectedParkingSpace.camera_id == m.Camera.id).where(
        m.Camera.facility_id == facility_id)).all()
    for space_id, status, detect_confidence, occupy_confidence, at, camera_name in current_spaces:
        key = f"space:{space_id}"
        occupied = True if status == "occupied" else False if status == "available" else None
        confidence = min(detect_confidence, occupy_confidence) if occupy_confidence is not None else detect_confidence
        if not history[key] or history[key][-1][0] < at:
            history[key].append((at, occupied, confidence))
        bay_names[key] = camera_name
    entities.extend({"sensor_id": key, "slot_id": None, "slot_code": key.split(":", 1)[1][:8],
        "floor": "Camera", "source_type": "camera_detected_bay", "camera_name": bay_names[key],
        "status": history[key][-1][1]} for key in sorted(bay_names))
    silent_limit = timedelta(hours=silent_after_hours)
    result = []
    for entity in entities:
        observations = history.get(entity["sensor_id"], [])
        latest = observations[-1] if observations else None
        states = [row[1] for row in observations if row[1] is not None]
        transitions = sum(a != b for a, b in zip(states, states[1:]))
        span = (max(row[0] for row in observations if row[1] is not None) -
                min(row[0] for row in observations if row[1] is not None)) if len(states) > 1 else timedelta()
        flags = []
        if latest is None or now - latest[0] > silent_limit:
            flags.append("silent")
        if len(states) >= 8 and span >= timedelta(hours=3) and len(set(states)) == 1:
            flags.append("stuck_suspected")
        if len(states) >= 10 and span >= timedelta(hours=1) and transitions >= 6 and transitions / (len(states) - 1) >= .5:
            flags.append("flickering_suspected")
        confidences = [row[2] for row in observations[-10:] if row[2] is not None]
        if confidences and sum(confidences) / len(confidences) < .45:
            flags.append("low_confidence")
        result.append({**entity, "sample_count_7d": len(observations),
            "transitions_7d": transitions, "last_seen_at": latest[0] if latest else None,
            "average_confidence": sum(confidences) / len(confidences) if confidences else None,
            "flags": flags, "severity": "critical" if "silent" in flags else "warning" if flags else "ok"})
    counts = {key: sum(key in item["flags"] for item in result) for key in
              ("silent", "stuck_suspected", "flickering_suspected", "low_confidence")}
    return {"facility_id": facility_id, "window_days": 7, "silent_after_hours": silent_after_hours,
        "generated_at": now, "counts": counts, "sensors": result,
        "methodology": "Heuristic flags use occupancy records and camera bay histories; suspected stuck/flicker requires repeated confirmed samples. Not a hardware fault diagnosis."}
