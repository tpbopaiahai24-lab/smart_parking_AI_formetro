"""Smart Parking Availability and Vehicle Localization System - backend.

Flask + SQLite. Slot status arrives from the simulator, the camera module (vision/) or any
sensor through POST /api/sensor. Swap SQLite for MySQL/PostgreSQL later by changing
the connection helper; the SQL used here is plain.
"""
import hashlib
import hmac
import os
import sqlite3
import time
from datetime import datetime, timedelta

from flask import Flask, g, jsonify, request, send_from_directory
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

DB_PATH = os.environ.get("PARKING_DB", os.path.join(os.path.dirname(__file__), "parking.db"))
RESERVE_MINUTES = int(os.environ.get("RESERVE_MINUTES", "15"))  # hold time before a no-show reservation expires
STALE_SECONDS = int(os.environ.get("STALE_SECONDS", "600"))  # no update for this long => sensor fault suspected

# Security settings. Left unset, the app runs open (fine for local development). Set them for any shared use.
INGEST_KEY = os.environ.get("INGEST_KEY")                  # sensors and cameras must send this in X-API-Key
OPERATOR_PASSWORD = os.environ.get("OPERATOR_PASSWORD")    # protects analytics, forecasts and camera logs
SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-change-me")
TOKEN_HOURS = 8

app = Flask(__name__, static_folder="static", static_url_path="/static")


def bad(msg, code=400):
    return jsonify({"error": msg}), code


@app.before_request
def guard():
    p = request.path
    if request.method == "POST" and p in ("/api/sensor", "/api/camera/event") and INGEST_KEY:
        if not hmac.compare_digest(request.headers.get("X-API-Key", ""), INGEST_KEY):
            return bad("invalid or missing X-API-Key", 401)
    protected = p in ("/api/analytics", "/api/forecast", "/api/forecast/train", "/api/camera/events") \
        or p.startswith(("/api/analytics/", "/api/admin/"))
    if protected and OPERATOR_PASSWORD:
        tok = request.headers.get("Authorization", "").removeprefix("Bearer ")
        try:
            URLSafeTimedSerializer(SECRET_KEY, salt="operator").loads(tok, max_age=TOKEN_HOURS * 3600)
        except (BadSignature, SignatureExpired):
            return bad("operator login required", 401)


@app.post("/api/operator/login")
def operator_login():
    pw = (request.get_json(silent=True) or {}).get("password", "")
    if OPERATOR_PASSWORD and not hmac.compare_digest(pw, OPERATOR_PASSWORD):
        return bad("wrong password", 401)
    token = URLSafeTimedSerializer(SECRET_KEY, salt="operator").dumps("operator") if OPERATOR_PASSWORD else ""
    return jsonify({"token": token, "auth_enabled": bool(OPERATOR_PASSWORD), "hours": TOKEN_HOURS})


# ---------------------------------------------------------------- database
def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


SCHEMA = """
CREATE TABLE IF NOT EXISTS facility (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS slot (
    id INTEGER PRIMARY KEY, facility_id INTEGER NOT NULL REFERENCES facility(id),
    floor INTEGER NOT NULL, zone TEXT NOT NULL, number INTEGER NOT NULL,
    label TEXT NOT NULL, dist REAL NOT NULL,          -- walking distance to entrance (m)
    status TEXT NOT NULL DEFAULT 'free',              -- free | occupied
    last_update REAL NOT NULL DEFAULT 0,
    kind TEXT NOT NULL DEFAULT 'standard',            -- standard | accessible | ev
    enabled INTEGER NOT NULL DEFAULT 1);              -- 0 = closed for maintenance
CREATE TABLE IF NOT EXISTS record (
    id INTEGER PRIMARY KEY, plate_hash TEXT NOT NULL, plate_hint TEXT NOT NULL,
    slot_id INTEGER NOT NULL REFERENCES slot(id), start_ts REAL NOT NULL, end_ts REAL);
CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY, ts REAL NOT NULL, facility_id INTEGER NOT NULL,
    occupied INTEGER NOT NULL, total INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS reservation (
    id INTEGER PRIMARY KEY, slot_id INTEGER NOT NULL REFERENCES slot(id),
    plate_hash TEXT NOT NULL, plate_hint TEXT NOT NULL,
    created_ts REAL NOT NULL, expires_ts REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'active');           -- active | used | expired | cancelled
CREATE TABLE IF NOT EXISTS camera_event (
    id INTEGER PRIMARY KEY, ts REAL NOT NULL, slot_id INTEGER NOT NULL REFERENCES slot(id),
    event TEXT NOT NULL,                              -- arrived | left
    confidence REAL, x REAL, y REAL);                 -- vehicle position on the floor plan (m), if known
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY, ts REAL NOT NULL, action TEXT NOT NULL, detail TEXT);
CREATE INDEX IF NOT EXISTS idx_resv ON reservation(slot_id, status);
CREATE INDEX IF NOT EXISTS idx_history ON history(facility_id, ts);
CREATE INDEX IF NOT EXISTS idx_record_plate ON record(plate_hash, end_ts);
"""

