from threading import Event
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from app.main import app
from app.db import models as m
from app.services.ai.config import AISettings
from app.services.ai.manager import ProcessingManager, get_manager
from app.services.ai.occupancy import Estimate
from app.services.ai.types import Detection, ProcessingError
from app.services.ai.store import EstimateStore
import app.services.ai.store as store_module


class ControlledProcessor:
    ready = Event()
    def __init__(self, config):
        pass
    def run(self, source, kind, capacity, stop, on_frame):
        on_frame(1.0, [Detection(3, "car", .9, (0, 0, 20, 20), True)], Estimate(capacity, 1, 1), None)
        self.ready.set()
        stop.wait(5)


class DisconnectedProcessor:
    def __init__(self, config):
        pass
    def run(self, source, kind, capacity, stop, on_frame):
        raise ProcessingError("Camera stream disconnected.")


def camera(client):
    facility = client.post("/api/v1/facilities", json={"name": "Test", "address": "Test"}).json()
    return client.post("/api/v1/cameras", json={"facility_id": facility["id"], "name": "Test camera",
        "camera_type": "fixed", "stream_url": "rtsp://example.invalid/live", "parking_capacity": 4}).json()["id"]


def test_upload_lifecycle_and_persistence(client, engine, monkeypatch):
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(store_module, "session_factory", lambda: factory)
    ControlledProcessor.ready.clear()
    manager = ProcessingManager(ControlledProcessor, EstimateStore(), lambda: AISettings())
    app.dependency_overrides[get_manager] = lambda: manager
    try:
        cid = camera(client)
        base = f"/api/v1/cameras/{cid}"
        assert client.get(base + "/processing").json()["status"] == "idle"
        assert client.get(base + "/detections/latest").status_code == 404
        assert client.post(base + "/processing/upload", content=b"", headers={"Content-Type": "video/mp4"}).status_code == 422
        result = client.post(base + "/processing/upload?filename=test.mp4", content=b"test input",
                             headers={"Content-Type": "video/mp4"})
        assert result.status_code == 202
        assert ControlledProcessor.ready.wait(5)
        assert client.get(base + "/detections/latest").json()["detections"][0]["track_id"] == 3
        assert client.get(base + "/occupancy/latest").json()["available_estimate"] == 3
        assert client.patch(base + "/capacity", json={"parking_capacity": 5}).status_code == 409
        assert client.post(base + "/processing/rtsp").status_code == 409
        assert client.get(base + "/connection").json()["camera_connected"] is None
        client.post(base + "/processing/stop")
        manager.shutdown()
        assert client.get(base + "/processing").json()["status"] == "stopped"
        with factory() as db:
            row = db.scalar(select(m.CameraOccupancyEstimate))
            assert row.camera_id == cid and row.parked_count == 1 and row.source_kind == "upload"
            assert db.scalar(select(m.OccupancyRecord)) is None
    finally:
        manager.shutdown()
        app.dependency_overrides.pop(get_manager, None)


def test_rtsp_disconnect(client, engine, monkeypatch):
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(store_module, "session_factory", lambda: factory)
    manager = ProcessingManager(DisconnectedProcessor, EstimateStore(), lambda: AISettings())
    app.dependency_overrides[get_manager] = lambda: manager
    try:
        cid = camera(client)
        base = f"/api/v1/cameras/{cid}"
        assert client.post(base + "/processing/rtsp").status_code == 202
        manager.shutdown()
        status = client.get(base + "/processing").json()
        assert status["status"] == "error" and "disconnected" in status["error"]
        assert client.get(base + "/connection").json()["stored_status"] == "error"
        assert client.get(base + "/occupancy/latest").status_code == 404
    finally:
        manager.shutdown()
        app.dependency_overrides.pop(get_manager, None)


def test_capacity_required(client):
    facility = client.post("/api/v1/facilities", json={"name": "Test", "address": "Test"}).json()
    cam = client.post("/api/v1/cameras", json={"facility_id": facility["id"], "name": "No capacity",
                       "camera_type": "fixed"}).json()
    base = f"/api/v1/cameras/{cam['id']}"
    assert client.patch(base + "/capacity", json={"parking_capacity": 0}).status_code == 422
    assert client.patch(base + "/capacity", json={"parking_capacity": 8}).status_code == 200
    assert client.post(base + "/processing/rtsp").status_code == 422
