"""VeLoc-lite: simulated phone-motion localization in a garage (numpy only).

A car drives from the entrance to a parking spot. We simulate noisy phone sensing (speed from the
accelerometer, heading from the gyroscope), then compare:
  1. dead reckoning (just integrate the noisy signals), and
  2. a particle filter that also uses the floor map (cars stay on aisles) and virtual landmarks (turns at corners).
This follows the idea of Gao et al. (2018) at a much smaller scale. It runs on SIMULATED traces, so the errors
below are NOT comparable with the paper's field results.

  python localization/veloc_lite.py            # 200 simulated drives, prints a summary table
"""
import json
import sys

import numpy as np

W, Hh = 60.0, 40.0                  # garage floor, metres
AISLE = 6.0
MID_Y = 20.0
START = np.array([3.0, 3.0])
CORNERS = np.array([[3, 3], [57, 3], [57, 20], [3, 20], [57, 37], [3, 37]], dtype=float)
LANDMARK_SIGMA = 4.0
DT = 0.5
SLOT_W = 2.8
SLOTS = np.array([[x, y] for x in np.arange(9, 52, SLOT_W) for y in (MID_Y - 4.5, MID_Y + 4.5)])  # bays beside the middle aisle


def drivable(p):
    """True where a car can be: the loop aisles and the middle aisle."""
    x, y = p[..., 0], p[..., 1]
    h = AISLE / 2
    ring = (x <= AISLE) | (x >= W - AISLE) | (y <= AISLE) | (y >= Hh - AISLE)
    mid = np.abs(y - MID_Y) <= h
    return (ring | mid) & (x >= 0) & (x <= W) & (y >= 0) & (y <= Hh)


def true_route(rng):
    """Entrance -> two turns -> along the middle aisle -> stop. Returns waypoints and the stop x."""
    stop_x = rng.uniform(10, 50)
    if rng.random() < 0.5:   # east, north on the right, west along the middle aisle
        pts = [START, [57, 3], [57, MID_Y], [stop_x, MID_Y]]
    else:                    # north on the left, east along the middle aisle
        pts = [START, [3, MID_Y], [stop_x, MID_Y]]
    return np.array(pts, dtype=float)


def drive(route, rng, speed=2.5):
    """Sample true positions and headings every DT seconds, with smooth speed changes."""
    pos, head, t = [route[0].copy()], [], 0
    seg, p = 0, route[0].copy()
    v = speed
    while seg < len(route) - 1:
        d = route[seg + 1] - p
        n = np.linalg.norm(d)
        v = np.clip(v + rng.normal(0, 0.2), 1.5, 3.5)
        step = v * DT
        h = np.arctan2(d[1], d[0])
        if n <= step:
            p = route[seg + 1].copy()
            seg += 1
        else:
            p = p + d / n * step
        pos.append(p.copy())
        head.append(h)
    head.append(head[-1])
    return np.array(pos), np.unwrap(np.array(head))


def measure(pos, head, rng):
    """Noisy phone signals: speed with a scale bias, heading with drift and noise."""
    true_speed = np.linalg.norm(np.diff(pos, axis=0), axis=1) / DT
    scale = 1 + rng.normal(0, 0.05)                                  # accelerometer integration bias
    speed = np.maximum(true_speed * scale + rng.normal(0, 0.15, len(true_speed)), 0)
    drift = np.cumsum(np.full(len(head), np.deg2rad(0.15) * DT)) * rng.choice([-1, 1]) \
        + np.cumsum(rng.normal(0, np.deg2rad(0.8), len(head)))        # gyro bias plus random walk
    h_meas = head + drift
    return speed, h_meas


def dead_reckon(speed, h_meas, h0):
    p = START.copy()
    for k in range(len(speed)):
        a = h_meas[k] - h_meas[0] + h0
        p = p + speed[k] * DT * np.array([np.cos(a), np.sin(a)])
    return p


def particle_filter(speed, h_meas, h0, rng, n=600):
    pts = np.tile(START, (n, 1)) + rng.normal(0, 0.5, (n, 2))
    scale = rng.normal(1, 0.06, n)
    hoff = rng.normal(0, np.deg2rad(3), n)
    w = np.ones(n) / n
    last_event_head = h_meas[0]
    for k in range(len(speed)):
        a = h_meas[k] - h_meas[0] + h0 + hoff + rng.normal(0, np.deg2rad(1), n)
        pts = pts + (speed[k] * scale * DT + rng.normal(0, 0.1, n))[:, None] * np.stack([np.cos(a), np.sin(a)], 1)
        w = w * np.where(drivable(pts), 1.0, 1e-3)                    # map constraint
        if abs(h_meas[k] - last_event_head) > np.deg2rad(45):         # turn detected: virtual landmark
            d = np.linalg.norm(pts[:, None, :] - CORNERS[None], axis=2).min(axis=1)
            w = w * (np.exp(-d ** 2 / (2 * LANDMARK_SIGMA ** 2)) + 1e-3)
            last_event_head = h_meas[k]
        w = w / w.sum()
        if 1.0 / np.sum(w ** 2) < n / 2:                              # resample
            idx = rng.choice(n, n, p=w)
            pts, scale, hoff = pts[idx], scale[idx], hoff[idx]
            w = np.ones(n) / n
    return (pts * w[:, None]).sum(axis=0)


def nearest_slots(p, k):
    return set(np.argsort(np.linalg.norm(SLOTS - p, axis=1))[:k])


def evaluate(n_traces=200, seed=1):
    rng = np.random.default_rng(seed)
    err_dr, err_pf, hit3, hit5 = [], [], [], []
    for _ in range(n_traces):
        route = true_route(rng)
        pos, head = drive(route, rng)
        speed, hm = measure(pos, head, rng)
        h0 = head[0]
        truth = pos[-1]
        est_dr = dead_reckon(speed, hm, h0)
        est_pf = particle_filter(speed, hm, h0, rng)
        err_dr.append(np.linalg.norm(est_dr - truth))
        err_pf.append(np.linalg.norm(est_pf - truth))
        true_slot = int(np.argmin(np.linalg.norm(SLOTS - truth, axis=1)))
        hit3.append(true_slot in nearest_slots(est_pf, 3))
        hit5.append(true_slot in nearest_slots(est_pf, 5))
    stat = lambda e: {"median_m": round(float(np.median(e)), 2), "p90_m": round(float(np.percentile(e, 90)), 2),
                      "max_m": round(float(np.max(e)), 2)}
    return {"traces": n_traces, "dead_reckoning": stat(err_dr), "particle_filter": stat(err_pf),
            "true_slot_in_top3_candidates": round(float(np.mean(hit3)), 3),
            "true_slot_in_top5_candidates": round(float(np.mean(hit5)), 3)}


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    r = evaluate(n)
    print("SIMULATED traces (not real phone data)\n")
    print(f"{'Method':<18}{'median (m)':>12}{'90th pct (m)':>14}{'max (m)':>10}")
    for k, name in (("dead_reckoning", "Dead reckoning"), ("particle_filter", "Particle filter")):
        s = r[k]
        print(f"{name:<18}{s['median_m']:>12}{s['p90_m']:>14}{s['max_m']:>10}")
    print(f"\ntrue slot among the 3 nearest candidates: {r['true_slot_in_top3_candidates']:.0%}")
    print(f"true slot among the 5 nearest candidates: {r['true_slot_in_top5_candidates']:.0%}")
    json.dump(r, open("localization_results.json", "w"), indent=2)
