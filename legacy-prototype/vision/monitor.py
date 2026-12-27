"""Real-time parking monitor: video -> vehicle detection -> slot occupancy -> parking API.

  python vision/monitor.py --source lot.mp4 --slots slots.json --method yolo --api http://127.0.0.1:5000 --facility 1
  python vision/monitor.py --source 0 --slots slots.json --method hybrid --reference empty.jpg   # webcam / RTSP url also work

Methods: yolo (YOLOv8 + overlap with slot polygons), classical (difference to an empty-lot image),
hybrid (YOLO, with the classical test catching vehicles that YOLO misses).
"""
import argparse
import os
import sys
import time

import cv2

sys.path.insert(0, os.path.dirname(__file__))
from classical import ReferenceDiffClassifier  # noqa: E402
from mapper import assign  # noqa: E402
from slots import SlotMap  # noqa: E402
from temporal import Debouncer  # noqa: E402


class Monitor:
    def __init__(self, slots, method="yolo", detector=None, reference=None, debounce=4,
                 min_overlap=0.30, hybrid_fraction=0.45):
        self.slots, self.method = slots, method
        self.detector, self.min_overlap, self.hybrid_fraction = detector, min_overlap, hybrid_fraction
        self.classifier = ReferenceDiffClassifier(reference, slots) if reference is not None else None
        if method in ("classical", "hybrid") and self.classifier is None:
            raise ValueError("classical/hybrid need a reference image of the empty lot")
        if method in ("yolo", "hybrid") and detector is None:
            raise ValueError("yolo/hybrid need a detector")
        self.deb = Debouncer(len(slots), debounce)

    def raw(self, frame):
        """Per-slot occupancy for one frame, before debouncing."""
        dets, transit, occ_info, yolo = [], [], None, None
        if self.method in ("yolo", "hybrid"):
            dets = self.detector.detect(frame)
            occ_info, transit = assign(dets, self.slots, self.min_overlap)
            yolo = [o is not None for o in occ_info]
        if self.method == "yolo":
            reading = yolo
        elif self.method == "classical":
            reading, _ = self.classifier.occupied(frame)
        else:
            _, fr = self.classifier.occupied(frame)
            reading = [y or f >= self.hybrid_fraction for y, f in zip(yolo, fr)]
        return reading, dets, transit, occ_info

    def step(self, frame):
        reading, dets, transit, occ_info = self.raw(frame)
        changed = self.deb.update(reading)
        return {"reading": reading, "state": list(self.deb.state), "changed": changed,
                "detections": dets, "transit": transit, "assigned": occ_info}

    def draw(self, frame, res, fps=None):
        v = frame.copy()
        for i, p in enumerate(self.slots.polys):
            occ = res["state"][i]
            col = (60, 60, 230) if occ else (80, 200, 80)
            cv2.polylines(v, [p.reshape(-1, 1, 2)], True, col, 3)
            c = self.slots.centre(i).astype(int)
            cv2.putText(v, self.slots.labels[i], (int(c[0]) - 30, int(c[1]) + 5), cv2.FONT_HERSHEY_SIMPLEX, 0.55, col, 2)
        for d in res["detections"]:
            x1, y1, x2, y2 = map(int, d.box)
            cv2.rectangle(v, (x1, y1), (x2, y2), (255, 160, 0), 2)
            cv2.putText(v, f"{d.cls} {d.conf:.2f}", (x1, max(y1 - 6, 12)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 160, 0), 2)
        free = len(res["state"]) - sum(res["state"])
        txt = f"Free {free}/{len(res['state'])}" + (f"   {fps:.1f} fps" if fps else "")
        cv2.rectangle(v, (0, 0), (330, 34), (30, 30, 30), -1)
        cv2.putText(v, txt, (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
        return v


class ApiPusher:
    """Sends slot changes to the parking API, plus a periodic heartbeat so the server knows the camera is alive."""

    def __init__(self, base, facility, labels, heartbeat=120, key=None):
        import requests
        self.r, self.base, self.heartbeat, self.last = requests.Session(), base.rstrip("/"), heartbeat, 0
        if key:
            self.r.headers["X-API-Key"] = key
        slots = self.r.get(f"{self.base}/api/availability", params={"facility": facility}, timeout=5).json()["slots"]
        by_label = {s["label"]: s["id"] for s in slots}
        missing = [l for l in labels if l not in by_label]
        if missing:
            raise ValueError(f"slot labels not in facility {facility}: {missing}")
        self.ids = [by_label[l] for l in labels]

    def event(self, i, kind, conf=None, xy=None):
        body = {"slot_id": self.ids[i], "event": kind, "confidence": conf}
        if xy:
            body["x"], body["y"] = round(xy[0], 2), round(xy[1], 2)
        self.r.post(f"{self.base}/api/camera/event", json=body, timeout=5)

    def push(self, state, changed, force=False):
        now = time.time()
        full = force or now - self.last >= self.heartbeat
        idx = range(len(state)) if full else changed
        updates = [{"slot_id": self.ids[i], "status": "occupied" if state[i] else "free"} for i in idx]
        if updates:
            self.r.post(f"{self.base}/api/sensor", json=updates, timeout=5)
            if full:
                self.last = now
        return len(updates)


def run(args):
    slots = SlotMap.load(args.slots)
    detector = None
    if args.method in ("yolo", "hybrid"):
        from detector import VehicleDetector
        detector = VehicleDetector(args.weights, conf=args.conf)
    reference = cv2.imread(args.reference) if args.reference else None
    mon = Monitor(slots, args.method, detector, reference, args.debounce)
    pusher = ApiPusher(args.api, args.facility, slots.labels, args.heartbeat, args.api_key) if args.api else None
    cap = cv2.VideoCapture(int(args.source) if str(args.source).isdigit() else args.source)
    writer, n, done, t0, first = None, 0, 0, time.time(), True
    while True:
        ok, frame = cap.read()
        if not ok or (args.max_frames and n >= args.max_frames):
            break
        n += 1
        if n % args.every:
            continue
        done += 1
        if (frame.shape[1], frame.shape[0]) != tuple(slots.size):
            frame = cv2.resize(frame, tuple(slots.size))
        res = mon.step(frame)
        fps = done / (time.time() - t0)
        for i in res["changed"]:
            print(f"[frame {n}] {slots.labels[i]} -> {'OCCUPIED' if res['state'][i] else 'free'}")
        for t in res["transit"]:
            if done % 10 == 0:
                fl = f", floor position {t['floor_xy'][0]:.1f} m, {t['floor_xy'][1]:.1f} m" if t["floor_xy"] else ""
                print(f"[frame {n}] vehicle moving near {t['nearest_slot']} at pixel {t['image_xy']}{fl}")
        if pusher:
            for i in res["changed"]:
                a = res["assigned"][i] if res["assigned"] else None
                conf = res["detections"][a[0]].conf if a else None
                gp = res["detections"][a[0]].ground_point if a else None
                pusher.event(i, "arrived" if res["state"][i] else "left", conf, slots.to_floor(gp) if gp else None)
            pusher.push(res["state"], res["changed"], force=first)
            first = False
        if args.out or args.show:
            v = mon.draw(frame, res, fps)
            if args.out:
                if writer is None:
                    writer = cv2.VideoWriter(args.out, cv2.VideoWriter_fourcc(*"mp4v"),
                                             max(cap.get(cv2.CAP_PROP_FPS) / args.every, 1), tuple(slots.size))
                writer.write(v)
            if args.show:
                cv2.imshow("parking", v)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    if writer:
        writer.release()
    print(f"read {n} frames, processed {done} in {time.time() - t0:.1f}s")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", required=True, help="video file, camera index, or RTSP url")
    ap.add_argument("--slots", required=True, help="slot polygons JSON (see slots.py)")
    ap.add_argument("--method", choices=["yolo", "classical", "hybrid"], default="yolo")
    ap.add_argument("--weights", default="yolov8n.pt")
    ap.add_argument("--conf", type=float, default=0.25)
    ap.add_argument("--reference", help="image of the empty lot (classical/hybrid)")
    ap.add_argument("--api", help="parking API base url, e.g. http://127.0.0.1:5000")
    ap.add_argument("--api-key", default=os.environ.get("INGEST_KEY"), help="X-API-Key if the server sets INGEST_KEY")
    ap.add_argument("--facility", type=int, default=1)
    ap.add_argument("--every", type=int, default=2, help="process every Nth frame")
    ap.add_argument("--debounce", type=int, default=4, help="frames a change must persist")
    ap.add_argument("--heartbeat", type=int, default=120, help="seconds between full status pushes")
    ap.add_argument("--out", help="write annotated video here")
    ap.add_argument("--show", action="store_true")
    ap.add_argument("--max-frames", type=int, default=0)
    run(ap.parse_args())


if __name__ == "__main__":
    main()
