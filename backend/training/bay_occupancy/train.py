"""Train the small bay-occupancy network that ships in app/assets/.

Data: CNRPark+EXT patches (https://github.com/fabiocarrara/deep-parking/releases/tag/archive, ODbL).
  python train.py --data DIR --out bay_occupancy.onnx
DIR holds the two extracted patch archives as DIR/a (CNRPark) and DIR/b (CNR-EXT).

Split by camera, never by image, because neighbouring frames show the same parked cars:
  train  CNR-EXT cameras 1 2 3 5 6 7      validate  camera 9 (early stopping, calibration)
  test   CNR-EXT cameras 4 8, and CNRPark cameras A B (other months, never used for any choice)
"""
import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

STORE, SIZE = 72, 64
TRAIN, VALIDATE, TEST = (1, 2, 3, 5, 6, 7), (9,), (4, 8)


class Block(nn.Sequential):
    def __init__(self, a, b, stride):
        super().__init__(nn.Conv2d(a, a, 3, stride, 1, groups=a, bias=False), nn.BatchNorm2d(a), nn.ReLU(True),
                         nn.Conv2d(a, b, 1, bias=False), nn.BatchNorm2d(b), nn.ReLU(True))


class BayNet(nn.Module):
    """About 60k parameters. Output is one logit, positive for occupied."""
    def __init__(self):
        super().__init__()
        self.body = nn.Sequential(
            nn.Conv2d(3, 24, 3, 2, 1, bias=False), nn.BatchNorm2d(24), nn.ReLU(True),
            Block(24, 48, 1), Block(48, 64, 2), Block(64, 96, 1), Block(96, 128, 2), Block(128, 160, 1), Block(160, 160, 2))
        self.head = nn.Linear(160, 1)

    def forward(self, x):
        return self.head(self.body(x).mean((2, 3)))


def read(paths):
    def one(path):
        return cv2.resize(cv2.imread(str(path)), (STORE, STORE), interpolation=cv2.INTER_AREA)
    with ThreadPoolExecutor(4) as pool:
        return torch.from_numpy(np.stack(list(pool.map(one, paths)))).permute(0, 3, 1, 2)


def extended(root, cameras):
    rows = [line.split() for c in cameras for line in (root / f"b/LABELS/camera{c}.txt").read_text().splitlines()]
    return [root / "b/PATCHES" / r[0] for r in rows], torch.tensor([float(r[1]) for r in rows])


def original(root):
    paths = [p for cam in "AB" for p in sorted((root / "a" / cam).rglob("*.jpg"))]
    return paths, torch.tensor([float(p.parent.name == "busy") for p in paths])


def augment(x):
    """Imitate other viewpoints, hand-drawn bays, weather, night, blur and low resolution."""
    n = len(x)
    def u(low, high, *shape):
        return torch.empty(n, *shape).uniform_(low, high)
    angle, zoom, aspect, shear = u(-.3, .3), u(.72, 1.3), u(.8, 1.25), u(-.2, .2)
    flip = (torch.rand(n) < .5).float() * 2 - 1
    cos, sin = torch.cos(angle), torch.sin(angle)
    theta = torch.stack([torch.stack([flip * cos * zoom * aspect, (shear - sin) * zoom, u(-.18, .18)], 1),
                         torch.stack([flip * sin * zoom, cos * zoom / aspect, u(-.18, .18)], 1)], 1)
    x = F.grid_sample(x, F.affine_grid(theta, (n, 3, SIZE, SIZE), align_corners=False), padding_mode="reflection", align_corners=False)
    k = int(torch.randint(0, 4, ()))
    if k == 0:
        small = int(torch.randint(14, 40, ()))
        x = F.interpolate(F.interpolate(x, size=small, mode="area"), size=SIZE, mode="bilinear")
    elif k == 1:
        x = F.avg_pool2d(x, 3, 1, 1)
    x = x.clamp(0, 1) ** torch.exp(u(-.6, .6, 1, 1, 1))
    mean = x.mean((1, 2, 3), keepdim=True)
    x = (x - mean) * u(.5, 1.5, 1, 1, 1) + mean * u(.7, 1.3, 1, 1, 1)
    x = x * u(.85, 1.15, 3, 1, 1)
    dark = (torch.rand(n, 1, 1, 1) < .2).float()
    x = x * (1 - dark * u(.5, .88, 1, 1, 1))
    grey = (torch.rand(n, 1, 1, 1) < .15).float()
    x = x * (1 - grey) + x.mean(1, keepdim=True) * grey
    return (x + torch.randn_like(x) * u(0, .05, 1, 1, 1)).clamp(0, 1)


