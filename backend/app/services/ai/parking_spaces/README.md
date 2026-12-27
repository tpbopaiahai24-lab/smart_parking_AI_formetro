# Automatic parking-space foundation

The existing vehicle detector, ByteTrack and camera-capacity estimator remain in use. When local parking-specific weights are configured, the video processor also runs an instance segmentation model on each sampled frame. The model predicts bay polygons directly. A separate crop classifier supplies occupancy evidence. Existing tracked vehicles provide overlap and motion evidence. Missing or conflicting evidence produces an uncertain status.

Normalized polygons refer to the original frame, with origin at the upper left. IDs are UUIDs matched by polygon overlap within a camera. Stored polygons seed matching after a restart. Camera movement or a change of zoom can invalidate IDs. Temporal confirmation requires consecutive consistent samples. Basic crop lighting and sharpness, mask overlap and shape checks reduce confidence for ambiguous views. These heuristics do not guarantee detection of all occlusions or camera-angle problems.

No space is created without a qualifying segmentation result. Model file presence is not proof of compatibility or accuracy. The model-status endpoint's inference_verified flag means a parking inference call completed in a currently retained processing job. It does not certify accuracy or classifier quality.

Results are saved periodically using the existing database configuration. A result can contain zero spaces. The latest result represents the last persisted sample, and timestamps are UTC processing times. History is sampled, not frame-by-frame. Old per-space records are retained even if a space disappears from the latest result.

## Setup

Follow the [training guide](../../../../training/parking_spaces/README.md) or supply compatible locally trained weights. The segmentation checkpoint must contain class parking_space and the classifier classes available and occupied. Configure the paths in backend/.env. Apply migration 0003 using Alembic before enabling the models. Restart the backend and process a camera through the existing upload or RTSP endpoint.

```powershell
cd backend
.\venv\Scripts\python.exe -m alembic upgrade head
```

## Read endpoints

- GET /api/v1/parking-spaces/model-status
- GET /api/v1/cameras/{camera_id}/parking-spaces/status
- GET /api/v1/cameras/{camera_id}/parking-spaces
- GET /api/v1/cameras/{camera_id}/parking-spaces/latest
- GET /api/v1/cameras/{camera_id}/parking-spaces/{space_id}/occupancy
- GET /api/v1/cameras/{camera_id}/parking-spaces/{space_id}/history?limit=50&offset=0

The latest endpoint returns 404 before any result has been saved. Space history is paginated. A space's individual occupancy is its last observed state, so check its timestamp and the latest result before treating it as current. Processing status is process-local. Run one backend worker as in Phase 3.

See the training guide for dataset preparation and held-out evaluation. No trained weights or accuracy measurements are included.


## Step 3.2 integration

Set these paths in backend/.env. Paths are relative to backend and process environment variables take precedence.

    PARKING_SPACE_MODEL_PATH=models/parking-bays.pt
    PARKING_SPACE_CLASSIFIER_PATH=models/bay-occupancy.pt

Restart the API after changing the paths. The existing vehicle model remains configured separately through AI_MODEL_PATH. A missing or invalid segmentation checkpoint disables bay inference while vehicle processing continues. A missing or invalid occupancy classifier leaves detected bays uncertain. Check the camera parking-spaces/status endpoint for warnings. Database failures stop parking persistence and are reported there.

The segmenter receives sampled BGR frames and returns normalized bay polygons. A padded crop is classified for each bay. Vehicle overlap, image quality and confidence can force uncertainty. Consecutive consistent samples are required before a stable status is reported. Space IDs are matched per camera. Results and history are saved periodically, including the final pending sample.

Migration 0003 supplies the existing parking-space tables. Review the migration and check the current database revision before enabling persistence. No migration is run by application startup. Applying it to Supabase requires a separate deliberate operation.

From backend in PowerShell

    .\venv\Scripts\python.exe -m training.parking_spaces.cli check-checkpoints --segment models/parking-bays.pt --classifier models/bay-occupancy.pt
    .\venv\Scripts\python.exe -m pytest -q
    .\venv\Scripts\python.exe -m alembic current
    .\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

Use an existing camera with capacity configured. POST a raw video body to /api/v1/cameras/{camera_id}/processing/upload?filename=sample.mp4 with Content-Type video/mp4, or POST /api/v1/cameras/{camera_id}/processing/rtsp for a configured stream. Poll the parking-spaces/status and parking-spaces/latest endpoints. The latest endpoint returns 404 until a result is saved. A zero-space result is possible. The original vehicle preview remains unchanged.

Validate against representative authorized CCTV footage before relying on occupancy. Confidence is a heuristic score and has not been calibrated against your site.
