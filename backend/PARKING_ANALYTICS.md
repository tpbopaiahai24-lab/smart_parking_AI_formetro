# Historical analytics and forecasts

## Data sources

Analytics uses facility-linked slot records with manual or CCTV sources.
Simulation records are excluded. Records are grouped by UTC minute, retaining
the latest observation per slot. No missing slots are forward-filled.

Completed video recordings can contribute one snapshot each, from their final
sampled frame. The capture start must be explicitly supplied with a timezone.
The observation time is capture start plus video offset. Upload and processing
timestamps are never treated as capture times. Failed and unfinished recordings
are excluded. Uncertain classifications are reported separately and excluded
from the confirmed occupancy denominator. Invalid scores do not count as
confirmed. An empty detection frame contributes no observation.

Slot and video data may describe the same spaces. For each facility and requested
date range, the stream with the most recent observation is used, without adding
the two streams together. Ties prefer slot records. This means changing the date
range can change the selected stream. Video history uses the most recent camera
view only. An unlinked recording is its own series and cannot establish a
multi-session forecast. Legacy camera-processing history is
excluded because it lacks a durable successful-session status and reliable
capture timestamps. Registered slot count is the only facility capacity used.
A camera capacity is not assumed to be facility capacity.

Date windows are UTC, start-inclusive and end-exclusive, and limited to 366 days.
The default analytics window is 30 days. Forecasts use the last 90 days.
Daily and Monday-based weekly trends weight by confirmed observed bay counts.
Peak hours require at least three distinct UTC days with observations in that
hour. Percentages describe confirmed observed bays, which may be a partial view.

## Forecasting and evaluation

The forecast is the mean of the latest three comparable occupancy percentages.
Persistence uses the latest percentage and is the comparison baseline.
All three horizons may therefore have the same estimate. Estimated available
capacity is an extrapolation and is only returned when registered capacity is
known. No numerical confidence is invented.

Requirements are eight observations spaced at least 15 minutes apart, three
distinct UTC days, at least two hours of span and a latest comparable observation
within two hours. With registered capacity, confirmed coverage must be 80–100%
of capacity. Without capacity, observed counts must be within 20% of the median.
These rules are conservative heuristics and do not establish forecasting accuracy.

Evaluation uses a chronological 70/30 split with rolling origins and at most
2,000 spaced observations. Each origin only uses observations available at that
time. A target must occur at or within 15 minutes after the requested horizon.
At least five eligible pairs per horizon are required to report MAE and RMSE
in percentage points. Persistence and moving average use the same targets.
Evaluation is conditional on the selected source and does not establish
real-world generalization.

## Setup

From the backend directory in PowerShell, review the configured database and
back up the target before applying the migration.

~~~powershell
.\venv\Scripts\python.exe -m alembic current
.\venv\Scripts\python.exe -m alembic upgrade head
.\venv\Scripts\python.exe -m uvicorn app.main:app --reload
~~~

Revision 0005 adds nullable video_recordings.capture_started_at. It does not
backfill timestamps. Use Video Analysis to enter a known capture start during
upload or for an existing recording. Do not enter an upload time in its place.

From the frontend directory

~~~powershell
npm.cmd install
npm.cmd run dev
npm.cmd run build
npm.cmd test
~~~

Open http://localhost:5173/analytics and http://localhost:5173/demand-prediction.
The API docs are at http://localhost:8000/docs.

## API

- GET /api/v1/analytics/overview
- GET /api/v1/analytics/facilities/{facility_id}
- GET /api/v1/analytics/facilities/{facility_id}/history?period=day
- GET /api/v1/predictions/facilities/{facility_id}
- GET /api/v1/predictions/facilities/{facility_id}/evaluation
- PATCH /api/v1/recordings/{id}/capture-time

Analytics and evaluation accept timezone-aware start and end parameters.
History period is hour, day or week. Forecast accepts an optional horizon of
30, 60 or 120. Capture-time updates accept a JSON capture_started_at ISO timestamp.

## Verification

~~~powershell
.\venv\Scripts\python.exe -m pytest -q
~~~

Tests use isolated SQLite and synthetic fixtures only. A successful local test
does not verify the configured Supabase deployment or its data.
