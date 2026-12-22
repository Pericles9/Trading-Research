"""moon_ml scratch: can signed flow predict the MID (gross) at 300 s? Spearman per feature; then a quick GBM, train 2023-H1 tickers, test 2023-H2 rows of
tickers NOT in training (ticker-blocked), long and short net labels by predicted decile. Hypothesis screen only."""
import json
import numpy as np, pandas as pd
from scipy.stats import spearmanr
from sklearn.ensemble import HistGradientBoostingRegressor
ds = "moon_ml_flow_2023"
base = f"Terminal/replay_terminal/user/datasets/{ds}"
meta = json.load(open(f"{base}/meta.json", encoding="utf-8"))
df = pd.read_parquet(f"{base}/data.parquet")
fx = {f["col"]: f["expr"] for f in meta["features"]}
inv = {e: c for c, e in fx.items()}
X = [c for c in fx]
df = df[(df[inv["price"]] >= 1) & (df[inv["agent_rth_state.rth_gap"]] >= 30) & df.fwd_mid_bp_300.notna()].copy()
df["loc"] = 2.0 / df[inv["price"]] * 100
df["L"] = df.fwd_take_bp_300_t10000_retail; df["S"] = df.fwd_short_cross_bp_300_retail - df["loc"]
y = df.fwd_mid_bp_300.clip(*df.fwd_mid_bp_300.quantile([.01, .99]))
print("rows", len(df))
res = []
for c in X:
    ok = df[c].notna()
    if ok.mean() < .5: continue
    r = spearmanr(df.loc[ok, c], y[ok]).correlation
    res.append((fx[c], round(r, 4)))
print(sorted(res, key=lambda t: -abs(t[1]))[:15])
h1 = df.date < "2023-07-01"
tk_test = set(df.loc[~h1, "ticker"])
tr = df[h1 & ~df.ticker.isin(tk_test)]
te = df[~h1]
print("train", len(tr), tr.ticker.nunique(), "test", len(te), te.ticker.nunique())
for tgt in ("mid", "L", "S"):
    yt = (tr.fwd_mid_bp_300 if tgt == "mid" else tr[tgt]).clip(*((tr.fwd_mid_bp_300 if tgt == "mid" else tr[tgt]).quantile([.01, .99])))
    m = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=500, l2_regularization=1.0, random_state=0).fit(tr[X], yt)
    p = m.predict(te[X])
    yy = te.fwd_mid_bp_300 if tgt == "mid" else te[tgt]
    print(tgt, "OOS spearman", round(spearmanr(p, yy, nan_policy="omit").correlation, 4))
    d = pd.qcut(pd.Series(p, index=te.index).rank(method="first"), 10, labels=False)
    print(pd.DataFrame({"pred": pd.Series(p, index=te.index).groupby(d).mean(), "mid": te.fwd_mid_bp_300.groupby(d).mean(), "L": te.L.groupby(d).mean(), "S": te.S.groupby(d).mean(),
                        "spr": te[inv["spread_bps"]].groupby(d).median(), "n": d.value_counts().sort_index()}).round(1).T.to_string())
