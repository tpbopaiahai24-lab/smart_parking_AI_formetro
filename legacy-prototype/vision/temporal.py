"""Debounce per-slot readings so one bad frame does not flip a slot on the display."""


class Debouncer:
    def __init__(self, n_slots, frames_to_change=4):
        self.k = frames_to_change
        self.state = [False] * n_slots
        self._streak = [0] * n_slots

    def update(self, readings):
        """readings: list of bool. Returns indices whose state changed."""
        changed = []
        for i, r in enumerate(readings):
            if r == self.state[i]:
                self._streak[i] = 0
            else:
                self._streak[i] += 1
                if self._streak[i] >= self.k:
                    self.state[i] = r
                    self._streak[i] = 0
                    changed.append(i)
        return changed
