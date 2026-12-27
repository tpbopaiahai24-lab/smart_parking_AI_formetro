# Parking detection diagnostics

## Run locally

From backend in PowerShell

~~~powershell
.\venv\Scripts\python.exe -m training.parking_spaces.diagnose_comparison `
  --video "$env:USERPROFILE\Downloads\parkinglot.mp4" `
  --output camera_evaluation/my-comparison `
  --interval 0.5 --max-frames 100 --probe-confidence 0.1 --probe-size 1280
~~~

Use a new or empty output directory. Sampling is spread over the recording
when the frame cap would otherwise be exceeded. Each image has production,
size-only and confidence-plus-size panels. Cyan means the polygon parser
accepted a candidate. Red means rejected. Neither color establishes a true
parking bay. report.json contains per-frame boxes, normalized masks, rejection
reasons, pre-NMS boxes and scores above each variant's threshold, input shapes,
and classifier probe results. Pre-NMS masks are not decoded. The comparison
never changes production configuration or writes to the database.

## Developer dashboard

Set RECORDING_DIAGNOSTICS_ENABLED=true in backend/.env and
VITE_ENABLE_DEVELOPER_DIAGNOSTICS=true in frontend/.env, then restart both
servers. Select a recording in Video Analysis and run diagnostics. Both flags
default off. These are feature switches for a local development environment.
The existing application has no login or role system, so enabling the API
exposes diagnostics to anyone who can reach the backend. Keep it disabled
on shared deployments until access control is available.

Endpoints under /api/v1/recordings include GET /diagnostics/settings,
POST /{id}/diagnostics?interval=1, GET /{id}/diagnostics,
GET /{id}/diagnostics/images/{frame_number}, and GET /{id}/diagnostics/report.
Only one diagnostic job runs per API process. Results are stored alongside
the recording. Deleting the recording also removes its diagnostic files.

## Observations from parkinglot.mp4

The frozen segmentation checkpoint has a Segment head and one class,
parking_space (ID 0), with training image size 640 and 10 epochs. The
classifier has a Classify head with available (0) and occupied (1), trained
at 224. The existing crop helper is shared with training. The classifier
predictor used a 224 center crop, tensor conversion and identity normalization.
Top-1 confidence is a classifier score, not proof that the input is a bay.

On 11 frames at 0.5-second intervals, production 0.65 yielded 0 boxes.
At 1280 with the same 0.65 threshold it also yielded 0. The diagnostic-only
0.10 / 1280 probe returned 13 boxes, 6 parser-accepted polygons and 7 invalid
polygons. On three frames sampled every 2 seconds the probe returned 3 boxes,
2 accepted and 1 rejected. Counts are per frame, not distinct bays.
The highest pre-NMS baseline score across the 11 frames was about 0.515.
Visual inspection shows some accepted masks follow a person or vehicle/shadow
rather than a bay. No labeled accuracy was measured.

The immediate cause is low segmentation confidence before the parser.
The exact training-domain cause remains unproven. Aerial viewpoint, shadows,
annotation conventions and training coverage warrant labeled evaluation.
Increasing resolution alone did not resolve the failure. Production thresholds,
weights, inference, temporal smoothing and database schema remain unchanged.
