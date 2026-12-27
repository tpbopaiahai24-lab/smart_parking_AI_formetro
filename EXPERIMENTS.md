# Parking simulations and forecast experiments

The active project is the GitHub FastAPI and React application. The supplied ZIP
is preserved under `legacy-prototype/`; its Flask application, scripts, demo media,
and dependencies remain available without replacing the current application.

## Search, arrival guidance, bay assignment, and pricing

From `backend/` run:

```powershell
python -m experiments.parking_simulation --drivers 500 --seed 7
```

The JSON compares search time, distance, and failed arrivals with and without
availability guidance. The guided policy estimates availability at arrival using
trip duration and expected arrivals. It also reports one-to-one Hungarian bay
assignments and a fixed-price versus demand-price occupancy experiment. The
facility sizes, travel times, arrival rates, demand distribution, and price
elasticity are illustrative assumptions. Results are simulation outputs, not
field measurements. Replace these parameters with local measurements before
reporting project findings.

The active app exposes these experiment summaries at `/research` and
`GET /api/v1/research/summary?drivers=500`. This endpoint is read-only apart
from running deterministic in-memory simulations; it does not alter parking
records or pricing in a connected facility.

The research page lets you adjust price elasticity and capacity. Dynamic prices
and revenue remain illustrative calculations; no tariff is written to a real
facility or charged to a customer. The existing batch allocator uses Hungarian
matching on fresh, manually confirmed bays and creates unique active sessions.

## Weather, calendar features, floors, and model comparison

The older project's experiment runner supports weather columns and optional
`holiday` and `exam_day` indicators. It compares persistence, time-of-day average,
SVR, gradient boosting, LSTM, and GRU. It writes an 80% empirical quantile range
for expected free bays to a sibling `*_intervals.csv` file. Supply calendar and
weather observations in the CSV; synthetic inputs are only for pipeline checks.
If the CSV has a `floor` column, choose one floor with `--floor` and run once per
floor. The legacy live service still does not fetch weather; real weather-driven
live predictions need historical weather joined to occupancy and a trained model.

```powershell
Set-Location legacy-prototype
python forecast/train_eval.py --synthetic --out work_results.csv --no-lstm
python forecast/melbourne_loader.py melbourne-bays.csv lot.csv `
  --timestamp timestamp --bay bay_id --status status --floor floor
python forecast/train_eval.py --csv lot.csv --floor 1 --out floor-1.csv
```

The event-data loader accepts configurable source column names. Use the
appropriate occupied status values via `--occupied-values` when they differ
from the defaults.

The file now supplied, `datasets/on-street-parking-bays.csv`, is a location
inventory rather than the sensor-event dataset: it has `RoadSegmentID`, bay
coordinates, and `LastUpdated`, but no occupancy status and no timestamped
arrival/departure observations. Its real-data inventory summary is reproducible:

```powershell
python backend/experiments/melbourne_inventory.py
```

The supplied file contains 29,053 location rows across 1,413 road segments,
5,053 distinct non-empty Kerbside IDs, and 23,981 rows without a Kerbside ID.
The segment summary and machine-readable results are in `datasets/`. These
counts describe inventory records; they are not occupancy results or verified
capacity. A separate official City of Melbourne 2019 sensor archive was obtained
and processed for a real-data run on Queen Street. See
`datasets/melbourne-real-data-results.md` for the extraction method, model
comparison, limits, and reproduction commands. The result is one street for one
year, not a citywide or multi-storey evaluation. It shows persistence beating
the trained models on the chronological holdout; weather did not help
consistently. Exam-day labels were unavailable, so that feature was not
fabricated. The large raw archive is not included in the project ZIP.

## Camera robustness

The generated-scene evaluator can now compare clean, night, rain, shadow, and
glare conditions:

```powershell
Set-Location legacy-prototype
python vision/evaluate.py 40
```

These are controlled transformations of generated scenes. They are useful for
stress testing and do not replace annotated real CCTV evaluation.

## Live weather and arrival guidance

Facilities now accept optional latitude and longitude. The predictions page
requests the free Open-Meteo hourly forecast and displays temperature and rain
beside each live occupancy estimate. The recommendation page accepts a
destination coordinate and orders facilities using estimated trip time and the
nearest validated occupancy horizon. Trip time is straight-line distance
adjusted by 1.35 and divided by the assumed average speed; it is not road routing.

Weather is shown as live context. It is not yet a trained occupancy-model input:
the production database has no historical weather series joined to occupancy.
The model comparison accepts weather columns, but production use requires
weather history and a trained, validated weather-conditioned model.

Batch assignment is available at `POST /api/v1/recommendations/allocate`. Give
one facility and registered vehicle IDs. The API matches fresh, manually
confirmed free bays and creates active sessions in one database transaction.
This treats an allocation request as vehicles arriving now; database uniqueness
constraints reject concurrent duplicate assignments.

Review and apply migration 0008 before entering facility coordinates. Existing
facilities remain valid with null coordinates and show fallback messages.
