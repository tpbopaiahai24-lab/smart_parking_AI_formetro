"""Conservative, explainable facility recommendations from current observations."""
from datetime import timedelta
from math import isfinite
import os
from sqlalchemy import func, select
from app.db import models as m
from app.db.recordings import Recording, RecordingFrame
from app.services import parking_analytics as analytics
from app.services.ai.parking_spaces.config import space_settings

PROCESSING_STATES = ("queued", "running", "completed", "error")


def freshness_minutes():
    value = int(os.getenv("RECOMMENDATION_MAX_AGE_MINUTES", "15"))
    if not 1 <= value <= 1440:
        raise ValueError("Recommendation freshness must be between 1 and 1440 minutes.")
    return value


def latest_processing(db, facility_id):
    return db.scalar(select(Recording).where(Recording.facility_id == facility_id,
        Recording.status.in_(PROCESSING_STATES)).order_by(
        func.coalesce(Recording.started_at, Recording.created_at).desc(), Recording.id.desc()).limit(1))


def current_slots(db, facility_id, now):
    ranked = select(m.OccupancyRecord.id.label("id"), func.row_number().over(
        partition_by=m.OccupancyRecord.slot_id,
        order_by=(m.OccupancyRecord.recorded_at.desc(), m.OccupancyRecord.id.desc())).label("rank")) \
        .join(m.ParkingSlot, m.ParkingSlot.id == m.OccupancyRecord.slot_id) \
        .join(m.ParkingZone, m.ParkingZone.id == m.ParkingSlot.zone_id).where(
            m.ParkingZone.facility_id == facility_id, m.OccupancyRecord.recorded_at <= now,
            m.OccupancyRecord.source.in_([m.RecordSource.manual, m.RecordSource.cctv])).subquery()
    return db.execute(select(m.OccupancyRecord, m.ParkingSlot.vehicle_type)
        .join(ranked, ranked.c.id == m.OccupancyRecord.id).join(m.ParkingSlot,
            m.ParkingSlot.id == m.OccupancyRecord.slot_id).where(ranked.c.rank == 1)).all()


def normalize(value):
    return value.strip().casefold() if value else None


def video_estimate(db, recording, now, max_age):
    if not recording or recording.status != "completed" or not recording.capture_started_at:
        return None
    frame = db.scalar(select(RecordingFrame).where(RecordingFrame.recording_id == recording.id)
                      .order_by(RecordingFrame.frame_number.desc()).limit(1))
    if not frame or not isfinite(frame.video_time_seconds) or frame.video_time_seconds < 0:
        return None
    at = recording.capture_started_at + timedelta(seconds=frame.video_time_seconds)
    if not now - max_age <= at <= now or not isinstance(frame.spaces, list):
        return None
    config = space_settings()
    counts = {"available": 0, "occupied": 0, "uncertain": 0}
    seen = set()
    for space in frame.spaces:
        if not isinstance(space, dict) or not isinstance(space.get("space_id"), str):
            continue
        if space["space_id"] in seen:
            continue
        seen.add(space["space_id"])
        status = space.get("status")
        if status not in counts:
            continue
        d, c = space.get("detection_confidence"), space.get("occupancy_confidence")
        if status != "uncertain" and not (analytics.finite_score(d) and analytics.finite_score(c)
            and d >= config.detection_threshold and c >= config.occupancy_threshold):
            status = "uncertain"
        counts[status] += 1
    return (at, counts) if sum(counts.values()) else None


def supported_forecasts(db, facility_id, now, capacity):
    try:
        items = analytics.slot_observations(db, facility_id, now - timedelta(days=90), now,
                                            sources=[m.RecordSource.manual])
        if not items:
            return [], "No comparable manual slot history is available for this recommendation."
        forecast = analytics.forecast(items, capacity, now)
        if forecast["status"] != "ready":
            return [], "Historical data is insufficient or stale for a forecast."
        evaluation = analytics.evaluate(items, capacity)
        validated = {h["horizon_minutes"] for h in evaluation["horizons"]
                     if h["status"] == "evaluated" and h["moving_average"]["mae"] <= h["persistence"]["mae"]}
        values = [p for p in forecast["predictions"] if p["horizon_minutes"] in validated]
        return values, None if values else "Forecast evaluation is insufficient or does not match the persistence baseline."
    except ValueError:
        return [], "Historical data could not be evaluated for forecasting."


