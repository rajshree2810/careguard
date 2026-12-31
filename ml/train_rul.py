"""Train RUL models on NASA C-MAPSS (FD001-FD004) and export results for the CareGuard demo.

Models: Ridge, XGBoost (flattened last-window features), 1D-CNN, LSTM (PyTorch).
Metrics on the official test set (last window per engine): RMSE and the NASA asymmetric score.
"""
import json, sys, time
from pathlib import Path
import numpy as np, pandas as pd, torch, torch.nn as nn
from sklearn.cluster import KMeans
from sklearn.linear_model import Ridge
from xgboost import XGBRegressor

torch.set_num_threads(2)
ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "results"
OUT.mkdir(parents=True, exist_ok=True)
COLS = ["unit", "cycle", "op1", "op2", "op3"] + [f"s{i}" for i in range(1, 22)]
RUL_CAP, WIN = 125, 30
EPOCHS = int(sys.argv[1]) if len(sys.argv) > 1 else 12


def load(fd):
    tr = pd.read_csv(RAW / f"train_{fd}.txt", sep=r"\s+", header=None, names=COLS)
    te = pd.read_csv(RAW / f"test_{fd}.txt", sep=r"\s+", header=None, names=COLS)
    rul = pd.read_csv(RAW / f"RUL_{fd}.txt", header=None)[0].values
    return tr, te, rul


def preprocess(tr, te, multi_cond):
    sensors = [c for c in COLS[5:] if tr[c].std() > 1e-6]
    if multi_cond:  # normalise each sensor inside its operating condition
        km = KMeans(6, n_init=5, random_state=0).fit(tr[["op1", "op2", "op3"]])
        tr["cond"] = km.labels_
        te["cond"] = km.predict(te[["op1", "op2", "op3"]])
        stats = tr.groupby("cond")[sensors].agg(["mean", "std"])
        for d in (tr, te):
            for s in sensors:
                m = d["cond"].map(stats[(s, "mean")])
                sd = d["cond"].map(stats[(s, "std")]).replace(0, 1)
                d[s] = (d[s] - m) / (sd + 1e-8)
    else:
        mu, sd = tr[sensors].mean(), tr[sensors].std().replace(0, 1)
        tr[sensors] = (tr[sensors] - mu) / sd
        te[sensors] = (te[sensors] - mu) / sd
    return tr, te, sensors


def windows(df, sensors, with_label):
    X, y, u = [], [], []
    for unit, g in df.groupby("unit"):
        a = g[sensors].values.astype(np.float32)
        n = len(a)
        if with_label:
            rul = np.minimum(n - g["cycle"].values, RUL_CAP)
        pad = np.vstack([np.repeat(a[:1], WIN - 1, 0), a])
        for t in range(n):
            X.append(pad[t:t + WIN])
            if with_label:
                y.append(rul[t])
            u.append(unit)
    return np.array(X), (np.array(y, dtype=np.float32) if with_label else None), np.array(u)


def last_windows(df, sensors):
    X, u = [], []
    for unit, g in df.groupby("unit"):
        a = g[sensors].values.astype(np.float32)
        if len(a) < WIN:
            a = np.vstack([np.repeat(a[:1], WIN - len(a), 0), a])
        X.append(a[-WIN:]); u.append(unit)
    return np.array(X), np.array(u)


def nasa_score(err):  # err = pred - true
    return float(np.sum(np.where(err < 0, np.exp(-err / 13) - 1, np.exp(err / 10) - 1)))


class CNN(nn.Module):
    def __init__(self, f):
        super().__init__()
        self.net = nn.Sequential(
            nn.Conv1d(f, 48, 5, padding=2), nn.ReLU(), nn.Conv1d(48, 48, 5, padding=2), nn.ReLU(),
            nn.Conv1d(48, 32, 3, padding=1), nn.ReLU(), nn.AdaptiveAvgPool1d(1), nn.Flatten(),
            nn.Dropout(0.2), nn.Linear(32, 1))
    def forward(self, x):
        return self.net(x.transpose(1, 2)).squeeze(-1)


class LSTM(nn.Module):
    def __init__(self, f):
        super().__init__()
        self.rnn = nn.LSTM(f, 64, num_layers=2, batch_first=True, dropout=0.1)
        self.head = nn.Sequential(nn.Dropout(0.2), nn.Linear(64, 1))
    def forward(self, x):
        o, _ = self.rnn(x)
        return self.head(o[:, -1]).squeeze(-1)


