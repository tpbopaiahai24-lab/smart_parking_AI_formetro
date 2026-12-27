from collections import deque
from dataclasses import dataclass, replace
from math import hypot
from statistics import median
from app.services.ai.config import AISettings
from app.services.ai.types import Box, Detection


def overlap(a: Box, b: Box) -> float:
    intersection = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    area_a = max(0, a[2] - a[0]) * max(0, a[3] - a[1])
    area_b = max(0, b[2] - b[0]) * max(0, b[3] - b[1])
    union = area_a + area_b - intersection
    return intersection / union if union else 0


def center(box: Box) -> tuple[float, float]:
    return ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)


@dataclass
class Track:
    anchor: tuple[float, float]
    stationary_since: float
    last_seen: float


@dataclass(frozen=True)
class Estimate:
    capacity: int
    parked_count: int
    raw_parked_count: int

    @property
    def available_estimate(self) -> int:
        return max(0, self.capacity - self.parked_count)


class OccupancyEstimator:
    def __init__(self, config: AISettings, capacity: int):
        if capacity <= 0:
            raise ValueError("Capacity must be positive")
        self.config = config
        self.capacity = capacity
        self.tracks: dict[int, Track] = {}
        self.samples: deque[int] = deque(maxlen=config.smoothing_samples)
        self.started: float | None = None
        self.last_time: float | None = None

    def update(self, detections: list[Detection], timestamp: float) -> tuple[list[Detection], Estimate | None]:
        if self.last_time is not None and timestamp < self.last_time:
            raise ValueError("Video timestamps must be monotonic")
        self.last_time = timestamp
        if self.started is None:
            self.started = timestamp
        gap = self.config.max_track_gap
        self.tracks = {key: track for key, track in self.tracks.items() if timestamp - track.last_seen <= gap}
        # Suppress duplicate IDs and heavily overlapping boxes before updating dwell.
        accepted: list[Detection] = []
        ids: set[int] = set()
        for detection in sorted(detections, key=lambda d: d.confidence, reverse=True):
            if detection.track_id is not None and detection.track_id in ids:
                continue
            if any(overlap(detection.box, other.box) >= 0.65 for other in accepted):
                continue
            accepted.append(detection)
            if detection.track_id is not None:
                ids.add(detection.track_id)
        marked = []
        for detection in accepted:
            parked = False
            if detection.track_id is not None:
                point = center(detection.box)
                track = self.tracks.get(detection.track_id)
                scale = max(1, hypot(detection.box[2] - detection.box[0], detection.box[3] - detection.box[1]))
                if track is None:
                    track = Track(point, timestamp, timestamp)
                    self.tracks[detection.track_id] = track
                elif hypot(point[0] - track.anchor[0], point[1] - track.anchor[1]) > scale * self.config.motion_ratio:
                    track.anchor = point
                    track.stationary_since = timestamp
                track.last_seen = timestamp
                parked = timestamp - track.stationary_since >= self.config.dwell_seconds
            marked.append(replace(detection, parked=parked))
        raw = sum(d.parked for d in marked)
        if any(d.track_id is None for d in marked):
            return marked, None
        if timestamp - self.started < self.config.dwell_seconds:
            return marked, None
        self.samples.append(raw)
        return marked, Estimate(self.capacity, int(median(self.samples) + 0.5), raw)
