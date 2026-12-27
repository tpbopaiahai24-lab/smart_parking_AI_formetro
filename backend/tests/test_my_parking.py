from datetime import datetime, timedelta, timezone
import pytest
from app.main import app
from app.api.my_parking import current_parking_owner

BASE = "/api/v1/my-parking/sessions"


@pytest.fixture
def identity(client):
    # Test-only identities. Production has no identity provider.
    state = {"owner": "test-owner-a"}
    app.dependency_overrides[current_parking_owner] = lambda: state["owner"]
    try:
        yield state
    finally:
        app.dependency_overrides.pop(current_parking_owner, None)


def catalog(client):
    def post(path, data):
        r = client.post("/api/v1/" + path, json=data)
        assert r.status_code == 201, r.text
        return r.json()["id"]
    f = post("facilities", {"name": "Garage A", "address": "A"})
    other = post("facilities", {"name": "Garage B", "address": "B"})
    z = post("zones", {"facility_id": f, "name": "North", "floor": "1"})
    other_z = post("zones", {"facility_id": other, "name": "South", "floor": "2"})
    s = post("slots", {"zone_id": z, "slot_code": "N1", "vehicle_type": "car"})
    other_s = post("slots", {"zone_id": other_z, "slot_code": "S1", "vehicle_type": "car"})
    return f, z, s, other, other_z, other_s


def test_unconfigured_identity_is_unavailable(client):
    for method, path, body in [
        ("get", BASE, None), ("get", BASE + "/current", None),
        ("get", BASE + "/1", None), ("delete", BASE + "/1", None),
        ("patch", BASE + "/1/complete", {}), ("post", BASE, {"facility_id": 1, "started_at": "2025-01-01T00:00:00Z"})]:
        r = client.request(method, path, json=body)
        assert r.status_code == 503
        assert "authenticated user identity" in r.json()["detail"]


def test_lifecycle_history_and_multiple_vehicles(client, identity):
    f, z, s, *_ = catalog(client)
    start = datetime.now(timezone.utc) - timedelta(days=2)
    payload = {"facility_id": f, "zone_id": z, "slot_id": s, "nickname": "Blue",
               "notes": "Near stairs", "started_at": start.isoformat()}
    r = client.post(BASE, json=payload)
    assert r.status_code == 201, r.text
    first = r.json()
    assert first["status"] == "active" and first["ended_at"] is None
    assert "owner_ref" not in first and "vehicle_key" not in first
    assert client.get(BASE + "/" + str(first["id"])).json() == first
    assert client.post(BASE, json={**payload, "nickname": " blue "}).status_code == 409
    second = client.post(BASE, json={**payload, "nickname": "Red", "zone_id": None, "slot_id": None}).json()
    assert second["slot_id"] is None and second["zone_id"] is None
    assert len(client.get(BASE + "/current").json()) == 2
    assert client.get(BASE, params={"nickname": "blu", "status": "active", "facility_id": f}).json()["total"] == 1
    assert client.get(BASE, params={"start": (start + timedelta(days=1)).isoformat()}).json()["total"] == 0
    assert client.get(BASE, params={"start": start.isoformat(), "end": start.isoformat()}).status_code == 422
    assert client.get(BASE, params={"limit": 1, "offset": 1}).json()["total"] == 2
    path = BASE + "/" + str(first["id"])
    assert client.patch(path + "/complete", json={"ended_at": (start - timedelta(seconds=1)).isoformat()}).status_code == 422
    done = client.patch(path + "/complete", json={})
    assert done.status_code == 200 and done.json()["status"] == "completed"
    assert client.patch(path + "/complete", json={}).status_code == 409
    assert len(client.get(BASE + "/current").json()) == 1
    assert client.get(BASE, params={"status": "completed"}).json()["total"] == 1
    assert client.delete(path).status_code == 204
    assert client.get(path).status_code == 404


def test_location_validation(client, identity):
    f, z, s, other, other_z, other_s = catalog(client)
    payload = {"facility_id": f, "started_at": "2025-01-01T00:00:00Z"}
    assert client.post(BASE, json={**payload, "facility_id": 9999}).status_code == 404
    for changes in [{"zone_id": 9999}, {"zone_id": other_z}, {"slot_id": 9999},
                    {"slot_id": other_s}, {"zone_id": other_z, "slot_id": s}]:
        assert client.post(BASE, json={**payload, **changes}).status_code == 422
    inferred = client.post(BASE, json={**payload, "slot_id": s}).json()
    assert inferred["zone_id"] == z
    assert client.post(BASE, json={**payload, "started_at": "2025-01-01T00:00:00"}).status_code == 422
    assert client.post(BASE, json={**payload, "started_at": "2999-01-01T00:00:00Z"}).status_code == 422


def test_persistence_partition_with_test_identities(client, identity):
    f, *_ = catalog(client)
    payload = {"facility_id": f, "nickname": "Car", "started_at": "2025-01-01T00:00:00Z"}
    record = client.post(BASE, json=payload).json()
    path = BASE + "/" + str(record["id"])
    identity["owner"] = "test-owner-b"
    assert client.get(BASE).json()["total"] == 0
    assert client.get(BASE + "/current").json() == []
    assert client.get(path).status_code == 404
    assert client.patch(path + "/complete", json={}).status_code == 404
    assert client.delete(path).status_code == 404
    assert client.post(BASE, json=payload).status_code == 201
    identity["owner"] = "test-owner-a"
    assert client.get(path).json()["status"] == "active"
