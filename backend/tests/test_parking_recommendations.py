from datetime import datetime, timedelta, timezone
from uuid import uuid4
import pytest
from app.db import models as m
from app.db.recordings import Recording, RecordingFrame
from app.schemas.recommendations import Preferences
from app.services import parking_recommendations as r

NOW = datetime(2026, 12, 26, 12, tzinfo=timezone.utc)


def facility(db, name, count=2, access="public", accessible=None):
    f = m.Facility(name=name, address=name, access_type=access, accessible=accessible)
    db.add(f); db.flush()
    zone = m.ParkingZone(facility_id=f.id, name="Zone", floor="0")
    db.add(zone); db.flush()
    slots = [m.ParkingSlot(zone_id=zone.id, slot_code=str(i), vehicle_type="car" if i % 2 == 0 else "van")
             for i in range(count)]
    db.add_all(slots); db.flush()
    return f, slots


def observe(db, slot, occupied=False, age=1, source=m.RecordSource.manual, confidence=None):
    db.add(m.OccupancyRecord(slot_id=slot.id, occupied=occupied, source=source, confidence=confidence,
                             recorded_at=NOW - timedelta(minutes=age)))


def evaluate(db, f, **preferences):
    db.flush()
    return r.evaluate_facility(db, f, Preferences(**preferences), NOW, timedelta(minutes=15), False)


def test_ranking_and_vehicle_matching(db_session):
    a, slots = facility(db_session, "A", 4)
    b, other = facility(db_session, "B", 2)
    for slot in slots: observe(db_session, slot)
    observe(db_session, other[0])
    observe(db_session, other[1], occupied=True)
    first = evaluate(db_session, a, vehicle_type="CAR")
    second = evaluate(db_session, b, vehicle_type="car")
    assert first["confirmed_available"] == 4 and first["compatible_available"] == 2
    assert first["recommended"] and second["recommended"]
    assert [x["facility_id"] for x in r.rank([second, first])] == [a.id, b.id]
    assert r.rank([first, second], preferred=b.id)[0]["facility_id"] == b.id
    assert not evaluate(db_session, a, vehicle_type="truck")["recommended"]


def test_full_stale_unknown_and_uncertain(db_session):
    full, slots = facility(db_session, "Full")
    for slot in slots: observe(db_session, slot, occupied=True)
    result = evaluate(db_session, full)
    assert result["confirmed_available"] == 0 and not result["recommended"]
    stale, ss = facility(db_session, "Stale")
    observe(db_session, ss[0], age=16)
    assert evaluate(db_session, stale)["availability"] == "unknown"
    unknown, _ = facility(db_session, "No capacity", 0)
    assert evaluate(db_session, unknown)["capacity"] is None
    ai, ais = facility(db_session, "AI")
    observe(db_session, ais[0], source=m.RecordSource.cctv, confidence=.2)
    assert evaluate(db_session, ai)["availability"] == "unknown"
    observe(db_session, ais[1], source=m.RecordSource.cctv, confidence=.95)
    result = evaluate(db_session, ai)
    assert result["availability"] == "estimated" and result["confirmed_available"] is None
    assert not result["recommended"]
    sim, simslots = facility(db_session, "Simulation")
    observe(db_session, simslots[0], source=m.RecordSource.simulation)
    assert evaluate(db_session, sim)["availability"] == "unknown"


def test_failed_session_blocks_and_video_never_confirms(db_session):
    f, slots = facility(db_session, "Failure")
    observe(db_session, slots[0])
    rec = Recording(id=str(uuid4()), facility_id=f.id, filename="x.mp4", extension=".mp4",
        size_bytes=10, fps=10, frame_count=10, width=10, height=10, status="error",
        created_at=NOW - timedelta(minutes=1))
    db_session.add(rec)
    result = evaluate(db_session, f)
    assert not result["recommended"] and result["availability"] == "unknown"
    assert any("failed" in reason for reason in result["reasons"])
    g, _ = facility(db_session, "Video")
    video = Recording(id=str(uuid4()), facility_id=g.id, filename="x.mp4", extension=".mp4",
        size_bytes=10, fps=10, frame_count=10, width=10, height=10, status="completed",
        capture_started_at=NOW - timedelta(minutes=2), created_at=NOW - timedelta(minutes=1))
    db_session.add(video); db_session.flush()
    db_session.add(RecordingFrame(recording_id=video.id, frame_number=0, video_time_seconds=0,
        spaces=[{"space_id": "a", "status": "uncertain"},
                {"space_id": "b", "status": "available", "detection_confidence": .95,
                 "occupancy_confidence": .95}]))
    result = evaluate(db_session, g)
    assert result["availability"] == "estimated" and result["uncertain"] == 1
    assert result["estimated_available"] == 1 and not result["recommended"]


