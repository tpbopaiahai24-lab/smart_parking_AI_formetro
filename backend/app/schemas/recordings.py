from datetime import datetime
from typing import Annotated, Literal
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator
from app.services.ai.parking_spaces.geometry import validate_polygon

class ReadModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)

class Bay(BaseModel):
    label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=36)]
    polygon: list[tuple[float, float]] = Field(min_length=3, max_length=16)

    @field_validator("polygon")
    @classmethod
    def sound(cls, value):
        return [tuple(round(v, 5) for v in p) for p in validate_polygon(value)]

class BayList(BaseModel):
    bays: list[Bay] = Field(max_length=600)

    @model_validator(mode="after")
    def unique(self):
        if len({b.label for b in self.bays}) != len(self.bays):
            raise ValueError("Each bay needs its own label.")
        return self

class LayoutWrite(BayList):
    facility_id: int = Field(gt=0)
    camera_id: int | None = Field(default=None, gt=0)
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]

class LayoutRead(ReadModel):
    id: int
    facility_id: int
    camera_id: int | None
    name: str
    bays: list[Bay]
    updated_at: datetime

class RecordingRead(ReadModel):
    id: str
    facility_id: int
    camera_id: int | None
    filename: str
    size_bytes: int
    fps: float
    frame_count: int
    width: int
    height: int
    status: Literal["uploaded", "queued", "running", "completed", "error"]
    error: str | None
    sampled_frames: int
    total_spaces: int | None
    available: int | None
    occupied: int | None
    uncertain: int | None
    occupancy_percentage: float | None
    media_kind: Literal["photo", "video"]
    vehicle_count: int | None
    bay_count: int
    created_at: datetime
    capture_started_at: datetime | None
    started_at: datetime | None
    finished_at: datetime | None

class SpaceItem(BaseModel):
    space_id: str
    polygon: list[tuple[float, float]]
    status: Literal["available", "occupied", "uncertain"]
    detection_confidence: float
    occupancy_confidence: float | None

class FrameRead(ReadModel):
    frame_number: int
    video_time_seconds: float
    spaces: list[SpaceItem]
    vehicles: list[dict] | None = None

class RecordingPage(BaseModel):
    items: list[RecordingRead]
    total: int
    limit: int
    offset: int

class FramePage(BaseModel):
    items: list[FrameRead]
    total: int
    limit: int
    offset: int

class CaptureTimeUpdate(BaseModel):
    capture_started_at: AwareDatetime
    camera_id: int | None = Field(default=None, gt=0)