def fit_torch(model, X, y, seed, epochs=EPOCHS):
    torch.manual_seed(seed); np.random.seed(seed)
    opt = torch.optim.Adam(model.parameters(), 2e-3, weight_decay=1e-5)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, epochs)
    Xt, yt = torch.tensor(X), torch.tensor(y)
    n = len(Xt)
    for ep in range(epochs):
        model.train(); perm = torch.randperm(n)
        for i in range(0, n, 256):
            b = perm[i:i + 256]
            opt.zero_grad()
            loss = nn.functional.mse_loss(model(Xt[b]), yt[b])
            loss.backward(); opt.step()
        sched.step()
    return model


def predict_torch(model, X):
    model.eval()
    with torch.no_grad():
        return model(torch.tensor(X)).numpy()


def flat_feats(X):  # last cycle, window mean, window slope
    last, mean = X[:, -1], X.mean(1)
    slope = X[:, -1] - X[:, 0]
    return np.hstack([last, mean, slope])


def main():
    results, t0 = {}, time.time()
    for fd in ["FD001", "FD002", "FD003", "FD004"]:
        multi = fd in ("FD002", "FD004")
        tr, te, rul_true = load(fd)
        tr, te, sensors = preprocess(tr, te, multi)
        Xtr, ytr, _ = windows(tr, sensors, True)
        Xte, ute = last_windows(te, sensors)
        yte = np.minimum(rul_true, RUL_CAP).astype(np.float32)
        res = {}

        def score(name, pred):
            err = pred - yte
            res[name] = {"rmse": float(np.sqrt(np.mean(err ** 2))), "score": nasa_score(err)}
            print(fd, name, res[name], f"{time.time()-t0:.0f}s", flush=True)

        r = Ridge(alpha=10).fit(flat_feats(Xtr), ytr); score("Ridge", r.predict(flat_feats(Xte)))
        xg = XGBRegressor(n_estimators=300, max_depth=5, learning_rate=0.05, subsample=0.8,
                          n_jobs=2, random_state=0).fit(flat_feats(Xtr), ytr)
        score("XGBoost", xg.predict(flat_feats(Xte)))
        cnn = fit_torch(CNN(len(sensors)), Xtr, ytr, 0); score("1D-CNN", predict_torch(cnn, Xte))
        lstm = fit_torch(LSTM(len(sensors)), Xtr, ytr, 0); score("LSTM", predict_torch(lstm, Xte))
        results[fd] = res
        (OUT / "metrics.json").write_text(json.dumps(results, indent=2))

        if fd == "FD001":  # keep models and a 3-seed LSTM ensemble for the demo
            ens = [lstm] + [fit_torch(LSTM(len(sensors)), Xtr, ytr, s) for s in (1, 2)]
            pe = np.stack([predict_torch(m, Xte) for m in ens])
            score("LSTM-ensemble(3)", pe.mean(0))
            results[fd] = res
            export_fleet(te, sensors, ens, yte, ute, pe)
            (OUT / "metrics.json").write_text(json.dumps(results, indent=2))
    print("done", time.time() - t0)


def export_fleet(te, sensors, ens, yte, ute, pe):
    """Per-engine RUL curves over time + ensemble spread, for the demo fleet."""
    fleet = []
    Xall, _, uall = windows(te, sensors, False)
    for k, unit in enumerate(ute):
        m = uall == unit
        preds = np.stack([predict_torch(mm, Xall[m]) for mm in ens])  # (3, T)
        mean, sd = preds.mean(0), preds.std(0)
        g = te[te["unit"] == unit]
        cyc = g["cycle"].values
        keep = ["s2", "s4", "s7", "s11", "s12", "s15"]
        fleet.append({
            "unit": int(unit), "cycles": int(len(cyc)), "true_rul": float(yte[k]),
            "pred_rul": float(mean[-1]), "sd": float(sd[-1]),
            "curve": [round(float(v), 1) for v in mean[::2]],
            "curve_sd": [round(float(v), 1) for v in sd[::2]],
            "sensors": {s: [round(float(v), 2) for v in g[s].values[::2]] for s in keep if s in g},
        })
    (OUT / "fleet_fd001.json").write_text(json.dumps(fleet))


if __name__ == "__main__":
    main()
