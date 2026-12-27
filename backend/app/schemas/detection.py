from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class CapacityUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    parking_capacity: int = Field(gt=0, le=100000)


class VehicleDetection(BaseModel):
    track_id: int | None
    vehicle_class: str
    confidence: float
    box: tuple[float, float, float, float]
    parked: bool


class DetectionSnapshot(BaseModel):
    run_id: str
    video_time_seconds: float
    detections: list[VehicleDetection]


class EstimateSnapshot(BaseModel):
    camera_id: int
    run_id: str
    source_kind: Literal["upload", "rtsp"]
    capacity: int
    parked_count: int
    raw_parked_count: int
    available_estimate: int
    video_time_seconds: float
    observed_at: datetime


class ProcessingStatus(BaseModel):
    camera_id: int
    run_id: str | None
    source_kind: Literal["upload", "rtsp"] | None
    status: Literal["idle", "starting", "running", "stopping", "stopped", "completed", "error"]
    camera_connected: bool | None
    error: str | None
    video_time_seconds: float | None


class ConnectionStatus(BaseModel):
    camera_id: int
    stored_status: str
    camera_connected: bool | None
