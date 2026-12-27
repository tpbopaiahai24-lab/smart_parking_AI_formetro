"""Measure per-slot occupancy accuracy of each method on generated scenes.

  python vision/evaluate.py [N]       # N scenes, default 40. Uses bus-photo test scenes (see synth.py).
"""
import os
import sys

import numpy as np


def weather_and_lighting(frame, condition, rng):
    """Deterministic synthetic camera degradations, applied after scene rendering."""
    import cv2
    image = frame.copy().astype(np.float32)
    if condition == "night":
        image = image * .38 + 12
    elif condition == "rain":
        image = image * .72
        h, w = image.shape[:2]
        for _ in range(max(12, w // 3)):
            x, y = int(rng.integers(0, w)), int(rng.integers(0, h))
            cv2.line(image, (x, y), (x-2, min(h-1, y+8)), (190, 200, 210), 1)
        image = cv2.GaussianBlur(image, (3, 3), .55)
    elif condition == "glare":
        h, w = image.shape[:2]
        overlay = np.zeros_like(image)
        cv2.circle(overlay, (int(w*.75), int(h*.25)), max(12, w//5), (235, 245, 255), -1)
        overlay = cv2.GaussianBlur(overlay, (0, 0), max(4, w//12))
        image = np.clip(image + overlay * .72, 0, 255)
    elif condition == "shadow":
        h, w = image.shape[:2]
        mask = np.zeros((h, w), np.float32)
        points = np.array([[int(w*.05), int(h*.12)], [int(w*.7), int(h*.25)],
                           [int(w*.95), int(h*.85)], [int(w*.3), int(h*.7)]], np.int32)
        cv2.fillPoly(mask, [points], .48)
        image *= (1 - mask[..., None])
    elif condition != "clean":
        raise ValueError(f"unknown camera condition: {condition}")
    return np.uint8(np.clip(image, 0, 255))

sys.path.insert(0, os.path.dirname(__file__))
import synth  # noqa: E402
from classical import ReferenceDiffClassifier  # noqa: E402
from mapper import assign  # noqa: E402


def evaluate(n=40, seed=0, weights="yolov8n.pt", shadows=0.0, condition="clean"):
    from detector import VehicleDetector
    rng = np.random.default_rng(seed)
    slots, sprite = synth.default_slots(), synth.vehicle_sprite()
    bg = synth.background(rng, slots)
    ref = synth.scene(slots, [False] * len(slots), rng, sprite, bg=bg)
    clf, det = ReferenceDiffClassifier(ref, slots), VehicleDetector(weights)
    names = ("yolo", "classical", "hybrid")
    tot = 0
    tp, fp, fn, correct = ({m: 0 for m in names} for _ in range(4))
    for _ in range(n):
        occ = (rng.random(len(slots)) < 0.5).tolist()
        f = synth.scene(slots, occ, rng, sprite, brightness=rng.uniform(0.85, 1.15), bg=bg, shadows=shadows)
        f = weather_and_lighting(f, condition, rng)
        o, _ = assign(det.detect(f), slots)
        y = [x is not None for x in o]
        c, frac = clf.occupied(f)
        h = [a or fr >= 0.45 for a, fr in zip(y, frac)]
        for m, pred in (("yolo", y), ("classical", c), ("hybrid", h)):
            for p, t in zip(pred, occ):
                correct[m] += p == t
                tp[m] += p and t
                fp[m] += p and not t
                fn[m] += (not p) and t
        tot += len(occ)
    out = {}
    for m in names:
        out[m] = {"accuracy": round(correct[m] / tot, 3), "precision": round(tp[m] / max(tp[m] + fp[m], 1), 3),
                  "recall": round(tp[m] / max(tp[m] + fn[m], 1), 3)}
    return out, tot


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    w = os.environ.get("YOLO_WEIGHTS", "yolov8n.pt")
    for condition in ("clean", "night", "rain", "shadow", "glare"):
        res, checked = evaluate(n, weights=w, condition=condition, shadows=.25 if condition == "shadow" else 0)
        print(f"\n{condition} condition: {checked} slot readings on generated bus-photo scenes (NOT real CCTV footage)")
        print(f"{'method':<11}{'accuracy':>10}{'precision':>11}{'recall':>8}")
        for m, r in res.items():
            print(f"{m:<11}{r['accuracy']:>10}{r['precision']:>11}{r['recall']:>8}")


def evaluate_video(weights="yolov8n.pt", every=5, debounce=2):
    """Replay the demo video through each method. Reports frame-level slot accuracy and how late changes are noticed."""
    import tempfile

    import cv2
    from detector import VehicleDetector
    from monitor import Monitor
    tmp = os.path.join(tempfile.mkdtemp(), "demo.mp4")
    truth = synth.make_demo_video(tmp)
    slots = synth.default_slots()
    rng = np.random.default_rng(0)
    ref = synth.scene(slots, [False] * len(slots), rng, bg=synth.background(np.random.default_rng(0), slots))
    det = VehicleDetector(weights)
    out = {}
    for method in ("yolo", "classical", "hybrid"):
        mon = Monitor(slots, method, det, ref, debounce)
        cap = cv2.VideoCapture(tmp)
        ok_n = tot = 0
        delays = []
        pending = {}
        k = 0
        prev_truth = [False] * len(slots)
        while True:
            ok, f = cap.read()
            if not ok:
                break
            t = truth[k]
            for i in range(len(slots)):
                if t[i] != prev_truth[i]:
                    pending[i] = k
            prev_truth = t
            if k % every == 0:
                res = mon.step(f)
                for i in range(len(slots)):
                    ok_n += res["state"][i] == t[i]
                    tot += 1
                    if i in pending and res["state"][i] == t[i]:
                        delays.append((k - pending.pop(i)) / 10.0)
            k += 1
        out[method] = {"frame_accuracy": round(ok_n / tot, 3),
                       "mean_delay_s": round(float(np.mean(delays)), 2) if delays else None,
                       "changes_detected": len(delays)}
    return out


if __name__ == "__main__" and "--video" in sys.argv:
    print("\nDemo video replay (40 s, 10 slots, 14 arrivals/departures):")
    for m, r in evaluate_video(os.environ.get("YOLO_WEIGHTS", "yolov8n.pt")).items():
        print(f"  {m:<10} accuracy {r['frame_accuracy']}  mean delay {r['mean_delay_s']} s  changes caught {r['changes_detected']}")
