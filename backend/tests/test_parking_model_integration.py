from types import SimpleNamespace
from threading import Event
import sys

import pytest
from sqlalchemy.orm import sessionmaker

from app.services.ai.config import AISettings
from app.services.ai.manager import Job, ProcessingManager
from app.services.ai.video_processor import VideoProcessor
from app.services.ai.parking_spaces.config import SpaceSettings
from app.services.ai.parking_spaces.checkpoints import ParkingModelError, load_yolo
from app.services.ai.parking_spaces.pipeline import ParkingSpacePipeline
from app.services.ai.parking_spaces.segmentation import crop_bay
from app.services.ai.parking_spaces.types import SpaceDetection, SpaceStatus
import app.services.ai.parking_spaces.config as config_module
import app.services.ai.parking_spaces.pipeline as pipeline_module
import app.services.ai.parking_spaces.store as store_module

POLYGON = ((.1, .1), (.4, .1), (.4, .4), (.1, .4))


def test_crop_uses_padded_bay_and_rgb():
    Image = pytest.importorskip("PIL.Image")
    image = Image.new("RGB", (100, 100), "red")
    crop = crop_bay(image, (.2, .2, .4, .4))
    assert crop.size == (24, 24) and crop.getpixel((0, 0)) == (255, 0, 0)
    with pytest.raises(ValueError, match="Empty"):
        crop_bay(image, (.8, .8, .2, .2))


def test_invalid_checkpoint_is_reported_without_library_details(tmp_path, monkeypatch):
    path = tmp_path / "invalid.pt"
    path.write_bytes(b"invalid")
    def fail(_):
        raise RuntimeError("internal detail")
    monkeypatch.setitem(sys.modules, "ultralytics", SimpleNamespace(YOLO=fail))
    with pytest.raises(ParkingModelError, match="could not be loaded") as exc:
        load_yolo(path, "segmentation")
    assert "internal detail" not in str(exc.value)
    with pytest.raises(ParkingModelError, match="unavailable"):
        load_yolo(tmp_path / "missing.pt", "segmentation")


def test_missing_classifier_keeps_segmentation_uncertain(monkeypatch):
    config = SpaceSettings(model_path="segment.pt", classifier_path="missing.pt", stable_samples=1)
    detector = SimpleNamespace(detect=lambda _: [SpaceDetection(POLYGON, .95)])
    def fail(_):
        raise ParkingModelError("Parking occupancy classifier weights are unavailable.")
    monkeypatch.setattr(pipeline_module, "space_settings", lambda: config)
    monkeypatch.setattr(pipeline_module, "ParkingSpaceDetector", lambda _: detector)
    monkeypatch.setattr(pipeline_module, "BayVisualClassifier", fail)
    pipeline = pipeline_module.create_pipeline()
    result = pipeline.process(SimpleNamespace(shape=(100, 100, 3)), [])
    assert pipeline.warning and result[0].status == SpaceStatus.uncertain
    assert result[0].occupancy_confidence is None


def test_camera_processing_persists_bay_history(client, engine, tmp_path, monkeypatch):
    facility = client.post("/api/v1/facilities", json={"name": "Integration", "address": "Test"}).json()
    camera = client.post("/api/v1/cameras", json={"facility_id": facility["id"], "name": "Camera",
                                                  "camera_type": "fixed"}).json()
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(store_module, "session_factory", lambda: factory)
    settings = SpaceSettings(model_path="mock.pt", stable_samples=2, persist_seconds=.1)
    monkeypatch.setattr(config_module, "space_settings", lambda: settings)
    segmenter = SimpleNamespace(detect=lambda _: [SpaceDetection(POLYGON, .95)])
    classifier = SimpleNamespace(classify=lambda *_: ("available", .95))
    pipeline = ParkingSpacePipeline(settings, segmenter=segmenter, classifier=classifier, quality=lambda *_: 1)
    monkeypatch.setattr(pipeline_module, "create_pipeline", lambda known: pipeline)
    class Reader:
        fps = 2
        def __init__(self, *_):
            self.frames = iter([SimpleNamespace(shape=(100, 100, 3))] * 2)
        def read(self):
            frame = next(self.frames, None)
            return frame is not None, frame
        def close(self):
            pass
    class Vehicles:
        def __init__(self, _):
            pass
        def track(self, _):
            return []
    def processor(config):
        return VideoProcessor(config, reader_factory=Reader, detector_factory=Vehicles)
    manager = ProcessingManager(processor_factory=processor)
    source = tmp_path / "video.mp4"
    source.write_bytes(b"test fixture")
    job = Job(camera["id"], "upload")
    manager._run(job, str(source), 2, AISettings(render_preview=False))
    assert job.status == "completed" and job.space_verified
    base = f"/api/v1/cameras/{camera['id']}/parking-spaces"
    latest = client.get(base + "/latest").json()["spaces"][0]
    assert latest["status"] == "available"
    history = client.get(base + f"/{latest['space_id']}/history").json()
    assert history["total"] == 2
    assert not source.exists()
