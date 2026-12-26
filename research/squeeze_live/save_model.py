"""`save_model.py DIR`: the frozen scikit-learn model of research/squeeze_stars/score.py as plain arrays, checked on every 2023-24 scored minute."""
import sys, os, json, pickle; sys.path.insert(0, os.getcwd())
import numpy as np, pandas as pd
from Terminal.replay_terminal.live import squeeze_score as Q
D = sys.argv[1]; m = pickle.load(open(D + "/model.pkl", "rb")); z = json.load(open("results/squeeze_stars/frozen_watchlist.json")); cols = {k: [] for k in ("feat", "thr", "left", "right", "miss", "leaf", "val")}; root, off = [], 0
for (p,) in m._predictors:
    n = p.nodes; assert not n["is_categorical"].any(); root.append(off)
    for k, v in dict(feat=n["feature_idx"], thr=n["num_threshold"], left=n["left"].astype(int) + off, right=n["right"].astype(int) + off, miss=n["missing_go_to_left"].astype(bool), leaf=n["is_leaf"].astype(bool), val=n["value"]).items(): cols[k].append(v)
    off += len(n)
np.savez_compressed(Q.MODEL_FILE, root=np.array(root), base=float(m._baseline_prediction.ravel()[0]), cut=z["cuts"][str(z["top"])], features=np.array(Q.FEATURES), **{k: np.concatenate(v) for k, v in cols.items()})
X = pd.read_parquet(D + "/stars.parquet"); assert tuple(list(X.columns[2:]) + ["m"]) == Q.FEATURES; y = pd.read_parquet(D + "/ev2.parquet", columns=["d"]).d.dt.year.values; X = X[y[X.i.values] >= 2023][list(Q.FEATURES)].values.astype(np.float32)
a = m.predict_proba(X)[:, 1]; b = np.concatenate([Q.Model().score(X[k:k + 50000]) for k in range(0, len(X), 50000)]); print("minutes", len(X), "largest difference", np.abs(a - b).max(), "| size", os.path.getsize(Q.MODEL_FILE))
r = np.random.default_rng(0).choice(len(X), 300, replace=False); np.savez_compressed("Terminal/replay_terminal/tests/data_squeeze_score.npz", X=X[r], p=a[r])
