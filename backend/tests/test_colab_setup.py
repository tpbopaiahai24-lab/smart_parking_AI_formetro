import json
from io import BytesIO
import tarfile
from pathlib import Path

from training.parking_spaces.colab_setup import (
    find_archives, suggested_archives, extract_spots, suggested_scenes,
)


def test_colab_archive_discovery_and_scene_suggestions(tmp_path):
    images = [
        {"id": 1, "file_name": "a.jpg", "dataset": "pklot", "subset": "ufpr04"},
        {"id": 2, "file_name": "b.jpg", "dataset": "pklot", "subset": "ufpr05"},
        {"id": 3, "file_name": "c.jpg", "dataset": "pklot", "subset": "pucpr"},
        {"id": 4, "file_name": "d.jpg", "dataset": "cnrpark-ext", "subset": "cam1"},
    ]
    payload = json.dumps({"images": images, "annotations": [],
                          "categories": [{"id": 0, "name": "empty"}]}).encode()
    base = tmp_path / "annotations/original/spots/PKLot"
    base.mkdir(parents=True)
    for name in ("ufpr04", "pucpr"):
        with tarfile.open(base / f"{name}_spots.tar.xz", "w:xz") as archive:
            item = tarfile.TarInfo("spots.json")
            item.size = len(payload)
            archive.addfile(item, BytesIO(payload))
    assert len(find_archives(tmp_path)) == 2
    assert len(suggested_archives(tmp_path)) == 2
    files = extract_spots(suggested_archives(tmp_path)[:1], tmp_path / "out")
    scenes = suggested_scenes(files)
    assert scenes["pklot/ufpr04"] == scenes["pklot/ufpr05"]
    assert len(set(scenes.values())) == 3