FACILITIES = [
    ("City Mall Parking", 2, ["A", "B"], 10),
    ("Campus Block C Parking", 3, ["A", "B"], 8),
]


def init_db(reset=False):
    if reset and os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    conn.executescript(SCHEMA)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(slot)")}          # upgrade databases made by older versions
    if "kind" not in cols:
        conn.execute("ALTER TABLE slot ADD COLUMN kind TEXT NOT NULL DEFAULT 'standard'")
    if "enabled" not in cols:
        conn.execute("ALTER TABLE slot ADD COLUMN enabled INTEGER NOT NULL DEFAULT 1")
    if conn.execute("SELECT COUNT(*) FROM facility").fetchone()[0] == 0:
        now = time.time()
        for name, floors, zones, per_zone in FACILITIES:
            fid = conn.execute("INSERT INTO facility(name) VALUES (?)", (name,)).lastrowid
            for floor in range(1, floors + 1):
                for zi, zone in enumerate(zones):
                    for n in range(1, per_zone + 1):
                        # entrance at ground; each floor adds 25 m, each zone 30 m, each slot 3 m
                        dist = floor * 25 + zi * 30 + n * 3
                        # first bay of zone A is accessible (nearest the lift), last two of zone B have EV chargers
                        kind = "accessible" if (zi == 0 and n == 1) else "ev" if (zi == 1 and n > per_zone - 2) else "standard"
                        conn.execute(
                            "INSERT INTO slot(facility_id,floor,zone,number,label,dist,last_update,kind)"
                            " VALUES (?,?,?,?,?,?,?,?)",
                            (fid, floor, zone, n, f"F{floor}-{zone}{n}", dist, now, kind))
    conn.commit()
    conn.close()


# ---------------------------------------------------------------- helpers
def plate_hash(plate):
    return hashlib.sha256(plate.strip().upper().encode()).hexdigest()


def plate_hint(plate):
    p = plate.strip().upper()
    return "*" * max(len(p) - 3, 0) + p[-3:]


def expire_reservations(conn):
    """Release holds that were never used (no-shows). Called lazily before any read or write."""
    conn.execute("UPDATE reservation SET status='expired' WHERE status='active' AND expires_ts<=?", (time.time(),))
    conn.commit()


def active_reservations(conn):
    """{slot_id: plate_hash} of live reservations."""
    expire_reservations(conn)
    return {r["slot_id"]: r["plate_hash"] for r in
            conn.execute("SELECT slot_id, plate_hash FROM reservation WHERE status='active'")}


def slot_dict(row, now=None, reserved=None):
    now = now or time.time()
    stale = (now - row["last_update"]) > STALE_SECONDS
    status = "reserved" if (row["status"] == "free" and reserved and row["id"] in reserved) else row["status"]
    if not row["enabled"]:
        status = "closed"
    return {"id": row["id"], "facility_id": row["facility_id"], "floor": row["floor"],
            "zone": row["zone"], "number": row["number"], "label": row["label"],
            "dist": row["dist"], "status": status, "stale": stale, "kind": row["kind"]}


