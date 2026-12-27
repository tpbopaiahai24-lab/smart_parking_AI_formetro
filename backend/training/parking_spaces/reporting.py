"""Metrics and visual reports derived only from actual model outputs."""
import csv
from importlib.metadata import version, PackageNotFoundError
import json
from pathlib import Path
import shutil


def classification_metrics(matrix, names):
    total = sum(sum(row) for row in matrix)
    per_class = {}
    for i, name in enumerate(names):
        tp = matrix[i][i]
        predicted = sum(row[i] for row in matrix)
        actual = sum(matrix[i])
        precision = tp / predicted if predicted else 0.0
        recall = tp / actual if actual else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_class[name] = {"precision": precision, "recall": recall, "f1": f1, "support": actual}
    return {"class_order": names, "confusion_matrix_rows_true_columns_predicted": matrix,
            "accuracy": sum(matrix[i][i] for i in range(len(names))) / total if total else None,
            "per_class": per_class, "macro": {key: sum(v[key] for v in per_class.values()) / len(names)
                for key in ("precision", "recall", "f1")}, "zero_division": 0}


def write_json(path, data):
    Path(path).write_text(json.dumps(data, indent=2, allow_nan=False), encoding="utf-8")


def collect_training(model, args):
    run = Path(model.trainer.save_dir)
    run.mkdir(parents=True, exist_ok=True)
    history = run / "results.csv"
    if history.is_file():
        shutil.copy2(history, run / "training_history.csv")
    packages = {}
    for package in ("ultralytics", "torch", "numpy", "Pillow"):
        try:
            packages[package] = version(package)
        except PackageNotFoundError:
            pass
    write_json(run / "model_configuration.json", {
        "task": args.task, "starting_weights": str(args.weights), "data": str(args.data),
        "epochs": args.epochs, "imgsz": args.imgsz, "device": args.device,
        "batch": getattr(args, "batch", 8), "seed": getattr(args, "seed", 42),
        "deterministic": True, "packages": packages, "best_checkpoint": str(model.trainer.best),
        "limitations": "Dataset performance does not establish CCTV performance."})


def evaluate_model(model, args):
    data = Path(args.data).resolve()
    out = Path(args.report_dir).resolve()
    if out.exists() and any(out.iterdir()):
        raise ValueError("Evaluation report directory must be new or empty")
    out.mkdir(parents=True, exist_ok=True)
    split = args.split
    target = data / ("data.yaml" if args.task == "segment" else "classification")
    metrics = model.val(data=str(target), split=split, device=args.device,
                        plots=True, project=str(out), name="ultralytics", exist_ok=True)
    result = {"task": args.task, "split": split, "weights": str(args.weights),
              "ultralytics_metrics": {str(k): float(v) for k, v in metrics.results_dict.items()},
              "scope": "Dataset split only; real CCTV performance has not been measured."}
    if args.task == "segment":
        seg = metrics.seg
        precision, recall = float(seg.mp), float(seg.mr)
        result["mask_metrics"] = {"precision": precision, "recall": recall,
            "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0.0,
            "map50": float(seg.map50), "map50_95": float(seg.map)}
        result["metric_note"] = "Ultralytics mask precision/recall at its selected operating point. Its confusion matrix is box-based."
        images = sorted((data / "images" / split).glob("*.jpg"))
        if not images:
            raise ValueError("No prepared images for split " + split)
        examples = out / "segmentation_examples"
        examples.mkdir()
        for i, path in enumerate(images[:args.examples]):
            prediction = model.predict(str(path), device=args.device, verbose=False, save=False)[0]
            import cv2
            if not cv2.imwrite(str(examples / f"{i:03d}_{path.stem}.jpg"), prediction.plot()):
                raise OSError("Could not save segmentation visualization")
    else:
        names = ["available", "occupied"]
        matrix = [[0, 0], [0, 0]]
        files = []
        for label in names:
            directory = data / "classification" / split / label
            files.extend((p, label) for p in sorted(directory.iterdir()) if p.is_file())
        if not files:
            raise ValueError("No classification images for split " + split)
        for start in range(0, len(files), 16):
            batch = files[start:start + 16]
            predictions = model.predict([str(p) for p, _ in batch], device=args.device,
                                        verbose=False, save=False)
            if len(predictions) != len(batch):
                raise ValueError("Prediction count mismatch")
            for (_, actual), prediction in zip(batch, predictions):
                if prediction.probs is None:
                    raise ValueError("Classifier returned no probabilities")
                label = prediction.names[int(prediction.probs.top1)]
                if label not in names:
                    raise ValueError("Unexpected classifier class: " + str(label))
                matrix[names.index(actual)][names.index(label)] += 1
        result["classification"] = classification_metrics(matrix, names)
        with (out / "confusion_matrix.csv").open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["true / predicted", *names])
            writer.writerows([name, *row] for name, row in zip(names, matrix))
    write_json(out / "metrics.json", result)
    return result
