from datetime import datetime
from pydantic import BaseModel
from app.services.ai.parking_spaces.types import SpaceStatus

Point = tuple[float, float]
Box = tuple[float, float, float, float]


class SpaceRead(BaseModel):
    space_id: str
    polygon: list[Point]
    box: Box
    detection_confidence: float
    status: SpaceStatus
    occupancy_confidence: float | None
    observed_at: datetime


class SpaceResultRead(BaseModel):
    result_id: str
    camera_id: int
    run_id: str
    video_time_seconds: float
    observed_at: datetime
    spaces: list[SpaceRead]


class SpaceHistoryPage(BaseModel):
    items: list[SpaceRead]
    total: int
    limit: int
    offset: int


class ModelReadiness(BaseModel):
    detector_configured: bool
    detector_file_present: bool
    classifier_configured: bool
    classifier_file_present: bool
    inference_verified: bool


class SpaceProcessingStatus(BaseModel):
    camera_id: int
    run_id: str | None
    status: str
    error: str | None
    video_time_seconds: float | None
