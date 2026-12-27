from datetime import datetime
from typing import Literal
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

class ReadModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)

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
