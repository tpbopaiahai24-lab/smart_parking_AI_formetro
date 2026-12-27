"""Helpers for real MetaPKLot files in a Colab runtime."""
from pathlib import Path
import tarfile
from .cli import read_coco, group_key, split_groups


def find_archives(root):
    base = Path(root) / "annotations" / "original" / "spots"
    return sorted(base.rglob("*.tar.xz")) if base.is_dir() else []


def suggested_archives(root):
    archives = find_archives(root)
    chosen = []
    # Prefer independent sites when these source archives are present.
    for token in ("ufpr04", "pucpr", "cnrpark"):
        match = next((p for p in archives if token in str(p).lower()), None)
        if match and match not in chosen:
            chosen.append(match)
    return chosen


def extract_spots(archives, destination):
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    files = []
    for index, archive in enumerate(archives):
        archive = Path(archive)
        target = destination / f"{index:03d}_{archive.name.removesuffix('.tar.xz')}"
        target.mkdir(parents=True, exist_ok=True)
        with tarfile.open(archive, "r:xz") as tar:
            tar.extractall(target, filter="data")
        found = sorted(target.rglob("*.json"))
        if not found:
            raise ValueError(f"No JSON found in {archive}")
        files.extend(found)
    return files


def suggested_scenes(coco):
    images, _ = read_coco(coco, issues=[])
    mapping = {}
    for im in images.values():
        dataset, subset = group_key(im)
        if dataset == "pklot" and subset.startswith("ufpr"):
            scene = "pklot-ufpr"
        elif dataset == "pklot" and subset.startswith("pucpr"):
            scene = "pklot-pucpr"
        elif dataset in ("cnrpark-ext", "cnrpark"):
            scene = "cnrpark"
        else:
            # Keep unknown views together until the user reviews the mapping.
            scene = dataset
        mapping[f"{dataset}/{subset}"] = scene
    return dict(sorted(mapping.items()))


def validate_scenes(coco, mapping):
    images, _ = read_coco(coco, issues=[])
    return split_groups(images, 42, scene_map=mapping)
