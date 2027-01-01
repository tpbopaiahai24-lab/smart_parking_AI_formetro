"""Uploads in many formats, marked bays and the bundled occupancy model."""
import io
import shutil
import subprocess
import pytest
from sqlalchemy.orm import sessionmaker
from app.api import recordings as api
from app.db.layouts import OccupancySnapshot
from app.db.models import Camera, Facility, OccupancyRecord, ParkingSlot, ParkingZone
from app.services import media, recorded_video as video, vehicle_finder

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")
Image = pytest.importorskip("PIL.Image")


def picture(width=320, height=240):
    rng = np.random.default_rng(1)
    return Image.fromarray(np.clip(rng.normal(110, 6, (height, width, 3)), 0, 255).astype("uint8"))


def encode(fmt, **options):
    out = io.BytesIO()
    picture().save(out, fmt, **options)
    return out.getvalue()


@pytest.fixture
def site(tmp_path, monkeypatch, db_session, engine):
    facility = Facility(name="Any media", address="Test")
    db_session.add(facility)
    db_session.flush()
    camera = Camera(facility_id=facility.id, name="Gate", camera_type="fixed")
    zone = ParkingZone(facility_id=facility.id, name="North", floor="G")
    db_session.add_all([camera, zone])
    db_session.flush()
    db_session.add(ParkingSlot(zone_id=zone.id, slot_code="A-01", vehicle_type="car"))
    db_session.commit()
    config = video.RecordingConfig(tmp_path / "storage", 20 * 1024 * 1024, .5, 1, 10)
    monkeypatch.setattr(api, "recording_config", lambda: config)
    monkeypatch.setattr(video, "session_factory", lambda: sessionmaker(bind=engine, expire_on_commit=False))
    monkeypatch.setattr(vehicle_finder, "available", lambda: False)
    monkeypatch.setattr(api.worker, "start", lambda *_: True)
    return facility.id, camera.id, config


def send(client, facility, name, data, **extra):
    return client.post("/api/v1/recordings", params={"facility_id": facility, "filename": name, **extra}, content=data,
                       headers={"Content-Type": "application/octet-stream"})


BAYS = {"bays": [{"label": "A-01", "polygon": [[.1, .1], [.4, .1], [.4, .6], [.1, .6]]},
                 {"label": "A-02", "polygon": [[.5, .1], [.8, .1], [.8, .6], [.5, .6]]}]}


@pytest.mark.parametrize("fmt,options,extension", [
    ("JPEG", {}, ".jpg"), ("PNG", {}, ".png"), ("WEBP", {}, ".webp"), ("BMP", {}, ".bmp"), ("TIFF", {}, ".tif"),
    ("GIF", {}, ".gif"), ("JPEG2000", {}, ".jp2"), ("HEIF", {}, ".heic"), ("AVIF", {}, ".avif")])
def test_photo_formats_with_a_wrong_extension(client, site, fmt, options, extension):
    if fmt in ("HEIF", "AVIF"):
        pillow_heif = pytest.importorskip("pillow_heif")
        pillow_heif.register_heif_opener()
    try:
        data = encode(fmt, **options)
    except (KeyError, OSError):
        pytest.skip(f"No {fmt} encoder here")
    response = send(client, site[0], "holiday.whatever", data)
    assert response.status_code == 201, response.text
    row = response.json()
    assert (row["media_kind"], row["width"], row["height"], row["frame_count"]) == ("photo", 320, 240, 1)
    assert client.get(f"/api/v1/recordings/{row['id']}/poster").headers["content-type"] == "image/jpeg"
    assert (site[2].root / row["id"] / ("source" + extension)).is_file()


@pytest.mark.parametrize("name,options", [
    ("a.mp4", "-c:v libx264"), ("a.mov", "-c:v mpeg4"), ("a.avi", "-c:v mpeg4"), ("a.mkv", "-c:v libx264"), ("a.webm", "-c:v libvpx"),
    ("a.wmv", "-c:v wmv2"), ("a.flv", "-c:v flv"), ("a.mpg", "-c:v mpeg2video"), ("a.ts", "-c:v libx264"), ("a.3gp", "-c:v mpeg4"), ("a.ogv", "-c:v libtheora")])
def test_video_formats(client, site, tmp_path, name, options):
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg is not installed")
    path = tmp_path / name
    made = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=176x144:rate=25:duration=2",
                           *options.split(), "-pix_fmt", "yuv420p", str(path)], capture_output=True)
    if made.returncode:
        pytest.skip("Encoder unavailable")
    response = send(client, site[0], "clip.bin", path.read_bytes())
    assert response.status_code == 201, response.text
    row = response.json()
    assert row["media_kind"] == "video" and row["width"] == 176 and 40 <= row["frame_count"] <= 60
    stored = next((site[2].root / row["id"]).glob("source*"))
    assert stored.suffix == media.identify(path)
    samples = [s[:2] for s in media.sample_video(stored, row["fps"], row["frame_count"], .5)]
    assert len(samples) == 4 and samples[0][0] == 0
    assert samples[-1][1] == pytest.approx(1.5, abs=.1)