def snapshot(facility_id=None):
    """Store occupancy counts for analytics."""
    conn = db()
    q = "SELECT facility_id, SUM(status='occupied') o, COUNT(*) t FROM slot WHERE enabled=1"
    args = ()
    if facility_id:
        q += " AND facility_id=?"
        args = (facility_id,)
    q += " GROUP BY facility_id"
    now = time.time()
    for r in conn.execute(q, args).fetchall():
        conn.execute("INSERT INTO history(ts,facility_id,occupied,total) VALUES (?,?,?,?)",
                     (now, r["facility_id"], r["o"], r["t"]))
    conn.commit()


# ---------------------------------------------------------------- pages
@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


# ---------------------------------------------------------------- API
@app.get("/api/facilities")
def facilities():
    conn = db()
    resv = active_reservations(conn)
    out = {}
    for r in conn.execute("SELECT s.id, s.status, f.id fid, f.name FROM slot s JOIN facility f ON f.id=s.facility_id"
                          " WHERE s.enabled=1"):
        o = out.setdefault(r["fid"], {"id": r["fid"], "name": r["name"], "total": 0, "free": 0})
        o["total"] += 1
        o["free"] += 1 if (r["status"] == "free" and r["id"] not in resv) else 0
    return jsonify(list(out.values()))


@app.get("/api/availability")
def availability():
    fid = request.args.get("facility", type=int)
    if not fid:
        return bad("facility is required")
    rows = db().execute("SELECT * FROM slot WHERE facility_id=? ORDER BY floor, zone, number", (fid,)).fetchall()
    if not rows:
        return bad("unknown facility", 404)
    now = time.time()
    resv = active_reservations(db())
    slots = [slot_dict(r, now, resv) for r in rows]
    free = sum(1 for s in slots if s["status"] == "free")
    return jsonify({"facility_id": fid, "total": len(slots), "free": free,
                    "reserved": sum(1 for s in slots if s["status"] == "reserved"),
                    "closed": sum(1 for s in slots if s["status"] == "closed"),
                    "stale": sum(1 for s in slots if s["stale"]), "slots": slots})


@app.post("/api/sensor")
def sensor():
    """Sensor or simulator update. Body: {"slot_id": 3, "status": "occupied"} or a list of them."""
    payload = request.get_json(silent=True)
    if payload is None:
        return bad("JSON body required")
    updates = payload if isinstance(payload, list) else [payload]
    conn = db()
    now = time.time()
    touched = set()
    for u in updates:
        sid, status = u.get("slot_id"), u.get("status")
        if status not in ("free", "occupied") or not isinstance(sid, int):
            return bad("each update needs integer slot_id and status free|occupied")
        row = conn.execute("SELECT facility_id FROM slot WHERE id=?", (sid,)).fetchone()
        if not row:
            return bad(f"unknown slot {sid}", 404)
        conn.execute("UPDATE slot SET status=?, last_update=? WHERE id=?", (status, now, sid))
        touched.add(row["facility_id"])
    conn.commit()
    for fid in touched:
        snapshot(fid)
    return jsonify({"updated": len(updates)})


@app.get("/api/recommend")
def recommend():
    """Proposed rule: nearest free, non-stale slot to the entrance. Optional floor, and kind
    (standard | accessible | ev). Without kind, accessible and EV bays are kept for those who need them."""
    fid = request.args.get("facility", type=int)
    floor = request.args.get("floor", type=int)
    kind = request.args.get("kind", "standard")
    if not fid:
        return bad("facility is required")
    if kind not in ("standard", "accessible", "ev"):
        return bad("kind must be standard, accessible or ev")
    q = "SELECT * FROM slot WHERE facility_id=? AND status='free' AND enabled=1 AND kind=?"
    args = [fid, kind]
    if floor:
        q += " AND floor=?"
        args.append(floor)
    resv = active_reservations(db())
    rows = db().execute(q + " ORDER BY dist", args).fetchall()
    now = time.time()
    for r in rows:
        s = slot_dict(r, now, resv)
        if s["status"] == "free" and not s["stale"]:
            return jsonify(s)
    return bad("no free slot available", 404)