def evaluate_facility(db, facility, preferences, now, max_age=None, include_forecasts=True):
    max_age = max_age or timedelta(minutes=freshness_minutes())
    capacity = analytics.facility_capacity(db, facility.id)
    session = latest_processing(db, facility.id)
    rows = current_slots(db, facility.id, now)
    reasons = []
    latest = max((r.recorded_at for r, _ in rows), default=None)
    fresh = [(r, t) for r, t in rows if now - max_age <= r.recorded_at <= now]
    manual = [(r, t) for r, t in fresh if r.source == m.RecordSource.manual]
    estimated = [(r, t) for r, t in fresh if r.source == m.RecordSource.cctv and
                 analytics.finite_score(r.confidence) and r.confidence >= space_settings().occupancy_threshold]
    confirmed_available = confirmed_occupied = estimated_available = estimated_occupied = None
    uncertain = None
    unknown_spaces = capacity
    status = "unknown"
    percentage = None
    compatible = 0
    blocked_session = bool(session and session.status in ("error", "queued", "running"))
    unreliable_session = False
    if blocked_session:
        reasons.append("Latest processing session failed." if session.status == "error"
                       else "Latest processing session has not completed.")
    else:
        video = video_estimate(db, session, now, max_age)
        if session and session.status == "completed" and (
            video is None or video[1]["available"] + video[1]["occupied"] == 0
        ):
            unreliable_session = True
            reasons.append("Latest completed recording has no fresh, usable parking detections.")
        if manual:
            status = "confirmed"
            confirmed_available = sum(not r.occupied for r, _ in manual)
            confirmed_occupied = sum(bool(r.occupied) for r, _ in manual)
            compatible = sum(not r.occupied and (not preferences.vehicle_type or
                normalize(t) == normalize(preferences.vehicle_type)) for r, t in manual)
            latest = max(r.recorded_at for r, _ in manual)
            uncertain = 0
            unknown_spaces = max(0, capacity - len(manual)) if capacity is not None else None
            percentage = 100 * confirmed_occupied / len(manual)
            reasons.append("Recent manual observations provide confirmed counts for observed slots.")
        elif estimated or video:
            status = "estimated"
            if estimated:
                estimated_available = sum(not r.occupied for r, _ in estimated)
                estimated_occupied = sum(bool(r.occupied) for r, _ in estimated)
                latest = max(r.recorded_at for r, _ in estimated)
                uncertain = 0
                unknown_spaces = max(0, capacity - len(estimated)) if capacity is not None else None
            else:
                latest, counts = video
                estimated_available, estimated_occupied = counts["available"], counts["occupied"]
                uncertain = counts["uncertain"]
                unknown_spaces = max(0, capacity - sum(counts.values())) if capacity is not None else None
            total = (estimated_available or 0) + (estimated_occupied or 0)
            percentage = 100 * estimated_occupied / total if total else None
            reasons.append("AI-derived observations are estimates and have not been validated for this facility.")
        else:
            reasons.append("No fresh, reliable occupancy observations are available.")
            if latest and latest < now - max_age:
                reasons.append("Latest slot observation is older than the freshness limit.")
    if capacity is None:
        reasons.append("Registered facility capacity is unknown.")
    elif status == "estimated" and (estimated_available or 0) + (estimated_occupied or 0) > capacity:
        reasons.append("Estimated detections exceed registered capacity.")
    if facility.access_type != "public":
        reasons.append("Facility access is " + facility.access_type.replace("_", " ") +
                       "; public eligibility is not established.")
    suitable = facility.access_type == "public"
    if preferences.accessibility_required and facility.accessible is not True:
        suitable = False
        reasons.append("Accessibility requirements are not confirmed for this facility.")
    if preferences.parking_category and normalize(facility.parking_category) != normalize(preferences.parking_category):
        suitable = False
        reasons.append("Requested parking category is not confirmed to match.")
    if status == "confirmed" and compatible == 0:
        reasons.append("No recently confirmed available slots match the requested vehicle type."
                       if preferences.vehicle_type else "No recently confirmed available slots.")
    recommended = bool(status == "confirmed" and capacity and compatible > 0 and suitable
                       and not blocked_session and not unreliable_session)
    if recommended:
        reasons.insert(0, "Recent confirmed available slots match the requested requirements.")
        if not preferences.vehicle_type:
            reasons.append("Vehicle type was not specified; check slot suitability before arrival.")
    elif status == "estimated":
        reasons.append("Estimated availability is not sufficient for a confirmed recommendation.")
    predictions = []
    forecast_note = "Forecast not evaluated for this facility."
    if include_forecasts and status in ("confirmed", "estimated") and capacity and not blocked_session and not unreliable_session:
        predictions, forecast_note = supported_forecasts(db, facility.id, now, capacity)
    return dict(facility_id=facility.id, name=facility.name, address=facility.address,
        description=facility.description, access_type=facility.access_type, accessible=facility.accessible,
        parking_category=facility.parking_category, capacity=capacity, availability=status,
        recommended=recommended, confirmed_available=confirmed_available,
        compatible_available=compatible if status == "confirmed" else None,
        confirmed_occupied=confirmed_occupied, estimated_available=estimated_available,
        estimated_occupied=estimated_occupied, uncertain=uncertain, unknown_spaces=unknown_spaces, occupancy_percentage=percentage,
        last_updated=latest, reasons=reasons, forecasts=predictions, forecast_note=forecast_note)


def rank(items, preferred=None):
    # Lexicographic ordering. No opaque score or forecast-derived availability.
    return sorted(items, key=lambda x: (
        not x["recommended"],
        (x.get("arrival_available_estimate") is None) if x.get("estimated_arrival_minutes") is not None else False,
        -(x.get("arrival_available_estimate") or 0) if x.get("estimated_arrival_minutes") is not None else 0,
        (x["facility_id"] != preferred) if x["recommended"] else True,
        -(x["compatible_available"] or 0) if x["recommended"] else 0,
        x["occupancy_percentage"] if x["recommended"] and x["occupancy_percentage"] is not None else float("inf"),
        -x["last_updated"].timestamp() if x["recommended"] and x["last_updated"] else 0,
        x["name"].casefold(), x["facility_id"]))
