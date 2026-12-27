"""Data loading for the forecasting experiment.

Real data: a CSV with columns  timestamp, occupied, total  (optionally also temperature, wind_speed,
pressure, humidity), one row per reading for ONE parking lot. Aggregate the Melbourne sensor data to
that shape first (see README). Synthetic data is provided only to test the pipeline.
"""
import numpy as np
import pandas as pd

WEATHER = ["temperature", "wind_speed", "pressure", "humidity", "precipitation", "holiday", "exam_day"]
STEP = "10min"


def make_synthetic(days=60, seed=0):
    """SYNTHETIC lot: morning and evening peaks, with wet weather lowering demand. Pipeline test only."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2024-01-01", periods=days * 144, freq=STEP)
    h = idx.hour + idx.minute / 60
    peak = lambda c, w: np.exp(-((h - c) ** 2) / (2 * w * w))
    base = 0.12 + 0.7 * peak(10, 2) + 0.55 * peak(17.5, 2)
    base = base * np.where(idx.dayofweek >= 5, 0.7, 1.0)
    # slowly changing weather: wetness 0..1 follows a smoothed random walk
    wet = np.clip(pd.Series(rng.normal(0, 1, len(idx))).rolling(72, min_periods=1).mean().to_numpy() * 2.5 + 0.3, 0, 1)
    temp = 18 + 6 * np.sin((h - 9) / 24 * 2 * np.pi) - 4 * wet + rng.normal(0, 0.3, len(idx))
    hum = 50 + 40 * wet + rng.normal(0, 3, len(idx))
    wind = 8 + 10 * wet + rng.normal(0, 1.5, len(idx))
    pres = 1015 - 12 * wet + rng.normal(0, 0.8, len(idx))
    occ_rate = np.clip(base * (1 - 0.3 * wet) + rng.normal(0, 0.03, len(idx)), 0.02, 0.98)
    total = 100
    df = pd.DataFrame({"timestamp": idx, "occupied": np.round(occ_rate * total), "total": total,
                       "temperature": temp, "wind_speed": wind, "pressure": pres, "humidity": hum})
    return df


def load_csv(path, floor=None):
    df = pd.read_csv(path, parse_dates=["timestamp"])
    need = {"timestamp", "occupied", "total"}
    if not need <= set(df.columns):
        raise ValueError(f"CSV must contain columns {sorted(need)}")
    if "floor" in df.columns:
        floors = sorted(df["floor"].dropna().astype(str).unique())
        if floor is None and len(floors) > 1:
            raise ValueError(f"CSV has multiple floors {floors}; choose one with --floor")
        if floor is not None:
            df = df[df["floor"].astype(str) == str(floor)]
    elif floor is not None:
        raise ValueError("--floor was supplied but the CSV has no floor column")
    df = df.sort_values("timestamp").set_index("timestamp")
    num = df.select_dtypes("number").resample(STEP).mean().interpolate(limit=6).dropna()
    num["rate"] = num["occupied"] / num["total"]
    return num


def prepare(df):
    """Return a frame with rate (target), time features and any weather columns present."""
    if "rate" not in df.columns:
        d = df.set_index("timestamp") if "timestamp" in df.columns else df.copy()
        d = d.copy()
        d["rate"] = d["occupied"] / d["total"]
        df = d
    h = df.index.hour + df.index.minute / 60
    out = pd.DataFrame(index=df.index)
    out["rate"] = df["rate"]
    out["tod_sin"] = np.sin(2 * np.pi * h / 24)
    out["tod_cos"] = np.cos(2 * np.pi * h / 24)
    out["dow_sin"] = np.sin(2 * np.pi * df.index.dayofweek / 7)
    out["dow_cos"] = np.cos(2 * np.pi * df.index.dayofweek / 7)
    weather = [c for c in WEATHER if c in df.columns]
    for c in weather:
        out[c] = df[c].fillna(0) if c in ("holiday", "exam_day") else df[c]
    return out, weather