@pytest.mark.parametrize("data", [b"#EXTM3U\nhttp://127.0.0.1/secret", b"ffconcat version 1.0\nfile /etc/passwd", b"<html>", b"\xff\xd8\xffbroken",
                                  b"PK\x03\x04something", b"\x00\x00\x00\x18ftypisom" + b"\x00" * 50])
def test_playlists_and_damaged_files_are_refused(client, site, data):
    response = send(client, site[0], "a.mp4", data)
    assert response.status_code == 422
    assert not list(site[2].root.iterdir())


def test_photo_is_turned_upright():
    exif = Image.Exif()
    exif[0x0112] = 6
    out = io.BytesIO()
    picture().save(out, "JPEG", exif=exif)
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "x.jpg"
        path.write_bytes(out.getvalue())
        assert media.load_image(path).shape[:2] == (320, 240)


def test_far_apart_samples_jump_and_match_reading_in_order(tmp_path):
    path = tmp_path / "long.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (64, 48))
    for i in range(400):
        writer.write(np.full((48, 64, 3), i % 250, np.uint8))
    writer.release()
    jumped = list(media.sample_video(path, 10, 400, 10))
    assert [s[0] for s in jumped] == [0, 100, 200, 300]
    assert all(abs(float(f.mean()) - n % 250) < 3 for n, _, f in jumped)


def test_bays_are_marked_analysed_and_copied_to_the_map(client, site, db_session):
    facility, camera, config = site
    rid = send(client, facility, "lot.png", encode("PNG"), camera_id=camera).json()["id"]
    url = f"/api/v1/recordings/{rid}"
    crossed = {"bays": [{"label": "x", "polygon": [[.1, .1], [.4, .6], [.4, .1], [.1, .6]]}]}
    assert client.put(url + "/bays", json=crossed).status_code == 422
    assert client.put(url + "/bays", json={"bays": [BAYS["bays"][0]] * 2}).status_code == 422
    assert client.post(url + "/apply-to-map").status_code == 409
    assert client.put(url + "/bays", json=BAYS).json()["bay_count"] == 2
    assert client.post(url + "/start").status_code == 202
    assert client.put(url + "/bays", json=BAYS).status_code == 409
    video.RecordingWorker().run(rid, config)
    row = client.get(url).json()
    assert row["status"] == "completed", row["error"]
    assert row["total_spaces"] == 2 and row["occupied"] == 0            # plain asphalt-like noise
    points = client.get(url + "/timeline").json()["points"]
    assert len(points) == 1 and points[0]["seconds"] == 0
    assert client.get(url + "/results.csv").text.splitlines()[0] == "seconds,bay,status,confidence"
    done = client.post(url + "/apply-to-map").json()
    assert done["unmatched"] == ["A-02"] and done["updated"] + done["uncertain"] == 1
    assert db_session.query(OccupancyRecord).count() == db_session.query(OccupancySnapshot).count() == done["updated"]
    # Marking again clears the old results, so the file can be analysed again.
    assert client.put(url + "/bays", json=BAYS).json()["status"] == "uploaded"
    assert client.get(url + "/frames").json()["total"] == 0


def test_layout_is_reused_for_the_same_camera(client, site):
    facility, camera, _ = site
    body = {"facility_id": facility, "camera_id": camera, "name": "Gate view", **BAYS}
    first = client.post("/api/v1/bay-layouts", json=body).json()
    assert client.post("/api/v1/bay-layouts", json=body).json()["id"] == first["id"]
    assert send(client, facility, "a.png", encode("PNG"), camera_id=camera).json()["bay_count"] == 2
    assert send(client, facility, "a.png", encode("PNG")).json()["bay_count"] == 0
    assert len(client.get("/api/v1/bay-layouts", params={"facility_id": facility}).json()) == 1
    assert client.delete(f"/api/v1/bay-layouts/{first['id']}").status_code == 204


def test_without_bays_or_models_the_message_says_what_to_do(client, site):
    rid = send(client, site[0], "a.png", encode("PNG")).json()["id"]
    client.post(f"/api/v1/recordings/{rid}/start")
    video.RecordingWorker().run(rid, site[2])
    row = client.get(f"/api/v1/recordings/{rid}").json()
    assert row["status"] == "error" and "Mark the parking bays" in row["error"]
    assert client.post(f"/api/v1/recordings/{rid}/find-vehicles").status_code == 503


def test_one_odd_frame_does_not_flip_a_bay():
    from app.services.bay_occupancy import MarkedBayPipeline
    class Fixed:
        values = iter([.97, .97, .2, .97, .03, .03, .03])
        def probabilities(self, crops):
            return [next(self.values)]
    pipeline = MarkedBayPipeline(BAYS["bays"][:1], Fixed())
    frame = np.full((240, 320, 3), 120, np.uint8)
    seen = [pipeline.process(frame)[0].status.value for _ in range(7)]
    assert seen[0] == "occupied" and "available" not in seen[:4] and seen[-1] == "available"
