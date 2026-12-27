from collections import deque
from app.services.ai.parking_spaces.types import SpaceStatus


class TemporalSmoother:
    def __init__(self, required: int):
        if required < 1:
            raise ValueError("required must be positive")
        self.required = required
        self.votes = {}

    def update(self, space_id, status):
        if status == SpaceStatus.uncertain:
            self.votes.pop(space_id, None)
            return SpaceStatus.uncertain
        votes = self.votes.setdefault(space_id, deque(maxlen=self.required))
        votes.append(status)
        return status if len(votes) == self.required and all(v == status for v in votes) else SpaceStatus.uncertain

    def retain(self, ids):
        self.votes = {key: value for key, value in self.votes.items() if key in ids}
