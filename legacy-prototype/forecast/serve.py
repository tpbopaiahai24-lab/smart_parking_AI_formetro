"""Train an LSTM on the parking app's own stored history and use it for live forecasts.

  python forecast/serve.py train          # trains one small model per facility, saved in models/
The app then answers GET /api/forecast?facility=1&minutes=30&model=lstm with it. Weather is not used here
(the app has no weather feed); the weather experiment lives in train_eval.py.
"""
import os
import sqlite3
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import data as D  # noqa: E402

WINDOW, HORIZONS = 12, (1, 2, 3)                        # 12 x 10 min of history -> 10, 20, 30 min ahead
FEATS = ["rate", "tod_sin", "tod_cos", "dow_sin", "dow_cos"]
MODEL_DIR = os.environ.get("MODEL_DIR", os.path.join(os.path.dirname(__file__), "..", "models"))


def model_path(fid):
    return os.path.join(MODEL_DIR, f"lstm_facility_{fid}.pt")


def history_frame(db_path, fid):
    """History rows -> one occupancy-rate value per 10-minute bin."""
    conn = sqlite3.connect(db_path)
    rows = conn.execute("SELECT ts, occupied, total FROM history WHERE facility_id=? ORDER BY ts", (fid,)).fetchall()
    conn.close()
    if not rows:
        return None
    df = pd.DataFrame(rows, columns=["ts", "occupied", "total"])
    df.index = pd.to_datetime(df["ts"], unit="s")          # UTC
    df["rate"] = df["occupied"] / df["total"]
    off = -time.timezone if not time.localtime().tm_isdst else -time.altzone
    df.index = df.index + pd.Timedelta(seconds=off)        # shift to server local time
    binned = df[["rate"]].resample("10min").mean().interpolate(limit=6).dropna()
    h = binned.index.hour + binned.index.minute / 60
    out = pd.DataFrame(index=binned.index)
    out["rate"] = binned["rate"]
    out["tod_sin"], out["tod_cos"] = np.sin(2 * np.pi * h / 24), np.cos(2 * np.pi * h / 24)
    out["dow_sin"], out["dow_cos"] = np.sin(2 * np.pi * binned.index.dayofweek / 7), np.cos(2 * np.pi * binned.index.dayofweek / 7)
    return out


def _net(n_in):
    from torch import nn

    class Net(nn.Module):
        def __init__(s):
            super().__init__()
            s.l = nn.LSTM(n_in, 32, batch_first=True)
            s.o = nn.Linear(32, len(HORIZONS))

        def forward(s, x):
            return s.o(s.l(x)[0][:, -1])

    return Net()


def train(db_path, fid, epochs=25, seed=0):
    import torch
    frame = history_frame(db_path, fid)
    if frame is None or len(frame) < WINDOW + max(HORIZONS) + 200:
        raise ValueError("not enough history to train (need about 2 days; run: python simulator.py backfill)")
    X = frame[FEATS].to_numpy(np.float32)
    y = frame["rate"].to_numpy(np.float32)
    xs, ys = [], []
    for t in range(WINDOW, len(frame) - max(HORIZONS)):
        xs.append(X[t - WINDOW:t])
        ys.append([y[t - 1 + h] for h in HORIZONS])
    xs, ys = np.array(xs), np.array(ys, np.float32)
    n_tr = int(len(xs) * 0.85)
    mu, sd = xs[:n_tr].reshape(-1, len(FEATS)).mean(0), xs[:n_tr].reshape(-1, len(FEATS)).std(0) + 1e-6
    f = lambda a: torch.tensor((a - mu) / sd, dtype=torch.float32)
    torch.manual_seed(seed)
    net = _net(len(FEATS))
    opt = torch.optim.Adam(net.parameters(), 2e-3)
    xt, yt, xv, yv = f(xs[:n_tr]), torch.tensor(ys[:n_tr]), f(xs[n_tr:]), torch.tensor(ys[n_tr:])
    best, state = 1e9, None
    for _ in range(epochs):
        net.train()
        perm = torch.randperm(len(xt))
        for i in range(0, len(xt), 128):
            b = perm[i:i + 128]
            opt.zero_grad()
            torch.nn.functional.mse_loss(net(xt[b]), yt[b]).backward()
            opt.step()
        net.eval()
        with torch.no_grad():
            v = torch.nn.functional.mse_loss(net(xv), yv).item()
        if v < best:
            best, state = v, {k: x.clone() for k, x in net.state_dict().items()}
    net.load_state_dict(state)
    os.makedirs(MODEL_DIR, exist_ok=True)
    torch.save({"state": state, "mu": mu, "sd": sd, "trained_at": time.time(), "val_mse": best}, model_path(fid))
    return {"facility_id": fid, "samples": len(xs), "val_rmse_points": round(float(np.sqrt(best)) * 100, 2)}


def predict(db_path, fid, max_age_min=30):
    """Returns {minutes: predicted_rate} or raises LookupError if there is no model or no fresh history."""
    import torch
    p = model_path(fid)
    if not os.path.exists(p):
        raise LookupError("no trained model for this facility (run: python forecast/serve.py train)")
    frame = history_frame(db_path, fid)
    if frame is None or len(frame) < WINDOW:
        raise LookupError("not enough recent history")
    local_now = pd.Timestamp.now()
    if (local_now - frame.index[-1]) > pd.Timedelta(minutes=max_age_min):
        raise LookupError("stored history is not recent enough for an LSTM forecast")
    ck = torch.load(p, weights_only=False)
    net = _net(len(FEATS))
    net.load_state_dict(ck["state"])
    net.eval()
    x = frame[FEATS].to_numpy(np.float32)[-WINDOW:]
    with torch.no_grad():
        out = net(torch.tensor((x - ck["mu"]) / ck["sd"], dtype=torch.float32)[None])[0].numpy()
    return {10 * h: float(np.clip(v, 0, 1)) for h, v in zip(HORIZONS, out)}


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "train":
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
        import app as parking
        conn = sqlite3.connect(parking.DB_PATH)
        for (fid,) in conn.execute("SELECT id FROM facility").fetchall():
            print(train(parking.DB_PATH, fid))
    else:
        print(__doc__)
