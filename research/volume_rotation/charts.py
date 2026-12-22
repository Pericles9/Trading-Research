"""Charts from the amendment 1 artifacts. Plotly, standalone HTML, one chart per file."""
import json, numpy as np, pandas as pd, plotly.graph_objects as go
import run as R
O = R.ROOT / "results/volume_rotation/charts"; S = {k: json.load(open(R.ART / f"a1_summary_{k}.json")) for k in "AB"}; N = {"A": "2020-22", "B": "2023-24"}; col = {"A": "#4C78A8", "B": "#E45756"}
def save(f, name, title, x, y): f.update_layout(title=title, xaxis_title=x, yaxis_title=y, template="plotly_white"); f.write_html(O / name, include_plotlyjs=True)
f = go.Figure()
for k in "AB":
    d = pd.read_parquet(R.ART / f"a1_excess_{k}.parquet").dropna()
    for c in R.C["regimes"]["clock_bins_minute_index"]:
        v = d.excess[d.clock == c]; f.add_trace(go.Box(y=v, x=[f"{c}<br>{N[k]}<br>n={len(v)}"] * len(v), marker_color=col[k], boxpoints="outliers", showlegend=False))
f.add_hline(y=0, line_dash="dash"); save(f, "excess_by_clock.html", "Other live names' volume when the leader goes quiet, against matched moments (every moment shown)", "clock (ET) and period", "log ratio, 0 = no different from normal")
f = go.Figure(); names = [n for n, v in S["A"].items() if isinstance(v, dict) and "mean" in v and "wake" not in n and not n.startswith(("year", "halt"))]
for k in "AB":
    v = [S[k][n] for n in names]; f.add_trace(go.Scatter(x=[a["mean"] for a in v], y=names, mode="markers", name=N[k], marker_color=col[k], text=[f"n={a['n']}" for a in v], error_x=dict(array=[a["hi"] - a["mean"] for a in v], arrayminus=[a["mean"] - a["lo"] for a in v])))
f.add_vline(x=0, line_dash="dash"); save(f, "effects_and_controls.html", f"Effect by regime, with null draws and injected rotation (all: n={S['A']['primary']['n']:,} and {S['B']['primary']['n']:,}; hover for each n)", "mean log ratio vs matched moments, 95% interval", "")
f = go.Figure()
for k in "AB":
    p = S[k]["profile"]; f.add_trace(go.Scatter(x=[a[0] for a in p], y=[a[1]["mean"] for a in p], name=N[k], line_color=col[k], text=[f"n={a[1]['n']}" for a in p], error_y=dict(array=[a[1]["hi"] - a[1]["mean"] for a in p], arrayminus=[a[1]["mean"] - a[1]["lo"] for a in p])))
f.add_vrect(x0=-10, x1=0, opacity=.15, fillcolor="gray", annotation_text="leader quiet"); f.add_hline(y=0, line_dash="dash"); save(f, "time_profile.html", "Other names' volume around the leader going quiet (hover for n per bin)", "minutes from the end of the quiet window", "mean log ratio vs matched moments")