def test_unusable_latest_recording_blocks_even_with_manual_observation(db_session):
    f, slots = facility(db_session, "Unusable")
    observe(db_session, slots[0])
    db_session.add(Recording(id=str(uuid4()), facility_id=f.id, filename="x.mp4", extension=".mp4",
        size_bytes=10, fps=10, frame_count=10, width=10, height=10, status="completed",
        capture_started_at=NOW - timedelta(minutes=1), created_at=NOW - timedelta(minutes=1)))
    result = evaluate(db_session, f)
    assert not result["recommended"]
    assert any("no fresh, usable" in reason for reason in result["reasons"])


def test_access_and_suitability(db_session, client):
    public, slots = facility(db_session, "Public", accessible=True)
    observe(db_session, slots[0])
    unknown, us = facility(db_session, "Unknown", access="unknown")
    observe(db_session, us[0])
    private, ps = facility(db_session, "Private", access="private")
    observe(db_session, ps[0])
    permit, _ = facility(db_session, "Permit", access="permit_required")
    db_session.commit()
    assert evaluate(db_session, public, accessibility_required=True)["recommended"]
    assert not evaluate(db_session, unknown)["recommended"]
    assert not evaluate(db_session, public, parking_category="garage")["recommended"]
    assert client.get(f"/api/v1/recommendations/{private.id}").status_code == 404
    assert client.get(f"/api/v1/recommendations/{permit.id}").status_code == 404
    response = client.post("/api/v1/recommendations/evaluate", json={"accessibility_required": True})
    assert response.status_code == 200
    ids = [x["facility_id"] for x in response.json()["items"]]
    assert private.id not in ids and permit.id not in ids
    assert client.post("/api/v1/recommendations/evaluate", json={"vehicle_type": ""}).status_code == 422
    assert client.post("/api/v1/recommendations/evaluate", json={"unexpected": True}).status_code == 422


def test_forecast_requires_evaluation_and_beats_or_matches_baseline(monkeypatch):
    monkeypatch.setattr(r.analytics, "slot_observations", lambda *args, **kwargs: [r.analytics.Observation(NOW, 1, 1, 0, "slot_records")])
    monkeypatch.setattr(r.analytics, "forecast", lambda *args: {"status": "ready", "predictions": [
        {"horizon_minutes": 30, "percentage": 50}]})
    monkeypatch.setattr(r.analytics, "evaluate", lambda *args: {"horizons": [
        {"horizon_minutes": 30, "status": "evaluated", "moving_average": {"mae": 5},
         "persistence": {"mae": 3}}]})
    assert r.supported_forecasts(None, 1, NOW, 10)[0] == []
    monkeypatch.setattr(r.analytics, "evaluate", lambda *args: {"horizons": [
        {"horizon_minutes": 30, "status": "evaluated", "moving_average": {"mae": 2},
         "persistence": {"mae": 3}}]})
    assert r.supported_forecasts(None, 1, NOW, 10)[0][0]["horizon_minutes"] == 30
    monkeypatch.setattr(r.analytics, "forecast", lambda *args: {"status": "insufficient_data"})
    assert r.supported_forecasts(None, 1, NOW, 10)[0] == []


def test_manual_observation_and_suitability_api(client, db_session):
    f, slots = facility(db_session, "API", access="unknown")
    db_session.commit()
    response = client.patch(f"/api/v1/facilities/{f.id}/suitability",
        json={"access_type": "public", "accessible": True, "parking_category": "garage"})
    assert response.status_code == 200
    response = client.post("/api/v1/occupancy/records", json={"slot_id": slots[0].id, "occupied": False,
        "recorded_at": datetime.now(timezone.utc).isoformat()})
    assert response.status_code == 201 and response.json()["source"] == "manual"
    rec = client.get(f"/api/v1/recommendations/{f.id}")
    assert rec.status_code == 200 and rec.json()["recommended"]
    assert client.post("/api/v1/occupancy/records", json={"slot_id": slots[0].id, "occupied": False,
        "recorded_at": "2099-01-01T00:00:00Z"}).status_code == 422
