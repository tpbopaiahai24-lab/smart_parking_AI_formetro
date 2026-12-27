from datetime import datetime, timezone
from app.db.models import Facility, ParkingZone, ParkingSlot, Camera, Vehicle, ParkingSession, OccupancyRecord, RecordSource


def create(client, path, data):
    response = client.post("/api/v1/" + path, json=data)
    assert response.status_code == 201, response.text
    return response.json()


def structure(client):
    facility = create(client, "facilities", {"name": "Test garage", "address": "1 Test Street"})
    zone = create(client, "zones", {"facility_id": facility["id"], "name": "North", "floor": "1"})
    slot = create(client, "slots", {"zone_id": zone["id"], "slot_code": "N1", "vehicle_type": "car"})
    camera = create(client, "cameras", {"facility_id": facility["id"], "name": "Entrance", "camera_type": "fixed"})
    vehicle = create(client, "vehicles", {"registration_number": "test123", "vehicle_type": "car"})
    return facility, zone, slot, camera, vehicle


def test_health_and_crud(client):
    assert client.get("/api/health").json()["status"] == "healthy"
    facility, zone, slot, camera, vehicle = structure(client)
    for resource, item in [("facilities", facility), ("zones", zone), ("slots", slot),
                           ("cameras", camera), ("vehicles", vehicle)]:
        assert client.get(f"/api/v1/{resource}/{item['id']}").json()["id"] == item["id"]
        page = client.get(f"/api/v1/{resource}?limit=1&offset=0").json()
        assert page["total"] == 1 and len(page["items"]) == 1
        assert client.get(f"/api/v1/{resource}?offset=1").json()["items"] == []
        assert client.get(f"/api/v1/{resource}/99999").status_code == 404
    assert slot["status"] == "unknown" and camera["status"] == "offline"
    assert vehicle["registration_number"] == "TEST123"
    assert client.patch(f"/api/v1/slots/{slot['id']}/status", json={"status": "available"}).json()["status"] == "available"
    assert client.patch(f"/api/v1/cameras/{camera['id']}/status", json={"status": "error"}).json()["status"] == "error"
    assert client.delete(f"/api/v1/facilities/{facility['id']}").status_code == 409
    empty = create(client, "facilities", {"name": "Empty", "address": "2 Test Street"})
    assert client.delete(f"/api/v1/facilities/{empty['id']}").status_code == 204


def test_validation_and_duplicates(client):
    facility, zone, slot, camera, vehicle = structure(client)
    assert client.post("/api/v1/facilities", json={"name": " ", "address": "x"}).status_code == 422
    assert client.post("/api/v1/facilities", json={"name": "Test garage", "address": "1 Test Street"}).status_code == 409
    assert client.post("/api/v1/vehicles", json={"registration_number": "TEST123", "vehicle_type": "car"}).status_code == 409
    assert client.post("/api/v1/slots", json={"zone_id": zone["id"], "slot_code": "N1", "vehicle_type": "car"}).status_code == 409
    assert client.post("/api/v1/zones", json={"facility_id": 999, "name": "X", "floor": "1"}).status_code == 404
    assert client.patch(f"/api/v1/slots/{slot['id']}/status", json={"status": "bad"}).status_code == 422
    assert client.patch(f"/api/v1/cameras/{camera['id']}/status", json={"status": "bad"}).status_code == 422
    assert client.get("/api/v1/facilities?limit=101").status_code == 422
    assert client.get("/api/v1/facilities?offset=-1").status_code == 422


def test_session_closure(client):
    _, _, slot, _, vehicle = structure(client)
    payload = {"vehicle_id": vehicle["id"], "slot_id": slot["id"], "entry_time": "2025-01-01T10:00:00Z"}
    session = create(client, "parking-sessions", payload)
    assert session["session_status"] == "active"
    assert client.post("/api/v1/parking-sessions", json=payload).status_code == 409
    url = f"/api/v1/parking-sessions/{session['id']}/close"
    assert client.post(url, json={"exit_time": "2025-01-01T09:00:00Z"}).status_code == 422
    assert client.post(url, json={"exit_time": "2025-01-01T11:00:00Z"}).json()["session_status"] == "closed"
    assert client.post(url).status_code == 409
    assert client.post("/api/v1/parking-sessions", json=payload).status_code == 201
    assert client.get("/api/v1/parking-sessions").json()["total"] == 2


def test_relationships_and_occupancy(client, db_session):
    facility, zone, slot, camera, vehicle = structure(client)
    create(client, "parking-sessions", {"vehicle_id": vehicle["id"], "slot_id": slot["id"]})
    db_session.add(OccupancyRecord(slot_id=slot["id"], camera_id=camera["id"], occupied=True,
                                   confidence=0.8, source=RecordSource.manual,
                                   recorded_at=datetime.now(timezone.utc)))
    db_session.commit()
    f = db_session.get(Facility, facility["id"])
    assert f.zones[0].slots[0].occupancy_records[0].camera.name == "Entrance"
    assert f.cameras[0].facility.id == f.id
    assert db_session.get(Vehicle, vehicle["id"]).sessions[0].slot.id == slot["id"]
    assert db_session.get(ParkingZone, zone["id"]).facility.id == f.id
    assert db_session.get(Camera, camera["id"]).id == camera["id"]
    assert db_session.get(ParkingSlot, slot["id"]).id == slot["id"]
    assert db_session.query(ParkingSession).count() == 1
    records = client.get("/api/v1/occupancy/records?source=manual").json()
    assert records["total"] == 1 and records["items"][0]["occupied"] is True
    summary = client.get(f"/api/v1/occupancy/summary?facility_id={f.id}").json()
    assert summary == {"total_slots": 1, "available": 0, "occupied": 0, "unknown": 1}
    assert client.get("/api/v1/occupancy/summary?facility_id=999").status_code == 404
