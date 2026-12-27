import io
import json
import tarfile
from PIL import Image
from training.parking_spaces import colab_download as dl


def test_starter_download_with_mock_upstream(tmp_path, monkeypatch):
    entries = [{"path": f"annotations/original/spots/{folder}/{name}.tar.xz",
                "download_url": f"archive:{i}"}
               for i, (folder, name) in enumerate([
                   ("PKLot", "ufpr04_spots"), ("PKLot", "pucpr_spots"),
                   ("CNRPark-EXT", "camera1_spots")])]
    archives = []
    for i in range(3):
        data = {"images": [{"id": 0, "file_name": f"scene{i}/frame.jpg",
                             "dataset": "pklot" if i < 2 else "cnrpark-ext",
                             "subset": ["ufpr04", "pucpr", "cam1"][i]}],
                "categories": [{"id": 0, "name": "empty"}],
                "annotations": [{"image_id": 0, "category_id": 0}]}
        content = json.dumps(data).encode()
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:xz") as tar:
            item = tarfile.TarInfo("spots.json")
            item.size = len(content)
            tar.addfile(item, io.BytesIO(content))
        archives.append(buf.getvalue())
    image = io.BytesIO()
    Image.new("RGB", (8, 8)).save(image, format="JPEG")
    def fetch(url):
        if url.startswith("archive:"):
            return archives[int(url.split(":")[1])]
        return image.getvalue()
    monkeypatch.setattr(dl, "list_archives", lambda: entries)
    monkeypatch.setattr(dl, "fetch", fetch)
    root, coco = dl.download_starter(tmp_path / "starter", per_scene=1)
    assert len(coco) == 3
    assert len(list((root / "images").glob("*.jpg"))) == 3
    assert dl.download_starter(root, per_scene=1) == (root, coco)
