"""Historical observations and transparent, time-ordered forecasting."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from math import isfinite, sqrt
from statistics import mean, median
from sqlalchemy import func, select
from app.db import models as m
from app.db.layouts import OccupancySnapshot
from app.db.recordings import Recording, RecordingFrame
from app.services.occupancy_forecast import LABELS, Forecaster

UTC = timezone.utc
HORIZONS = (30, 60, 120)
MIN_SAMPLES = 8
MIN_DAYS = 3
MIN_SPACING = timedelta(minutes=15)
MAX_AGE = timedelta(hours=2)
MIN_EVALUATION_PAIRS = 5


@dataclass(frozen=True)
class Observation:
    at: datetime
    available: int
    occupied: int
    uncertain: int
    source: str
    series_key: str | None = None

    @property
    def confirmed(self):
        return self.available + self.occupied

    @property
    def percentage(self):
        return 100 * self.occupied / self.confirmed if self.confirmed else None


def finite_score(value):
    return isinstance(value, (int, float)) and isfinite(value) and 0 <= value <= 1


def facility_capacity(db, facility_id, floor=None):
    count = db.scalar(select(func.count()).select_from(m.ParkingSlot)
        .join(m.ParkingZone, m.ParkingSlot.zone_id == m.ParkingZone.id)
        .where(m.ParkingZone.facility_id == facility_id,
               *([m.ParkingZone.floor == floor] if floor else [])))
    return count or None


def slot_observations(db, facility_id, start, end, sources=None, floor=None):
    # One latest observation per slot per UTC minute. No forward filling.
    query = select(m.OccupancyRecord).join(m.ParkingSlot, m.OccupancyRecord.slot_id == m.ParkingSlot.id) \
        .join(m.ParkingZone, m.ParkingSlot.zone_id == m.ParkingZone.id).where(
            m.ParkingZone.facility_id == facility_id, m.OccupancyRecord.recorded_at >= start,
            m.OccupancyRecord.recorded_at < end,
            m.OccupancyRecord.source.in_(sources or [m.RecordSource.manual, m.RecordSource.cctv]),
            *([m.ParkingZone.floor == floor] if floor else [])) \
        .order_by(m.OccupancyRecord.recorded_at, m.OccupancyRecord.id).limit(100001)
    rows = db.scalars(query).all()
    if len(rows) > 100000:
        raise ValueError("Too many observations. Narrow the date range.")
    groups = defaultdict(dict)
    for row in rows:
        if row.confidence is not None and not finite_score(row.confidence):
            continue
        if row.source == m.RecordSource.cctv and row.confidence is None:
            continue
        at = row.recorded_at.astimezone(UTC)
        groups[at.replace(second=0, microsecond=0)][row.slot_id] = (at, row.occupied)
    result = []
    for slots in groups.values():
        values = list(slots.values())
        occupied = sum(bool(v[1]) for v in values)
        result.append(Observation(max(v[0] for v in values), len(values) - occupied, occupied, 0, "slot_records"))
    return sorted(result, key=lambda o: o.at)


def video_observations(db, facility_id, start, end):
    # A recording contributes at most one snapshot, from its final sampled frame.
    latest = select(RecordingFrame.recording_id, func.max(RecordingFrame.frame_number).label("frame_number")) \
        .group_by(RecordingFrame.recording_id).subquery()
    query = select(Recording, RecordingFrame).join(latest, Recording.id == latest.c.recording_id) \
        .join(RecordingFrame, (RecordingFrame.recording_id == latest.c.recording_id) &
              (RecordingFrame.frame_number == latest.c.frame_number)).where(
            Recording.facility_id == facility_id, Recording.status == "completed",
            Recording.capture_started_at.is_not(None), Recording.capture_started_at < end)
    rows = db.execute(query.limit(100001)).all()
    if len(rows) > 100000:
        raise ValueError("Too many recordings. Narrow the date range.")
    result = []
    for recording, frame in rows:
        seconds = frame.video_time_seconds
        if not isfinite(seconds) or seconds < 0 or seconds > recording.frame_count / max(recording.fps, .001):
            continue
        at = recording.capture_started_at + timedelta(seconds=seconds)
        if not start <= at < end:
            continue
        spaces = frame.spaces
        if not isinstance(spaces, list):
            continue
        counts = {"available": 0, "occupied": 0, "uncertain": 0}
        seen = set()
        for space in spaces:
            if not isinstance(space, dict):
                continue
            sid = space.get("space_id")
            if not isinstance(sid, str) or sid in seen:
                continue
            seen.add(sid)
            status = space.get("status")
            if status not in counts:
                continue
            if status != "uncertain" and not (finite_score(space.get("detection_confidence")) and
                                              finite_score(space.get("occupancy_confidence"))):
                status = "uncertain"
            counts[status] += 1
        if sum(counts.values()):
            series = f"camera:{recording.camera_id}" if recording.camera_id else f"recording:{recording.id}"
            result.append(Observation(at, **counts, source="recorded_video", series_key=series))
    return sorted(result, key=lambda o: o.at)


def snapshot_observations(db, facility_id, start, end):
    """Whole-facility counts from data imports and operator map updates, as one series."""
    rows = db.execute(select(OccupancySnapshot.observed_at, OccupancySnapshot.available, OccupancySnapshot.occupied,
                             OccupancySnapshot.uncertain).where(OccupancySnapshot.facility_id == facility_id,
        OccupancySnapshot.observed_at >= start, OccupancySnapshot.observed_at < end).order_by(OccupancySnapshot.observed_at)).all()
    return [Observation(at, a, o, u, "facility_counts") for at, a, o, u in rows if a + o]


def series_capacity(items, registered):
    """Imported history has its own total, which can differ from the bays drawn on the map."""
    if items and items[-1].source == "facility_counts":
        totals = [o.available + o.occupied + o.uncertain for o in items[-500:]]
        return round(median(totals))
    return registered


def observations(db, facility_id, start, end, floor=None):
    # Sources can cover the same bays. Never add their counts together.
    slots = slot_observations(db, facility_id, start, end, floor=floor)
    if floor is not None:
        return slots
    videos = video_observations(db, facility_id, start, end)
    counts = snapshot_observations(db, facility_id, start, end)
    if counts and all(not other or counts[-1].at >= other[-1].at for other in
                      ([o for o in slots if o.at.replace(second=0, microsecond=0) > counts[-1].at], videos)):
        return counts
    if slots and (not videos or slots[-1].at >= videos[-1].at):
        return slots
    if videos:
        # Different camera views may cover different bays. Unlinked recordings
        # cannot establish a comparable series across sessions.
        latest_series = videos[-1].series_key
        return [v for v in videos if v.series_key == latest_series]
    return []


def bucket_start(at, period):
    at = at.astimezone(UTC).replace(second=0, microsecond=0)
    if period == "hour":
        return at.replace(minute=0)
    day = at.replace(hour=0, minute=0)
    if period == "day":
        return day
    if period == "week":
        return day - timedelta(days=day.weekday())
    return at


def aggregate(items, period="day"):
    groups = defaultdict(list)
    for item in items:
        groups[bucket_start(item.at, period)].append(item)
    result = []
    for at, values in sorted(groups.items()):
        available = sum(v.available for v in values)
        occupied = sum(v.occupied for v in values)
        uncertain = sum(v.uncertain for v in values)
        confirmed = available + occupied
        result.append(dict(at=at, available=available, occupied=occupied, uncertain=uncertain,
            percentage=100 * occupied / confirmed if confirmed else None, observations=len(values)))
    return result


def quality(items, capacity=None):
    valid = [o for o in items if o.percentage is not None and
             (capacity is None or .8 * capacity <= o.confirmed <= capacity)]
    spaced = []
    for item in sorted(valid, key=lambda o: o.at):
        if not spaced or item.at - spaced[-1].at >= MIN_SPACING:
            spaced.append(item)
    if capacity is None and spaced:
        typical = median(o.confirmed for o in spaced)
        spaced = [o for o in spaced if .8 * typical <= o.confirmed <= 1.2 * typical]
    days = len({o.at.date() for o in spaced})
    span = spaced[-1].at - spaced[0].at if len(spaced) > 1 else timedelta()
    reasons = []
    if len(spaced) < MIN_SAMPLES:
        reasons.append(f"Need at least {MIN_SAMPLES} comparable observations at least 15 minutes apart.")
    if days < MIN_DAYS:
        reasons.append(f"Need observations on at least {MIN_DAYS} distinct UTC days.")
    if span < timedelta(hours=2):
        reasons.append("Need at least 2 hours of observed history.")
    return spaced, {"sufficient": not reasons, "samples": len(spaced), "days": days,
                    "reasons": reasons, "capacity_known": capacity is not None}


def forecast(items, capacity, now, horizons=HORIZONS):
    if any(h not in HORIZONS for h in horizons):
        raise ValueError("Unsupported forecast horizon")
    past = [o for o in items if o.at <= now]
    samples, info = quality(past, capacity)
    if samples and now - samples[-1].at > MAX_AGE:
        info["reasons"].append("Latest comparable observation is older than 2 hours.")
        info["sufficient"] = False
    predictions, used = [], []
    if info["sufficient"]:
        model = forecaster(samples)
        for horizon in horizons:
            percent, method, error_band = model.predict(horizon)
            used.append(f"{horizon} min: {LABELS[method]}")
            low = max(0.0, percent - error_band)
            high = min(100.0, percent + error_band)
            predictions.append(dict(horizon_minutes=horizon, at=now + timedelta(minutes=horizon),
                percentage=percent, method=method, available_estimate=round(capacity * (1 - percent / 100), 1)
                if capacity else None,
                available_low_estimate=round(capacity * (1 - high / 100), 1) if capacity else None,
                available_high_estimate=round(capacity * (1 - low / 100), 1) if capacity else None,
                interval_method="80th percentile of past absolute errors of this method at this horizon"))
    return dict(status="ready" if info["sufficient"] else "insufficient_data",
                methodology="For each horizon, the method with the smallest error on this facility's own past is used. "
                            + ("Now using: " + "; ".join(used) + "." if used else
                               "Candidates: latest level, recent average, and weekly pattern."),
                quality=info, predictions=predictions, as_of=now)


def forecaster(samples):
    origin = samples[0].at
    return Forecaster([(o.at - origin).total_seconds() / 60 for o in samples], [o.percentage for o in samples])


def error_metrics(errors):
    return {"mae": mean(abs(e) for e in errors), "rmse": sqrt(mean(e * e for e in errors))} if errors else None


def evaluate(items, capacity=None):
    samples, _ = quality(items, capacity)
    samples = samples[-6000:]
    model = forecaster(samples) if len(samples) > 1 else None
    result = []
    for horizon in HORIZONS:
        method, errors = model.backtest(horizon) if model else (None, {"selected": []})
        enough = len(errors["selected"]) >= MIN_EVALUATION_PAIRS
        result.append(dict(horizon_minutes=horizon, samples=len(errors["selected"]),
            status="evaluated" if enough else "insufficient_data", method=method if enough else None,
            **{name: error_metrics([float(e) for e in errors[name]]) if enough else None
               for name in ("selected", "moving_average", "persistence")}))
    return {"split": "Chronological 70/30. Methods are chosen on the first 70% and measured on the last 30%, with targets 0–15 minutes after the horizon.",
            "minimum_pairs": MIN_EVALUATION_PAIRS, "horizons": result}


def heatmap(items, zone):
    """Average occupancy for each weekday and hour in local time. Shape: 7 rows from Monday, 24 columns."""
    occupied, confirmed = defaultdict(int), defaultdict(int)
    for item in items:
        local = item.at.astimezone(zone)
        key = local.weekday(), local.hour
        occupied[key] += item.occupied
        confirmed[key] += item.confirmed
    return [[100 * occupied[d, h] / confirmed[d, h] if confirmed[d, h] else None for h in range(24)] for d in range(7)]
