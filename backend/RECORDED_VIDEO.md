# Recorded CCTV analysis

For local model comparisons and the optional developer panel, see
[Parking detection diagnostics](PARKING_DIAGNOSTICS.md).

## Setup

From the repository root in PowerShell:

~~~powershell
Set-Location backend
.\venv\Scripts\python.exe -m pip install -r requirements-ai.txt
~~~

Set these entries in backend/.env, keeping the existing DATABASE_URL private:

~~~ini
PARKING_SPACE_MODEL_PATH=models/parking-bays.pt
PARKING_SPACE_CLASSIFIER_PATH=models/bay-occupancy.pt
PARKING_SPACE_DETECTION_THRESHOLD=0.65
PARKING_SPACE_OCCUPANCY_THRESHOLD=0.75
PARKING_SPACE_STABLE_SAMPLES=3
RECORDING_STORAGE_DIR=recording_storage
RECORDING_MAX_UPLOAD_MB=256
RECORDING_SAMPLE_SECONDS=1
RECORDING_MAX_JOBS=2
~~~

Review and back up the target database before applying the migration. Revision
0004 adds video_recordings and video_recording_frames. It does not modify
existing parking or camera tables. These commands use the configured database,
including Supabase when DATABASE_URL points there. Migration is never automatic.

~~~powershell
.\venv\Scripts\python.exe -m alembic current
.\venv\Scripts\python.exe -m alembic upgrade head
.\venv\Scripts\python.exe -m uvicorn app.main:app --reload
~~~

In another terminal from the repository root:

~~~powershell
Set-Location frontend
npm.cmd install
npm.cmd run dev
~~~

Set VITE_API_BASE_URL in frontend/.env if the backend is not at
http://localhost:8000. Open http://localhost:5173 and select Video Analysis.
Create or select a facility, choose an MP4, AVI or MOV, upload, then start
processing. Select View to inspect the original video, sampled annotated frames,
per-bay confidence and the latest frame's counts. Delete completed or failed
recordings when no longer needed. The existing app has no login flow configured;
this workflow uses its existing access model.

## API

Interactive schemas are at http://localhost:8000/docs.

| Method | Endpoint | Purpose |
|---|---|---|
| POST | /api/v1/recordings?facility_id=1&filename=clip.mp4 | Upload raw video body; optional camera_id |
| GET | /api/v1/recordings | Paginated session list; optional facility_id, limit, offset |
| GET | /api/v1/recordings/{id} | Metadata, status and latest sampled counts |
| POST | /api/v1/recordings/{id}/start | Queue an uploaded recording |
| GET | /api/v1/recordings/{id}/source | Original video |
| GET | /api/v1/recordings/{id}/frames | Paginated sampled detections |
| GET | /api/v1/recordings/{id}/frames/{frame_number}/image | Annotated JPEG |
| DELETE | /api/v1/recordings/{id} | Delete an inactive recording and stored files |

Upload using a video Content-Type or application/octet-stream. The optional
camera must belong to the chosen facility. An upload is validated before a
session is created. Starting requires the uploaded state. Status progresses
through queued and running to completed or error. A capacity limit returns 429.

## Processing and storage

The worker samples decoded frames using OpenCV, then uses the existing parking
segmenter, bay crop classifier, geometric association and temporal smoother.
Models are loaded lazily and shared by recorded jobs, with predictor access
serialized. Each job has independent tracking and smoothing state. No vehicle
detector or live stream is required. The existing camera workflow is unchanged.

Green denotes available, red occupied and yellow uncertain. Counts refer to
the latest sampled frame's detected bays. The percentage is occupied divided
by all detected bays, including uncertain bays. With no detections the
percentage is null. A detection count is not a verified facility capacity.
The existing confidence score is heuristic, not a calibrated probability.

Videos and JPEGs are stored on the backend filesystem, not in PostgreSQL.
Use persistent storage and backups for deployment. Files remain until deleted.
The process-local worker is intended for a single API process. A server crash
can leave queued/running sessions requiring operator recovery after all workers
have stopped. Multi-host deployment requires shared storage and a durable job
queue. Review storage capacity and access controls before deployment.

## Verification

~~~powershell
.\venv\Scripts\python.exe -m pytest -q
.\venv\Scripts\python.exe -m training.parking_spaces.recorded_smoke --video "$env:USERPROFILE\Downloads\parkinglot.mp4" --segment models/parking-bays.pt --classifier models/bay-occupancy.pt
~~~

The smoke command decodes one frame and loads the real frozen checkpoints
without writing to the database. It does not measure accuracy. A successful
load with zero detections is possible. Evaluate on reviewed camera annotations
using the Phase 4 camera evaluation workflow before claiming performance.
