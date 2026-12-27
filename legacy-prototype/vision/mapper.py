"""Map detected vehicles to parking slots, and locate vehicles that are not in a bay."""
import cv2
import numpy as np


def _overlap(det, slots, i, shape):
    m = np.zeros(shape, np.uint8)
    cv2.fillPoly(m, [det.footprint], 1)
    inter = np.logical_and(m.astype(bool), slots.masks[i]).sum()
    denom = min(m.sum(), slots.areas[i])
    return inter / denom if denom else 0.0


def assign(detections, slots, min_overlap=0.30):
    """One vehicle per slot, one slot per vehicle, best overlaps first.

    Returns (occupancy, transit): occupancy[i] = (detection index, overlap) or None;
    transit = list of dicts for vehicles outside every bay (moving along an aisle), with nearest slot.
    """
    shape = (slots.size[1], slots.size[0])
    ov = np.zeros((len(detections), len(slots)))
    for d, det in enumerate(detections):
        for s in range(len(slots)):
            ov[d, s] = _overlap(det, slots, s, shape)
    occupancy = [None] * len(slots)
    used = set()
    for flat in np.argsort(-ov, axis=None):
        d, s = divmod(int(flat), len(slots))
        if ov[d, s] < min_overlap:
            break
        if d in used or occupancy[s] is not None:
            continue
        occupancy[s] = (d, float(ov[d, s]))
        used.add(d)
    transit = []
    for d, det in enumerate(detections):
        if d in used:
            continue
        gp = det.ground_point
        gx, gy = int(gp[0]), int(gp[1])
        inside_taken = any(occupancy[s] is not None and 0 <= gy < slots.size[1] and 0 <= gx < slots.size[0]
                           and slots.masks[s][gy, gx] for s in range(len(slots)))
        if inside_taken:               # a second box on a vehicle that already fills a bay, not a moving vehicle
            continue
        j = int(np.argmin([np.linalg.norm(slots.centre(i) - gp) for i in range(len(slots))]))
        transit.append({"detection": d, "class": det.cls, "image_xy": [round(gp[0]), round(gp[1])],
                        "floor_xy": slots.to_floor(gp), "nearest_slot": slots.labels[j]})
    return occupancy, transit
