"""Opt-in structural smoke test. Random weights are never trained or deployed."""
import os
from importlib.metadata import distribution
from pathlib import Path

import pytest


@pytest.mark.skipif(os.getenv("RUN_PARKING_CHECKPOINT_SMOKE") != "1",
                    reason="Opt-in CPU test builds untrained YOLO architectures")
def test_real_checkpoint_roundtrip(tmp_path):
    import numpy as np
    import torch
    import yaml
    from ultralytics import YOLO
    from app.services.ai.parking_spaces.config import SpaceSettings
    from app.services.ai.parking_spaces.detection import ParkingSpaceDetector
    from app.services.ai.parking_spaces.classification import BayVisualClassifier

    torch.set_num_threads(2)
    package = distribution("ultralytics")
    for task, classes, filename in [
        ("seg", ["parking_space"], "segment.pt"),
        ("cls", ["available", "occupied"], "classify.pt"),
    ]:
        original = Path(package.locate_file(f"ultralytics/cfg/models/11/yolo11-{task}.yaml"))
        cfg = yaml.safe_load(original.read_text(encoding="utf-8"))
        cfg["nc"], cfg["scale"] = len(classes), "n"
        config_file = tmp_path / f"yolo11n-{task}.yaml"
        config_file.write_text(yaml.safe_dump(cfg), encoding="utf-8")
        model = YOLO(str(config_file))
        model.model.names = dict(enumerate(classes))
        model.save(str(tmp_path / filename))

    config = SpaceSettings(model_path=str(tmp_path / "segment.pt"),
                           classifier_path=str(tmp_path / "classify.pt"))
    detector, classifier = ParkingSpaceDetector(config), BayVisualClassifier(config)
    frame = np.zeros((128, 128, 3), dtype=np.uint8)
    assert isinstance(detector.detect(frame), list)
    label, confidence = classifier.classify(frame, (0, 0, 1, 1))
    assert label in ("available", "occupied") and 0 <= confidence <= 1
