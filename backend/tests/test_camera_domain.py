from pathlib import Path
import json
import pytest
from PIL import Image

from training.parking_spaces.camera_frames import fingerprint, extract
from training.parking_spaces.camera_annotations import AnnotationEditor
from training.parking_spaces.camera_annotations import annotate
from training.parking_spaces.camera_dataset import load_dataset, make_split, verify_split
from training.parking_spaces.camera_evaluation import (
    segmentation_metrics, match_predictions, occupancy_report, evaluate,
)
import training.parking_spaces.camera_evaluation as evaluation

POLY = ((.1, .1), (.4, .1), (.4, .4), (.1, .4))


def dataset(root, session="s1", camera="c1", video="a"):
    root.mkdir()
    image = root / "frame.png"
    Image.new("RGB", (100, 100), "gray").save(image)
    frame = {"id": 1, "file_name": "frame.png", "frame_number": 0, "timestamp_seconds": 0,
             "width": 100, "height": 100, "image_sha256": fingerprint(image)}
    (root / "frames.json").write_text(json.dumps({"session_id": session, "camera_id": camera,
        "video_sha256": video * 64, "frames": [frame]}))
    editor = AnnotationEditor(root)
    editor.put(1, POLY, "available")
    editor.reviewed.add(1)
    editor.save()
    return root


def test_annotation_roundtrip_and_validation(tmp_path):
    root = dataset(tmp_path / "data")
    loaded = load_dataset(root)
    assert loaded["annotations"][1][0]["occupancy"] == "available"
    editor = AnnotationEditor(root)
    editor.put(1, POLY, "occupied", 0)
    assert 1 not in editor.reviewed
    editor.save()
    with pytest.raises(ValueError, match="Review every frame"):
        load_dataset(root)
    with pytest.raises(ValueError):
        editor.put(1, ((0, 0), (1, 1), (0, 1), (1, 0)), "available")
    editor.delete(1, 0)
    editor.reviewed.add(1)
    editor.save()
    assert not load_dataset(root)["annotations"].get(1)


def test_explicit_review_persists_and_preserves_polygons(tmp_path):
    root = dataset(tmp_path / "data")
    editor = AnnotationEditor(root)
    editor.put(1, POLY, "occupied", 0)
    editor.save()
    with pytest.raises(ValueError, match="frame.png"):
        load_dataset(root)
    reopened = AnnotationEditor(root)
    assert not reopened.reviewed
    reopened.mark_reviewed(1)
    saved = load_dataset(root)
    assert saved["reviewed"] == {1}
    assert saved["annotations"][1][0]["occupancy"] == "occupied"
    assert saved["annotations"][1][0]["polygon"] == POLY


def test_review_ui_saves_empty_frame_without_automatically_reviewing(tmp_path, monkeypatch):
    cv2 = pytest.importorskip("cv2")
    root = dataset(tmp_path / "data")
    manifest = json.loads((root / "frames.json").read_text())
    Image.new("RGB", (100, 100), "red").save(root / "empty.png")
    second = dict(manifest["frames"][0], id=2, frame_number=1, file_name="empty.png",
                  image_sha256=fingerprint(root / "empty.png"))
    manifest["frames"].append(second)
    (root / "frames.json").write_text(json.dumps(manifest))
    coco = json.loads((root / "annotations.json").read_text())
    coco["images"].append(second)
    coco["reviewed_image_ids"] = []
    (root / "annotations.json").write_text(json.dumps(coco))
    with pytest.raises(ValueError, match=r"empty.png, frame.png"):
        load_dataset(root)
    keys = iter([ord("r"), ord("]"), ord("r"), ord("q")])
    displayed = []
    original_put = cv2.putText
    def put_text(image, text, *args):
        displayed.append(text)
        return original_put(image, text, *args)
    def wait_key(_):
        key = next(keys)
        if key == ord("]"):
            assert AnnotationEditor(root).reviewed == {1}
        if key == ord("q"):
            assert AnnotationEditor(root).reviewed == {1, 2}
        return key
    for name in ("namedWindow", "setMouseCallback", "imshow", "destroyWindow"):
        monkeypatch.setattr(cv2, name, lambda *args: None)
    monkeypatch.setattr(cv2, "putText", put_text)
    monkeypatch.setattr(cv2, "waitKey", wait_key)
    annotate(root)
    saved = load_dataset(root)
    assert saved["reviewed"] == {1, 2}
    assert len(saved["annotations"][1]) == 1
    assert not saved["annotations"].get(2)
    assert any("UNREVIEWED" in text for text in displayed)
    assert any("REVIEWED" in text and "UNREVIEWED" not in text for text in displayed)


