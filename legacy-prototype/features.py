"""Extra backend features: congestion alerts, floor plans and directions, quietest time to arrive,
usage statistics, and operator administration (close/reopen bays, force release, audit log, API docs).

Registered from app.py so it can reuse the app's database helpers.
"""
import os
import statistics
import time
from datetime import datetime, timedelta

from flask import Blueprint, current_app, jsonify, request

bp = Blueprint("features", __name__)
D = {}
WARN = float(os.environ.get("ALERT_WARN", "0.80"))     # busy at this share of bays taken or reserved
FULL = float(os.environ.get("ALERT_FULL", "0.95"))
KINDS = ("standard", "accessible", "ev")


def register(app, **deps):
    D.update(deps)
    app.register_blueprint(bp)


def _audit(conn, action, detail):
    conn.execute("INSERT INTO audit(ts,action,detail) VALUES (?,?,?)", (time.time(), action, detail))


# ------------------------------------------------------------------ congestion alerts
@bp.get("/api/alerts")
def alerts():
    """Current congestion alerts per facility: busy, full, a full floor, or a data feed that has gone quiet."""
    conn, now = D["db"](), time.time()
    resv = D["active_reservations"](conn)
    out = []
    for f in conn.execute("SELECT id, name FROM facility").fetchall():
        rows = conn.execute("SELECT * FROM slot WHERE facility_id=? AND enabled=1", (f["id"],)).fetchall()
        if not rows:
            continue
        taken = sum(1 for r in rows if r["status"] == "occupied" or r["id"] in resv)
        rate = taken / len(rows)
        level = "full" if rate >= FULL else "busy" if rate >= WARN else "ok"
        if level != "ok":
            out.append({"facility_id": f["id"], "facility": f["name"], "level": level, "occupancy": round(rate, 3),
                        "message": f"{f['name']} is {'full' if level == 'full' else 'busy'} ({round(rate * 100)}% taken)"})
        for floor in sorted({r["floor"] for r in rows}):
            fr = [r for r in rows if r["floor"] == floor]
            if level != "full" and all(r["status"] == "occupied" or r["id"] in resv for r in fr):
                out.append({"facility_id": f["id"], "facility": f["name"], "level": "floor_full", "floor": floor,
                            "message": f"{f['name']}: floor {floor} is full"})
        quiet = sum(1 for r in rows if now - r["last_update"] > D["stale_seconds"]())
        if quiet / len(rows) >= 0.2:
            out.append({"facility_id": f["id"], "facility": f["name"], "level": "feed",
                        "message": f"{f['name']}: {quiet} of {len(rows)} bays have sent no recent signal, counts may be wrong"})
    return jsonify(out)


# ------------------------------------------------------------------ floor plan and directions
LANE0, LANE_GAP, BAY_STEP = 10.0, 30.0, 3.0


def _xy(zone, number):
    zi = ord(zone) - 65
    return 6.0 + (number - 1) * BAY_STEP, LANE0 + LANE_GAP * zi


@bp.get("/api/floorplan")
def floorplan():
    """Schematic floor plan (metres): lanes and bays with their current status."""
    fid, floor = request.args.get("facility", type=int), request.args.get("floor", type=int)
    if not fid or not floor:
        return D["bad"]("facility and floor are required")
    conn = D["db"]()
    rows = conn.execute("SELECT * FROM slot WHERE facility_id=? AND floor=? ORDER BY zone, number", (fid, floor)).fetchall()
    if not rows:
        return D["bad"]("unknown facility or floor", 404)
    resv, now = D["active_reservations"](conn), time.time()
    slots = []
    for r in rows:
        x, lane_y = _xy(r["zone"], r["number"])
        s = D["slot_dict"](r, now, resv)
        slots.append({"id": r["id"], "label": r["label"], "x": x, "y": lane_y - 7.0, "w": 2.4, "h": 5.0,
                      "status": s["status"], "kind": r["kind"], "zone": r["zone"]})
    zones = sorted({r["zone"] for r in rows})
    max_x = max(s["x"] for s in slots) + 6
    lanes = [{"zone": z, "y": LANE0 + LANE_GAP * (ord(z) - 65), "x1": 0.0, "x2": max_x} for z in zones]
    return jsonify({"facility_id": fid, "floor": floor, "width": max_x + 4, "height": lanes[-1]["y"] + 8,
                    "entry": [0.0, LANE0], "lanes": lanes, "slots": slots})


