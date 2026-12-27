# SmartPark AI system integration

## Local setup

Requirements are Python 3.11+, Node.js 20.19+ or 22.12+, and a configured Supabase PostgreSQL database for persistent operation. Run commands from the project root in PowerShell.

```powershell
cd backend
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\venv\Scripts\python.exe -m pip install -r requirements-ai.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Edit backend/.env locally. DATABASE_URL is the PostgreSQL connection string from the Supabase project's Connect panel. APP_ENV can be development. Keep the real connection string out of the frontend and source control.

The AI paths are relative to backend. Use trusted local checkpoints at models/yolo11n.pt, models/parking-bays.pt and models/bay-occupancy.pt. Relevant settings include AI_MODEL_PATH, PARKING_SPACE_MODEL_PATH, PARKING_SPACE_CLASSIFIER_PATH, PARKING_SPACE_DETECTION_THRESHOLD, PARKING_SPACE_OCCUPANCY_THRESHOLD, RECORDING_STORAGE_DIR and RECORDING_SAMPLE_SECONDS. Diagnostics are optional through RECORDING_DIAGNOSTICS_ENABLED. The example file lists the remaining settings.

Check the configured connection and migration state without changing the database

```powershell
.\venv\Scripts\python.exe -m app.db.check_connection
.\venv\Scripts\python.exe -m alembic current
.\venv\Scripts\python.exe -m alembic heads
```

Migration revisions 0001–0008 are in backend/migrations/versions. Revision 0008 adds optional facility latitude and longitude for weather and arrival guidance. No migration runs at startup. Review the target database, backups and pending revisions before an operator explicitly applies them with `python -m alembic upgrade head` using the backend virtual environment. Do not run this against production as part of integration testing.

The Analytics page includes seven-day sensor health heuristics; see [Sensor health](SENSOR_HEALTH.md). CCTV inputs require a per-action privacy confirmation. Completed recordings are automatically removed after the configured `PRIVACY_RECORDING_RETENTION_DAYS` period (30 days by default); see [Privacy controls](PRIVACY_FEATURES.md). Plate OCR is an optional, ephemeral still-image tool, not a deployed vehicle re-identification pipeline; see [Plate reading](PLATE_READING.md).

Start the API

```powershell
.\venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

In a second terminal from the project root

```powershell
cd frontend
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
npm.cmd install
npm.cmd run dev
```

Frontend http://localhost:5173, API http://localhost:8000, API documentation http://localhost:8000/docs. VITE_API_BASE_URL controls the frontend API address.

## Features and limitations

Facility, zone and slot management, recorded video processing, optional diagnostics, historical analytics, forecasts and recommendations share the existing API and database. Forecasts require sufficient historical observations. Uncertain and estimated observations do not establish confirmed availability. CCTV parking-bay detection can fail on unfamiliar camera views. Check actual footage and labels before relying on results.

My Parking has a persistence layer and frontend integration. The current application has no verified account identity provider, so personal endpoints remain unavailable. Account integration and verification with real identities remain outstanding. See [My Parking](MY_PARKING.md). No automatic plate recognition or vehicle identification is provided.

Recorded video is uploaded through Video Analysis. Live RTSP features were not added in Phase 10. Processing depends on local weights and optional AI dependencies. No test metrics establish real-world CCTV accuracy.

## Tests

From backend

```powershell
.\venv\Scripts\python.exe -m pytest -q
.\venv\Scripts\python.exe -m pytest tests/test_migrations.py -q
```

Tests use isolated SQLite databases and controlled fixtures. The migration test upgrades and downgrades only its temporary database. AI checkpoint smoke tests are opt-in where indicated by pytest.

From frontend

```powershell
npm.cmd test
npm.cmd run build
```

See [recorded video](backend/RECORDED_VIDEO.md), [diagnostics](backend/PARKING_DIAGNOSTICS.md), [analytics](backend/PARKING_ANALYTICS.md) and [recommendations](backend/PARKING_RECOMMENDATIONS.md) for feature details.
