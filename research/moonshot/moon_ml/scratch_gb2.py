"""moon_ml scratch 2: mid models at 300 and 900 s (train 2023-H1, ticker-blocked test 2023-H2); trade only where the predicted mid move clears the round-trip cost
estimate (spread + fees ~ 2c/price... + locate for shorts) by a factor k. Net L/S labels at those rows, ticker-clustered CI."""
import json
import numpy as np, pandas as pd
from scipy.stats import spearmanr
from sklearn.ensemble import HistGradientBoostingRegressor
base = "Terminal/replay_terminal/user/datasets/moon_ml_flow_2023"
meta = json.load(open(f"{base}/meta.json", encoding="utf-8"))
df = pd.read_parquet(f"{base}/data.parquet")
fx = {f["col"]: f["expr"] for f in meta["features"]}
inv = {e: c for c, e in fx.items()}
X = list(fx)
df = df[(df[inv["price"]] >= 1) & (df[inv["agent_rth_state.rth_gap"]] >= 30)].copy()
pxx = df[inv["price"]]
df["fee_bp"] = (0.007 + 0.006 + 0.0002) / pxx * 1e4
df["loc"] = 2.0 / pxx * 100
rng = np.random.default_rng(1)
def ci(v, tk, reps=500):
    g = pd.DataFrame({"v": v.values, "t": tk.values}).dropna().groupby("t")["v"].agg(["sum", "count"])
    s, c = g["sum"].values, g["count"].values
    if len(s) < 3: return None
    idx = rng.integers(0, len(s), (reps, len(s)))
    return np.percentile(s[idx].sum(1) / c[idx].sum(1), [2.5, 97.5]).round(1).tolist()
h1 = df.date < "2023-07-01"
tk_test = set(df.loc[~h1, "ticker"])
for H in (300, 900):
    lab = f"fwd_mid_bp_{H}" if f"fwd_mid_bp_{H}" in df else None
    d = df.copy()
    # gross mid at H: only fwd_mid_bp_300 exists; for 900 reconstruct from long label: L = mid_move - cost... use long label + spread as proxy
    if lab is None:
        d["y"] = d[f"fwd_take_bp_{H}_t10000_retail"] + d[inv["spread_bps"]] + d.fee_bp
    else:
        d["y"] = d[lab]
    d = d[d.y.notna()]
    tr = d[(d.date < "2023-07-01") & ~d.ticker.isin(tk_test)]; te = d[d.date >= "2023-07-01"]
    yt = tr.y.clip(*tr.y.quantile([.01, .99]))
    m = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=500, l2_regularization=1.0, random_state=0).fit(tr[X], yt)
    p = pd.Series(m.predict(te[X]), index=te.index)
    print(f"H={H} OOS spearman", round(spearmanr(p, te.y).correlation, 4), "test rows", len(te))
    L = te[f"fwd_take_bp_{H}_t10000_retail"]; S = te[f"fwd_short_cross_bp_{H}_retail"] - te["loc"]
    cost = te[inv["spread_bps"]] + te.fee_bp
    for k in (0.5, 1.0, 1.5, 2.0, 3.0):
        lo = p > k * cost; so = p < -k * (cost + te["loc"])
        print(f"  k={k}: LONG n={lo.sum()} ev={te[lo].groupby(['ticker','date']).ngroups} tk={te[lo].ticker.nunique()} mean={L[lo].mean():.1f} ci={ci(L[lo], te.ticker[lo])} | "
              f"SHORT n={so.sum()} ev={te[so].groupby(['ticker','date']).ngroups} tk={te[so].ticker.nunique()} mean={S[so].mean():.1f} ci={ci(S[so], te.ticker[so])}")
