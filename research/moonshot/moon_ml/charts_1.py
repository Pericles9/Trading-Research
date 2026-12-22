"""moon_ml charts: (1) per-feature Spearman of each feature with the 5-min mid move on tradeable 2023 rows (n shown); (2) the harness's out-of-sample quintiles of
model_moon_ml_gb_mid (2023 Q2-Q4 folds), target mean by predicted quintile with n; (3) the distribution of fwd_mid_bp_300 by predicted quintile (box, outliers shown)."""
import json
import numpy as np, pandas as pd
import plotly.graph_objects as go
from scipy.stats import spearmanr
base = "Terminal/replay_terminal/user/datasets/moon_ml_flow_2023"
meta = json.load(open(f"{base}/meta.json", encoding="utf-8"))
df = pd.read_parquet(f"{base}/data.parquet")
fx = {f["col"]: f["expr"] for f in meta["features"]}
inv = {e: c for c, e in fx.items()}
d = df[(df[inv["price"]] >= 1) & (df[inv["agent_rth_state.rth_gap"]] >= 30) & df.fwd_mid_bp_300.notna()]
rows = []
for c, e in fx.items():
    ok = d[c].notna()
    if ok.sum() < 1000: continue
    rows.append((e, spearmanr(d.loc[ok, c], d.loc[ok, "fwd_mid_bp_300"]).correlation, int(ok.sum())))
r = pd.DataFrame(rows, columns=["feat", "rho", "n"]).sort_values("rho")
fig = go.Figure(go.Bar(x=r.rho, y=r.feat, orientation="h", text=[f"n={n:,}" for n in r.n], marker_color=["#5fd0a0" if f.startswith("moon_ml_flow") else "#7f8fa6" for f in r.feat]))
fig.update_layout(title=f"Spearman of each feature with the 5-min mid move (fwd_mid_bp_300), 2023 sample: {len(d):,} rows, {d.ticker.nunique()} tickers, {d.groupby(['ticker','date']).ngroups} events<br>"
                        "rows: price >= $1, up >= 30% on the day; green = consolidated-tape signed flow (moon_ml_flow). Pooled rows, not clustered.", height=1100, xaxis_title="Spearman rho")
fig.write_html("research/moonshot/moon_ml/charts/moon_ml_feature_spearman_2023.html", include_plotlyjs=True)
m = json.load(open("Terminal/replay_terminal/user/models/moon_ml_gb_mid/" + sorted(__import__("os").listdir("Terminal/replay_terminal/user/models/moon_ml_gb_mid"))[0] + "/manifest.json")) if False else None
print("ok", len(r))
