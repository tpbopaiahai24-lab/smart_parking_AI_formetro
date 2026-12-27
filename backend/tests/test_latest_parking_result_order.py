from datetime import datetime, timezone
from app.db.models import Facility, Camera, ParkingSpaceResult
from app.api.parking_spaces import latest_result


def test_latest_result_breaks_timestamp_ties_by_video_offset(db_session):
    facility = Facility(name="Tie test", address="Test")
    db_session.add(facility); db_session.flush()
    camera = Camera(facility_id=facility.id, name="Camera", camera_type="fixed")
    db_session.add(camera); db_session.flush()
    at = datetime(2026, 1, 1, tzinfo=timezone.utc)
    db_session.add_all([
        ParkingSpaceResult(id="z", camera_id=camera.id, run_id="run", observed_at=at, video_time_seconds=0),
        ParkingSpaceResult(id="a", camera_id=camera.id, run_id="run", observed_at=at, video_time_seconds=1),
    ])
    db_session.commit()
    assert latest_result(db_session, camera.id).id == "a"
