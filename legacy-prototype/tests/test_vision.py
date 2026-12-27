import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "vision"))
cv2 = pytest.importorskip("cv2")
import synth  # noqa: E402
from classical import ReferenceDiffClassifier  # noqa: E402
from detector import Detection  # noqa: E402
from mapper import assign  # noqa: E402
from monitor import Monitor  # noqa: E402
from slots import SlotMap  # noqa: E402
from temporal import Debouncer  # noqa: E402


def det_in_slot(slots, i, cls="car", conf=0.9):
    x, y = slots.polys[i][0]
    return Detection((x + 8, y + 6, x + 180, y + 124), cls, conf)


def test_slot_map_roundtrip(tmp_path):
    s = synth.default_slots()
    s.H = np.eye(3)
    p = tmp_path / "s.json"
    s.save(p)
    s2 = SlotMap.load(p)
    assert s2.labels == s.labels and len(s2) == 10 and s2.to_floor((5, 7)) == (5.0, 7.0)


def test_vehicle_assigned_to_correct_slot():
    s = synth.default_slots()
    occ, transit = assign([det_in_slot(s, 3), det_in_slot(s, 7)], s)
    assert [i for i, o in enumerate(occ) if o] == [3, 7] and not transit


def test_duplicate_detection_does_not_fill_two_slots():
    s = synth.default_slots()
    occ, transit = assign([det_in_slot(s, 2), det_in_slot(s, 2, "truck", 0.4)], s)
    assert sum(o is not None for o in occ) == 1 and transit == []


def test_extra_box_inside_taken_bay_is_not_transit():
    s = synth.default_slots()
    x, y = s.polys[4][0]
    extra = Detection((x + 60, y + 60, x + 120, y + 124), "car", 0.5)
    occ, transit = assign([det_in_slot(s, 4), extra], s)
    assert occ[4] is not None and transit == []


def test_vehicle_in_aisle_is_transit_with_floor_position():
    s = synth.default_slots()
    s.H = np.array([[60 / 1280, 0, 0], [0, 40 / 720, 0], [0, 0, 1]])
    occ, transit = assign([Detection((400, 270, 580, 390), "car", 0.8)], s)
    assert all(o is None for o in occ) and len(transit) == 1
    x, y = transit[0]["floor_xy"]
    assert 22 < x < 24 and 21 < y < 22          # pixel (490, 390) is about (23.0 m, 21.7 m)


def test_debouncer_needs_consecutive_frames():
    d = Debouncer(1, 3)
    assert d.update([True]) == [] and d.update([True]) == []
    assert d.update([False]) == []                        # streak broken
    d.update([True]); d.update([True])
    assert d.update([True]) == [0] and d.state == [True]


def test_classical_detects_vehicles_and_ignores_lighting():
    rng = np.random.default_rng(1)
    s = synth.default_slots()
    bg = synth.background(rng, s)
    clf = ReferenceDiffClassifier(synth.scene(s, [False] * 10, rng, bg=bg), s)
    truth = [True, False, True, True, False, False, True, False, False, True]
    for b in (0.8, 1.0, 1.2):
        pred, _ = clf.occupied(synth.scene(s, truth, rng, brightness=b, bg=bg))
        assert pred == truth


class FakeDetector:
    """Stands in for YOLO so the pipeline logic can be tested without model weights."""

    def __init__(self, slots, occupied):
        self.slots, self.occupied = slots, occupied

    def detect(self, frame):
        return [det_in_slot(self.slots, i) for i in self.occupied]


def test_monitor_reports_changes_after_debounce():
    s = synth.default_slots()
    det = FakeDetector(s, [1])
    mon = Monitor(s, "yolo", det, debounce=2)
    frame = np.zeros((720, 1280, 3), np.uint8)
    assert mon.step(frame)["changed"] == []
    assert mon.step(frame)["changed"] == [1]
    det.occupied = []
    mon.step(frame)
    assert mon.step(frame)["changed"] == [1] and mon.deb.state[1] is False


def test_hybrid_catches_vehicle_yolo_misses():
    rng = np.random.default_rng(2)
    s = synth.default_slots()
    bg = synth.background(rng, s)
    ref = synth.scene(s, [False] * 10, rng, bg=bg)
    frame = synth.scene(s, [False, False, True] + [False] * 7, rng, bg=bg)
    mon = Monitor(s, "hybrid", FakeDetector(s, []), ref, debounce=1)       # YOLO sees nothing
    assert mon.step(frame)["state"][2] is True


@pytest.fixture()
def client(tmp_path):
    os.environ["PARKING_DB"] = str(tmp_path / "t.db")
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    import app as parking
    parking.DB_PATH = os.environ["PARKING_DB"]
    parking.init_db(reset=True)
    return parking.app.test_client()


def test_camera_event_api(client):
    assert client.post("/api/camera/event", json={"slot_id": 1, "event": "arrived", "confidence": 0.9, "x": 4.5, "y": 6.0}).status_code == 201
    assert client.post("/api/camera/event", json={"slot_id": 1, "event": "exploded"}).status_code == 400
    assert client.post("/api/camera/event", json={"slot_id": 9999, "event": "left"}).status_code == 404
    ev = client.get("/api/camera/events?facility=1").get_json()
    assert ev[0]["slot"] == "F1-A1" and ev[0]["event"] == "arrived" and ev[0]["x"] == 4.5