def normalise(x):
    """Per-crop brightness and contrast normalisation. It is part of the exported graph."""
    mean = x.mean((1, 2, 3), keepdim=True)
    return (x - mean) / (((x - mean) ** 2).mean((1, 2, 3), keepdim=True) + 1e-3) ** .5


def plain(x):
    return F.interpolate(x.float() / 255, size=SIZE, mode="area")


@torch.no_grad()
def logits(model, x):
    model.eval()
    return torch.cat([model(normalise(plain(x[i:i + 512])))[:, 0] for i in range(0, len(x), 512)])


def score(z, y):
    p, t = z > 0, y > .5
    tp, fp, fn = (p & t).sum().item(), (p & ~t).sum().item(), (~p & t).sum().item()
    return dict(bays=len(y), occupied_share=round(t.float().mean().item(), 3), accuracy=round((p == t).float().mean().item(), 4),
                precision=round(tp / max(tp + fp, 1), 4), recall=round(tp / max(tp + fn, 1), 4))


class Export(nn.Module):
    def __init__(self, model, temperature):
        super().__init__()
        self.model, self.t = model, temperature

    def forward(self, x):
        return torch.sigmoid(self.model(normalise(x)) / self.t)


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--data", type=Path, required=True)
    args.add_argument("--out", type=Path, default=Path("bay_occupancy.onnx"))
    args.add_argument("--epochs", type=int, default=8)
    args = args.parse_args()
    torch.manual_seed(7)
    began = time.time()
    paths, y = extended(args.data, TRAIN)
    x = read(paths)
    vp, vy = extended(args.data, VALIDATE)
    vx = read(vp)
    print("loaded", len(x), len(vx), round(time.time() - began), "s", flush=True)
    model = BayNet()
    print("parameters", sum(p.numel() for p in model.parameters()))
    steps = len(x) // 128
    opt = torch.optim.AdamW(model.parameters(), 3e-3, weight_decay=1e-2)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, 6e-3, total_steps=steps * args.epochs)
    best, state = 9., None
    for epoch in range(args.epochs):
        model.train()
        order = torch.randperm(len(x))
        for s in range(steps):
            pick = order[s * 128:(s + 1) * 128]
            target = y[pick] * .96 + .02
            loss = F.binary_cross_entropy_with_logits(model(normalise(augment(x[pick].float() / 255)))[:, 0], target)
            opt.zero_grad(); loss.backward(); opt.step(); sched.step()
        z = logits(model, vx)
        bce = F.binary_cross_entropy_with_logits(z, vy).item()
        print(epoch, "validation loss", round(bce, 4), score(z, vy), round(time.time() - began), "s", flush=True)
        if bce < best:
            best, state = bce, {k: v.clone() for k, v in model.state_dict().items()}
    model.load_state_dict(state)
    z = logits(model, vx)
    temperature = min((F.binary_cross_entropy_with_logits(z / t, vy).item(), t) for t in np.arange(.4, 3, .05))[1]
    report = {"split": "by camera; test cameras were not used for training or any choice", "temperature": round(float(temperature), 2),
              "validation_camera_9": score(z, vy)}
    for name, (p, t) in {"test_camera_4": extended(args.data, (4,)), "test_camera_8": extended(args.data, (8,)),
                         "test_cnrpark_a_b": original(args.data)}.items():
        images = read(p)
        report[name] = score(logits(model, images), t)
        report[name + "_simulated_night"] = score(logits(model, (images.float() * .2).to(torch.uint8)), t)
    print(json.dumps(report, indent=2), flush=True)
    args.out.with_suffix(".json").write_text(json.dumps(report, indent=2))
    torch.save(model.state_dict(), args.out.with_suffix(".state"))
    model.eval()
    torch.onnx.export(Export(model, float(temperature)).eval(), torch.zeros(2, 3, SIZE, SIZE), str(args.out), opset_version=12,
                      input_names=["crops"], output_names=["occupied"], dynamic_axes={"crops": {0: "n"}, "occupied": {0: "n"}}, dynamo=False)


if __name__ == "__main__":
    main()
