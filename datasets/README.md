# Melbourne data used by the project

`on-street-parking-bays.csv` is the user-provided Melbourne on-street parking
bay location inventory. It has road segment IDs, coordinates, Kerbside IDs, and
row-level update dates. The stream-derived 2019 Queen Street event series below
comes from the official Melbourne arrival/departure archive; those are two
different source files and must not be confused.

Run `python backend/experiments/melbourne_inventory.py` from the project root to
rebuild:

- `melbourne-segment-inventory.csv`: record counts and coordinate centroids by
  road segment.
- `melbourne-inventory-summary.json`: total rows, segments, identifiers, and
  update-date coverage.

The input can support geographic inventory and segment-level analysis. Forecast
training and evaluation require a separate time-series file with occupancy
status per timestamp. Do not treat row counts as occupied or available bays.

## Real occupancy experiment

- `melbourne-queen-street-2019.csv`: 52,560 ten-minute occupancy records derived
  from 2019 Queen Street sensor events.
- `melbourne-queen-street-2019-weather.csv`: the occupancy series joined with
  historical hourly weather and Victorian public-holiday features.
- `melbourne-queen-street-model-results.csv`: chronological model evaluation.
- `melbourne-queen-street-model-results_intervals.csv`: forecast ranges and
  validation calibration corrections.
- `melbourne-real-data-results.md`: extraction method, assumptions, metrics, and
  limitations.

The original event archive is 684 MiB compressed and is not included in the ZIP.
The project includes a streaming parser so it can be regenerated from the
official source archive without extracting the 7.4 GB CSV to disk.
