"""moon_ml screen 2 (2023 discovery dataset): univariate features vs long / short round-trip labels net of retail fees (short also minus a 2c locate),
on tradeable rows (price >= $1, spread <= max_spread bp, after the +30% crossing proxy rth_gap >= 30%). Quintiles within those rows, ticker-clustered CI on the
extreme quintiles. Hypotheses only."""
import json, sys
import numpy as np, pandas as pd
ds = sys.argv[1]; max_spread = float(sys.argv[2]) if len(sys.argv) > 2 else 150
base = f"Terminal/replay_terminal/user/datasets/{ds}"
meta = json.load(open(f"{base}/meta.json", encoding="utf-8"))
df = pd.read_parquet(f"{base}/data.parquet")
fx = {f["col"]: f["expr"] for f in meta["features"]}
inv = {e: c for c, e in fx.items()}
px, spr, gap = df[inv["price"]], df[inv["spread_bps"]], df[inv["agent_rth_state.rth_gap"]]
keep = (px >= 1) & (spr <= max_spread) & (gap >= 30)
print("rows", len(df), "with data", df[inv["price"]].notna().sum(), "tradeable", keep.sum(), "events", df[keep].groupby(["ticker","date"]).ngroups, "tickers", df[keep].ticker.nunique())
df = df[keep].copy()
loc_bp = 2.0 / df[inv["price"]] * 100
labs = {}
for h in (60, 300, 900):
    labs[f"L{h}"] = df[f"fwd_take_bp_{h}_t10000_retail"]
    labs[f"S{h}"] = df[f"fwd_short_cross_bp_{h}_retail"] - loc_bp
print("unconditional mean / median:", {k: (round(v.mean(), 1), round(v.median(), 1)) for k, v in labs.items()})
rng = np.random.default_rng(0)
def ci(v, tk, reps=400):
    g = pd.DataFrame({"v": v.values, "t": tk.values}).dropna().groupby("t")["v"].agg(["sum", "count"])
    s, c = g["sum"].values, g["count"].values
    idx = rng.integers(0, len(s), (reps, len(s)))
    m = s[idx].sum(1) / c[idx].sum(1)
    return np.percentile(m, [2.5, 97.5]).round(1).tolist(), len(s)
rows = []
for c, e in fx.items():
    x = df[c]
    if x.notna().mean() < 0.5 or x.nunique() < 10: continue
    q = pd.qcut(x.rank(method="first"), 5, labels=False)
    for k, y in labs.items():
        m = y.groupby(q).mean()
        rows.append({"feat": e, "lab": k, **{f"q{i}": round(m.get(i, np.nan), 1) for i in range(5)}})
R = pd.DataFrame(rows)
R["best"] = R[["q0", "q4"]].max(axis=1)
pd.set_option("display.width", 250); pd.set_option("display.max_rows", 400)
for k in labs:
    print("==", k); print(R[R.lab == k].sort_values("best", ascending=False).head(8).to_string(index=False))
R.to_csv(f"research/moonshot/moon_ml/screen2_{ds}_{int(max_spread)}.csv", index=False)
