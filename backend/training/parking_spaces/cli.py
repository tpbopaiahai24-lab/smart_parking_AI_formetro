"""Local MetaPKLot COCO conversion and explicit training commands."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import random
import shutil

from app.services.ai.parking_spaces.geometry import (
    validate_polygon, bounding_box, clip, box_polygon, area,
)
from app.services.ai.parking_spaces.segmentation import crop_bay


def read_coco(paths, issues=None):
    if isinstance(paths, (str, Path)):
        paths = [paths]
    labels = {"empty": "available", "available": "available", "occupied": "occupied"}
    images, annotations, seen_files = {}, defaultdict(list), set()
    for path in paths:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        categories = {c["id"]: c["name"].lower().strip() for c in data["categories"]}
        if not categories or any(name not in labels for name in categories.values()):
            raise ValueError("Use parking-spot COCO annotations with empty/occupied categories, not vehicle annotations")
        local = {}
        for im in data["images"]:
            if not isinstance(im, dict) or "id" not in im:
                if issues is None:
                    raise ValueError("Image is missing an ID")
                issues.append({"file": str(path), "reason": "missing_image_id"})
                continue
            filename = im.get("file_name")
            if im["id"] in local or (filename and filename in seen_files):
                raise ValueError("Duplicate image ID or file path")
            key = len(images)
            local[im["id"]] = key
            images[key] = im
            if filename:
                seen_files.add(filename)
        for ann in data["annotations"]:
            if not isinstance(ann, dict):
                if issues is None:
                    raise ValueError("Invalid annotation")
                issues.append({"file": str(path), "reason": "invalid_annotation_object"})
                continue
            if ann.get("image_id") not in local or ann.get("category_id") not in categories:
                if issues is None:
                    raise ValueError("Annotation references an unknown image or category")
                issues.append({"file": str(path), "reason": "unknown_annotation_reference"})
                if ann.get("image_id") in local:
                    annotations[local[ann["image_id"]]].append((None, "invalid_reference"))
                continue
            annotations[local[ann["image_id"]]].append((ann, labels[categories[ann["category_id"]]]))
    return images, annotations


def group_key(im):
    if not im.get("dataset") or not im.get("subset"):
        raise ValueError("Each image needs dataset and subset metadata for grouped splitting")
    return str(im["dataset"]).lower(), str(im["subset"]).lower()


def split_groups(images, seed, test_dataset=None, val_dataset=None, scene_map=None):
    """Group all views of the same physical scene into one split."""
    groups = sorted({group_key(im) for im in images.values()})
    scenes = {}
    for group in groups:
        key = "/".join(group)
        # Without a reviewed map, keep an entire dataset together.
        scene = scene_map.get(key) if scene_map is not None else group[0]
        if not isinstance(scene, str) or not scene.strip():
            raise ValueError("Missing scene mapping for " + key)
        scenes[group] = scene.strip().lower()
    sites = sorted(set(scenes.values()))
    if len(sites) < 3:
        raise ValueError("At least three independent scenes are required")
    rng = random.Random(seed)
    rng.shuffle(sites)
    test_dataset = test_dataset.lower() if test_dataset else None
    val_dataset = val_dataset.lower() if val_dataset else None
    if test_dataset and test_dataset == val_dataset:
        raise ValueError("Test and validation datasets must differ")
    datasets = {g[0] for g in groups}
    if any(d and d not in datasets for d in (test_dataset, val_dataset)):
        raise ValueError("Requested held-out dataset not found")
    def held_out(dataset):
        selected = {scenes[g] for g in groups if g[0] == dataset} if dataset else set()
        if dataset and any(scenes[g] in selected and g[0] != dataset for g in groups):
            raise ValueError("A held-out dataset shares a scene with another dataset")
        return selected
    test, val = held_out(test_dataset), held_out(val_dataset)
    if test & val:
        raise ValueError("Validation and test share scenes")
    remaining = [site for site in sites if site not in test | val]
    if not test:
        n = max(1, len(remaining) // 5)
        test, remaining = set(remaining[:n]), remaining[n:]
    if not val:
        n = max(1, len(remaining) // 5)
        val, remaining = set(remaining[:n]), remaining[n:]
    if not remaining:
        raise ValueError("Split needs nonempty train, validation and test scenes")
    return {g: "test" if site in test else "val" if site in val else "train"
            for g, site in scenes.items()}


def safe_image(root, name, dataset=None):
    root = Path(root).resolve()
    candidates = [(root / name).resolve()]
    if dataset and root.is_dir():
        normalized = lambda s: "".join(c for c in str(s).lower() if c.isalnum())
        dataset_key = normalized(dataset)
        aliases = {dataset_key}
        if dataset_key in {"cnrpark", "cnrparkext"}:
            aliases.update({"cnrpark", "cnrparkext"})
        candidates.extend((folder / name).resolve() for folder in root.iterdir()
                          if folder.is_dir() and normalized(folder.name) in aliases)
    matches = {p for p in candidates if p.is_relative_to(root) and p.is_file()}
    if len(matches) != 1:
        raise ValueError("Missing image or path outside image root: " + str(name))
    return matches.pop()


def rectangle(im):
    w, h = int(im["width"]), int(im["height"])
    rect = im.get("annotationsRectangle")
    if rect is None:
        return 0, 0, w, h
    if not isinstance(rect, (list, tuple)) or len(rect) != 4:
        raise ValueError("Invalid annotationsRectangle")
    x, y, rw, rh = map(int, rect)
    if min(x, y) < 0 or min(rw, rh) <= 0 or x + rw > w or y + rh > h:
        raise ValueError("Annotation rectangle outside image")
    return x, y, x + rw, y + rh


def convert_polygon(ann, roi):
    segments = ann.get("segmentation")
    if not isinstance(segments, list) or len(segments) != 1:
        raise ValueError("Expected one polygon per parking spot; masks and multipart polygons are unsupported")
    coords = segments[0]
    if len(coords) < 6 or len(coords) % 2 or any(not isfinite(float(v)) for v in coords):
        raise ValueError("Invalid polygon coordinates")
    x1, y1, x2, y2 = roi
    # Clip to the guaranteed annotated rectangle before normalizing.
    points = list(zip(map(float, coords[::2]), map(float, coords[1::2])))
    clipped = clip(points, box_polygon(roi))
    if area(clipped) < 1:
        return None
    normalized = [((x - x1) / (x2 - x1), (y - y1) / (y2 - y1)) for x, y in clipped]
    return validate_polygon([(max(0, min(1, x)), max(0, min(1, y))) for x, y in normalized])


def prepare(args):
    from .audit import audit
    from PIL import Image
    output = Path(args.output).resolve()
    if output.exists() and any(output.iterdir()):
        raise ValueError("Output must be a new or empty directory")
    valid, report = audit(args.coco, args.images)
    output.mkdir(parents=True, exist_ok=True)
    (output / "dataset_audit.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "excluded_images"}, indent=2))
    if not valid:
        raise ValueError("No valid images; inspect dataset_audit.json")
    scene_file = getattr(args, "scene_map", None)
    if not scene_file:
        raise ValueError("Provide a reviewed --scene-map JSON file")
    scene_map = {k.lower(): v for k, v in json.loads(Path(scene_file).read_text(encoding="utf-8")).items()}
    paths = [args.coco] if isinstance(args.coco, (str, Path)) else args.coco
    sources = []
    for path in paths:
        digest = sha256()
        with Path(path).open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
        sources.append({"file": Path(path).name, "sha256": digest.hexdigest()})
    images = {i: im for i, (im, _) in valid.items()}
    splits = split_groups(images, args.seed, args.test_dataset, args.val_dataset, scene_map)
    counts = Counter()
    for split in ("train", "val", "test"):
        for directory in ("images", "labels"):
            (output / directory / split).mkdir(parents=True, exist_ok=True)
        for label in ("available", "occupied"):
            (output / "classification" / split / label).mkdir(parents=True, exist_ok=True)
    for iid, (im, converted) in valid.items():
        split = splits[group_key(im)]
        source = safe_image(args.images, im["file_name"], im.get("dataset"))
        roi = rectangle(im)
        name = sha256((str(group_key(im)) + "/" + str(im["file_name"])).encode()).hexdigest()[:24]
        with Image.open(source) as original:
            image = original.convert("RGB").crop(roi)
            image.save(output / "images" / split / (name + ".jpg"), quality=95)
            lines = []
            for index, (poly, label) in enumerate(converted):
                lines.append("0 " + " ".join(f"{v:.8f}" for point in poly for v in point))
                crop_bay(image, bounding_box(poly)).save(
                    output / "classification" / split / label / f"{name}_{index}.jpg", quality=95)
                counts[f"{split}_{label}"] += 1
            (output / "labels" / split / (name + ".txt")).write_text("\n".join(lines) + "\n", encoding="utf-8")
        counts[f"{split}_images"] += 1
    manifest = {"groups": [{"dataset": g[0], "subset": g[1], "scene": scene_map["/".join(g)],
                             "split": split} for g, split in sorted(splits.items())],
                "counts": dict(counts), "seed": args.seed, "annotation_sources": sources}
    (output / "split_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    for split in ("train", "val", "test"):
        if not all(counts[f"{split}_{label}"] for label in ("available", "occupied")):
            raise ValueError(f"{split} lacks an occupancy class; revise the scene split")
    (output / "data.yaml").write_text(json.dumps({"path": str(output), "train": "images/train",
        "val": "images/val", "test": "images/test", "names": {0: "parking_space"}}, indent=2), encoding="utf-8")


def inspect(args):
    from .audit import audit
    valid, report = audit(args.coco, args.images)
    groups = sorted({"/".join(group_key(im)) for im, _ in valid.values()})
    print(json.dumps({k: v for k, v in report.items() if k != "excluded_images"}, indent=2))
    if args.report:
        Path(args.report).write_text(json.dumps(report, indent=2), encoding="utf-8")
    if args.scene_template:
        target = Path(args.scene_template)
        if target.exists():
            raise ValueError("Scene template already exists")
        target.write_text(json.dumps({g: "" for g in groups}, indent=2), encoding="utf-8")


def model_for(path, task):
    path = Path(path).resolve()
    if not path.is_file():
        raise ValueError("Local weights file required: " + str(path))
    from ultralytics import YOLO
    model = YOLO(str(path))
    if model.task != task:
        raise ValueError(f"Expected {task} weights, got {model.task}")
    return model


def train(args):
    from .reporting import collect_training
    data = Path(args.data).resolve()
    model = model_for(args.weights, args.task)
    target = str(data / ("data.yaml" if args.task == "segment" else "classification"))
    model.train(data=target, epochs=args.epochs, imgsz=args.imgsz, device=args.device,
                batch=args.batch, seed=args.seed, deterministic=True,
                project=str(Path(args.project).resolve()), name=args.name, exist_ok=False)
    collect_training(model, args)


def evaluate(args):
    from .reporting import evaluate_model
    model = model_for(args.weights, args.task)
    result = evaluate_model(model, args)
    print(json.dumps(result, indent=2))


def visualize(args):
    from PIL import Image, ImageDraw
    from .audit import audit
    valid, _ = audit(args.coco, args.images)
    output = Path(args.output)
    if output.exists() and any(output.iterdir()):
        raise ValueError("Visualization directory must be new or empty")
    output.mkdir(parents=True, exist_ok=True)
    for n, (im, spots) in enumerate(list(valid.values())[:args.examples]):
        with Image.open(safe_image(args.images, im["file_name"], im.get("dataset"))) as original:
            image = original.convert("RGB").crop(rectangle(im))
            draw = ImageDraw.Draw(image)
            w, h = image.size
            for poly, label in spots:
                points = [(int(x * w), int(y * h)) for x, y in poly]
                color = "lime" if label == "available" else "orange"
                draw.line(points + points[:1], fill=color, width=3)
                draw.text(points[0], label, fill=color)
            image.save(output / f"annotation_{n:03d}.jpg", quality=90)


def check_checkpoints(args):
    from app.services.ai.parking_spaces.config import SpaceSettings
    from app.services.ai.parking_spaces.detection import ParkingSpaceDetector
    from app.services.ai.parking_spaces.classification import BayVisualClassifier
    config = SpaceSettings(model_path=str(Path(args.segment).resolve()),
                           classifier_path=str(Path(args.classifier).resolve()))
    detector, classifier = ParkingSpaceDetector(config), BayVisualClassifier(config)
    if args.image:
        import cv2
        frame = cv2.imread(str(args.image))
        if frame is None:
            raise ValueError("Could not read sample image")
        detections = detector.detect(frame)
        # Also exercise the classifier when the detector finds no bays.
        box = detections[0].box if detections else (0, 0, 1, 1)
        classifier.classify(frame, box)
        print("Checkpoint inference completed. Detected bays:", len(detections))
    else:
        print("Both checkpoints loaded with compatible tasks and class names.")


def export(args):
    source = Path(args.weights).resolve()
    target = Path(args.output).resolve()
    if not source.is_file() or source.suffix != ".pt" or target.suffix != ".pt":
        raise ValueError("Export requires .pt source and destination")
    if target.exists():
        raise ValueError("Export destination already exists")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)
    print(target)


def predict(args):
    import cv2
    from app.services.ai.parking_spaces.config import SpaceSettings
    from app.services.ai.parking_spaces.pipeline import ParkingSpacePipeline
    if not Path(args.weights).is_file():
        raise ValueError("Local segmentation weights required")
    if args.classifier and not Path(args.classifier).is_file():
        raise ValueError("Local classifier weights required")
    frame = cv2.imread(str(args.image))
    if frame is None:
        raise ValueError("Could not read image")
    config = SpaceSettings(model_path=str(Path(args.weights).resolve()),
        classifier_path=str(Path(args.classifier).resolve()) if args.classifier else None)
    pipeline = ParkingSpacePipeline(config)
    for item in pipeline.process(frame, []):
        print(json.dumps({"space_id": item.space_id, "polygon": item.polygon, "box": item.box,
              "detection_confidence": item.detection_confidence, "status": item.status,
              "occupancy_confidence": item.occupancy_confidence}))
    print("Single-frame output only; temporal confirmation requires consecutive frames.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    for name, func in (("inspect", inspect), ("prepare", prepare)):
        p = subs.add_parser(name)
        p.add_argument("--coco", nargs="+", required=True)
        p.add_argument("--images", required=True)
        if name == "inspect":
            p.add_argument("--report")
            p.add_argument("--scene-template")
        if name == "prepare":
            p.add_argument("--scene-map", required=True)
            p.add_argument("--output", required=True)
            p.add_argument("--seed", type=int, default=42)
            p.add_argument("--test-dataset")
            p.add_argument("--val-dataset")
        p.set_defaults(func=func)
    for name, func in (("train", train), ("evaluate", evaluate)):
        p = subs.add_parser(name)
        p.add_argument("--data", required=True)
        p.add_argument("--weights", required=True)
        p.add_argument("--task", choices=["segment", "classify"], required=True)
        p.add_argument("--device", default="cpu")
        if name == "train":
            p.add_argument("--epochs", type=int, default=50)
            p.add_argument("--imgsz", type=int, default=640)
            p.add_argument("--batch", type=int, default=8)
            p.add_argument("--seed", type=int, default=42)
            p.add_argument("--project", default="training_runs")
            p.add_argument("--name", required=True)
        else:
            p.add_argument("--split", choices=["val", "test"], default="test")
            p.add_argument("--report-dir", required=True)
            p.add_argument("--examples", type=int, default=5)
        p.set_defaults(func=func)
    p = subs.add_parser("visualize")
    p.add_argument("--coco", nargs="+", required=True)
    p.add_argument("--images", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--examples", type=int, default=5)
    p.set_defaults(func=visualize)
    p = subs.add_parser("check-checkpoints")
    p.add_argument("--segment", required=True)
    p.add_argument("--classifier", required=True)
    p.add_argument("--image")
    p.set_defaults(func=check_checkpoints)
    p = subs.add_parser("export")
    p.add_argument("--weights", required=True)
    p.add_argument("--output", required=True)
    p.set_defaults(func=export)
    p = subs.add_parser("predict")
    p.add_argument("--weights", required=True)
    p.add_argument("--classifier")
    p.add_argument("--image", required=True)
    p.set_defaults(func=predict)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
