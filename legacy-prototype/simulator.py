"""Simulated sensors. Stands in for ESP32 + ultrasonic/IR sensors.

  python simulator.py backfill   # fill 14 days of SIMULATED history for analytics demos
  python simulator.py live       # send live slot updates to a running server
"""
import math
import random
import sqlite3
import sys
import time

import os

import requests

import app as parking

API = os.environ.get("API", "http://127.0.0.1:5000")
HEADERS = {"X-API-Key": os.environ["INGEST_KEY"]} if os.environ.get("INGEST_KEY") else {}


def demand(hour):
    """Fraction of slots occupied by hour of day: morning and evening peaks (simulated)."""
    peak = lambda h, c, w: math.exp(-((h - c) ** 2) / (2 * w * w))
    return min(0.95, 0.12 + 0.7 * peak(hour, 10, 2) + 0.55 * peak(hour, 17.5, 2))


def backfill(days=14, step_min=10):
    parking.init_db()
    conn = sqlite3.connect(parking.DB_PATH)
    conn.execute("DELETE FROM history")
    fac = conn.execute("SELECT f.id, COUNT(s.id) FROM facility f JOIN slot s ON s.facility_id=f.id GROUP BY f.id").fetchall()
    now = time.time()
    n = 0
    for fid, total in fac:
        for i in range(int(days * 1440 / step_min)):
            ts = now - (days * 1440 - i * step_min) * 60
            hour = time.localtime(ts).tm_hour + time.localtime(ts).tm_min / 60
            occ = max(0, min(total, round(total * (demand(hour) + random.gauss(0, 0.04)))))
            conn.execute("INSERT INTO history(ts,facility_id,occupied,total) VALUES (?,?,?,?)", (ts, fid, occ, total))
            n += 1
    conn.commit()
    conn.close()
    print(f"wrote {n} simulated history rows (SIMULATED data, for demonstration only)")


def live(interval=3):
    print("sending simulated sensor readings, Ctrl+C to stop")
    while True:
        facs = requests.get(f"{API}/api/facilities", timeout=5).json()
        hour = time.localtime().tm_hour + time.localtime().tm_min / 60
        for f in facs:
            slots = requests.get(f"{API}/api/availability", params={"facility": f["id"]}, timeout=5).json()["slots"]
            target = demand(hour)
            updates = []
            for s in slots:
                p_occ = target
                new = "occupied" if random.random() < p_occ else "free"
                # only flip a few slots per tick so the display changes gradually
                status = new if random.random() < 0.08 else s["status"]
                updates.append({"slot_id": s["id"], "status": status})  # every slot sends a heartbeat
            requests.post(f"{API}/api/sensor", json=updates, headers=HEADERS, timeout=5)
        time.sleep(interval)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "live"
    backfill() if mode == "backfill" else live()
