import os
import sys
import tempfile
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["PARKING_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
import app as parking  # noqa: E402


@pytest.fixture()
def client():
    parking.init_db(reset=True)
    return parking.app.test_client()


def first_free(client, fid=1):
    return client.get(f"/api/recommend?facility={fid}").get_json()


def test_availability_counts(client):
    a = client.get("/api/availability?facility=1").get_json()
    assert a["total"] == 40 and a["free"] == 40


def test_recommend_is_nearest_free(client):
    s = first_free(client)
    assert s["label"] == "F1-A2"                     # F1-A1 is an accessible bay, kept for those who need it
    client.post("/api/sensor", json={"slot_id": s["id"], "status": "occupied"})
    assert first_free(client)["label"] == "F1-A3"


def test_recommend_respects_floor(client):
    s = client.get("/api/recommend?facility=1&floor=2").get_json()
    assert s["floor"] == 2


def test_park_locate_leave_cycle(client):
    s = first_free(client)
    r = client.post("/api/park", json={"plate": "KA01AB1234", "slot_id": s["id"]})
    assert r.status_code == 201
    loc = client.get("/api/locate?plate=ka01ab1234").get_json()
    assert loc["slot"] == s["label"]
    assert client.post("/api/leave", json={"plate": "KA01AB1234"}).status_code == 200
    assert client.get("/api/locate?plate=KA01AB1234").status_code == 404
    assert client.get("/api/availability?facility=1").get_json()["free"] == 40


def test_double_booking_rejected(client):
    s = first_free(client)
    assert client.post("/api/park", json={"plate": "AAA1111", "slot_id": s["id"]}).status_code == 201
    assert client.post("/api/park", json={"plate": "BBB2222", "slot_id": s["id"]}).status_code == 409


def test_plate_not_stored_in_clear(client):
    s = first_free(client)
    client.post("/api/park", json={"plate": "KA01AB1234", "slot_id": s["id"]})
    with parking.app.app_context():
        row = parking.db().execute("SELECT plate_hash, plate_hint FROM record").fetchone()
    assert "KA01AB1234" not in tuple(row)
    assert row["plate_hint"].endswith("234")


def test_bad_inputs(client):
    assert client.post("/api/sensor", json={"slot_id": 1, "status": "broken"}).status_code == 400
    assert client.post("/api/sensor", json={"slot_id": 9999, "status": "free"}).status_code == 404
    assert client.post("/api/park", json={"plate": "x", "slot_id": 1}).status_code == 400
    assert client.get("/api/availability").status_code == 400


def test_stale_slot_not_suggested(client):
    with parking.app.app_context():
        c = parking.db()
        c.execute("UPDATE slot SET last_update=? WHERE label='F1-A2'", (time.time() - 99999,))
        c.commit()
    assert first_free(client)["label"] == "F1-A3"
    a = client.get("/api/availability?facility=1").get_json()
    assert a["stale"] == 1


def test_analytics_and_forecast_after_updates(client):
    for sid in range(1, 6):
        client.post("/api/sensor", json={"slot_id": sid, "status": "occupied"})
    a = client.get("/api/analytics?facility=1").get_json()
    assert a["samples"] >= 5 and any(v is not None for v in a["hourly_occupancy"])
    f = client.get("/api/forecast?facility=1&minutes=30").get_json()
    assert f["predicted_occupancy"] is not None


def test_forecast_windows_align():
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "forecast"))
    import data as D
    import train_eval as T
    frame, _ = D.prepare(D.make_synthetic(days=3))
    X, y, idx = T.windows(frame, ["rate"])
    r = frame["rate"].to_numpy()
    assert X.shape[1] == T.WINDOW
    t = idx[5]
    assert abs(X[5, -1, 0] - r[t]) < 1e-6          # last input is "now"
    assert abs(y[5, 0] - r[t + 1]) < 1e-6          # 10 min ahead
    assert abs(y[5, 2] - r[t + 3]) < 1e-6          # 30 min ahead


def test_reservation_blocks_others_and_recommend(client):
    s = first_free(client)
    r = client.post("/api/reserve", json={"plate": "AAA1111", "slot_id": s["id"]})
    assert r.status_code == 201
    assert first_free(client)["id"] != s["id"]                       # held slot not suggested
    assert client.post("/api/reserve", json={"plate": "BBB2222", "slot_id": s["id"]}).status_code == 409
    assert client.post("/api/park", json={"plate": "BBB2222", "slot_id": s["id"]}).status_code == 409
    a = client.get("/api/availability?facility=1").get_json()
    assert a["reserved"] == 1 and a["free"] == 39
    assert client.post("/api/park", json={"plate": "AAA1111", "slot_id": s["id"]}).status_code == 201
    assert client.get("/api/reserve?plate=AAA1111").status_code == 404   # reservation used


