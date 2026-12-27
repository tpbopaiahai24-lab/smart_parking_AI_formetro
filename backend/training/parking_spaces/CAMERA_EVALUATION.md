# Camera-domain evaluation

Run commands from the backend directory in PowerShell. These tools do not
write to the database, change production settings, train models or replace weights.
Use the backend virtual environment with OpenCV, Pillow and Ultralytics installed.
The annotation window requires a desktop OpenCV installation and a display.

```powershell
Set-Location backend
$py = ".\venv\Scripts\python.exe"
$data = "camera_evaluation\parkinglot-session-001"
& $py -m training.parking_spaces.camera_frames --video "$env:USERPROFILE\Downloads\parkinglot.mp4" --output $data --session parkinglot-clip-001 --camera 1 --count 8
```

Use a new or empty output directory. The source is opened read-only. PNGs retain
decoded resolution. The manifest records zero-based frame indices, nominal
timestamps (index / reported FPS), source SHA-256 and image SHA-256. Variable-frame-rate
timestamps may differ from the original presentation timestamps. The eight frames
are samples of one recording session, not eight independent sessions.

## Annotate and validate

```powershell
& $py -m training.parking_spaces.camera_annotations --dataset $data
& $py -m training.parking_spaces.camera_dataset validate --datasets $data
```

Press N and click around the visible bay boundary. Press Enter to commit or
Esc to cancel. Select a polygon by clicking inside it, then drag its vertices
to edit. Press 1 for available, 2 for occupied or 3 for uncertain. X deletes
the selected polygon. Use [ and ] to move between frames. Label all visible
bays consistently, including empty bays. Use uncertain when occupancy cannot
be determined. Press R after reviewing the entire frame, including frames
without visible bays. R immediately saves that frame's review state to
annotations.json. The header shows the filename, review state and reviewed count.
Viewing a frame or pressing S alone does not mark it reviewed. S saves edits
and Q saves and closes. Editing invalidates the
frame's reviewed flag. Reopen the same dataset to continue.

Annotations are saved as COCO-style pixel polygons in annotations.json with
an occupancy extension. Validation checks references, image hashes and sizes,
polygon geometry, labels and review flags. Keep the manifest with the images.
Do not use these annotations as production parking-slot configuration.

## Evaluate the frozen checkpoints

```powershell
& $py -m training.parking_spaces.camera_evaluation --datasets $data --segment models/parking-bays.pt --classifier models/bay-occupancy.pt --output camera_evaluation/reports/parkinglot-v1
```

Omit --classifier to evaluate segmentation alone. A new or empty report directory
is required. Outputs are metrics.json, frames.json and report.md. Production
inference is run separately at 0.65. Diagnostic inference uses a lower
evaluation-only floor (default 0.001) and reports filtered sweeps, with accepted
polygons processed by the existing parser. Use --floor and --sweep to change
diagnostics only. The reported polygon AP uses confidence-ranked one-to-one
matching and 101-point interpolation over polygon IoU thresholds. It is not
official COCO mask AP. AP is truncated by the specified confidence floor.
Confidence distributions describe predictions returned by Ultralytics, not
all raw network proposals.

Occupancy metrics use only available/occupied ground truth. They report
classifier performance on ground-truth crops and on matched production
detections separately. The classifier-only confidence threshold is distinct
from the full production fusion and temporal smoothing. Uncertain ground
truth is excluded. A missing classifier or absent valid labels yields no
occupancy accuracy. Detection misses remain in segmentation metrics.
Do not interpret a single clip as general CCTV performance.

## Independent splits

Collect and annotate independent recordings before making train/validation/test
splits. Assign globally unique session IDs and stable camera IDs when extracting.
Never assign different session IDs to portions of the same recording session.
The splitter groups matching session IDs or video hashes, and optionally cameras.
It requires at least three independent groups. Use camera grouping to hold out
entire camera views. Different encodings of the same footage must share a session
ID because hashes alone cannot detect re-encoded duplicates.

```powershell
# Replace these paths with real, independently recorded and reviewed datasets.
$sets = @("camera_evaluation/session-a", "camera_evaluation/session-b", "camera_evaluation/session-c")
& $py -m training.parking_spaces.camera_dataset split --datasets $sets --group-by camera --output camera_evaluation/splits.json
& $py -m training.parking_spaces.camera_evaluation --datasets $sets --split-file camera_evaluation/splits.json --split test --segment models/parking-bays.pt --classifier models/bay-occupancy.pt --output camera_evaluation/reports/held-out-v1
```

Camera grouping requires at least three independent camera groups. Use
--group-by session only when evaluating independent sessions rather than unseen
cameras. Splits include annotation fingerprints and must be regenerated after
edits. Without --split-file the evaluation is an unsplit diagnostic.

## Tests

```powershell
& $py -m pytest tests/test_camera_domain.py -q
& $py -m pytest -q
```

Generated camera_evaluation data is ignored by Git. No fine-tuning is performed.
