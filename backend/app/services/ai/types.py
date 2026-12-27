from dataclasses import dataclass

Box = tuple[float, float, float, float]


@dataclass(frozen=True)
class Detection:
    track_id: int | None
    vehicle_class: str
    confidence: float
    box: Box
    parked: bool = False


class ProcessingError(Exception):
    """A message safe to return to the API client."""
