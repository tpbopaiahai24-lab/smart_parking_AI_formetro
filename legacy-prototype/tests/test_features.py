import os
import sys
import tempfile
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("PARKING_DB", os.path.join(tempfile.mkdtemp(), "f.db"))
import app as parking  # noqa: E402


@pytest.fixture()
def client(tmp_path):
    parking.DB_PATH = str(tmp_path / "t.db")
    parking.init_db(reset=True)
    return parking.app.test_client()


def fill(client, labels, status="occupied"):
    av = client.get("/api/availability?facility=1").get_json()["slots"]
    ids = [s["id"] for s in av if s["label"] in labels]
    client.post("/api/sensor", json=[{"slot_id": i, "status": status} for i in ids])


def test_kinds_seeded_and_recommend_filters(client):
    av = client.get("/api/availability?facility=1").get_json()["slots"]
    kinds = {s["label"]: s["kind"] for s in av}
    assert kinds["F1-A1"] == "accessible" and kinds["F1-B9"] == "ev" and kinds["F1-A5"] == "standard"
    assert client.get("/api/recommend?facility=1").get_json()["kind"] == "standard"
    assert client.get("/api/recommend?facility=1&kind=accessible").get_json()["label"] == "F1-A1"
    assert client.get("/api/recommend?facility=1&kind=ev").get_json()["kind"] == "ev"
    assert client.get("/api/recommend?facility=1&kind=vip").status_code == 400


def test_closed_bay_is_skipped_everywhere(client):
    sid = next(s["id"] for s in client.get("/api/availability?facility=1").get_json()["slots"] if s["label"] == "F1-A2")
    r = client.post("/api/admin/slot", json={"slot_id": sid, "enabled": False})
    assert r.status_code == 200
    a = client.get("/api/availability?facility=1").get_json()
    assert a["closed"] == 1 and a["free"] == 39
    assert client.get("/api/recommend?facility=1").get_json()["label"] == "F1-A3"
    assert client.post("/api/park", json={"plate": "AAA1111", "slot_id": sid}).status_code == 409
    assert client.post("/api/reserve", json={"plate": "AAA1111", "slot_id": sid}).status_code == 409
    assert client.get("/api/facilities").get_json()[0]["total"] == 39
    client.post("/api/admin/slot", json={"slot_id": sid, "enabled": True})
    assert client.get("/api/recommend?facility=1").get_json()["label"] == "F1-A2"


def test_admin_validation_and_audit(client):
    assert client.post("/api/admin/slot", json={"slot_id": 1}).status_code == 400
    assert client.post("/api/admin/slot", json={"slot_id": 1, "kind": "vip"}).status_code == 400
    assert client.post("/api/admin/slot", json={"slot_id": 1, "enabled": "no"}).status_code == 400
    assert client.post("/api/admin/slot", json={"slot_id": 9999, "enabled": False}).status_code == 404
    client.post("/api/admin/slot", json={"slot_id": 1, "kind": "ev"})
    log = client.get("/api/admin/audit").get_json()
    assert log[0]["action"] == "slot" and "kind=ev" in log[0]["detail"]


def test_admin_release_ends_stay_and_reservation(client):
    s = client.get("/api/recommend?facility=1").get_json()
    client.post("/api/park", json={"plate": "KA01AB1234", "slot_id": s["id"]})
    r = client.post("/api/admin/release", json={"slot_id": s["id"]}).get_json()
    assert r["stays_ended"] == 1
    assert client.get("/api/locate?plate=KA01AB1234").status_code == 404
    s2 = client.get("/api/recommend?facility=1").get_json()
    client.post("/api/reserve", json={"plate": "BBB2222", "slot_id": s2["id"]})
    rows = client.get("/api/admin/reservations?facility=1").get_json()
    assert rows[0]["slot"] == s2["label"] and rows[0]["vehicle"].endswith("222")
    assert client.post("/api/admin/release", json={"slot_id": s2["id"]}).get_json()["reservations_cancelled"] == 1


def test_alerts_levels(client):
    assert client.get("/api/alerts").get_json() == []
    floor1 = [s["label"] for s in client.get("/api/availability?facility=1").get_json()["slots"] if s["floor"] == 1]
    fill(client, floor1)
    levels = [a["level"] for a in client.get("/api/alerts").get_json()]
    assert "floor_full" in levels and "full" not in levels
    fill(client, [s["label"] for s in client.get("/api/availability?facility=1").get_json()["slots"]])
    a = [x for x in client.get("/api/alerts").get_json() if x["facility_id"] == 1]
    assert a[0]["level"] == "full" and "100%" in a[0]["message"]


