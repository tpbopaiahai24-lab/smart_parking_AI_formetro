"""Cross-feature workflows using isolated SQLite and controlled video fixtures."""
from datetime import timedelta
from types import SimpleNamespace
import json
import pytest
from app.db.base import utc_now
from app.main import app
from app.services import parking_diagnostics as diagnostics
from app.api import recordings as recording_api
from app.services.recorded_video import RecordingConfig


def test_facility_to_analytics_forecast_and_recommendations(client):
    def post(path, body):
        r = client.post("/api/v1/" + path, json=body)
        assert r.status_code == 201, r.text
        return r.json()

    facility = post("facilities", {"name": "Workflow garage", "address": "Test address"})
    fid = facility["id"]
    assert client.get(f"/api/v1/facilities/{fid}").json()["name"] == "Workflow garage"
    assert client.get("/api/v1/facilities").json()["total"] == 1
    r = client.patch(f"/api/v1/facilities/{fid}/suitability", json={
        "access_type": "public", "accessible": True, "parking_category": "garage"})
    assert r.status_code == 200
    zone = post("zones", {"facility_id": fid, "name": "North", "floor": "1"})
    slot = post("slots", {"zone_id": zone["id"], "slot_code": "N1", "vehicle_type": "car"})
    empty = client.get(f"/api/v1/predictions/facilities/{fid}").json()
    assert empty["status"] == "insufficient_data" and empty["predictions"] == []
    post("occupancy/records", {"slot_id": slot["id"], "occupied": False,
                              "recorded_at": (utc_now() - timedelta(seconds=5)).isoformat()})
    analytics = client.get(f"/api/v1/analytics/facilities/{fid}").json()
    assert analytics["latest"]["available"] == 1
    result = client.post("/api/v1/recommendations/evaluate", json={"vehicle_type": "car"}).json()
    assert result["items"][0]["facility_id"] == fid
    assert result["items"][0]["recommended"] is True
    assert client.get(f"/api/v1/predictions/facilities/{fid}").json()["predictions"] == []


def test_diagnostic_report_roundtrip(client, tmp_path, monkeypatch):
    cv2 = pytest.importorskip("cv2")
    np = pytest.importorskip("numpy")
    source = tmp_path / "clip.avi"
    writer = cv2.VideoWriter(str(source), cv2.VideoWriter_fourcc(*"MJPG"), 10, (64, 48))
    if not writer.isOpened():
        pytest.skip("MJPG encoder unavailable")
    for _ in range(12):
        writer.write(np.zeros((48, 64, 3), dtype=np.uint8))
    writer.release()
    config = RecordingConfig(tmp_path / "storage", 1024 * 1024, .5, 1)
    monkeypatch.setattr(recording_api, "recording_config", lambda: config)
    monkeypatch.setenv("RECORDING_DIAGNOSTICS_ENABLED", "true")
    facility = client.post("/api/v1/facilities", json={"name": "Diagnostic garage", "address": "Test"}).json()
    r = client.post(f"/api/v1/recordings?facility_id={facility['id']}&filename=clip.avi",
                    content=source.read_bytes(), headers={"Content-Type": "video/x-msvideo"})
    assert r.status_code == 201, r.text
    rid = r.json()["id"]
    # Exercise diagnostic rendering and report transport without model predictions.
    model = SimpleNamespace(overrides={"imgsz": 640}, task="segment", names={0: "parking_space"},
                            model=SimpleNamespace(model=["Segment"]), ckpt={})
    monkeypatch.setattr(diagnostics, "space_settings",
                        lambda: SimpleNamespace(classifier_path=None, detection_threshold=.65))
    monkeypatch.setattr(diagnostics, "ParkingSpaceDetector", lambda _: SimpleNamespace(model=model, class_id=0))
    monkeypatch.setattr(diagnostics, "inspect_frame", lambda *args: {
        "stats": {"box_count": 0, "accepted": 0, "confidence_scores": [], "rejection_reasons": {}},
        "candidates": []})
    class ImmediateThread:
        def __init__(self, target, daemon):
            self.target = target
        def start(self):
            self.target()
    monkeypatch.setattr(diagnostics, "Thread", ImmediateThread)
    assert client.post(f"/api/v1/recordings/{rid}/diagnostics").status_code == 202
    result = client.get(f"/api/v1/recordings/{rid}/diagnostics").json()
    assert result["status"] == "completed" and result["sampled_frames"] >= 1
    report = client.get(f"/api/v1/recordings/{rid}/diagnostics/report")
    assert report.status_code == 200 and json.loads(report.content)["model"]["production_threshold"] == .65
    assert client.get(f"/api/v1/recordings/{rid}/diagnostics/images/0").status_code == 200


def test_registered_workflow_routes():
    paths = app.openapi()["paths"]
    for path, methods in {
        "/api/v1/facilities": {"get", "post"},
        "/api/v1/recordings": {"get", "post"},
        "/api/v1/recordings/{recording_id}/start": {"post"},
        "/api/v1/recordings/{recording_id}/frames": {"get"},
        "/api/v1/recordings/{recording_id}/diagnostics": {"get", "post"},
        "/api/v1/recordings/{recording_id}/diagnostics/report": {"get"},
        "/api/v1/analytics/facilities/{facility_id}": {"get"},
        "/api/v1/predictions/facilities/{facility_id}": {"get"},
        "/api/v1/recommendations/evaluate": {"post"},
        "/api/v1/my-parking/sessions": {"get", "post"},
    }.items():
        assert methods <= set(paths[path])