def route_for(slot):
    """Turn-by-turn directions from the gate to a bay. Total length equals the slot's stored distance."""
    zi, floor = ord(slot["zone"]) - 65, slot["floor"]
    x, lane_y = _xy(slot["zone"], slot["number"])
    steps = [{"text": "Enter the gate and follow the ramp up to floor %d" % floor if floor > 1
              else "Enter the gate and drive in to floor 1", "meters": floor * 25}]
    pts = [[0.0, LANE0]]
    if zi:
        steps.append({"text": f"At the top of the ramp turn right and cross to the Zone {slot['zone']} lane",
                      "meters": LANE_GAP * zi})
        pts.append([0.0, lane_y])
    steps.append({"text": f"Turn left and drive along the Zone {slot['zone']} lane to bay {slot['number']}",
                  "meters": slot["number"] * BAY_STEP})
    pts.append([x, lane_y])
    steps.append({"text": f"Park in {slot['label']} (on your left)", "meters": 0})
    return {"slot": slot["label"], "slot_id": slot["id"], "facility_id": slot["facility_id"], "floor": floor,
            "zone": slot["zone"], "kind": slot["kind"], "total_m": round(sum(s["meters"] for s in steps)),
            "steps": steps, "polyline": pts}


@bp.get("/api/route")
def route():
    """Directions to a bay: ?slot_id=  or to a parked vehicle: ?plate="""
    conn = D["db"]()
    sid, plate = request.args.get("slot_id", type=int), request.args.get("plate", "").strip()
    if sid:
        row = conn.execute("SELECT * FROM slot WHERE id=?", (sid,)).fetchone()
    elif len(plate) >= 4:
        from app import plate_hash
        row = conn.execute("SELECT s.* FROM record r JOIN slot s ON s.id=r.slot_id WHERE r.plate_hash=? AND r.end_ts IS NULL",
                           (plate_hash(plate),)).fetchone()
    else:
        return D["bad"]("give slot_id or plate")
    if not row:
        return D["bad"]("no such bay or parked vehicle", 404)
    return jsonify(route_for(row))


# ------------------------------------------------------------------ quietest time to arrive
def _baseline(conn, fid, target):
    tmin = target.hour * 60 + target.minute
    vals = []
    for r in conn.execute("SELECT ts, occupied, total FROM history WHERE facility_id=?", (fid,)):
        d = datetime.fromtimestamp(r["ts"])
        diff = abs(d.hour * 60 + d.minute - tmin)
        if min(diff, 1440 - diff) <= 30:
            vals.append(r["occupied"] / r["total"])
    return sum(vals) / len(vals) if vals else None


@bp.get("/api/besttime")
def besttime():
    """Expected occupancy every 30 minutes for the next few hours (time-of-day average), and the quietest slot."""
    fid, hours = request.args.get("facility", type=int), request.args.get("hours", default=4, type=int)
    if not fid or not (1 <= hours <= 12):
        return D["bad"]("facility and hours (1-12) required")
    conn, now = D["db"](), datetime.now()
    series = []
    for k in range(hours * 2 + 1):
        t = now + timedelta(minutes=30 * k)
        v = _baseline(conn, fid, t)
        if v is not None:
            series.append({"time": t.strftime("%H:%M"), "occupancy": round(v, 3)})
    if not series:
        return D["bad"]("no history yet", 404)
    best = min(series, key=lambda s: s["occupancy"])
    return jsonify({"facility_id": fid, "method": "time-of-day average", "series": series, "quietest": best})


# ------------------------------------------------------------------ usage statistics (operator)
@bp.get("/api/analytics/usage")
def usage():
    """How long vehicles stay, how often bays turn over, and the busiest bays."""
    fid, days = request.args.get("facility", type=int), request.args.get("days", default=7, type=int)
    if not fid or not (1 <= days <= 365):
        return D["bad"]("facility and days (1-365) required")
    conn = D["db"]()
    cutoff = time.time() - days * 86400
    rows = conn.execute("SELECT r.start_ts, r.end_ts, s.label FROM record r JOIN slot s ON s.id=r.slot_id"
                        " WHERE s.facility_id=? AND r.end_ts IS NOT NULL AND r.start_ts>=?", (fid, cutoff)).fetchall()
    n_slots = conn.execute("SELECT COUNT(*) FROM slot WHERE facility_id=? AND enabled=1", (fid,)).fetchone()[0]
    active = conn.execute("SELECT COUNT(*) FROM record r JOIN slot s ON s.id=r.slot_id WHERE s.facility_id=? AND r.end_ts IS NULL",
                          (fid,)).fetchone()[0]
    mins = [(r["end_ts"] - r["start_ts"]) / 60 for r in rows]
    per_slot = {}
    for r in rows:
        per_slot[r["label"]] = per_slot.get(r["label"], 0) + 1
    busiest = sorted(per_slot.items(), key=lambda kv: -kv[1])[:5]
    return jsonify({"facility_id": fid, "days": days, "completed_stays": len(rows), "active_now": active,
                    "avg_minutes": round(statistics.mean(mins), 1) if mins else None,
                    "median_minutes": round(statistics.median(mins), 1) if mins else None,
                    "longest_minutes": round(max(mins), 1) if mins else None,
                    "turnover_per_bay_per_day": round(len(rows) / max(n_slots, 1) / days, 3),
                    "busiest_bays": [{"slot": k, "stays": v} for k, v in busiest]})


