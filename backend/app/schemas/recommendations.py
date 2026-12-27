from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from typing import Annotated
from app.db.models import FacilityAccess
from app.schemas.analytics import Prediction

PreferenceText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]

class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid")
    vehicle_type: PreferenceText | None = None
    preferred_facility_id: int | None = Field(default=None, gt=0)
    accessibility_required: bool = False
    parking_category: PreferenceText | None = None

class Recommendation(BaseModel):
    facility_id: int
    name: str
    address: str
    description: str | None
    access_type: FacilityAccess
    accessible: bool | None
    parking_category: str | None
    capacity: int | None
    availability: Literal["confirmed", "estimated", "unknown"]
    recommended: bool
    confirmed_available: int | None
    compatible_available: int | None
    confirmed_occupied: int | None
    estimated_available: int | None
    estimated_occupied: int | None
    uncertain: int | None
    unknown_spaces: int | None
    occupancy_percentage: float | None
    last_updated: datetime | None
    reasons: list[str]
    forecasts: list[Prediction]
    forecast_note: str | None
    estimated_arrival_minutes: float | None = None
    arrival_available_estimate: float | None = None
    arrival_horizon_minutes: int | None = None
    arrival_note: str | None = None

class ArrivalRequest(Preferences):
    destination_latitude: float = Field(ge=-90, le=90)
    destination_longitude: float = Field(ge=-180, le=180)
    average_speed_kmh: float = Field(default=25, gt=5, le=100)

class BatchAllocationRequest(BaseModel):
    facility_id: int = Field(gt=0)
    vehicle_ids: list[int] = Field(min_length=1, max_length=50)

    @classmethod
    @field_validator("vehicle_ids")
    def unique_vehicles(cls, value):
        if any(item <= 0 for item in value) or len(set(value)) != len(value):
            raise ValueError("Vehicle IDs must be positive and unique.")
        return value

class BayAssignment(BaseModel):
    vehicle_id: int
    slot_id: int
    slot_code: str
    floor: str

class BatchAllocation(BaseModel):
    facility_id: int
    assignments: list[BayAssignment]

class Recommendations(BaseModel):
    items: list[Recommendation]
    freshness_minutes: int
    ranking: str
