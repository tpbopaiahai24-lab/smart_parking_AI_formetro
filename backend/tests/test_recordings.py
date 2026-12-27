from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy.orm import sessionmaker
from app.db.models import Facility, Camera
from app.db.recordings import Recording, RecordingFrame
from app.services import recorded_video as video
from app.api import recordings as api
from app.services.ai.parking_spaces.types import SpaceObservation, SpaceStatus
from app.db.base import utc_now


@pytest.fixture
def setup_video(tmp_path, monkeypatch, db_session, engine):
    cv2 = pytest.importorskip("cv2")
    np = pytest.importorskip("numpy")
    path = tmp_path / "test.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (64, 48))
    if not writer.isOpened():
        pytest.skip("MJPG encoder unavailable")
    for _ in range(12):
        writer.write(np.zeros((48, 64, 3), dtype=np.uint8))
    writer.release()
    facility = Facility(name="Test", address="Test address")
    db_session.add(facility)
    db_session.commit()
    config = video.RecordingConfig(tmp_path / "storage", 1024 * 1024, .5, 1)
    monkeypatch.setattr(api, "recording_config", lambda: config)
    monkeypatch.setattr(video, "session_factory", lambda: sessionmaker(bind=engine, expire_on_commit=False))
    return path, facility.id, config


def test_upload_validation_and_metadata(client, setup_video, db_session):
    path, facility, config = setup_video
    url = f"/api/v1/recordings?facility_id={facility}&filename=test.avi"
    headers = {"Content-Type": "video/x-msvideo"}
    assert client.post(url, content=b"bad", headers=headers).status_code == 422
    assert client.post(url, content=b"", headers=headers).status_code == 422
    assert client.post(url, content=path.read_bytes(), headers={"Content-Type": "text/plain"}).status_code == 415
    response = client.post(url, content=path.read_bytes(), headers=headers)
    assert response.status_code == 201, response.text
    row = response.json()
    assert row["status"] == "uploaded" and row["width"] == 64
    assert "storage" not in response.text
    assert client.get(f"/api/v1/recordings/{row['id']}/source").content == path.read_bytes()
    assert len(list(config.root.iterdir())) == 1
    assert client.delete(f"/api/v1/recordings/{row['id']}").status_code == 204
    assert not list(config.root.iterdir())


def test_recording_processing_and_persistence(client, setup_video, db_session, monkeypatch):
    path, facility, config = setup_video
    row = client.post(f"/api/v1/recordings?facility_id={facility}&filename=test.avi",
        content=path.read_bytes(), headers={"Content-Type": "application/octet-stream"}).json()
    rid = row["id"]
    monkeypatch.setattr(api.worker, "start", lambda *_: True)
    assert client.post(f"/api/v1/recordings/{rid}/start").status_code == 202
    assert client.post(f"/api/v1/recordings/{rid}/start").status_code == 409
    assert client.delete(f"/api/v1/recordings/{rid}").status_code == 409
    obs = SpaceObservation("bay-1", ((.1,.1),(.4,.1),(.4,.4),(.1,.4)), .9,
                           SpaceStatus.uncertain, .6, utc_now())
    worker = video.RecordingWorker()
    monkeypatch.setattr(worker.models, "pipeline", lambda: object())
    monkeypatch.setattr(worker.models, "process", lambda *_: [obs])
    worker.run(rid, config)
    result = client.get(f"/api/v1/recordings/{rid}").json()
    assert result["status"] == "completed"
    assert result["sampled_frames"] == 3
    assert result["available"] == 0 and result["uncertain"] == 1
    frames = client.get(f"/api/v1/recordings/{rid}/frames").json()
    assert frames["total"] == 3 and frames["items"][0]["spaces"][0]["status"] == "uncertain"
    assert client.get(f"/api/v1/recordings/{rid}/frames/0/image").headers["content-type"] == "image/jpeg"
    assert client.get(f"/api/v1/recordings/{rid}/frames/999/image").status_code == 404
    assert client.delete(f"/api/v1/recordings/{rid}").status_code == 204


def test_model_failure_and_empty_detection_summary(client, setup_video, monkeypatch):
    path, facility, config = setup_video
    row = client.post(f"/api/v1/recordings?facility_id={facility}&filename=test.avi",
        content=path.read_bytes(), headers={"Content-Type": "video/avi"}).json()
    rid = row["id"]
    monkeypatch.setattr(api.worker, "start", lambda *_: True)
    client.post(f"/api/v1/recordings/{rid}/start")
    worker = video.RecordingWorker()
    def fail():
        raise video.ParkingModelError("Parking segmentation weights are unavailable.")
    monkeypatch.setattr(worker.models, "pipeline", fail)
    worker.run(rid, config)
    result = client.get(f"/api/v1/recordings/{rid}").json()
    assert result["status"] == "error" and "weights" in result["error"]
    assert video.summarize([])["occupancy_percentage"] is None
    assert video.summarize([])["total_spaces"] == 0


def test_video_validation_and_camera_facility(client, setup_video, db_session):
    path, facility, config = setup_video
    other = Facility(name="Other", address="Other address")
    db_session.add(other)
    db_session.flush()
    cam = Camera(facility_id=other.id, name="Camera", camera_type="recorded")
    db_session.add(cam)
    db_session.commit()
    response = client.post(f"/api/v1/recordings?facility_id={facility}&camera_id={cam.id}&filename=test.avi",
        content=path.read_bytes(), headers={"Content-Type": "video/avi"})
    assert response.status_code == 422
    assert not config.root.exists()
    assert video.inspect_video(path, ".avi")["frame_count"] == 12
    with pytest.raises(ValueError):
        video.inspect_video(path, ".mp4")
