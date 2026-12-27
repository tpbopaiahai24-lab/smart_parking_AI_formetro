"""Small Open-Meteo forecast client. No API key is needed for this public feed."""
from datetime import datetime, timedelta, timezone
import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

UTC = timezone.utc
BASE = "https://api.open-meteo.com/v1/forecast"


def hourly_forecast(latitude: float, longitude: float, horizons=(30, 60, 120)):
    params = urlencode({"latitude": latitude, "longitude": longitude,
        "hourly": "temperature_2m,precipitation,wind_speed_10m,weather_code",
        "forecast_days": 2, "timezone": "UTC"})
    req = Request(BASE + "?" + params, headers={"Accept": "application/json", "User-Agent": "SmartParkAI/1.0"})
    try:
        with urlopen(req, timeout=4) as response:
            data = json.loads(response.read())
    except (HTTPError, URLError, TimeoutError, ValueError, OSError):
        return None
    hourly = data.get("hourly", {})
    times = hourly.get("time", [])
    if not times:
        return None
    current = datetime.now(UTC)
    result = []
    for minutes in horizons:
        target = current + timedelta(minutes=minutes)
        parsed = [datetime.fromisoformat(value).replace(tzinfo=UTC) for value in times]
        ix = min(range(len(parsed)), key=lambda index: abs(parsed[index] - target))
        result.append({"horizon_minutes": minutes, "valid_at": parsed[ix],
            "temperature_c": hourly.get("temperature_2m", [None] * len(times))[ix],
            "precipitation_mm": hourly.get("precipitation", [None] * len(times))[ix],
            "wind_speed_kmh": hourly.get("wind_speed_10m", [None] * len(times))[ix],
            "weather_code": hourly.get("weather_code", [None] * len(times))[ix]})
    return result
