from types import SimpleNamespace
import json
from uuid import uuid4

import pytest
from app.db.models import Facility
from app.db.recordings import Recording
from app.services import parking_diagnostics as d

POLY = [(0.1, 0.1), (0.4, 0.1), (0.4, 0.4), (0.1, 0.4)]


def test_histogram_and_candidate_rejections():
    tensor = lambda values: SimpleNamespace(cpu=lambda: SimpleNamespace(tolist=lambda: values))
    class Result:
        def __init__(self, indices):
            self.indices = indices
            self.boxes = SimpleNamespace(conf=tensor([.9 if i == 0 else .8 for i in indices]),
                cls=tensor([0 for _ in indices]), xyxy=tensor([[1, 1, 40, 40] for _ in indices]))
            self.masks = SimpleNamespace(xyn=[POLY for _ in indices])
        def __getitem__(self, index):
            return Result([self.indices[index]])
    rows, stats = d.candidate_rows(Result([0, 1]), SimpleNamespace(class_id=0), .65)
    assert stats["accepted"] == 1
    assert rows[0]["accepted"] and rows[1]["reasons"] == ["duplicate_polygon"]
    assert sum(d.histogram([0, .1, .99, 1])) == 4


def test_sampled_comparison_keeps_production_threshold(tmp_path, monkeypatch):
    cv2 = pytest.importorskip("cv2")
    np = pytest.importorskip("numpy")
    source = tmp_path / "clip.avi"
    writer = cv2.VideoWriter(str(source), cv2.VideoWriter_fourcc(*"MJPG"), 10, (64, 48))
    if not writer.isOpened():
        pytest.skip("MJPG encoder unavailable")
    for _ in range(21):
        writer.write(np.zeros((48, 64, 3), dtype=np.uint8))
    writer.release()
    config = SimpleNamespace(classifier_path=None, detection_threshold=.65)
    model = SimpleNamespace(overrides={"imgsz": 640}, task="segment", names={0: "parking_space"},
        model=SimpleNamespace(model=["Segment"]), ckpt={"train_args": {"imgsz": 640, "epochs": 10}})
    monkeypatch.setattr(d, "space_settings", lambda: config)
    monkeypatch.setattr(d, "ParkingSpaceDetector", lambda _: SimpleNamespace(model=model, class_id=0))
    calls = []
    def inspect(detector, frame, confidence, size):
        calls.append((confidence, size))
        return {"stats": {"box_count": 0, "accepted": 0, "confidence_scores": [], "rejection_reasons": {}},
                "candidates": []}
    monkeypatch.setattr(d, "inspect_frame", inspect)
    report = d.run_diagnostics(source, tmp_path / "output", interval=.1, max_frames=3)
    assert report["sampled_frames"] == 3
    assert report["effective_interval_seconds"] == pytest.approx(1)
    assert calls[:3] == [(.65, 640), (.65, 1280), (.1, 1280)]
    assert (tmp_path / "output/frame_0.jpg").is_file()
    assert json.loads((tmp_path / "output/report.json").read_text())["model"]["production_threshold"] == .65
    with pytest.raises(ValueError, match="new or empty"):
        d.run_diagnostics(source, tmp_path / "output")


def test_diagnostics_api_opt_in(client, db_session, monkeypatch):
    facility = Facility(name="Diagnostics", address="Test")
    db_session.add(facility)
    db_session.flush()
    rid = str(uuid4())
    db_session.add(Recording(id=rid, facility_id=facility.id, filename="clip.mp4", extension=".mp4",
        size_bytes=10, fps=30, frame_count=10, width=64, height=48))
    db_session.commit()
    monkeypatch.setenv("RECORDING_DIAGNOSTICS_ENABLED", "false")
    assert client.get("/api/v1/recordings/diagnostics/settings").json() == {"enabled": False}
    assert client.post(f"/api/v1/recordings/{rid}/diagnostics").status_code == 404
    monkeypatch.setenv("RECORDING_DIAGNOSTICS_ENABLED", "true")
    assert client.get(f"/api/v1/recordings/{rid}/diagnostics").json()["status"] == "idle"
    monkeypatch.setattr(d.jobs, "start", lambda *_: True)
    assert client.post(f"/api/v1/recordings/{rid}/diagnostics?interval=0").status_code == 422
    assert client.post(f"/api/v1/recordings/{rid}/diagnostics?interval=2").status_code == 202