def test_image_fingerprint_and_label_validation(tmp_path):
    root = dataset(tmp_path / "data")
    ann = json.loads((root / "annotations.json").read_text())
    ann["annotations"][0]["occupancy"] = "invalid"
    (root / "annotations.json").write_text(json.dumps(ann))
    with pytest.raises(ValueError, match="occupancy"):
        load_dataset(root)
    Image.new("RGB", (100, 100), "red").save(root / "frame.png")
    with pytest.raises(ValueError, match="fingerprint"):
        load_dataset(root)


def test_group_splits_do_not_leak(tmp_path):
    roots = [dataset(tmp_path / str(i), f"s{i}", f"c{i}", str(i)) for i in range(3)]
    data = [load_dataset(r) for r in roots]
    split = make_split(data)
    verify_split(data, split)
    assert set(split["splits"].values()) == {"train", "val", "test"}
    with pytest.raises(ValueError, match="three independent"):
        make_split(data[:1])
    data[1]["session"] = data[0]["session"]
    with pytest.raises(ValueError, match="leakage"):
        verify_split(data, split)
    data[1]["session"] = "s1"
    data[1]["camera"] = data[0]["camera"]
    with pytest.raises(ValueError, match="three independent"):
        make_split(data, group_by="camera")


def test_polygon_metrics_and_abstentions():
    gt = {"a": [POLY], "b": [POLY]}
    pred = {"a": [{"polygon": POLY, "confidence": .9},
                  {"polygon": POLY, "confidence": .8}], "b": []}
    metrics = segmentation_metrics(gt, pred)
    assert metrics["true_positives"] == 1 and metrics["false_positives"] == 1
    assert metrics["missed_bays"] == 1 and metrics["recall"] == .5
    assert metrics["mean_matched_polygon_iou"] == pytest.approx(1)
    assert segmentation_metrics({"a": [POLY]}, {"a": pred["a"][:1]})["polygon_map50_95"] == pytest.approx(1)
    assert segmentation_metrics({}, {})["polygon_ap50"] is None
    assert segmentation_metrics(gt, pred, .85)["predictions"] == 1
    occ = occupancy_report([("available", "available", .9), ("occupied", "available", .5),
                            ("uncertain", "occupied", .9)], .75)
    assert occ["accepted"] == 1 and occ["abstained"] == 1 and occ["accuracy_when_accepted"] == 1


def test_evaluation_writes_reports_with_mock_model(tmp_path, monkeypatch):
    pytest.importorskip("cv2")
    root = dataset(tmp_path / "data")
    weights = tmp_path / "mock.pt"
    weights.write_bytes(b"test-only")
    monkeypatch.setattr(evaluation, "ParkingSpaceDetector", lambda config: object())
    def predict(_, frame, floor):
        stats = {"box_count": 1, "confidence_scores": [.9], "rejection_reasons": {}}
        return [{"polygon": POLY, "confidence": .9}], stats
    monkeypatch.setattr(evaluation, "predict_frame", predict)
    report = evaluate([root], weights, None, .001, [.1, .65], tmp_path / "report")
    assert report["production"]["recall"] == 1
    assert report["occupancy"] is None
    assert (tmp_path / "report/metrics.json").is_file()
    assert (tmp_path / "report/report.md").is_file()


def test_extract_preserves_video_and_resolution(tmp_path):
    cv2 = pytest.importorskip("cv2")
    np = pytest.importorskip("numpy")
    video = tmp_path / "source.avi"
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"MJPG"), 10, (64, 48))
    if not writer.isOpened():
        pytest.skip("MJPG encoder unavailable")
    for _ in range(5):
        writer.write(np.zeros((48, 64, 3), dtype=np.uint8))
    writer.release()
    before = fingerprint(video)
    result = extract(video, tmp_path / "frames", "session", "camera", 3)
    assert fingerprint(video) == before == result["video_sha256"]
    assert [f["frame_number"] for f in result["frames"]] == [0, 2, 4]
    assert all((f["width"], f["height"]) == (64, 48) for f in result["frames"])
