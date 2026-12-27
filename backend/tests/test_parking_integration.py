from threading import Event
from types import SimpleNamespace

from app.services.ai.config import AISettings
from app.services.ai.video_processor import VideoProcessor
import app.services.ai.parking_spaces.config as space_config
import app.services.ai.parking_spaces.pipeline as space_pipeline
from app.services.ai.parking_spaces.checkpoints import ParkingModelError
from app.services.ai.parking_spaces.errors import ParkingPersistenceError


class Reader:
    fps = 2

    def __init__(self):
        self.frames = iter([object(), object()])
        self.closed = False

    def read(self):
        frame = next(self.frames, None)
        return frame is not None, frame

    def close(self):
        self.closed = True


class VehicleDetector:
    def __init__(self, config):
        pass

    def track(self, frame):
        return []


def test_parking_failure_does_not_stop_vehicle_processing(monkeypatch):
    monkeypatch.setattr(space_config, "space_settings", lambda: SimpleNamespace(model_path="missing.pt"))

    def fail(known):
        raise ValueError("Unavailable model")

    monkeypatch.setattr(space_pipeline, "create_pipeline", fail)
    reader = Reader()
    processor = VideoProcessor(AISettings(render_preview=False), reader_factory=lambda *_: reader,
                               detector_factory=VehicleDetector)
    states, frames = [], []
    processor.configure_spaces(lambda: {}, lambda *_: None, lambda *args: states.append(args))
    processor.run("unused", "upload", 2, Event(), lambda *args: frames.append(args))
    assert reader.closed and len(frames) == 2
    assert states[-1][0] == "error"


def test_parking_samples_follow_vehicle_processing(monkeypatch):
    monkeypatch.setattr(space_config, "space_settings", lambda: SimpleNamespace(model_path="local.pt"))
    pipeline = SimpleNamespace(process=lambda frame, vehicles: [])
    monkeypatch.setattr(space_pipeline, "create_pipeline", lambda known: pipeline)
    reader = Reader()
    processor = VideoProcessor(AISettings(render_preview=False), reader_factory=lambda *_: reader,
                               detector_factory=VehicleDetector)
    states, samples = [], []
    processor.configure_spaces(lambda: {}, lambda *args: samples.append(args), lambda *args: states.append(args))
    processor.run("unused", "upload", 2, Event(), lambda *_: None)
    assert [sample[0] for sample in samples] == [0, .5]
    assert states[-1][0] == "finished" and reader.closed


def test_missing_checkpoint_reports_error_without_stopping_vehicles(monkeypatch):
    monkeypatch.setattr(space_config, "space_settings", lambda: SimpleNamespace(model_path="missing.pt"))
    def fail(_):
        raise ParkingModelError("Parking segmentation weights are unavailable.")
    monkeypatch.setattr(space_pipeline, "create_pipeline", fail)
    reader = Reader()
    processor = VideoProcessor(AISettings(render_preview=False), reader_factory=lambda *_: reader,
                               detector_factory=VehicleDetector)
    states, frames = [], []
    processor.configure_spaces(lambda: {}, lambda *_: None, lambda *args: states.append(args))
    processor.run("unused", "upload", 2, Event(), lambda *args: frames.append(args))
    assert len(frames) == 2 and reader.closed
    assert states[-1] == ("error", "Parking segmentation weights are unavailable.")


def test_parking_save_failure_keeps_vehicle_processing(monkeypatch):
    monkeypatch.setattr(space_config, "space_settings", lambda: SimpleNamespace(model_path="local.pt"))
    monkeypatch.setattr(space_pipeline, "create_pipeline",
                        lambda known: SimpleNamespace(process=lambda *_: []))
    def fail(*_):
        raise ParkingPersistenceError()
    reader = Reader()
    processor = VideoProcessor(AISettings(render_preview=False), reader_factory=lambda *_: reader,
                               detector_factory=VehicleDetector)
    states, frames = [], []
    processor.configure_spaces(lambda: {}, fail, lambda *args: states.append(args))
    processor.run("unused", "upload", 2, Event(), lambda *args: frames.append(args))
    assert len(frames) == 2 and reader.closed
    assert states[-1][0] == "error" and "migration 0003" in states[-1][1]
