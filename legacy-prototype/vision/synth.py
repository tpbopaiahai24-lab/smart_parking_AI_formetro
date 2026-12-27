"""Test scenes and a demo video for the vision pipeline.

No real parking footage is bundled, so vehicles are real photographs of a bus (shipped with Ultralytics)
pasted into bays on a drawn lot. This checks the detection-to-slot logic end to end. It is NOT a measure of
accuracy on real CCTV footage.
"""
import cv2
import numpy as np

from slots import grid_slots

SIZE = (1280, 720)
BAY_W, BAY_H = 190, 130


def default_slots():
    return grid_slots(SIZE, rows=2, cols=5, x0=100, y0=120, w=BAY_W, h=BAY_H, gap_x=20, gap_y=300)


def vehicle_sprite():
    from ultralytics.utils import ASSETS
    img = cv2.imread(str(ASSETS / "bus.jpg"))
    crop = img[231:756, 22:805]                           # bus bounding box in bus.jpg
    return cv2.resize(crop, (BAY_W - 14, BAY_H - 12))


def background(rng, slots):
    bg = np.full((SIZE[1], SIZE[0], 3), 105, np.uint8)
    bg = np.clip(bg + rng.normal(0, 4, bg.shape), 0, 255).astype(np.uint8)
    bg = cv2.GaussianBlur(bg, (3, 3), 0)
    for p in slots.polys:
        cv2.polylines(bg, [p.reshape(-1, 1, 2)], True, (235, 235, 235), 3)
    return bg


def paste(frame, sprite, x, y):
    h, w = sprite.shape[:2]
    x0, y0 = max(x, 0), max(y, 0)
    x1, y1 = min(x + w, frame.shape[1]), min(y + h, frame.shape[0])
    if x1 > x0 and y1 > y0:
        frame[y0:y1, x0:x1] = sprite[y0 - y:y1 - y, x0 - x:x1 - x]


def scene(slots, occupied, rng, sprite=None, brightness=1.0, noise=3.0, moving_x=None, bg=None, shadows=0.0):
    sprite = sprite if sprite is not None else vehicle_sprite()
    f = (bg if bg is not None else background(rng, slots)).copy()
    for i, occ in enumerate(occupied):
        if occ:
            x, y = slots.polys[i][0]
            s = np.clip(sprite.astype(np.float32) * rng.uniform(0.85, 1.1), 0, 255).astype(np.uint8)
            paste(f, s, int(x + 7 + rng.integers(-4, 5)), int(y + 6 + rng.integers(-3, 4)))
    if moving_x is not None:                              # a vehicle driving along the aisle
        paste(f, sprite, int(moving_x), 300)
    if shadows:                                          # dark patches (shadows, oil stains, puddles) on EMPTY bays
        for i, occ in enumerate(occupied):
            if not occ and rng.random() < shadows:
                x, y = slots.polys[i][0]
                ov = f.copy()
                cv2.ellipse(ov, (int(x + BAY_W * rng.uniform(.3, .7)), int(y + BAY_H * rng.uniform(.3, .7))),
                            (int(BAY_W * .3), int(BAY_H * .28)), 0, 0, 360, (30, 30, 30), -1)
                f = cv2.addWeighted(ov, 0.45, f, 0.55, 0)
    f = np.clip(f.astype(np.float32) * brightness + rng.normal(0, noise, f.shape), 0, 255).astype(np.uint8)
    return f


def make_demo_video(path, seconds=40, fps=10, seed=0):
    """Vehicles arrive and leave on a schedule, and one drives past along the aisle."""
    rng = np.random.default_rng(seed)
    slots, sprite = default_slots(), vehicle_sprite()
    bg = background(rng, slots)
    n = len(slots)
    # (slot index, arrive second, leave second)
    sched = [(0, 2, 30), (3, 5, 22), (4, 8, 38), (6, 3, 14), (7, 12, 35), (9, 16, 28), (1, 24, 40), (5, 20, 40)]
    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, SIZE)
    truth = []
    for k in range(seconds * fps):
        t = k / fps
        occ = [False] * n
        for s, a, l in sched:
            if a <= t < l:
                occ[s] = True
        mx = -200 + (t - 10) * 120 if 10 <= t < 20 else None      # crosses the aisle between t=10 and t=20
        brightness = 1.0 + 0.08 * np.sin(t / 6)                   # slow light change
        w.write(scene(slots, occ, rng, sprite, brightness, moving_x=mx, bg=bg))
        truth.append(occ)
    w.release()
    return truth


if __name__ == "__main__":
    # python vision/synth.py  -> writes vision/samples/{slots.json, empty_lot.jpg, demo_lot.mp4}
    import os
    out = os.path.join(os.path.dirname(__file__), "samples")
    os.makedirs(out, exist_ok=True)
    s = default_slots()
    s.H = np.array([[60 / SIZE[0], 0, 0], [0, 40 / SIZE[1], 0], [0, 0, 1]])   # pixels -> metres on a 60 x 40 m floor
    s.save(os.path.join(out, "slots.json"))
    r = np.random.default_rng(0)
    cv2.imwrite(os.path.join(out, "empty_lot.jpg"), scene(s, [False] * len(s), r, bg=background(r, s)))
    make_demo_video(os.path.join(out, "demo_lot.mp4"))
    print("wrote samples to", out)
