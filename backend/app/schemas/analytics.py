from datetime import datetime
from typing import Literal
from pydantic import BaseModel

class Snapshot(BaseModel):
    at: datetime
    available: int
    occupied: int
    uncertain: int
    percentage: float | None
    source: str

class Trend(BaseModel):
    at: datetime
    available: int
    occupied: int
    uncertain: int
    percentage: float | None
    observations: int

class Peak(BaseModel):
    hour_utc: int
    percentage: float
    observations: int
    days: int

class FacilityAnalytics(BaseModel):
    facility_id: int
    facility_name: str
    capacity: int | None
    source: str | None
    observation_count: int
    latest: Snapshot | None
    daily: list[Trend]
    weekly: list[Trend]
    peak: Peak | None
    start: datetime
    end: datetime

class AnalyticsOverview(BaseModel):
    facilities: list[FacilityAnalytics]

class History(BaseModel):
    facility_id: int
    period: Literal["hour", "day", "week"]
    points: list[Trend]

class Quality(BaseModel):
    sufficient: bool
    samples: int
    days: int
    reasons: list[str]
    capacity_known: bool

class Prediction(BaseModel):
    horizon_minutes: int
    at: datetime
    percentage: float
    available_estimate: float | None
    available_low_estimate: float | None = None
    available_high_estimate: float | None = None
    interval_method: str | None = None
    method: str | None = None

class WeatherContext(BaseModel):
    horizon_minutes: int
    valid_at: datetime
    temperature_c: float | None
    precipitation_mm: float | None
    wind_speed_kmh: float | None
    weather_code: int | None

class Forecast(BaseModel):
    facility_id: int
    capacity: int | None
    source: str | None
    status: Literal["ready", "insufficient_data"]
    methodology: str
    quality: Quality
    predictions: list[Prediction]
    as_of: datetime
    history: list[Trend]
    weather_context: list[WeatherContext] | None = None
    weather_note: str | None = None
    floor: str | None = None

class Metrics(BaseModel):
    mae: float
    rmse: float

class HorizonEvaluation(BaseModel):
    horizon_minutes: int
    samples: int
    status: Literal["evaluated", "insufficient_data"]
    method: str | None = None
    selected: Metrics | None = None
    moving_average: Metrics | None
    persistence: Metrics | None

class Evaluation(BaseModel):
    facility_id: int
    split: str
    minimum_pairs: int
    horizons: list[HorizonEvaluation]

class Heatmap(BaseModel):
    facility_id: int
    timezone: str
    observations: int
    cells: list[list[float | None]]
