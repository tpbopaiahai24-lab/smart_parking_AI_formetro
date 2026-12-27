"""Validation and recording-level splits for camera-domain evaluation."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path
import random

from PIL import Image
from app.services.ai.parking_spaces.geometry import validate_polygon, bounding_box
from .camera_frames import fingerprint

LABELS = {"available", "occupied", "uncertain"}


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False), encoding="utf-8")


def image_path(root, name):
    root = Path(root).resolve()
    path = (root / name).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("Missing or invalid image path: " + str(name))
    return path


def pixel_polygon(coords, width, height):
    if not isinstance(coords, list) or len(coords) < 6 or len(coords) % 2:
        raise ValueError("Expected a flat polygon with at least three vertices")
    if any(not isinstance(v, (int, float)) or not math.isfinite(v) for v in coords):
        raise ValueError("Polygon coordinates must be finite numbers")
    return validate_polygon([(x / width, y / height) for x, y in zip(coords[::2], coords[1::2])])


def load_dataset(root, require_reviewed=True):
    root = Path(root).resolve()
    manifest = read_json(root / "frames.json")
    session, camera, video = (manifest.get(k) for k in ("session_id", "camera_id", "video_sha256"))
    if not all(isinstance(v, str) and v.strip() for v in (session, camera, video)):
        raise ValueError("Session, camera and video fingerprint are required")
    if len(video) != 64 or any(c not in "0123456789abcdef" for c in video):
        raise ValueError("Invalid video SHA-256")
    frames, paths, numbers = {}, set(), set()
    for frame in manifest["frames"]:
        fid, number = frame["id"], frame["frame_number"]
        if fid in frames or number in numbers or not isinstance(number, int) or number < 0:
            raise ValueError("Duplicate or invalid frame ID/number")
        timestamp = frame["timestamp_seconds"]
        if not isinstance(timestamp, (int, float)) or not math.isfinite(timestamp) or timestamp < 0:
            raise ValueError("Invalid timestamp")
        path = image_path(root, frame["file_name"])
        if path in paths:
            raise ValueError("Duplicate image path")
        if not frame.get("image_sha256") or fingerprint(path) != frame["image_sha256"]:
            raise ValueError("Image fingerprint mismatch")
        with Image.open(path) as image:
            if image.size != (frame["width"], frame["height"]):
                raise ValueError("Image dimensions disagree with manifest")
            image.verify()
        frames[fid] = frame
        paths.add(path)
        numbers.add(number)
    if not frames:
        raise ValueError("No frames in manifest")
    coco = read_json(root / "annotations.json")
    categories = {c["id"]: c["name"] for c in coco["categories"]}
    if categories != {1: "parking_space"}:
        raise ValueError("Expected one parking_space category with ID 1")
    images = {}
    for image in coco["images"]:
        fid = image["id"]
        if fid in images or fid not in frames or any(image.get(k) != frames[fid][k]
            for k in ("file_name", "width", "height")):
            raise ValueError("COCO image does not match frame manifest")
        images[fid] = image
    if set(images) != set(frames):
        raise ValueError("COCO images must include every manifest frame")
    reviewed = set(coco.get("reviewed_image_ids", []))
    if not reviewed <= set(frames):
        raise ValueError("Reviewed image ID not in manifest")
    if require_reviewed and reviewed != set(frames):
        missing = sorted((frames[fid]["file_name"] for fid in set(frames) - reviewed))
        raise ValueError("Review every frame before evaluation or splitting. Unreviewed frames: "
                         + ", ".join(missing))
    annotations, ids = defaultdict(list), set()
    for ann in coco["annotations"]:
        aid, fid = ann["id"], ann["image_id"]
        if aid in ids or fid not in frames or ann["category_id"] != 1:
            raise ValueError("Duplicate annotation ID or invalid image/category reference")
        ids.add(aid)
        if ann.get("occupancy") not in LABELS:
            raise ValueError("Invalid occupancy label")
        segments = ann.get("segmentation")
        if not isinstance(segments, list) or len(segments) != 1:
            raise ValueError("Expected one polygon per bay")
        frame = frames[fid]
        poly = pixel_polygon(segments[0], frame["width"], frame["height"])
        annotations[fid].append({"polygon": poly, "occupancy": ann["occupancy"], "id": aid})
    dataset_id = sha256(json.dumps([session, camera, video]).encode()).hexdigest()[:20]
    digest = sha256((fingerprint(root / "frames.json") + fingerprint(root / "annotations.json")).encode()).hexdigest()
    return {"root": root, "id": dataset_id, "fingerprint": digest, "session": session,
            "camera": camera, "video": video, "frames": frames, "annotations": annotations,
            "reviewed": reviewed}


def components(datasets, group_by="session"):
    if group_by not in ("session", "camera"):
        raise ValueError("group_by must be session or camera")
    parent = list(range(len(datasets)))
    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    seen = {}
    for i, data in enumerate(datasets):
        keys = [("session", data["session"]), ("video", data["video"])]
        if group_by == "camera":
            keys.append(("camera", data["camera"]))
        for key in keys:
            if key in seen:
                parent[find(i)] = find(seen[key])
            else:
                seen[key] = i
    groups = defaultdict(list)
    for i, data in enumerate(datasets):
        groups[find(i)].append(data["id"])
    return sorted(sorted(group) for group in groups.values())


def make_split(datasets, group_by="session", seed=42):
    if len({d["id"] for d in datasets}) != len(datasets):
        raise ValueError("Duplicate dataset")
    groups = components(datasets, group_by)
    if len(groups) < 3:
        raise ValueError("At least three independent recording groups are required; one clip cannot be split")
    random.Random(seed).shuffle(groups)
    n_test = max(1, len(groups) // 5)
    n_val = max(1, len(groups) // 5)
    mapping = {}
    for i, group in enumerate(groups):
        split = "test" if i < n_test else "val" if i < n_test + n_val else "train"
        mapping.update({did: split for did in group})
    return {"schema_version": 1, "seed": seed, "group_by": group_by, "splits": mapping,
            "fingerprints": {d["id"]: d["fingerprint"] for d in datasets}}


def verify_split(datasets, split):
    ids = {d["id"] for d in datasets}
    if len(ids) != len(datasets) or ids != set(split["splits"]) or ids != set(split["fingerprints"]):
        raise ValueError("Split must cover exactly the supplied datasets")
    if any(split["fingerprints"][d["id"]] != d["fingerprint"] for d in datasets):
        raise ValueError("Dataset annotations or manifest changed since splitting")
    if set(split["splits"].values()) != {"train", "val", "test"}:
        raise ValueError("Train, validation and test groups are required")
    for group in components(datasets, split["group_by"]):
        if len({split["splits"][did] for did in group}) != 1:
            raise ValueError("Recording or camera leakage across splits")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    validate = sub.add_parser("validate")
    validate.add_argument("--datasets", nargs="+", required=True)
    split = sub.add_parser("split")
    split.add_argument("--datasets", nargs="+", required=True)
    split.add_argument("--group-by", choices=["session", "camera"], default="session")
    split.add_argument("--seed", type=int, default=42)
    split.add_argument("--output", required=True)
    args = p.parse_args()
    datasets = [load_dataset(root) for root in args.datasets]
    if args.command == "validate":
        print("Validated", len(datasets), "datasets;", sum(len(d["frames"]) for d in datasets), "frames")
    else:
        output = Path(args.output)
        if output.exists():
            raise ValueError("Split output already exists")
        write_json(output, make_split(datasets, args.group_by, args.seed))
        print("Wrote", output)


if __name__ == "__main__":
    main()
