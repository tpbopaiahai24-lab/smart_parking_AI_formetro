"""Check a running SmartPark API from start to finish:  python tools/smoke_test.py

Uploads a photo and a video, marks bays, analyses them, imports a small table, reads the results, and removes the files.
It leaves one facility named "SMOKE TEST" behind.
"""
import json
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = "http://127.0.0.1:8000/api/v1/"
PHOTO = Path(__file__).resolve().parents[2] / "docs" / "images" / "bay-editor.jpg"


def call(path, method="GET", body=None):
    raw = isinstance(body, bytes)
    request = urllib.request.Request(BASE + path, body if raw or body is None else json.dumps(body).encode(), method=method,
        headers={"Content-Type": "application/octet-stream" if raw else "application/json", "X-Privacy-Consent": "true"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            data = response.read()
            return json.loads(data) if data and "json" in response.headers.get("Content-Type", "") else data
    except urllib.error.HTTPError as error:
        sys.exit(f"FAILED {method} {path}: {error.code} {error.read().decode(errors='replace')}")


def video():
    import cv2
    import numpy as np
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "clip.avi"
        writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (320, 240))
        for i in range(40):
            writer.write(np.full((240, 320, 3), 90 + i, np.uint8))
        writer.release()
        return path.read_bytes()


def main():
    name = "SMOKE TEST " + str(int(time.time()))
    facility = call("facilities", "POST", {"name": name, "address": "Automatic check"})["id"]
    bays = {"bays": [{"label": f"T-{i + 1}", "polygon": [[.1 + i * .2, .3], [.28 + i * .2, .3], [.28 + i * .2, .6], [.1 + i * .2, .6]]} for i in range(4)]}
    for label, data, frames in (("photo", PHOTO.read_bytes(), 1), ("video", video(), 4)):
        rid = call(f"recordings?facility_id={facility}&filename={urllib.parse.quote('कार park ' + label)}", "POST", data)["id"]
        call(f"recordings/{rid}/bays", "PUT", bays)
        call(f"recordings/{rid}/start", "POST")
        for _ in range(120):
            row = call(f"recordings/{rid}")
            if row["status"] in ("completed", "error"):
                break
            time.sleep(.5)
        assert row["status"] == "completed", row["error"] or row["status"]
        assert row["sampled_frames"] == frames and row["total_spaces"] == 4, row
        assert len(call(f"recordings/{rid}/frames/0/image")) > 1000
        assert len(call(f"recordings/{rid}/timeline")["points"]) == frames
        call(f"recordings/{rid}", "DELETE")
        print(f"{label}: analysed {frames} picture(s), 4 bays, vehicles seen: {row['vehicle_count']}")
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    table = "Date Time,Occupied,Total\n" + "\n".join(f"{now - timedelta(minutes=30 * i):%d/%m/%Y %H:%M},{i % 40},50" for i in range(400))
    saved = call(f"data-import?facility_id={facility}&save=true&timezone=Asia/Kolkata", "POST", table.encode())
    assert saved["saved"] and saved["snapshots"] >= 380, saved
    assert call(f"analytics/facilities/{facility}/heatmap?timezone=Asia/Kolkata")["observations"] >= 380
    print(f"import: {saved['snapshots']} moments")
    print("ALL CHECKS PASSED")


if __name__ == "__main__":
    main()
