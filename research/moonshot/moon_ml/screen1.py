"""moon_ml screen 1: univariate signed-flow features vs long and short round-trip labels (net of retail fees; short also minus a 2c locate), 2020-22 sample.
Quintiles per feature; mean net bp per quintile with a ticker-clustered bootstrap CI on the top and bottom quintile. Hypotheses only."""
import json, sys
import numpy as np, pandas as pd
ds = sys.argv[1] if len(sys.argv) > 1 else "moon_ml_flow_2022"
base = f"Terminal/replay_terminal/user/datasets/{ds}"
meta = json.load(open(f"{base}/meta.json", encoding="utf-8"))
df = pd.read_parquet(f"{base}/data.parquet")
fx = {f["col"]: f["expr"] for f in meta["features"]}
print(df.shape, df.ticker.nunique(), df.date.nunique())
px = df[[c for c, e in fx.items() if e == "price"][0]]
loc_bp = 2.0 / px.clip(lower=0.01) * 100   # 2 cents per share in bp of price
labs = {}
for h in (60, 300, 900):
    labs[f"L{h}"] = df[f"fwd_take_bp_{h}_t10000_retail"]
    labs[f"S{h}"] = df[f"fwd_short_cross_bp_{h}_retail"] - loc_bp
rng = np.random.default_rng(0)
def ci(v, tk, reps=300):
    g = pd.DataFrame({"v": v, "t": tk}).dropna().groupby("t")["v"].agg(["sum", "count"])
    s, c = g["sum"].values, g["count"].values
    if len(s) < 5: return (np.nan, np.nan)
    idx = rng.integers(0, len(s), (reps, len(s)))
    m = s[idx].sum(1) / c[idx].sum(1)
    return tuple(np.percentile(m, [2.5, 97.5]).round(1))
# unconditional
print("unconditional mean net bp:", {k: round(v.mean(), 1) for k, v in labs.items()})
rows = []
for c, e in fx.items():
    x = df[c]
    if x.notna().mean() < 0.5: continue
    try:
        q = pd.qcut(x.rank(method="first"), 5, labels=False)
    except Exception:
        continue
    for k, y in labs.items():
        m = y.groupby(q).mean()
        rows.append({"feat": e, "lab": k, **{f"q{i}": round(m.get(i, np.nan), 1) for i in range(5)}, "spread": m.get(4, np.nan) - m.get(0, np.nan)})
R = pd.DataFrame(rows)
R["best"] = R[["q0", "q4"]].max(axis=1)
pd.set_option("display.width", 250); pd.set_option("display.max_rows", 400)
print(R.sort_values("best", ascending=False).head(40).to_string())
R.to_csv(f"research/moonshot/moon_ml/screen1_{ds}.csv", index=False)
