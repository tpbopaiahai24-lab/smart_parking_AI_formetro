"""Fetch the 2019 hourly weather archive for Melbourne occupancy experiments."""
import argparse
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--latitude", type=float, default=-37.813334)
    ap.add_argument("--longitude", type=float, default=144.960020)
    ap.add_argument("--start", default="2019-01-01")
    ap.add_argument("--end", default="2019-12-31")
    ap.add_argument("--output", type=Path, default=Path("work/melbourne-weather-2019.json"))
    args = ap.parse_args()
    query = urlencode({"latitude": args.latitude, "longitude": args.longitude,
        "start_date": args.start, "end_date": args.end,
        "hourly": "temperature_2m,precipitation,wind_speed_10m,relative_humidity_2m,surface_pressure",
        "timezone": "Australia/Melbourne", "wind_speed_unit": "kmh"})
    request = Request("https://archive-api.open-meteo.com/v1/archive?"+query,
                      headers={"Accept": "application/json", "User-Agent": "SmartParkAI/1.0"})
    with urlopen(request, timeout=60) as response:
        data = response.read()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(data)
    print(f"saved hourly weather archive ({len(data):,} bytes) to {args.output}")


if __name__ == "__main__": main()
