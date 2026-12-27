import json
from types import SimpleNamespace
import pytest
from training.parking_spaces.cli import read_coco, split_groups, rectangle, convert_polygon, prepare


def test_conversion_and_grouped_split(tmp_path):
    Image = pytest.importorskip("PIL.Image")
    paths = []
    for i in range(3):
        name = f"camera{i}.jpg"
        Image.new("RGB", (100, 100), "gray").save(tmp_path / name)
        data = {"categories": [{"id": 0, "name": "empty"}, {"id": 1, "name": "occupied"}],
                "images": [{"id": 0, "file_name": name, "width": 100, "height": 100,
                            "dataset": "pklot", "subset": f"camera{i}", "annotationsRectangle": [10, 10, 80, 80]}],
                "annotations": [{"image_id": 0, "category_id": j,
                    "segmentation": [[15 + j * 35, 15, 40 + j * 35, 15, 40 + j * 35, 45, 15 + j * 35, 45]]}
                    for j in range(2)]}
        path = tmp_path / f"spots{i}.json"
        path.write_text(json.dumps(data))
        paths.append(path)
    images, anns = read_coco(paths)
    assert len(images) == 3 and len(anns) == 3
    scene_map = {f"pklot/camera{i}": f"site{i}" for i in range(3)}
    scene_file = tmp_path / "scenes.json"
    scene_file.write_text(json.dumps(scene_map))
    splits = split_groups(images, 42, scene_map=scene_map)
    assert set(splits.values()) == {"train", "val", "test"}
    output = tmp_path / "prepared"
    prepare(SimpleNamespace(coco=paths, images=tmp_path, output=output, seed=42,
                            test_dataset=None, val_dataset=None, scene_map=scene_file))
    assert (output / "data.yaml").is_file()
    for split in ("train", "val", "test"):
        assert len(list((output / "labels" / split).glob("*.txt"))) == 1
        assert len(list((output / "classification" / split / "available").glob("*.jpg"))) == 1
        assert len(list((output / "classification" / split / "occupied").glob("*.jpg"))) == 1
    with pytest.raises(ValueError):
        prepare(SimpleNamespace(coco=paths, images=tmp_path, output=output, seed=42,
                                test_dataset=None, val_dataset=None, scene_map=scene_file))


def test_roi_validation():
    with pytest.raises(ValueError):
        rectangle({"width": 100, "height": 100, "annotationsRectangle": [90, 0, 20, 20]})
    with pytest.raises(ValueError):
        convert_polygon({"segmentation": [[1, 2, 3], [4, 5, 6]]}, (0, 0, 100, 100))
    assert convert_polygon({"segmentation": [[1, 1, 5, 1, 5, 5, 1, 5]]}, (10, 10, 90, 90)) is None