# ------------------------------------------------------------------ operator administration
@bp.get("/api/admin/reservations")
def admin_reservations():
    fid = request.args.get("facility", type=int)
    conn = D["db"]()
    D["active_reservations"](conn)
    q = ("SELECT r.id, r.plate_hint, r.expires_ts, s.label, s.id slot_id FROM reservation r JOIN slot s ON s.id=r.slot_id "
         "WHERE r.status='active'")
    args = []
    if fid:
        q += " AND s.facility_id=?"
        args.append(fid)
    now = time.time()
    return jsonify([{"slot_id": r["slot_id"], "slot": r["label"], "vehicle": r["plate_hint"],
                     "minutes_left": max(0, round((r["expires_ts"] - now) / 60, 1))} for r in conn.execute(q, args)])


@bp.post("/api/admin/release")
def admin_release():
    """Operator override: cancel a reservation on a bay and/or end a stay (for example a vehicle was removed)."""
    sid = (request.get_json(silent=True) or {}).get("slot_id")
    if not isinstance(sid, int):
        return D["bad"]("slot_id (int) required")
    conn = D["db"]()
    slot = conn.execute("SELECT * FROM slot WHERE id=?", (sid,)).fetchone()
    if not slot:
        return D["bad"]("unknown slot", 404)
    now = time.time()
    cancelled = conn.execute("UPDATE reservation SET status='cancelled' WHERE slot_id=? AND status='active'", (sid,)).rowcount
    ended = conn.execute("UPDATE record SET end_ts=? WHERE slot_id=? AND end_ts IS NULL", (now, sid)).rowcount
    conn.execute("UPDATE slot SET status='free', last_update=? WHERE id=?", (now, sid))
    _audit(conn, "release", f"{slot['label']}: {cancelled} reservation(s) cancelled, {ended} stay(s) ended")
    conn.commit()
    return jsonify({"slot": slot["label"], "reservations_cancelled": cancelled, "stays_ended": ended})


@bp.post("/api/admin/slot")
def admin_slot():
    """Close or reopen a bay for maintenance, or change its kind. Body: {"slot_id", "enabled"?, "kind"?}."""
    b = request.get_json(silent=True) or {}
    sid = b.get("slot_id")
    if not isinstance(sid, int) or ("enabled" not in b and "kind" not in b):
        return D["bad"]("slot_id (int) and enabled and/or kind required")
    if "kind" in b and b["kind"] not in KINDS:
        return D["bad"]("kind must be standard, accessible or ev")
    if "enabled" in b and not isinstance(b["enabled"], bool):
        return D["bad"]("enabled must be true or false")
    conn = D["db"]()
    slot = conn.execute("SELECT * FROM slot WHERE id=?", (sid,)).fetchone()
    if not slot:
        return D["bad"]("unknown slot", 404)
    notes = []
    if "kind" in b:
        conn.execute("UPDATE slot SET kind=? WHERE id=?", (b["kind"], sid))
        notes.append(f"kind={b['kind']}")
    if "enabled" in b:
        conn.execute("UPDATE slot SET enabled=? WHERE id=?", (int(b["enabled"]), sid))
        notes.append("reopened" if b["enabled"] else "closed")
        if not b["enabled"]:
            conn.execute("UPDATE reservation SET status='cancelled' WHERE slot_id=? AND status='active'", (sid,))
    _audit(conn, "slot", f"{slot['label']}: {', '.join(notes)}")
    conn.commit()
    return jsonify({"slot": slot["label"], "changes": notes})


@bp.get("/api/admin/audit")
def admin_audit():
    limit = min(request.args.get("limit", default=30, type=int), 200)
    rows = D["db"]().execute("SELECT ts, action, detail FROM audit ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return jsonify([{"time": datetime.fromtimestamp(r["ts"]).isoformat(timespec="seconds"),
                     "action": r["action"], "detail": r["detail"]} for r in rows])


# ------------------------------------------------------------------ self-documenting API
@bp.get("/api/docs")
def docs():
    """List of every API route with its methods and a one-line description."""
    out = []
    for rule in sorted(current_app.url_map.iter_rules(), key=lambda r: r.rule):
        if not rule.rule.startswith("/api/") or rule.endpoint == "static":
            continue
        fn = current_app.view_functions[rule.endpoint]
        doc = (fn.__doc__ or "").strip().split("\n\n")[0].replace("\n", " ")
        p = rule.rule
        access = ("operator login" if p in ("/api/analytics", "/api/forecast", "/api/forecast/train", "/api/camera/events")
                  or p.startswith(("/api/analytics/", "/api/admin/"))
                  else "X-API-Key (if set)" if p in ("/api/sensor", "/api/camera/event") else "public")
        out.append({"path": p, "methods": sorted(rule.methods - {"HEAD", "OPTIONS"}), "access": access,
                    "description": " ".join(doc.split())})
    return jsonify(out)