def test_one_reservation_per_vehicle_and_cancel(client):
    assert client.post("/api/reserve", json={"plate": "AAA1111", "slot_id": 1}).status_code == 201
    assert client.post("/api/reserve", json={"plate": "AAA1111", "slot_id": 2}).status_code == 409
    assert client.post("/api/reserve/cancel", json={"plate": "AAA1111"}).status_code == 200
    assert client.get("/api/availability?facility=1").get_json()["reserved"] == 0


def test_no_show_reservation_expires(client):
    s = first_free(client)
    client.post("/api/reserve", json={"plate": "AAA1111", "slot_id": s["id"]})
    with parking.app.app_context():
        c = parking.db()
        c.execute("UPDATE reservation SET expires_ts=?", (time.time() - 1,))
        c.commit()
    assert first_free(client)["id"] == s["id"]                        # slot is back
    assert client.get("/api/reserve?plate=AAA1111").status_code == 404


def test_cannot_reserve_occupied_slot(client):
    client.post("/api/sensor", json={"slot_id": 1, "status": "occupied"})
    assert client.post("/api/reserve", json={"plate": "AAA1111", "slot_id": 1}).status_code == 409


def test_concurrent_reservations_only_one_wins(client):
    import threading
    results = []

    def go(i):
        c = parking.app.test_client()
        results.append(c.post("/api/reserve", json={"plate": f"CAR{i:04d}", "slot_id": 1}).status_code)

    ts = [threading.Thread(target=go, args=(i,)) for i in range(8)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert results.count(201) == 1 and results.count(409) == 7


def test_localization_filter_beats_dead_reckoning():
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "localization"))
    import veloc_lite as V
    r = V.evaluate(60, seed=3)
    assert r["particle_filter"]["median_m"] < r["dead_reckoning"]["median_m"]
    assert r["true_slot_in_top5_candidates"] > r["true_slot_in_top3_candidates"] * 0.9


def test_ingest_key_enforced(client, monkeypatch):
    monkeypatch.setattr(parking, "INGEST_KEY", "k123")
    body = {"slot_id": 1, "status": "occupied"}
    assert client.post("/api/sensor", json=body).status_code == 401
    assert client.post("/api/sensor", json=body, headers={"X-API-Key": "wrong"}).status_code == 401
    assert client.post("/api/sensor", json=body, headers={"X-API-Key": "k123"}).status_code == 200
    assert client.post("/api/camera/event", json={"slot_id": 1, "event": "left"}).status_code == 401
    assert client.get("/api/availability?facility=1").status_code == 200          # drivers need no key


def test_operator_login_protects_analytics(client, monkeypatch):
    monkeypatch.setattr(parking, "OPERATOR_PASSWORD", "pw!")
    assert client.get("/api/analytics?facility=1").status_code == 401
    assert client.post("/api/operator/login", json={"password": "nope"}).status_code == 401
    tok = client.post("/api/operator/login", json={"password": "pw!"}).get_json()["token"]
    h = {"Authorization": "Bearer " + tok}
    assert client.get("/api/analytics?facility=1", headers=h).status_code == 200
    assert client.get("/api/analytics?facility=1", headers={"Authorization": "Bearer " + tok + "x"}).status_code == 401
    assert client.get("/api/camera/events", headers=h).status_code == 200


def test_lstm_forecast_trains_and_serves(client, monkeypatch, tmp_path):
    pytest.importorskip("torch")
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    import simulator
    from forecast import serve
    monkeypatch.setattr(serve, "MODEL_DIR", str(tmp_path))
    assert client.get("/api/forecast?facility=1&minutes=30&model=lstm").status_code == 404   # no model yet
    simulator.backfill(days=4)
    r = client.post("/api/forecast/train", json={"facility": 1})
    assert r.status_code == 200 and r.get_json()["samples"] > 400
    f = client.get("/api/forecast?facility=1&minutes=30&model=lstm").get_json()
    assert 0 <= f["predicted_occupancy"] <= 1 and "LSTM" in f["method"]
    assert client.get("/api/forecast?facility=1&minutes=25&model=lstm").status_code == 400
