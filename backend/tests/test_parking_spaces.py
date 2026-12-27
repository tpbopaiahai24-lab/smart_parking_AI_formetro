from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy.orm import sessionmaker

from app.db.base import utc_now
from app.services.ai.types import Detection
from app.services.ai.parking_spaces.geometry import validate_polygon, bounding_box, polygon_iou
from app.services.ai.parking_spaces.types import SpaceDetection, SpaceObservation, SpaceStatus
from app.services.ai.parking_spaces.segmentation import parse_segments
from app.services.ai.parking_spaces.identification import SpaceIdentifier
from app.services.ai.parking_spaces.association import associated_vehicles
from app.services.ai.parking_spaces.classification import classify_occupancy
from app.services.ai.parking_spaces.smoothing import TemporalSmoother
from app.services.ai.parking_spaces.store import SpaceStore
import app.services.ai.parking_spaces.store as store_module

POLY = ((.1, .1), (.4, .1), (.4, .4), (.1, .4))


def test_geometry():
    assert bounding_box(validate_polygon(POLY)) == (.1, .1, .4, .4)
    assert polygon_iou(POLY, POLY) == pytest.approx(1)
    other = ((.6, .6), (.9, .6), (.9, .9), (.6, .9))
    assert polygon_iou(POLY, other) == 0
    for invalid in [[], [(0, 0), (1, 1), (0, 1), (1, 0)],
                    [(0, 0), (1, 0), (float("nan"), 1)], [(0, 0), (2, 0), (0, 1)]]:
        with pytest.raises(ValueError):
            validate_polygon(invalid)


def test_segment_parser_filters_invalid_and_duplicate():
    tensor = lambda values: SimpleNamespace(cpu=lambda: SimpleNamespace(tolist=lambda: values))
    result = SimpleNamespace(masks=SimpleNamespace(xyn=[POLY, POLY, [(0, 0), (1, 0), (float("nan"), 1)], POLY]),
        boxes=SimpleNamespace(conf=tensor([.9, .8, .9, .1]), cls=tensor([0, 0, 0, 0])))
    parsed = parse_segments(result, 0, .65)
    assert len(parsed) == 1
    assert parsed[0].confidence == .9
    assert parse_segments(SimpleNamespace(masks=None, boxes=None), 0, .65) == []


def test_segment_diagnostics_report_filter_stages():
    tensor = lambda values: SimpleNamespace(cpu=lambda: SimpleNamespace(tolist=lambda: values))
    result = SimpleNamespace(
        masks=SimpleNamespace(xyn=[POLY, POLY, POLY, [(0, 0), (0, 0), (0, 0)], [(2, 0), (0, 1), (1, 1)]]),
        boxes=SimpleNamespace(conf=tensor([.99, .9, .8, .75, .7]), cls=tensor([0, 0, 1, 0, 0])))
    stats = {}
    detections = parse_segments(result, 0, .65, stats)
    assert len(detections) == 1
    assert stats["box_count"] == stats["mask_count"] == 5
    assert stats["accepted"] == 1
    assert stats["rejection_reasons"] == {
        "duplicate_polygon": 1, "wrong_class": 1, "invalid_polygon": 1, "invalid_coordinates": 1}
    assert stats["invalid_polygon_details"]


def test_segment_diagnostics_when_model_returns_no_masks():
    tensor = lambda values: SimpleNamespace(cpu=lambda: SimpleNamespace(tolist=lambda: values))
    stats = {}
    result = SimpleNamespace(masks=None, boxes=SimpleNamespace(conf=tensor([.9])))
    assert parse_segments(result, 0, .65, stats) == []
    assert stats["box_count"] == 1 and stats["rejection_reasons"] == {"missing_masks_or_boxes": 1}


def test_identification_and_association():
    identifier = SpaceIdentifier()
    detection = SpaceDetection(POLY, .9)
    first = identifier.assign([detection])[0][0]
    assert identifier.assign([detection])[0][0] == first
    assert SpaceIdentifier({first: POLY}).assign([detection])[0][0] == first
    assert identifier.assign([detection, detection])[1][0] != first
    moving = Detection(1, "car", .9, (10, 10, 40, 40), False)
    outside = Detection(2, "car", .9, (60, 60, 80, 80), True)
    assert associated_vehicles(POLY, [moving, outside], 100, 100, .25) == [moving]


def test_classification_and_smoothing():
    moving = Detection(1, "car", .9, (10, 10, 40, 40), False)
    parked = Detection(1, "car", .9, (10, 10, 40, 40), True)
    classify = lambda label, vehicles, quality=1: classify_occupancy(.95, label, .95, quality, vehicles, .75)[0]
    assert classify("occupied", [moving]) == SpaceStatus.uncertain
    assert classify("available", [parked]) == SpaceStatus.uncertain
    assert classify("occupied", [parked]) == SpaceStatus.occupied
    assert classify("available", [], .2) == SpaceStatus.uncertain
    assert classify_occupancy(.9, None, None, 1, [], .75)[0] == SpaceStatus.uncertain
    smoother = TemporalSmoother(2)
    assert smoother.update("s", SpaceStatus.available) == SpaceStatus.uncertain
    assert smoother.update("s", SpaceStatus.available) == SpaceStatus.available
    assert smoother.update("s", SpaceStatus.occupied) == SpaceStatus.uncertain
    assert smoother.update("s", SpaceStatus.uncertain) == SpaceStatus.uncertain
    assert smoother.update("s", SpaceStatus.occupied) == SpaceStatus.uncertain


def test_persistence_and_api(client, engine, monkeypatch):
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(store_module, "session_factory", lambda: factory)
    facility = client.post("/api/v1/facilities", json={"name": "Test", "address": "Test"}).json()
    camera = client.post("/api/v1/cameras", json={"facility_id": facility["id"], "name": "A", "camera_type": "fixed"}).json()
    other = client.post("/api/v1/cameras", json={"facility_id": facility["id"], "name": "B", "camera_type": "fixed"}).json()
    base = f"/api/v1/cameras/{camera['id']}/parking-spaces"
    assert client.get(base).json() == []
    assert client.get(base + "/latest").status_code == 404
    sid, run = str(uuid4()), str(uuid4())
    obs = SpaceObservation(sid, POLY, .9, SpaceStatus.occupied, .85, utc_now())
    store = SpaceStore()
    store.save(camera["id"], run, 0, [obs])
    assert store.known(camera["id"])[sid] == POLY
    assert client.get(base + "/latest").json()["spaces"][0]["status"] == "occupied"
    assert client.get(base + f"/{sid}/occupancy").status_code == 200
    assert client.get(base + f"/{sid}/history").json()["total"] == 1
    assert client.get(f"/api/v1/cameras/{other['id']}/parking-spaces/{sid}/occupancy").status_code == 404
    assert client.get(base + "/status").json()["status"] == "idle"
    assert client.get("/api/v1/parking-spaces/model-status").status_code == 200
    store.save(camera["id"], run, 1, [])
    assert client.get(base).json() == []
    assert client.get(base + f"/{sid}/history").json()["total"] == 1
