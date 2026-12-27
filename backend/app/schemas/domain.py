from datetime import datetime
from typing import Annotated, Generic, TypeVar
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, field_validator
from app.db.models import SlotStatus, CameraStatus, SessionStatus, RecordSource, FacilityAccess

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
PositiveId = Annotated[int, Field(gt=0)]
Description = Annotated[str, StringConstraints(max_length=5000)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Output(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class FacilityCreate(Input):
    name: Name
    address: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    description: Description | None = None
    access_type: FacilityAccess = FacilityAccess.unknown
    accessible: bool | None = None
    parking_category: Short | None = None
    latitude: Annotated[float, Field(ge=-90, le=90)] | None = None
    longitude: Annotated[float, Field(ge=-180, le=180)] | None = None


class FacilitySuitabilityUpdate(Input):
    access_type: FacilityAccess
    accessible: bool | None = None
    parking_category: Short | None = None


class FacilityRead(Output):
    id: int
    name: str
    address: str
    description: str | None
    access_type: FacilityAccess
    accessible: bool | None
    parking_category: str | None
    latitude: float | None
    longitude: float | None
    created_at: datetime


class ZoneCreate(Input):
    facility_id: PositiveId
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    floor: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
    description: Description | None = None


class ZoneRead(Output):
    id: int
    facility_id: int
    name: str
    floor: str
    description: str | None


class SlotCreate(Input):
    zone_id: PositiveId
    slot_code: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    vehicle_type: Short
    status: SlotStatus = SlotStatus.unknown


class SlotRead(Output):
    id: int
    zone_id: int
    slot_code: str
    vehicle_type: str
    status: SlotStatus
    created_at: datetime


class SlotStatusUpdate(Input):
    status: SlotStatus


class CameraCreate(Input):
    facility_id: PositiveId
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    camera_type: Short
    stream_url: Annotated[str, Field(max_length=2048)] | None = None
    parking_capacity: Annotated[int, Field(gt=0, le=100000)] | None = None
    status: CameraStatus = CameraStatus.offline


class CameraRead(Output):
    id: int
    facility_id: int
    name: str
    camera_type: str
    stream_url: str | None
    parking_capacity: int | None
    status: CameraStatus
    created_at: datetime


class CameraStatusUpdate(Input):
    status: CameraStatus


class VehicleCreate(Input):
    registration_number: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
    vehicle_type: Short

    @field_validator("registration_number")
    @classmethod
    def normalize_registration(cls, value: str) -> str:
        return value.upper()


class VehicleRead(Output):
    id: int
    registration_number: str
    vehicle_type: str
    created_at: datetime


class SessionCreate(Input):
    vehicle_id: PositiveId
    slot_id: PositiveId | None = None
    entry_time: AwareDatetime | None = None


class SessionClose(Input):
    exit_time: AwareDatetime | None = None


class SessionRead(Output):
    id: int
    vehicle_id: int
    slot_id: int | None
    entry_time: datetime
    exit_time: datetime | None
    session_status: SessionStatus


class OccupancyRead(Output):
    id: int
    slot_id: int
    camera_id: int | None
    occupied: bool
    confidence: float | None
    source: RecordSource
    recorded_at: datetime


class ManualOccupancyCreate(Input):
    slot_id: PositiveId
    occupied: bool
    recorded_at: AwareDatetime


class OccupancySummary(Output):
    total_slots: int
    available: int
    occupied: int
    unknown: int


T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int
