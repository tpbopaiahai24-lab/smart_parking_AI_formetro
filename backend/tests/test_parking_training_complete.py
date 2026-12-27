import json
from types import SimpleNamespace
import sys

import pytest

from training.parking_spaces.audit import audit
from training.parking_spaces.cli import split_groups, model_for, check_checkpoints
from training.parking_spaces.reporting import classification_metrics
from app.services.ai.parking_spaces.config import SpaceSettings
from app.services.ai.parking_spaces.detection import ParkingSpaceDetector
from app.services.ai.parking_spaces.classification import BayVisualClassifier, classify_occupancy
from app.services.ai.parking_spaces.types import SpaceStatus


def test_audit_reports_invalid_and_missing_samples(tmp_path):
    from PIL import Image
    Image.new("RGB", (100, 100)).save(tmp_path / "good.jpg")
    Image.new("RGB", (100, 100)).save(tmp_path / "bad.jpg")
    images = [{"id": i, "file_name": name, "width": 100, "height": 100,
               "dataset": "test", "subset": "camera"}
              for i, name in enumerate(["good.jpg", "bad.jpg", "missing.jpg", "empty.jpg"])]
    Image.new("RGB", (100, 100)).save(tmp_path / "empty.jpg")
    data = {"images": images, "categories": [{"id": 0, "name": "empty"}],
            "annotations": [
                {"image_id": 0, "category_id": 0, "segmentation": [[10, 10, 40, 10, 40, 40, 10, 40]]},
                {"image_id": 1, "category_id": 0, "segmentation": [[0, 0, 200, 0, 50, 50]]},
                {"image_id": 99, "category_id": 0, "segmentation": []}]}
    path = tmp_path / "spots.json"
    path.write_text(json.dumps(data))
    valid, report = audit([path], tmp_path)
    assert len(valid) == 1
    assert report["excluded_image_reasons"] == {"invalid_annotation": 1,
        "missing_or_invalid_image_path": 1, "missing_annotations": 1}
    assert report["annotation_exclusion_reasons"]["invalid_polygon"] == 1
    assert report["structural_issues"][0]["reason"] == "unknown_annotation_reference"


def test_shared_scene_views_never_cross_splits():
    images = {i: {"dataset": "pklot", "subset": subset}
              for i, subset in enumerate(["a1", "a2", "b", "c"])}
    mapping = {"pklot/a1": "lot-a", "pklot/a2": "lot-a", "pklot/b": "lot-b", "pklot/c": "lot-c"}
    splits = split_groups(images, 42, scene_map=mapping)
    assert splits[("pklot", "a1")] == splits[("pklot", "a2")]
    with pytest.raises(ValueError, match="Missing scene"):
        split_groups(images, 42, scene_map={})
    with pytest.raises(ValueError, match="independent scenes"):
        split_groups(images, 42)


def test_missing_weights_and_task_validation(tmp_path, monkeypatch):
    missing = str(tmp_path / "missing.pt")
    config = SpaceSettings(model_path=missing, classifier_path=missing)
    with pytest.raises(ValueError, match="unavailable"):
        ParkingSpaceDetector(config)
    with pytest.raises(ValueError, match="unavailable"):
        BayVisualClassifier(config)
    with pytest.raises(ValueError, match="Local weights"):
        model_for(missing, "segment")
    path = tmp_path / "model.pt"
    path.write_bytes(b"mock checkpoint")
    fake = SimpleNamespace(task="segment", names={0: "parking_space"})
    monkeypatch.setitem(sys.modules, "ultralytics", SimpleNamespace(YOLO=lambda _: fake))
    config = SpaceSettings(model_path=str(path), classifier_path=str(path))
    assert ParkingSpaceDetector(config).class_id == 0
    with pytest.raises(ValueError, match="classification"):
        BayVisualClassifier(config)
    fake.task, fake.names = "classify", {0: "available", 1: "occupied"}
    assert BayVisualClassifier(config).names[0] == "available"
    fake.names = {0: "car", 1: "truck"}
    with pytest.raises(ValueError, match="available and occupied"):
        BayVisualClassifier(config)


def test_threshold_and_metrics():
    assert classify_occupancy(.9, "available", .74, 1, [], .75)[0] == SpaceStatus.uncertain
    assert classify_occupancy(.9, "available", .75, 1, [], .75)[0] == SpaceStatus.available
    assert classify_occupancy(.9, "available", float("nan"), 1, [], .75)[0] == SpaceStatus.uncertain
    result = classification_metrics([[3, 1], [2, 4]], ["available", "occupied"])
    assert result["accuracy"] == .7
    assert result["per_class"]["available"]["precision"] == pytest.approx(.6)
    assert result["per_class"]["available"]["recall"] == .75
