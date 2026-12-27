"""Bounded, opt-in MetaPKLot starter download for Colab. No repository clone."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path, PurePosixPath
import json
import random
import tarfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

REPO = "DSBD-Research/MetaPKLot-Dataset"
API = f"https://api.github.com/repos/{REPO}/contents"
RAW = f"https://raw.githubusercontent.com/{REPO}/main"


def fetch(url):
    for attempt in range(4):
        try:
            with urlopen(Request(url, headers={"User-Agent": "SmartPark-AI-Colab"}), timeout=60) as response:
                return response.read()
        except HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504) or attempt == 3:
                raise
        except (URLError, TimeoutError):
            if attempt == 3:
                raise
        time.sleep(2 ** attempt)


def list_archives():
    root = json.loads(fetch(API + "/annotations/original/spots"))
    folders = [entry["path"] for entry in root if entry["type"] == "dir"]
    entries = []
    for folder in folders:
        entries.extend(json.loads(fetch(API + "/" + quote(folder))))
    return [e for e in entries if e["type"] == "file" and e["name"].endswith(".tar.xz")]


def choose_archives(entries):
    def pick(predicate, label):
        matches = sorted((e for e in entries if predicate(e["path"].lower())), key=lambda e: e["path"])
        if not matches:
            raise ValueError("Could not find " + label + " spot archive in the official repository")
        return matches[0]
    return [
        pick(lambda p: "/pklot/" in p and "ufpr04" in p, "PKLot UFPR04"),
        pick(lambda p: "/pklot/" in p and "pucpr" in p, "PKLot PUCPR"),
        pick(lambda p: "cnrpark" in p, "CNRPark-EXT"),
    ]


def download_starter(output, per_scene=24):
    if per_scene < 1:
        raise ValueError("per_scene must be positive")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    manifest = output / "download_manifest.json"
    if manifest.is_file():
        saved = json.loads(manifest.read_text(encoding="utf-8"))
        if all((output / p).is_file() for p in saved["coco"]):
            return output, [output / p for p in saved["coco"]]
    archives = choose_archives(list_archives())
    images_dir = output / "images"
    images_dir.mkdir(exist_ok=True)
    coco_dir = output / "coco"
    coco_dir.mkdir(exist_ok=True)
    results, provenance = [], []
    for index, entry in enumerate(archives):
        print("Downloading annotation archive:", entry["path"], flush=True)
        archive = output / f"spots-{index}.tar.xz"
        if not archive.is_file():
            content = fetch(entry["download_url"])
            if content.startswith(b"version https://git-lfs.github.com/spec/"):
                content = fetch(f"https://media.githubusercontent.com/media/{REPO}/main/" +
                                quote(entry["path"], safe="/"))
            archive.write_bytes(content)
        extracted = output / f"annotations-{index}"
        extracted.mkdir(exist_ok=True)
        with tarfile.open(archive, "r:xz") as tar:
            tar.extractall(extracted, filter="data")
        candidates = []
        for path in extracted.rglob("*.json"):
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and all(k in data for k in ("images", "annotations", "categories")):
                candidates.append(data)
        if len(candidates) != 1:
            raise ValueError(f"Expected one COCO JSON in {entry['path']}, found {len(candidates)}")
        data = candidates[0]
        annotated_ids = {a["image_id"] for a in data["annotations"]}
        images = sorted((im for im in data["images"] if im["id"] in annotated_ids),
                        key=lambda im: im["file_name"])
        if not images:
            raise ValueError("No annotated images in " + entry["path"])
        # Spread samples across the archive; keep entire scenes in separate splits later.
        n = min(per_scene, len(images))
        chosen = [images[(i * len(images)) // n] for i in range(n)]
        folder = "CNRPark-EXT" if "cnrpark" in entry["path"].lower() else "PKLot"

        def download_image(im):
            name = str(PurePosixPath(im["file_name"]))
            filename = sha256((entry["path"] + "/" + name).encode()).hexdigest()[:24] + ".jpg"
            if (images_dir / filename).is_file() and (images_dir / filename).stat().st_size:
                return {**im, "file_name": "images/" + filename}
            paths = [name] if name.startswith(folder + "/") else [folder + "/" + name, name]
            last = None
            for relative in paths:
                try:
                    contents = fetch(RAW + "/" + quote(relative, safe="/"))
                    if contents.startswith(b"version https://git-lfs.github.com/spec/"):
                        contents = fetch(f"https://media.githubusercontent.com/media/{REPO}/main/" + quote(relative, safe="/"))
                    break
                except HTTPError as exc:
                    if exc.code != 404:
                        raise
                    last = exc
            else:
                raise ValueError("Image missing from upstream: " + name) from last
            (images_dir / filename).write_bytes(contents)
            return {**im, "file_name": "images/" + filename}

        print("Downloading", n, "images for", folder, flush=True)
        with ThreadPoolExecutor(max_workers=4) as pool:
            selected = list(pool.map(download_image, chosen))
        ids = {im["id"] for im in selected}
        subset = {"images": selected, "categories": data["categories"],
                  "annotations": [a for a in data["annotations"] if a["image_id"] in ids]}
        target = coco_dir / f"spots-{index}.json"
        target.write_text(json.dumps(subset), encoding="utf-8")
        results.append(target)
        provenance.append({"archive": entry["path"], "images": n})
    manifest.write_text(json.dumps({"coco": [str(p.relative_to(output)) for p in results],
                                    "sources": provenance}, indent=2), encoding="utf-8")
    return output, results
