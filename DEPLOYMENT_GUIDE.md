# SmartPark AI deployment guide

## Current release boundary

The application is suitable for a local demonstration. Public deployment remains blocked pending database connectivity and a separate review of access and cross-origin configuration. My Parking has no verified account provider. No deployment or production migration was performed in Phase 11.

## Backend hosting

Use Python 3.11 or newer. Install requirements.txt for the API and requirements-ai.txt for recorded-video processing. Install requirements-dev.txt for tests in a development environment.

From the backend directory on a host with the required dependencies and environment configured

~~~sh
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
~~~

Use the hosting platform's assigned port if it differs. Run one API process for the existing in-process video workers. Their job state and concurrency limits are process-local. Jobs can be interrupted on restart. Multiple workers do not share job coordination.

Set DATABASE_URL to the intended Supabase PostgreSQL connection through the host's environment settings. APP_ENV can be production. This value alone does not configure hosting or make the application ready for public access. The application currently has local-only browser origins configured. Production browser access and account integration need separate review before public use.

## Database

The application uses Supabase hosted PostgreSQL. No local PostgreSQL server is required. The project has Alembic revisions 0001 through 0007. The application does not automatically apply migrations.

From backend, check the connection and revision state

~~~powershell
.\venv\Scripts\python.exe -m app.db.check_connection
.\venv\Scripts\python.exe -m alembic current
.\venv\Scripts\python.exe -m alembic heads
~~~

These checks do not apply migrations. The readiness endpoint also reads the database revision. If the connection fails, the current migration revision is unknown. Review pending changes and backups separately before an authorized operator applies any migration. No production migration is part of this procedure.

## Models and video storage

Place the trusted model files at backend/models/yolo11n.pt, backend/models/parking-bays.pt and backend/models/bay-occupancy.pt, or supply the configured paths. Paths can be relative to backend. Model files are excluded from source control and must be provisioned separately.

Relevant settings include AI_MODEL_PATH, PARKING_SPACE_MODEL_PATH, PARKING_SPACE_CLASSIFIER_PATH, PARKING_SPACE_DETECTION_THRESHOLD and PARKING_SPACE_OCCUPANCY_THRESHOLD. Preserve the evaluated thresholds. The example environment file lists the other processing settings.

RECORDING_STORAGE_DIR selects the recording directory. Use persistent storage if recordings must survive restarts. Space requirements include the source video, sampled JPEGs and optional diagnostics. RECORDING_MAX_UPLOAD_MB limits upload size, RECORDING_SAMPLE_SECONDS controls sampling, and RECORDING_MAX_JOBS limits concurrent in-process jobs. Retention and capacity planning remain operator responsibilities. Interrupted jobs can leave files or unfinished records requiring review.

## Frontend hosting

Build from frontend

~~~sh
npm ci
npm run build
~~~

Set VITE_API_BASE_URL to the public API origin at build time. The generated dist directory is the static site output. The production build uses same-origin API paths when the variable is empty, which requires a host that already forwards API requests to the backend. The included public/_redirects provides an SPA fallback for hosts that support that format. Other hosts need their own fallback to index.html for client-side routes.

## Health and troubleshooting

- GET /api/health reports that the API process responds.
- GET /api/ready checks database connectivity and migration revision. It returns 503 when the database is unavailable or the revision is not current. It does not verify AI accuracy or account functionality.
- /docs provides the API reference.
- If readiness is unavailable, run the read-only connection check locally. The precise connection failure has not been established. Have the database operator investigate the connection with the hosting and database providers.
- If video processing fails, check the displayed job status, local checkpoint availability, installed AI dependencies and storage capacity.
- If a video produces zero bays, preserve the thresholds and evaluate labeled footage before drawing accuracy conclusions.
- My Parking remains unavailable until a real account identity provider is integrated.

See [production readiness](PRODUCTION_READINESS.md) and the [mentor demo guide](MENTOR_DEMO_GUIDE.md).