def test_stale_feed_alert(client):
    with parking.app.app_context():
        c = parking.db()
        c.execute("UPDATE slot SET last_update=? WHERE facility_id=2", (time.time() - 99999,))
        c.commit()
    assert any(a["level"] == "feed" and a["facility_id"] == 2 for a in client.get("/api/alerts").get_json())


def test_route_steps_match_stored_distance(client):
    for label in ("F1-A2", "F2-B7", "F2-A10"):
        s = next(x for x in client.get("/api/availability?facility=1").get_json()["slots"] if x["label"] == label)
        r = client.get(f"/api/route?slot_id={s['id']}").get_json()
        assert r["total_m"] == round(s["dist"])
        assert r["steps"][-1]["text"].startswith("Park in " + label)
        assert len(r["polyline"]) == (3 if label.split("-")[1][0] == "B" else 2)
    assert client.get("/api/route").status_code == 400
    assert client.get("/api/route?slot_id=9999").status_code == 404


def test_route_to_parked_car(client):
    s = client.get("/api/recommend?facility=1").get_json()
    client.post("/api/park", json={"plate": "KA05MN4321", "slot_id": s["id"]})
    r = client.get("/api/route?plate=ka05mn4321").get_json()
    assert r["slot"] == s["label"]
    assert client.get("/api/route?plate=ZZ99ZZ9999").status_code == 404


def test_floorplan(client):
    fp = client.get("/api/floorplan?facility=1&floor=2").get_json()
    assert len(fp["slots"]) == 20 and [l["zone"] for l in fp["lanes"]] == ["A", "B"]
    assert client.get("/api/floorplan?facility=1&floor=9").status_code == 404


def test_besttime_and_usage(client):
    assert client.get("/api/besttime?facility=1").status_code in (200, 404)
    import simulator
    simulator.backfill(days=3)
    b = client.get("/api/besttime?facility=1&hours=4").get_json()
    assert b["quietest"]["occupancy"] == min(p["occupancy"] for p in b["series"])
    s = client.get("/api/recommend?facility=1").get_json()
    client.post("/api/park", json={"plate": "KA01AB1234", "slot_id": s["id"]})
    client.post("/api/leave", json={"plate": "KA01AB1234"})
    u = client.get("/api/analytics/usage?facility=1&days=1").get_json()
    assert u["completed_stays"] == 1 and u["busiest_bays"][0]["slot"] == s["label"] and u["avg_minutes"] < 1


def test_new_endpoints_are_protected_and_documented(client, monkeypatch):
    monkeypatch.setattr(parking, "OPERATOR_PASSWORD", "pw!")
    for path in ("/api/admin/audit", "/api/admin/reservations", "/api/analytics/usage?facility=1"):
        assert client.get(path).status_code == 401
    assert client.post("/api/admin/slot", json={"slot_id": 1, "enabled": False}).status_code == 401
    assert client.get("/api/alerts").status_code == 200 and client.get("/api/route?slot_id=1").status_code == 200
    docs = client.get("/api/docs").get_json()
    byp = {d["path"]: d for d in docs}
    assert byp["/api/admin/slot"]["access"] == "operator login" and byp["/api/alerts"]["access"] == "public"
    assert "Close or reopen a bay" in byp["/api/admin/slot"]["description"]


def test_old_database_is_upgraded(tmp_path):
    import sqlite3
    path = str(tmp_path / "old.db")
    c = sqlite3.connect(path)
    c.executescript("""CREATE TABLE facility (id INTEGER PRIMARY KEY, name TEXT NOT NULL);
    CREATE TABLE slot (id INTEGER PRIMARY KEY, facility_id INTEGER, floor INTEGER, zone TEXT, number INTEGER,
      label TEXT, dist REAL, status TEXT NOT NULL DEFAULT 'free', last_update REAL NOT NULL DEFAULT 0);
    INSERT INTO facility(name) VALUES ('Old'); INSERT INTO slot(facility_id,floor,zone,number,label,dist) VALUES (1,1,'A',1,'F1-A1',28);""")
    c.commit(); c.close()
    parking.DB_PATH = path
    parking.init_db()
    cols = {r[1] for r in sqlite3.connect(path).execute("PRAGMA table_info(slot)")}
    assert {"kind", "enabled"} <= cols