@app.post("/api/park")
def park():
    """Driver confirms parking. Body: {"plate": "KA01AB1234", "slot_id": 5}. Marks the slot occupied."""
    body = request.get_json(silent=True) or {}
    plate, sid = (body.get("plate") or "").strip(), body.get("slot_id")
    if len(plate) < 4 or not isinstance(sid, int):
        return bad("plate (4+ characters) and integer slot_id required")
    conn = db()
    slot = conn.execute("SELECT * FROM slot WHERE id=?", (sid,)).fetchone()
    if not slot:
        return bad("unknown slot", 404)
    if not slot["enabled"]:
        return bad("slot is closed", 409)
    if slot["status"] == "occupied":
        return bad("slot already taken, ask for a new suggestion", 409)
    ph = plate_hash(plate)
    holder = active_reservations(conn).get(sid)
    if holder and holder != ph:
        return bad("slot is reserved for another vehicle", 409)
    if conn.execute("SELECT 1 FROM record WHERE plate_hash=? AND end_ts IS NULL", (ph,)).fetchone():
        return bad("this vehicle already has an active parking record", 409)
    now = time.time()
    conn.execute("UPDATE slot SET status='occupied', last_update=? WHERE id=?", (now, sid))
    conn.execute("UPDATE reservation SET status='used' WHERE status='active' AND plate_hash=?", (ph,))
    conn.execute("INSERT INTO record(plate_hash,plate_hint,slot_id,start_ts) VALUES (?,?,?,?)",
                 (ph, plate_hint(plate), sid, now))
    conn.commit()
    snapshot(slot["facility_id"])
    return jsonify({"message": "parked", "location": slot_dict(slot)}), 201


@app.get("/api/locate")
def locate():
    plate = request.args.get("plate", "").strip()
    if len(plate) < 4:
        return bad("plate required")
    row = db().execute(
        "SELECT r.start_ts, s.*, f.name facility FROM record r JOIN slot s ON s.id=r.slot_id"
        " JOIN facility f ON f.id=s.facility_id WHERE r.plate_hash=? AND r.end_ts IS NULL",
        (plate_hash(plate),)).fetchone()
    if not row:
        return bad("no active parking record for this vehicle", 404)
    return jsonify({"facility": row["facility"], "floor": row["floor"], "zone": row["zone"],
                    "slot": row["label"], "dist": row["dist"],
                    "parked_at": datetime.fromtimestamp(row["start_ts"]).isoformat(timespec="seconds")})


@app.post("/api/leave")
def leave():
    body = request.get_json(silent=True) or {}
    plate = (body.get("plate") or "").strip()
    if len(plate) < 4:
        return bad("plate required")
    conn = db()
    rec = conn.execute("SELECT id, slot_id FROM record WHERE plate_hash=? AND end_ts IS NULL",
                       (plate_hash(plate),)).fetchone()
    if not rec:
        return bad("no active parking record", 404)
    now = time.time()
    conn.execute("UPDATE record SET end_ts=? WHERE id=?", (now, rec["id"]))
    conn.execute("UPDATE slot SET status='free', last_update=? WHERE id=?", (now, rec["slot_id"]))
    fid = conn.execute("SELECT facility_id FROM slot WHERE id=?", (rec["slot_id"],)).fetchone()[0]
    conn.commit()
    snapshot(fid)
    return jsonify({"message": "slot released"})


@app.post("/api/camera/event")
def camera_event():
    """Camera pipeline reports that a vehicle arrived in or left a slot. Body: {"slot_id", "event", "confidence"?, "x"?, "y"?}."""
    b = request.get_json(silent=True) or {}
    if b.get("event") not in ("arrived", "left") or not isinstance(b.get("slot_id"), int):
        return bad("slot_id (int) and event (arrived|left) required")
    conn = db()
    if not conn.execute("SELECT 1 FROM slot WHERE id=?", (b["slot_id"],)).fetchone():
        return bad("unknown slot", 404)
    conn.execute("INSERT INTO camera_event(ts,slot_id,event,confidence,x,y) VALUES (?,?,?,?,?,?)",
                 (time.time(), b["slot_id"], b["event"], b.get("confidence"), b.get("x"), b.get("y")))
    conn.commit()
    return jsonify({"message": "logged"}), 201


