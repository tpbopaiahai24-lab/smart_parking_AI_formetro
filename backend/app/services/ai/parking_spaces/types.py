from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from app.services.ai.parking_spaces.geometry import Polygon, Box, bounding_box


class SpaceStatus(StrEnum):
    available = "available"
    occupied = "occupied"
    uncertain = "uncertain"


@dataclass(frozen=True)
class SpaceDetection:
    polygon: Polygon
    confidence: float

    @property
    def box(self) -> Box:
        return bounding_box(self.polygon)


@dataclass(frozen=True)
class SpaceObservation:
    space_id: str
    polygon: Polygon
    detection_confidence: float
    status: SpaceStatus
    occupancy_confidence: float | None
    observed_at: datetime

    @property
    def box(self) -> Box:
        return bounding_box(self.polygon)
