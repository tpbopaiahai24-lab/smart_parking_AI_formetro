"""Download the optional vehicle models into backend/models. Run once: python tools/get_models.py

yolox_s.onnx   finds vehicles in photos and recordings (Apache-2.0, 34 MB)
yolo11n.pt     live camera processing with Ultralytics (AGPL-3.0, 5 MB; needs requirements-ai.txt). Add --live.
The bay-occupancy model needs no download: it is already in app/assets.
"""
import hashlib
import sys
import urllib.request
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[1] / "models"
MODELS = {
    "yolox_s.onnx": ("https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_s.onnx",
                     "c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063"),
    "yolo11n.pt": ("https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt", "0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1"),
}


def fetch(name):
    url, expected = MODELS[name]
    target = FOLDER / name
    if target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest() == expected:
        print(f"{name}: already present")
        return
    FOLDER.mkdir(exist_ok=True)
    print(f"{name}: downloading...")
    with urllib.request.urlopen(url, timeout=120) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != expected:
        raise SystemExit(f"{name}: the download does not match the expected file, so it was not saved.")
    target.write_bytes(data)
    print(f"{name}: saved ({len(data) // 1048576} MB)")


if __name__ == "__main__":
    fetch("yolox_s.onnx")
    if "--live" in sys.argv:
        fetch("yolo11n.pt")
