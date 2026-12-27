# Phase 3, Step 1 — Vehicle processing

The backend accepts recorded video uploads and configured RTSP camera streams. Each run uses YOLO vehicle detections and ByteTrack IDs to estimate the number of stationary vehicles. Capacity minus the smoothed stationary count gives estimated availability, with a lower bound of zero. This is a camera-level estimate. It does not locate individual empty spaces or require drawing slots.

## Setup

From the project root in PowerShell

```powershell
Set-Location backend
.\venv\Scripts\python.exe -m pip install -r requirements-ai.txt
.\venv\Scripts\python.exe -m alembic upgrade head
.\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Use your existing virtual environment path if it is named `.venv`. The database URL remains in `backend/.env`. Migration 0002 adds nullable camera capacity and a camera estimate history table. It does not create slot records. Review the target database before applying migrations.

Place trusted pretrained weights at `backend/models/yolo11n.pt`. The official [YOLO11 release weights](https://github.com/ultralytics/assets/releases/tag/v8.3.0) are one option. The application requires a local file and does not download weights automatically. Only load trusted model files. Review [Ultralytics licensing](https://www.ultralytics.com/license) for your deployment.

## Configuration

Copy the Phase 3 settings from `backend/.env.example` into your existing `backend/.env` as needed. Process environment variables take precedence. Paths are relative to `backend` unless absolute.

| Variable | Default | Purpose |
| --- | --- | --- |
| AI_MODEL_PATH | models/yolo11n.pt | Local weights |
| AI_VEHICLE_CLASSES | car,motorcycle,bus,truck | Comma-separated model class names |
| AI_CONFIDENCE | 0.35 | Detection threshold |
| AI_PROCESSING_FPS | 5 | Maximum sampled frames per second |
| AI_FRAME_SKIP | 1 | Process at most every Nth source frame |
| AI_DWELL_SECONDS | 10 | Required stationary duration |
| AI_MOTION_RATIO | 0.12 | Movement tolerance relative to box diagonal |
| AI_MAX_TRACK_GAP | 2 | Maximum seconds between observations before dwell resets |
| AI_SMOOTHING_SAMPLES | 5 | Median window in processed samples |
| AI_PERSIST_SECONDS | 10 | Minimum source-time interval between saved estimates |
| AI_MAX_UPLOAD_MB | 256 | Maximum raw upload size |
| AI_MAX_JOBS | 2 | Concurrent jobs per API process |
| AI_RENDER_PREVIEW | true | Encode annotated JPEG previews |

A custom model can be selected by changing the weights and class names. The default COCO model has no auto-rickshaw class. Set the track gap above the effective sampling interval.

## API workflow

Open http://localhost:8000/docs for the existing API and schemas. Use an existing camera or create one through `POST /api/v1/cameras`. Set its `parking_capacity` at creation or with the capacity endpoint. A camera needs a stored RTSP URL for live processing. Uploaded videos need only a camera ID and capacity.

| Method | Path under /api/v1 | Purpose |
| --- | --- | --- |
| PATCH | /cameras/{id}/capacity | Set `{"parking_capacity": 100}` |
| POST | /cameras/{id}/processing/upload?filename=video.mp4 | Start a raw video body upload |
| POST | /cameras/{id}/processing/rtsp | Start the configured RTSP source |
| POST | /cameras/{id}/processing/stop | Request a stop |
| GET | /cameras/{id}/processing | Job state and error |
| GET | /cameras/{id}/connection | Stored camera state and observed connection state |
| GET | /cameras/{id}/detections/latest | Latest frame detections in pixel coordinates |
| GET | /cameras/{id}/preview | Annotated JPEG |
| GET | /cameras/{id}/occupancy/latest | Latest camera-level estimate |

For example, after setting `$cameraId` to an existing camera ID

```powershell
curl.exe -X POST "http://localhost:8000/api/v1/cameras/$cameraId/processing/upload?filename=parking.mp4" -H "Content-Type: video/mp4" --data-binary "@C:\Videos\parking.mp4"
Invoke-RestMethod "http://localhost:8000/api/v1/cameras/$cameraId/processing"
Invoke-RestMethod "http://localhost:8000/api/v1/cameras/$cameraId/occupancy/latest"
```

Uploads accept raw video bytes for mp4, avi, mov and mkv. Container decoding depends on the installed OpenCV codecs. A 202 response means the job was scheduled. Inspect processing status for completion or errors. A 404 for an estimate means none is available yet. Uploaded videos are removed after processing. The latest upload preview stays in memory until the next run or process restart.

## Interpretation and limitations

Dwell uses video time for uploads and elapsed time for live streams. A track must stay within the movement tolerance for the dwell period. Repeated IDs and heavily overlapping boxes are suppressed. Median smoothing can lag changes. Track IDs are local to a run and may switch after occlusion. Estimates are withheld during initial dwell warmup and when visible detections lack IDs.

Stationary traffic can be counted as parked. Vehicles outside the camera view, occlusion, perspective, moving cameras and poor lighting can affect results. Capacity must correspond to the monitored area. Counts can exceed capacity; estimated availability is clamped to zero. No individual slots or existing slot statuses are updated.

Estimate snapshots are saved periodically and at normal stop/completion using independent database transactions. They include source kind, run ID, source time and observation time. After restart, the latest estimate endpoint can return the last persisted snapshot. Check its timestamp before treating it as current. A recorded upload does not establish a live camera connection.

Jobs and latest detections are process-local. Run one Uvicorn worker for this step. There is no distributed job queue or automatic RTSP reconnection. Stop is cooperative and may wait for decoding or inference to return. RTSP timeouts depend on OpenCV's FFmpeg support. A server crash can lose unsaved results and temporary files.

## Tests

From `backend`

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\venv\Scripts\python.exe -m pytest -q
```

Automated tests use mocked frames, detections and sources with temporary SQLite databases. They do not write to Supabase.
