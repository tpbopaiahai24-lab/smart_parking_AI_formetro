"""Historical observations and transparent, time-ordered forecasting."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from math import isfinite, sqrt
from statistics import mean, median
from bisect import bisect_left
from sqlalchemy import func, select
from app.db import models as m
from app.db.recordings import Recording, RecordingFrame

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


def observations(db, facility_id, start, end, floor=None):
    # Sources can cover the same bays. Never add their counts together.
    slots = slot_observations(db, facility_id, start, end, floor=floor)
    if floor is not None:
        return slots
    videos = video_observations(db, facility_id, start, end)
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


def estimate(history, method="moving_average"):
    if not history:
        return None
    if method == "persistence":
        return history[-1].percentage
    if method == "moving_average":
        return mean(o.percentage for o in history[-3:])
    raise ValueError("Unknown forecasting method")


def forecast(items, capacity, now, horizons=HORIZONS):
    if any(h not in HORIZONS for h in horizons):
        raise ValueError("Unsupported forecast horizon")
    past = [o for o in items if o.at <= now]
    samples, info = quality(past, capacity)
    if samples and now - samples[-1].at > MAX_AGE:
        info["reasons"].append("Latest comparable observation is older than 2 hours.")
        info["sufficient"] = False
    predictions = []
    if info["sufficient"]:
        percent = estimate(samples)
        errors = [abs(estimate(samples[:index]) - samples[index].percentage)
                  for index in range(3, len(samples))]
        errors.sort()
        error_band = errors[min(len(errors)-1, int(.8 * (len(errors)-1)))] if errors else 0.0
        for horizon in horizons:
            low = max(0.0, percent - error_band)
            high = min(100.0, percent + error_band)
            predictions.append(dict(horizon_minutes=horizon, at=now + timedelta(minutes=horizon),
                percentage=percent, available_estimate=round(capacity * (1 - percent / 100), 1)
                if capacity else None,
                available_low_estimate=round(capacity * (1 - high / 100), 1) if capacity else None,
                available_high_estimate=round(capacity * (1 - low / 100), 1) if capacity else None,
                interval_method="80th percentile of rolling one-step absolute occupancy errors"))
    return dict(status="ready" if info["sufficient"] else "insufficient_data",
                methodology="Mean of the latest 3 comparable observations. The range uses the 80th percentile of rolling one-step absolute errors; persistence is the evaluation baseline.",
                quality=info, predictions=predictions, as_of=now)


def error_metrics(errors):
    return {"mae": mean(abs(e) for e in errors), "rmse": sqrt(mean(e * e for e in errors))} if errors else None


def evaluate(items, capacity=None):
    # Thin chronologically without using future observations to select training data.
    samples = []
    for item in sorted(items, key=lambda o: o.at):
        if item.percentage is None or (capacity and not .8 * capacity <= item.confirmed <= capacity):
            continue
        if not samples or item.at - samples[-1].at >= MIN_SPACING:
            samples.append(item)
    samples = samples[-2000:]
    times = [o.at for o in samples]
    split = int(len(samples) * .7)
    result = []
    for horizon in HORIZONS:
        errors, baseline = [], []
        for i in range(split, len(samples)):
            history, train_info = quality(samples[:i + 1], capacity)
            if not train_info["sufficient"] or history[-1].at != samples[i].at:
                continue
            target_time = samples[i].at + timedelta(minutes=horizon)
            j = bisect_left(times, target_time, lo=i + 1)
            if j >= len(samples) or samples[j].at - target_time > MIN_SPACING:
                continue
            target = samples[j]
            if capacity is None and not .8 * median(o.confirmed for o in history) <= target.confirmed <= 1.2 * median(o.confirmed for o in history):
                continue
            errors.append(estimate(history) - target.percentage)
            baseline.append(estimate(history, "persistence") - target.percentage)
        enough = len(errors) >= MIN_EVALUATION_PAIRS
        result.append(dict(horizon_minutes=horizon, samples=len(errors),
            status="evaluated" if enough else "insufficient_data",
            moving_average=error_metrics(errors) if enough else None,
            persistence=error_metrics(baseline) if enough else None))
    return {"split": "Chronological 70/30 rolling origins, up to 2000 spaced observations; targets 0–15 minutes after horizon.",
            "minimum_pairs": MIN_EVALUATION_PAIRS, "horizons": result}
