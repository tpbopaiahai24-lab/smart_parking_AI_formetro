"""Join hourly Open-Meteo archive weather to the Melbourne 10-minute series."""
import argparse
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VICTORIAN_PUBLIC_HOLIDAYS_2019 = {
    "2019-01-01", "2019-01-28", "2019-03-11", "2019-04-19", "2019-04-20",
    "2019-04-21", "2019-04-22", "2019-04-25", "2019-06-10", "2019-09-27",
    "2019-11-05", "2019-12-25", "2019-12-26",
}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--occupancy", type=Path, default=ROOT / "datasets/melbourne-queen-street-2019.csv")
    ap.add_argument("--weather-json", type=Path, required=True)
    ap.add_argument("--output", type=Path, default=ROOT / "datasets/melbourne-queen-street-2019-weather.csv")
    a = ap.parse_args()
    weather = json.loads(a.weather_json.read_text(encoding="utf-8"))["hourly"]
    index = {at[:13]: i for i, at in enumerate(weather["time"])}
    a.output.parent.mkdir(parents=True, exist_ok=True)
    fields = ["timestamp", "occupied", "total", "temperature", "wind_speed", "pressure", "humidity", "precipitation", "holiday"]
    missing = written = 0
    with a.occupancy.open("r", encoding="utf-8", newline="") as source, a.output.open("w", encoding="utf-8", newline="") as dest:
        rows = csv.DictReader(source); out = csv.DictWriter(dest, fieldnames=fields); out.writeheader()
        for row in rows:
            hour = row["timestamp"][:13].replace(" ", "T")
            i = index.get(hour)
            if i is None: missing += 1; continue
            out.writerow({"timestamp": row["timestamp"], "occupied": row["occupied"], "total": row["total"],
                "temperature": weather["temperature_2m"][i], "wind_speed": weather["wind_speed_10m"][i],
                "pressure": weather["surface_pressure"][i], "humidity": weather["relative_humidity_2m"][i],
                "precipitation": weather["precipitation"][i], "holiday": int(row["timestamp"][:10] in VICTORIAN_PUBLIC_HOLIDAYS_2019)}); written += 1
    print(json.dumps({"rows_with_weather": written,
        "missing_weather_rows": missing, "weather_source": "Open-Meteo Historical Weather API",
        "weather_location": {"latitude": -37.813334, "longitude": 144.960020},
        "weather_period": "2019-01-01 to 2019-12-31, Australia/Melbourne local time",
        "output": str(a.output)}, indent=2))


if __name__ == "__main__": main()
