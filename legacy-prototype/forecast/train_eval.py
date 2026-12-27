"""Compare forecasting models at 10, 20 and 30 minutes ahead (MAE and RMSE, in occupancy-rate points x100).

  python forecast/train_eval.py --synthetic            # pipeline test on SYNTHETIC data
  python forecast/train_eval.py --csv lot.csv          # your real single-lot CSV
"""
import argparse
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import data as D  # noqa: E402

WINDOW = 12            # 12 steps x 10 min = 2 hours of history
HORIZONS = [1, 2, 3]   # 10, 20, 30 minutes


def windows(frame, feats):
    X = frame[feats].to_numpy(dtype=np.float32)
    y = frame["rate"].to_numpy(dtype=np.float32)
    xs, ys, idx = [], [], []
    for t in range(WINDOW, len(frame) - max(HORIZONS)):
        xs.append(X[t - WINDOW:t])
        ys.append([y[t - 1 + h] for h in HORIZONS])
        idx.append(t - 1)
    return np.array(xs), np.array(ys), np.array(idx)


def metrics(y, p):
    e = (y - p) * 100
    return np.mean(np.abs(e, dtype=np.float64), axis=0), np.sqrt(np.mean(e.astype(np.float64) ** 2, axis=0))


def run_lstm(Xtr, ytr, Xva, yva, Xte, epochs=40, seed=0):
    import torch
    from torch import nn
    torch.manual_seed(seed)
    mu, sd = Xtr.reshape(-1, Xtr.shape[2]).mean(0), Xtr.reshape(-1, Xtr.shape[2]).std(0) + 1e-6
    f = lambda a: torch.tensor((a - mu) / sd, dtype=torch.float32)

    class Net(nn.Module):
        def __init__(s, n):
            super().__init__()
            s.l = nn.LSTM(n, 48, batch_first=True)
            s.o = nn.Linear(48, len(HORIZONS))

        def forward(s, x):
            return s.o(s.l(x)[0][:, -1])

    net, opt = Net(Xtr.shape[2]), None
    opt = torch.optim.Adam(net.parameters(), 2e-3)
    xt, yt, xv, yv = f(Xtr), torch.tensor(ytr), f(Xva), torch.tensor(yva)
    best, state = 1e9, None
    for _ in range(epochs):
        net.train()
        perm = torch.randperm(len(xt))
        for i in range(0, len(xt), 128):
            b = perm[i:i + 128]
            opt.zero_grad()
            loss = nn.functional.mse_loss(net(xt[b]), yt[b])
            loss.backward()
            opt.step()
        net.eval()
        with torch.no_grad():
            v = nn.functional.mse_loss(net(xv), yv).item()
        if v < best:
            best, state = v, {k: x.clone() for k, x in net.state_dict().items()}
    net.load_state_dict(state)
    net.eval()
    with torch.no_grad():
        return np.clip(net(f(Xte)).numpy(), 0, 1)