@app.get("/api/camera/events")
def camera_events():
    fid = request.args.get("facility", type=int)
    limit = min(request.args.get("limit", default=20, type=int), 200)
    q = ("SELECT e.ts, e.event, e.confidence, e.x, e.y, s.label, s.facility_id FROM camera_event e "
         "JOIN slot s ON s.id=e.slot_id")
    args = []
    if fid:
        q += " WHERE s.facility_id=?"
        args.append(fid)
    rows = db().execute(q + " ORDER BY e.ts DESC, e.id DESC LIMIT ?", args + [limit]).fetchall()
    return jsonify([{"time": datetime.fromtimestamp(r["ts"]).isoformat(timespec="seconds"), "slot": r["label"],
                     "event": r["event"], "confidence": r["confidence"], "x": r["x"], "y": r["y"]} for r in rows])


@app.post("/api/reserve")
def reserve():
    """Hold a free slot for RESERVE_MINUTES. Body: {"plate": "...", "slot_id": 5}.
    BEGIN IMMEDIATE takes the write lock first, so two drivers cannot both win the same slot."""
    body = request.get_json(silent=True) or {}
    plate, sid = (body.get("plate") or "").strip(), body.get("slot_id")
    if len(plate) < 4 or not isinstance(sid, int):
        return bad("plate (4+ characters) and integer slot_id required")
    conn = db()
    expire_reservations(conn)
    conn.execute("BEGIN IMMEDIATE")
    try:
        slot = conn.execute("SELECT * FROM slot WHERE id=?", (sid,)).fetchone()
        if not slot:
            conn.rollback()
            return bad("unknown slot", 404)
        ph, now = plate_hash(plate), time.time()
        if not slot["enabled"] or slot["status"] != "free" or (now - slot["last_update"]) > STALE_SECONDS:
            conn.rollback()
            return bad("slot is not available", 409)
        if conn.execute("SELECT 1 FROM reservation WHERE slot_id=? AND status='active'", (sid,)).fetchone():
            conn.rollback()
            return bad("slot is already reserved", 409)
        if conn.execute("SELECT 1 FROM reservation WHERE plate_hash=? AND status='active'", (ph,)).fetchone():
            conn.rollback()
            return bad("this vehicle already has an active reservation", 409)
        if conn.execute("SELECT 1 FROM record WHERE plate_hash=? AND end_ts IS NULL", (ph,)).fetchone():
            conn.rollback()
            return bad("this vehicle is already parked", 409)
        expires = now + RESERVE_MINUTES * 60
        conn.execute("INSERT INTO reservation(slot_id,plate_hash,plate_hint,created_ts,expires_ts) VALUES (?,?,?,?,?)",
                     (sid, ph, plate_hint(plate), now, expires))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return jsonify({"message": "reserved", "slot": slot["label"], "floor": slot["floor"], "zone": slot["zone"],
                    "expires_at": datetime.fromtimestamp(expires).isoformat(timespec="seconds"),
                    "hold_minutes": RESERVE_MINUTES}), 201


@app.post("/api/reserve/cancel")
def cancel_reservation():
    body = request.get_json(silent=True) or {}
    plate = (body.get("plate") or "").strip()
    if len(plate) < 4:
        return bad("plate required")
    conn = db()
    expire_reservations(conn)
    n = conn.execute("UPDATE reservation SET status='cancelled' WHERE status='active' AND plate_hash=?",
                     (plate_hash(plate),)).rowcount
    conn.commit()
    if not n:
        return bad("no active reservation", 404)
    return jsonify({"message": "cancelled"})


@app.get("/api/reserve")
def my_reservation():
    plate = request.args.get("plate", "").strip()
    if len(plate) < 4:
        return bad("plate required")
    conn = db()
    expire_reservations(conn)
    r = conn.execute("SELECT r.expires_ts, s.label, s.floor, s.zone FROM reservation r JOIN slot s ON s.id=r.slot_id"
                     " WHERE r.status='active' AND r.plate_hash=?", (plate_hash(plate),)).fetchone()
    if not r:
        return bad("no active reservation", 404)
    return jsonify({"slot": r["label"], "floor": r["floor"], "zone": r["zone"],
                    "expires_at": datetime.fromtimestamp(r["expires_ts"]).isoformat(timespec="seconds")})


