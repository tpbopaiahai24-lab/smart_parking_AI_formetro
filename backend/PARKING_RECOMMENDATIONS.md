# Parking recommendations

## Eligibility and data

Recommendations use registered facility slots and the latest non-simulation
occupancy record for each slot. A fresh manual observation can confirm that
slot's status. CCTV records and recorded-video detections are estimates only;
they never establish confirmed availability. An unknown capacity, stale
observations, no compatible confirmed slot, unknown access, or an unmet
preference prevents a recommendation.

A failed or in-progress latest recorded processing session blocks a recommendation.
A completed latest recording without fresh usable detections also blocks it.
These checks cover persisted recorded sessions. Legacy live camera job outcomes
are not durably recorded, so their historical failures cannot be verified here.

The default freshness limit is 15 minutes. Set
RECOMMENDATION_MAX_AGE_MINUTES in backend/.env to change it. The allowed range
is 1–1440 minutes. Counts describe observed slots only. Missing slots remain
unknown. Occupancy is occupied divided by observed confirmed slots for manual
data, or by usable estimated detections for AI data.

## Suitability and restrictions

Migration 0006 adds access_type, accessible and parking_category to facilities.
Existing facilities default to unknown access. Set these fields explicitly through
PATCH /api/v1/facilities/{id}/suitability or when creating a facility. Only
explicitly public facilities can be recommended. Private and permit-required
facilities are omitted from recommendation responses. The project has no user
identity or verified permit entitlement model, so it cannot grant access to
restricted facilities. Existing facility endpoints retain their prior access model.

Vehicle preferences match registered slot vehicle_type values, ignoring case
and surrounding whitespace. Accessibility and category requirements must match
explicit facility metadata. No assumptions are made from names or descriptions.

To record an actual manual observation, use POST /api/v1/occupancy/records
with slot_id, occupied and a timezone-aware recorded_at. The source is set to
manual by the server. Submit only observations actually made by an operator.
The application cannot independently verify the operator's assertion. Its
existing API has no authentication, so this workflow is intended for a trusted
local environment until an identity system is available.

## Ranking

Eligible facilities appear first. Within them, a requested preferred facility
comes first, followed by the number of compatible confirmed available slots
descending, observed occupancy ascending, and observation recency. Remaining
ties use facility name and ID. There are no numerical scores. Forecasts are
supplementary and never establish current availability. A forecast is included
only when Phase 7 has sufficient recent manual slot history and chronological evaluation
has at least the required pairs with MAE no worse than persistence for that
horizon. This does not guarantee future accuracy.

## API

- GET /api/v1/recommendations
- GET /api/v1/recommendations/{facility_id}
- POST /api/v1/recommendations/evaluate

The list and evaluate endpoints accept vehicle_type, preferred_facility_id,
accessibility_required and parking_category. GET uses query parameters and
POST uses a JSON body. Restricted facility details return 404.

## Setup

Review the target database and back it up before applying migrations. Revisions
0004 and 0005 are prerequisites for recorded sessions and capture timestamps.
No migration is applied automatically.

From backend in PowerShell

~~~powershell
.\venv\Scripts\python.exe -m alembic current
.\venv\Scripts\python.exe -m alembic upgrade head
.\venv\Scripts\python.exe -m uvicorn app.main:app --reload
~~~

From frontend in another terminal

~~~powershell
npm.cmd install
npm.cmd run dev
~~~

Open http://localhost:5173/recommendations. Use http://localhost:8000/docs
for the suitability and manual observation endpoints. Existing facilities need
explicit suitability metadata and fresh real observations before they qualify.

## Tests

From backend

~~~powershell
.\venv\Scripts\python.exe -m pytest -q
~~~

From frontend

~~~powershell
npm.cmd test
npm.cmd run build
~~~

Tests use isolated fixtures. Supabase connectivity and production migrations
must be verified separately.
