# Melbourne real-data run

## Inputs and scope

The original location file (`on-street-parking-bays.csv`) is a bay inventory,
not an occupancy history. To run the requested real-data forecast, the official
City of Melbourne 2019 arrival/departure event archive was fetched from the
[City of Melbourne dataset page](https://data.melbourne.vic.gov.au/explore/dataset/on-street-car-parking-sensor-data-2019/).
The archive has 42,672,743 event rows. The experiment uses **Queen Street** as
one street-level lot, a common single-area evaluation unit in Melbourne work.

The stream parser selected 2,342,922 Queen Street records. It retained
`VehiclePresent=true` intervals with valid `BayId`, arrival, and departure;
merged overlapping intervals per bay; and sampled occupancy every 10 minutes.
It found 167 distinct bay IDs with valid events and produced 52,560 samples for
2019. The denominator is the number of distinct bays observed in this event
subset, not a verified 2019 inventory capacity. 484,216 overlapping intervals
were merged. This is one street and one year, so the results do not establish
citywide or multi-storey garage accuracy.

Hourly temperature, rain, wind, humidity, and pressure were joined from the
[Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api)
at the mean Queen Street inventory coordinate (-37.813334, 144.960020). The
Victoria 2019 public-holiday calendar is included as a binary feature; exam-day
labels were not available. Weather was joined to all 52,560 occupancy samples.

## Evaluation

Models use a chronological 70/15/15 split, no shuffling. For runtime, fitted
models used the latest 8,000 training windows from the training portion; the
holdout contains 7,882 windows. LSTM and GRU runs used 15 epochs. Errors are
occupancy percentage points. `model-results.csv` has all MAE/RMSE values for
10, 20, and 30 minutes ahead.

| Model | MAE 10m | MAE 20m | MAE 30m |
| --- | ---: | ---: | ---: |
| Persistence | 0.24 | 0.35 | 0.44 |
| Time-of-day average | 35.60 | 35.62 | 35.63 |
| SVR | 36.25 | 36.32 | 36.28 |
| SVR + weather | 36.52 | 36.51 | 36.50 |
| Gradient boosting | 33.47 | 33.52 | 33.55 |
| Gradient boosting + weather | 33.47 | 33.52 | 33.57 |
| LSTM | 16.12 | 25.52 | 21.05 |
| LSTM + weather | 17.42 | 21.12 | 19.09 |
| GRU | 22.78 | 22.36 | 18.16 |
| GRU + weather | 15.60 | 13.85 | 18.90 |

On this holdout, persistence is much more accurate than each trained model.
Weather improves the GRU at 10 and 20 minutes and the LSTM at 20 and 30 minutes,
but worsens the other listed horizons. The data does **not** show a consistent
weather benefit. Mean observed occupancy was 88.14%; December averaged 30.66%,
which creates a sharp seasonal shift in the late-year test segment. These
results do not support replacing the live forecast with a weather model.

The gradient-boosting 80% ranges were calibrated on the validation period.
Their observed holdout coverage was only 46.9–47.3%, with mean widths around
3.1–3.7 bays. They are not calibrated confidence intervals under this seasonal
shift and should not be presented as a reliable “12 to 20 bays” range.

## Reproduce

The original 7.4 GB CSV is not copied into the project ZIP. To regenerate the
event series, download the linked 2019 archive and run these commands from the
project root:

```powershell
python backend/experiments/melbourne_events.py --archive work/melbourne-2019-events.zip --street "QUEEN STREET"
python backend/experiments/melbourne_weather_fetch.py --output work/melbourne-weather-2019.json
python backend/experiments/melbourne_weather_join.py --weather-json work/melbourne-weather-2019.json
Set-Location legacy-prototype
python forecast/train_eval.py --csv ../datasets/melbourne-queen-street-2019-weather.csv --max-train 8000 --epochs 15 --out ../datasets/melbourne-queen-street-model-results.csv
```

Source event archive terms are listed as CC BY on the City of Melbourne page.
The weather join uses the documented free Open-Meteo archive API.