@app.post("/api/forecast/train")
def forecast_train():
    """Operator action: (re)train the LSTM for a facility on the history stored so far."""
    fid = (request.get_json(silent=True) or {}).get("facility")
    if not isinstance(fid, int):
        return bad("facility (int) required")
    try:
        from forecast import serve
        return jsonify(serve.train(DB_PATH, fid))
    except ImportError:
        return bad("LSTM forecasting needs torch and pandas installed", 501)
    except ValueError as e:
        return bad(str(e), 409)


@app.get("/api/analytics")
def analytics():
    """Average occupancy rate by hour of day, and peak hours, from stored history."""
    fid = request.args.get("facility", type=int)
    if not fid:
        return bad("facility is required")
    rows = db().execute("SELECT ts, occupied, total FROM history WHERE facility_id=?", (fid,)).fetchall()
    sums, counts = [0.0] * 24, [0] * 24
    for r in rows:
        h = datetime.fromtimestamp(r["ts"]).hour
        sums[h] += r["occupied"] / r["total"]
        counts[h] += 1
    hourly = [round(sums[h] / counts[h], 3) if counts[h] else None for h in range(24)]
    known = [(v, h) for h, v in enumerate(hourly) if v is not None]
    peaks = [h for _, h in sorted(known, reverse=True)[:3]]
    return jsonify({"facility_id": fid, "samples": len(rows), "hourly_occupancy": hourly,
                    "peak_hours": sorted(peaks)})


@app.get("/api/forecast")
def forecast():
    """Baseline forecast: occupancy in `minutes` from now = average of past readings near that
    time of day. This is the simple baseline the ML model (LSTM) must beat in evaluation."""
    fid = request.args.get("facility", type=int)
    minutes = request.args.get("minutes", default=30, type=int)
    if request.args.get("model") == "lstm":
        if minutes not in (10, 20, 30):
            return bad("the LSTM model forecasts 10, 20 or 30 minutes ahead")
        try:
            from forecast import serve
            pred = serve.predict(DB_PATH, fid)
        except ImportError:
            return bad("LSTM forecasting needs torch and pandas installed", 501)
        except LookupError as e:
            return bad(str(e), 404)
        cur = db().execute("SELECT SUM(status='occupied') o, COUNT(*) t FROM slot WHERE facility_id=?", (fid,)).fetchone()
        return jsonify({"facility_id": fid, "minutes_ahead": minutes, "method": "LSTM trained on stored history",
                        "predicted_occupancy": round(pred[minutes], 3), "current_occupancy": round(cur["o"] / cur["t"], 3)})
    if not fid or not (5 <= minutes <= 180):
        return bad("facility and minutes (5-180) required")
    target = datetime.now() + timedelta(minutes=minutes)
    tmin = target.hour * 60 + target.minute
    rows = db().execute("SELECT ts, occupied, total FROM history WHERE facility_id=?", (fid,)).fetchall()
    vals = []
    for r in rows:
        d = datetime.fromtimestamp(r["ts"])
        diff = abs(d.hour * 60 + d.minute - tmin)
        if min(diff, 1440 - diff) <= 30:
            vals.append(r["occupied"] / r["total"])
    cur = db().execute("SELECT SUM(status='occupied') o, COUNT(*) t FROM slot WHERE facility_id=?", (fid,)).fetchone()
    return jsonify({"facility_id": fid, "minutes_ahead": minutes, "method": "time-of-day average (baseline)",
                    "predicted_occupancy": round(sum(vals) / len(vals), 3) if vals else None,
                    "samples_used": len(vals), "current_occupancy": round(cur["o"] / cur["t"], 3)})


init_db()

import features  # noqa: E402  (extra routes: alerts, directions, best time, usage, operator admin)

features.register(app, db=db, bad=bad, active_reservations=active_reservations, slot_dict=slot_dict,
                  db_path=lambda: DB_PATH, stale_seconds=lambda: STALE_SECONDS)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=False)
