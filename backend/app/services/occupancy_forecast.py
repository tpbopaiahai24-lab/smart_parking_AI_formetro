"""Pick, per facility and horizon, the forecasting method that did best on that facility's own past.

  persistence      the latest value continues
  moving_average   mean of the latest three values
  weekly_pattern   usual level at the target time, plus the part of today's difference from usual that tends to last
"""
import numpy as np

DAY = 1440.0
TOLERANCE = 15.0         # minutes between the requested and the nearest observed target time
MIN_PATTERN_PAIRS = 24
RECENT = 1500
LABELS = {"persistence": "the latest level continues", "moving_average": "the average of the latest 3 readings",
          "weekly_pattern": "the usual daily and weekly pattern, adjusted for how today differs"}


def usual_level(times, values, at):
    """Average of earlier days at the same time of day. The same weekday counts ten times as much as other days."""
    total, weight = np.zeros(len(at)), np.zeros(len(at))
    for days in range(1, 29):
        wanted = at - days * DAY
        i = np.clip(np.searchsorted(times, wanted), 1, len(times) - 1)
        i = np.where(np.abs(times[i - 1] - wanted) < np.abs(times[i] - wanted), i - 1, i)
        w = (np.abs(times[i] - wanted) <= 20) * (1.0 if days % 7 == 0 else .1)
        total += w * values[i]
        weight += w
    return np.divide(total, weight, out=np.full(len(at), np.nan), where=weight > 0)


class Forecaster:
    """Times are minutes, sorted. Values are occupancy percentages."""
    def __init__(self, times, values):
        self.t, self.v = np.asarray(times, float), np.asarray(values, float)
        running = np.cumsum(np.concatenate([[0.0], self.v]))
        n = np.arange(1, len(self.v) + 1)
        first = np.maximum(0, n - 3)
        self.mean3 = (running[n] - running[first]) / (n - first)
        enough = len(self.t) > 1 and self.t[-1] - self.t[0] >= 2 * DAY
        self.usual_now = usual_level(self.t, self.v, self.t) if enough else np.full(len(self.v), np.nan)

    def pairs(self, horizon):
        """Index of the later observation for every origin, and whether it exists."""
        target = np.searchsorted(self.t, self.t + horizon - .5)
        ok = target < len(self.t)
        target = np.minimum(target, len(self.t) - 1)
        return target, ok & (self.t[target] - self.t - horizon <= TOLERANCE)

    def candidates(self, horizon):
        later = usual_level(self.t, self.v, self.t + horizon) if np.isfinite(self.usual_now).any() else self.usual_now
        return {"persistence": self.v, "moving_average": self.mean3}, later

    def fit(self, horizon, known):
        """Choose using only origins whose outcome lies before index `known`.

        Returns (method, share of today's difference that lasts, predictions for every origin, past errors).
        """
        target, ok = self.pairs(horizon)
        past = ok & (target < known)
        past[:max(0, known - RECENT)] = False
        options, later = self.candidates(horizon)
        share = 0.0
        usable = np.isfinite(self.usual_now) & np.isfinite(later)
        train = past & usable
        if train.sum() >= MIN_PATTERN_PAIRS:
            unusual, outcome = (self.v - self.usual_now)[train], self.v[target][train] - later[train]
            share = float(np.clip(unusual @ outcome / (unusual @ unusual + 1e-9), 0, 1))
            pattern = np.clip(later + share * (self.v - self.usual_now), 0, 100)
            options["weekly_pattern"] = np.where(usable, pattern, self.v)
        if not past.any():
            return "persistence", 0.0, self.v, np.array([])
        judge = train if "weekly_pattern" in options else past
        loss = {name: np.abs(p - self.v[target])[judge].mean() for name, p in options.items()}
        # Prefer the simplest method unless another is clearly better.
        best = min(loss, key=lambda name: loss[name] * (.97 if name == "persistence" else 1))
        return best, share, options[best], np.abs(options[best] - self.v[target])[past]

    def predict(self, horizon):
        """Forecast from the latest observation: (percentage, method, typical error covering 80% of past cases)."""
        method, _, predictions, errors = self.fit(horizon, len(self.v))
        return float(predictions[-1]), method, float(np.quantile(errors, .8)) if len(errors) else 0.0

    def backtest(self, horizon, share=.7):
        """Errors on the last 30% of origins. Method choice and fitting see only the first 70%."""
        split = int(len(self.v) * share)
        method, _, predictions, _ = self.fit(horizon, split)
        target, ok = self.pairs(horizon)
        ok[:split] = False
        truth = self.v[target]
        return method, {"selected": (predictions - truth)[ok], "moving_average": (self.mean3 - truth)[ok],
                        "persistence": (self.v - truth)[ok]}
