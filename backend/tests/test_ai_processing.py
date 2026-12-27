from threading import Event
from types import SimpleNamespace
import pytest
from app.services.ai.config import AISettings
from app.services.ai.detector import VehicleDetector
from app.services.ai.occupancy import OccupancyEstimator
from app.services.ai.types import Detection, ProcessingError
from app.services.ai.video_processor import VideoProcessor


def detection(track_id=1, x=0, confidence=0.9):
    return Detection(track_id, "car", confidence, (x, 0, x + 100, 50))


def config(**kwargs):
    return AISettings(dwell_seconds=1, max_track_gap=2, smoothing_samples=1,
                      processing_fps=2, render_preview=False, **kwargs)


def test_dwell_motion_and_duplicate_suppression():
    estimator = OccupancyEstimator(config(), capacity=2)
    marked, estimate = estimator.update([detection()], 0)
    assert marked[0].track_id == 1 and not marked[0].parked and estimate is None
    _, estimate = estimator.update([detection(), detection(2, x=1, confidence=0.8)], 1)
    assert estimate.parked_count == 1 and estimate.available_estimate == 1
    marked, estimate = estimator.update([detection(x=50)], 1.5)
    assert not marked[0].parked and estimate.raw_parked_count == 0
    marked, _ = estimator.update([detection(x=50)], 2.5)
    assert marked[0].parked
    marked, _ = estimator.update([detection(x=50)], 5)
    assert not marked[0].parked  # Track gap resets dwell.


def test_smoothing_capacity_and_untracked():
    estimator = OccupancyEstimator(AISettings(dwell_seconds=1, smoothing_samples=3), capacity=1)
    cars = [detection(1), detection(2, x=200)]
    estimator.update(cars, 0)
    _, estimate = estimator.update(cars, 1)
    assert estimate.parked_count == 2 and estimate.available_estimate == 0
    _, estimate = estimator.update([], 1.2)
    assert estimate.raw_parked_count == 0 and estimate.parked_count == 1
    _, estimate = estimator.update([detection(None)], 1.5)
    assert estimate is None
    with pytest.raises(ValueError):
        estimator.update([], 1)


class Tensor:
    def __init__(self, values):
        self.values = values
    def cpu(self):
        return self
    def tolist(self):
        return self.values


class Boxes:
    xyxy = Tensor([[0, 0, 100, 50]])
    conf = Tensor([0.9])
    cls = Tensor([0])
    id = Tensor([7])
    def __len__(self):
        return 1


def test_detector_response_and_tracking_configuration():
    calls = []
    class Model:
        def track(self, frame, **kwargs):
            calls.append(kwargs)
            return [SimpleNamespace(boxes=Boxes())]
    detector = VehicleDetector.__new__(VehicleDetector)
    detector.model, detector.names, detector.classes, detector.confidence = Model(), {0: "car"}, [0], 0.35
    first, second = detector.track(object()), detector.track(object())
    assert first[0].track_id == second[0].track_id == 7
    assert first[0].box == (0, 0, 100, 50)
    assert all(c["persist"] and c["tracker"] == "bytetrack.yaml" for c in calls)


class Reader:
    fps = 2
    def __init__(self, source, kind):
        self.frames = iter([object(), object(), object()])
        self.closed = False
    def read(self):
        frame = next(self.frames, None)
        return frame is not None, frame
    def close(self):
        self.closed = True


class Detector:
    def __init__(self, config):
        pass
    def track(self, frame):
        return [detection()]


def test_video_time_and_release():
    reader = Reader("", "upload")
    processor = VideoProcessor(config(), reader_factory=lambda *_: reader, detector_factory=Detector)
    frames = []
    processor.run("unused", "upload", 3, Event(), lambda *args: frames.append(args))
    assert reader.closed
    assert [f[0] for f in frames] == [0, 0.5, 1]
    assert frames[-1][2].parked_count == 1


def test_disconnect_releases_reader():
    reader = Reader("", "rtsp")
    reader.frames = iter([object()])
    processor = VideoProcessor(config(), reader_factory=lambda *_: reader, detector_factory=Detector,
                               clock=iter([0, 0, 1]).__next__)
    with pytest.raises(ProcessingError, match="disconnected"):
        processor.run("unused", "rtsp", 3, Event(), lambda *args: None)
    assert reader.closed


def test_stop_releases_reader():
    reader = Reader("", "upload")
    stop = Event()
    processor = VideoProcessor(config(), reader_factory=lambda *_: reader, detector_factory=Detector)
    processor.run("unused", "upload", 3, stop, lambda *args: stop.set())
    assert reader.closed
