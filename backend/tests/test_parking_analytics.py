from datetime import datetime, timedelta, timezone
from uuid import uuid4
import pytest
from app.db import models as m
from app.db.recordings import Recording, RecordingFrame
from app.services import parking_analytics as a

UTC = timezone.utc
NOW = datetime(2026, 12, 26, 12, tzinfo=UTC)


def facility(db, name):
    f = m.Facility(name=name, address=name)
    db.add(f); db.flush()
    z = m.ParkingZone(facility_id=f.id, name="Zone", floor="0")
    db.add(z); db.flush()
    slots = [m.ParkingSlot(zone_id=z.id, slot_code=str(i), vehicle_type="car") for i in range(2)]
    db.add_all(slots); db.flush()
    return f, slots


def test_slot_aggregation_filters_and_api(client, db_session):
    f, slots = facility(db_session, "A")
    other, other_slots = facility(db_session, "B")
    at = datetime.now(UTC) - timedelta(days=1)
    db_session.add_all([
        m.OccupancyRecord(slot_id=slots[0].id, occupied=True, source=m.RecordSource.manual, recorded_at=at),
        m.OccupancyRecord(slot_id=slots[1].id, occupied=False, source=m.RecordSource.cctv,
                          confidence=.9, recorded_at=at),
        m.OccupancyRecord(slot_id=slots[0].id, occupied=False, source=m.RecordSource.simulation, recorded_at=at),
        m.OccupancyRecord(slot_id=other_slots[0].id, occupied=True, source=m.RecordSource.manual, recorded_at=at),
        m.OccupancyRecord(slot_id=slots[0].id, occupied=False, source=m.RecordSource.cctv, recorded_at=at),
    ])
    db_session.commit()
    items = a.observations(db_session, f.id, at - timedelta(hours=1), at + timedelta(hours=1))
    assert len(items) == 1 and items[0].percentage == 50
    assert a.facility_capacity(db_session, f.id) == 2
    assert a.aggregate(items, "week")[0]["occupied"] == 1
    params = {"start": (at - timedelta(hours=1)).isoformat(), "end": (at + timedelta(hours=1)).isoformat()}
    response = client.get(f"/api/v1/analytics/facilities/{f.id}", params=params)
    assert response.status_code == 200, response.text
    assert response.json()["latest"]["percentage"] == 50
    assert client.get(f"/api/v1/analytics/facilities/{f.id}/history", params={**params, "period": "week"}).json()["points"]
    assert client.get(f"/api/v1/analytics/facilities/{f.id}", params={"start": "2026-01-01"}).status_code == 422
    assert client.get(f"/api/v1/predictions/facilities/{f.id}", params={"horizon": 45}).status_code == 422
    assert client.get("/api/v1/analytics/facilities/999999").status_code == 404


def test_video_only_completed_timestamped_and_uncertain_excluded(db_session):
    f, _ = facility(db_session, "Video")
    def recording(status, captured):
        r = Recording(id=str(uuid4()), facility_id=f.id, filename="test.mp4", extension=".mp4",
            size_bytes=10, fps=10, frame_count=100, width=10, height=10, status=status,
            capture_started_at=captured)
        db_session.add(r); db_session.flush()
        return r
    good = recording("completed", NOW - timedelta(hours=1))
    failed = recording("error", NOW - timedelta(hours=2))
    missing = recording("completed", None)
    for r in [good, failed, missing]:
        db_session.add(RecordingFrame(recording_id=r.id, frame_number=0, video_time_seconds=0,
            spaces=[{"space_id": "a", "status": "occupied", "detection_confidence": .9, "occupancy_confidence": .9},
                    {"space_id": "b", "status": "uncertain"},
                    {"space_id": "c", "status": "available", "detection_confidence": .9}]))
    db_session.commit()
    items = a.video_observations(db_session, f.id, NOW - timedelta(days=1), NOW)
    assert len(items) == 1
    assert items[0].occupied == 1 and items[0].uncertain == 2 and items[0].percentage == 100
    assert not a.forecast(items, 2, NOW)["predictions"]


def test_forecast_quality_horizons_and_metrics():
    items = [a.Observation(NOW - timedelta(days=d, minutes=30*i), 1, 1, 0, "slot_records")
             for d in (0, 1, 2) for i in range(4)]
    result = a.forecast(items, 2, NOW)
    assert result["status"] == "ready"
    assert [p["horizon_minutes"] for p in result["predictions"]] == [30, 60, 120]
    assert result["predictions"][0]["percentage"] == 50
    assert a.forecast(items, 2, NOW + timedelta(hours=3))["status"] == "insufficient_data"
    with pytest.raises(ValueError):
        a.forecast(items, 2, NOW, (45,))
    assert a.error_metrics([3, -4]) == {"mae": 3.5, "rmse": pytest.approx(12.5 ** .5)}
    assert a.error_metrics([]) is None
    assert not a.forecast([], None, NOW)["predictions"]


def test_chronological_evaluation_and_insufficient_pairs():
    items = [a.Observation(NOW - timedelta(days=d) + timedelta(minutes=30*i), 1, 1, 0, "slot_records")
             for d in (3, 2, 1) for i in range(16)]
    result = a.evaluate(items, 2)
    assert all(h["status"] == "evaluated" for h in result["horizons"])
    assert all(h["moving_average"]["mae"] == 0 and h["persistence"]["rmse"] == 0 for h in result["horizons"])
    assert all(h["moving_average"] is None for h in a.evaluate(items[:2], 2)["horizons"])


def test_capture_time_and_empty_forecast_api(client, db_session):
    f, _ = facility(db_session, "Empty")
    db_session.commit()
    r = client.get(f"/api/v1/predictions/facilities/{f.id}")
    assert r.status_code == 200
    assert r.json()["status"] == "insufficient_data" and r.json()["predictions"] == []
    rec = Recording(id=str(uuid4()), facility_id=f.id, filename="x.mp4", extension=".mp4",
        size_bytes=1, fps=10, frame_count=1, width=10, height=10)
    db_session.add(rec); db_session.commit()
    path = f"/api/v1/recordings/{rec.id}/capture-time"
    assert client.patch(path, json={"capture_started_at": "2026-01-01T00:00:00"}).status_code == 422
    response = client.patch(path, json={"capture_started_at": "2025-01-01T00:00:00Z"})
    assert response.status_code == 200 and response.json()["capture_started_at"]


def test_video_series_do_not_mix_unlinked_recordings(db_session):
    f, _ = facility(db_session, "Separate views")
    for i in range(3):
        rec = Recording(id=str(uuid4()), facility_id=f.id, filename="x.mp4", extension=".mp4",
            size_bytes=10, fps=10, frame_count=10, width=10, height=10, status="completed",
            capture_started_at=NOW - timedelta(hours=i + 1))
        db_session.add(rec); db_session.flush()
        db_session.add(RecordingFrame(recording_id=rec.id, frame_number=0, video_time_seconds=0,
            spaces=[{"space_id": "s", "status": "available", "detection_confidence": .9,
                     "occupancy_confidence": .9}]))
    db_session.commit()
    items = a.observations(db_session, f.id, NOW - timedelta(days=1), NOW)
    assert len(items) == 1
    assert not a.forecast(items, 2, NOW)["predictions"]