def run_gru(Xtr, ytr, Xva, yva, Xte, epochs=40, seed=0):
    """GRU counterpart using the same time-ordered split and training recipe."""
    import torch
    from torch import nn
    torch.manual_seed(seed)
    mu, sd = Xtr.reshape(-1, Xtr.shape[2]).mean(0), Xtr.reshape(-1, Xtr.shape[2]).std(0) + 1e-6
    f = lambda a: torch.tensor((a - mu) / sd, dtype=torch.float32)
    class Net(nn.Module):
        def __init__(self, n):
            super().__init__(); self.r = nn.GRU(n, 48, batch_first=True); self.o = nn.Linear(48, len(HORIZONS))
        def forward(self, x): return self.o(self.r(x)[0][:, -1])
    net = Net(Xtr.shape[2]); opt = torch.optim.Adam(net.parameters(), 2e-3)
    xt, yt, xv, yv = f(Xtr), torch.tensor(ytr), f(Xva), torch.tensor(yva)
    best, state = 1e9, None
    for _ in range(epochs):
        net.train()
        for i in range(0, len(xt), 128):
            opt.zero_grad(); nn.functional.mse_loss(net(xt[i:i+128]), yt[i:i+128]).backward(); opt.step()
        net.eval()
        with torch.no_grad():
            val = nn.functional.mse_loss(net(xv), yv).item()
        if val < best: best, state = val, {k: v.clone() for k, v in net.state_dict().items()}
    net.load_state_dict(state); net.eval()
    with torch.no_grad(): return np.clip(net(f(Xte)).numpy(), 0, 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv")
    ap.add_argument("--floor", help="select one floor when the CSV contains multiple floors")
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--no-lstm", action="store_true")
    ap.add_argument("--max-train", type=int, help="cap model fit rows while preserving the latest time-ordered training segment")
    ap.add_argument("--epochs", type=int, default=40, help="epochs for recurrent models (when enabled)")
    ap.add_argument("--out", default="forecast_results.csv")
    a = ap.parse_args()
    if a.csv:
        raw = D.load_csv(a.csv, floor=a.floor)
    elif a.synthetic:
        raw = D.make_synthetic()
        print("NOTE: SYNTHETIC data. These numbers only show the pipeline works.\n")
    else:
        ap.error("give --csv FILE or --synthetic")
    frame, weather = D.prepare(raw)
    base = ["rate", "tod_sin", "tod_cos", "dow_sin", "dow_cos"]
    X0, y, idx = windows(frame, base)
    Xw, _, _ = windows(frame, base + weather) if weather else (None, None, None)
    n = len(y)
    a1, a2 = int(n * 0.7), int(n * 0.85)           # time-ordered split, no shuffling
    if a.max_train is not None and a.max_train < 100:
        ap.error("--max-train must be at least 100")
    if a.epochs < 1: ap.error("--epochs must be positive")
    tr_start = max(0, a1 - a.max_train) if a.max_train else 0
    sl = {"tr": slice(tr_start, a1), "va": slice(a1, a2), "te": slice(a2, n)}
    yte = y[sl["te"]]
    res = {}

    # baseline 1: persistence (same as now)
    res["Persistence"] = np.repeat(X0[sl["te"]][:, -1, :1], len(HORIZONS), axis=1)
    # baseline 2: average rate at the same time of day in training data
    tod = (frame.index.hour * 6 + frame.index.minute // 10).to_numpy()
    tr_rows = idx[sl["tr"]]
    avg = pd.Series(frame["rate"].to_numpy()[tr_rows]).groupby(tod[tr_rows]).mean()
    pt = np.array([[avg.get(tod[i + h], frame["rate"].mean()) for h in HORIZONS] for i in idx[sl["te"]]])
    res["Time-of-day average"] = pt
    # SVR (flattened window)
    from sklearn.multioutput import MultiOutputRegressor
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.svm import SVR
    flat = lambda X: X.reshape(len(X), -1)
    print(f"temporal split: train rows {sl['tr'].stop-sl['tr'].start}, validation rows {a2-a1}, test rows {n-a2}", flush=True)
    print("fitting SVR", flush=True)
    svr = make_pipeline(StandardScaler(), MultiOutputRegressor(SVR(C=1.0, epsilon=0.02)))
    svr.fit(flat(X0[sl["tr"]]), y[sl["tr"]])
    res["SVR"] = np.clip(svr.predict(flat(X0[sl["te"]])), 0, 1)
    if weather:
        print("fitting weather SVR", flush=True)
        svr_weather = make_pipeline(StandardScaler(), MultiOutputRegressor(SVR(C=1.0, epsilon=0.02)))
        svr_weather.fit(flat(Xw[sl["tr"]]), y[sl["tr"]])
        res["SVR + weather"] = np.clip(svr_weather.predict(flat(Xw[sl["te"]])), 0, 1)
    from sklearn.ensemble import GradientBoostingRegressor
    print("fitting gradient boosting", flush=True)
    gb = MultiOutputRegressor(GradientBoostingRegressor(
        n_estimators=100, max_depth=2, learning_rate=.04, loss="huber", random_state=0))
    gb.fit(flat(X0[sl["tr"]]), y[sl["tr"]])
    res["Gradient boosting"] = np.clip(gb.predict(flat(X0[sl["te"]])), 0, 1)
    if weather:
        print("fitting weather gradient boosting", flush=True)
        gb_weather = MultiOutputRegressor(GradientBoostingRegressor(n_estimators=100, max_depth=2,
            learning_rate=.04, loss="huber", random_state=0))
        gb_weather.fit(flat(Xw[sl["tr"]]), y[sl["tr"]])
        res["Gradient boosting + weather"] = np.clip(gb_weather.predict(flat(Xw[sl["te"]])), 0, 1)
    # Calibrated 10th/90th conditional quantiles expose an empirical forecast range.
    quantiles = {}
    interval_calibration = {}
    print("fitting 80% forecast ranges", flush=True)
    for q in (.1, .9):
        models = []
        for h in range(len(HORIZONS)):
            model = GradientBoostingRegressor(loss="quantile", alpha=q, n_estimators=100,
                max_depth=2, learning_rate=.04, random_state=0)
            model.fit(flat(X0[sl["tr"]]), y[sl["tr"], h]); models.append(model)
        quantiles[q] = np.column_stack([m.predict(flat(X0[sl["te"]])) for m in models])
        if q == .1:
            quantiles["validation_low"] = np.column_stack([m.predict(flat(X0[sl["va"]])) for m in models])
        else:
            quantiles["validation_high"] = np.column_stack([m.predict(flat(X0[sl["va"]])) for m in models])
    for h in range(len(HORIZONS)):
        scores = np.maximum.reduce((quantiles["validation_low"][:, h] - y[sl["va"], h],
                                    y[sl["va"], h] - quantiles["validation_high"][:, h],
                                    np.zeros(len(y[sl["va"]]))))
        interval_calibration[h] = float(np.quantile(scores, .8, method="higher"))
    if not a.no_lstm:
        print(f"fitting LSTM ({a.epochs} epochs)", flush=True)
        res["LSTM (no weather)"] = run_lstm(X0[sl["tr"]], y[sl["tr"]], X0[sl["va"]], y[sl["va"]], X0[sl["te"]], epochs=a.epochs)
        print(f"fitting GRU ({a.epochs} epochs)", flush=True)
        res["GRU (no weather)"] = run_gru(X0[sl["tr"]], y[sl["tr"]], X0[sl["va"]], y[sl["va"]], X0[sl["te"]], epochs=a.epochs)
        if weather:
            print(f"fitting weather LSTM ({a.epochs} epochs)", flush=True)
            res["LSTM + weather"] = run_lstm(Xw[sl["tr"]], y[sl["tr"]], Xw[sl["va"]], y[sl["va"]], Xw[sl["te"]], epochs=a.epochs)
            print(f"fitting weather GRU ({a.epochs} epochs)", flush=True)
            res["GRU + weather"] = run_gru(Xw[sl["tr"]], y[sl["tr"]], Xw[sl["va"]], y[sl["va"]], Xw[sl["te"]], epochs=a.epochs)

    rows = []
    for name, p in res.items():
        mae, rmse = metrics(yte, p)
        rows.append([name] + [round(v, 2) for v in list(mae) + list(rmse)])
    cols = ["Model", "MAE 10m", "MAE 20m", "MAE 30m", "RMSE 10m", "RMSE 20m", "RMSE 30m"]
    out = pd.DataFrame(rows, columns=cols)
    out.to_csv(a.out, index=False)
    intervals = pd.DataFrame({"test_timestamp": frame.index[idx[sl["te"]]].astype(str)})
    capacity = int(round(float(raw["total"].median()))) if "total" in raw else 100
    for j, horizon in enumerate(HORIZONS):
        calibration = interval_calibration[j]
        low_occupancy = np.clip(quantiles[.1][:, j] - calibration, 0, 1)
        high_occupancy = np.clip(quantiles[.9][:, j] + calibration, 0, 1)
        intervals[f"forecast_low_80_{horizon*10}m_available_bays"] = np.round((1-high_occupancy)*capacity)
        intervals[f"forecast_high_80_{horizon*10}m_available_bays"] = np.round((1-low_occupancy)*capacity)
        intervals[f"validation_calibration_error_{horizon*10}m_occupancy_rate"] = calibration
    intervals.to_csv(os.path.splitext(a.out)[0] + "_intervals.csv", index=False)
    print(f"train samples: {sl['tr'].stop - sl['tr'].start}; test samples: {len(yte)}  (units: occupancy percentage points)\n")
    print(out.to_string(index=False))


if __name__ == "__main__":
    main()
