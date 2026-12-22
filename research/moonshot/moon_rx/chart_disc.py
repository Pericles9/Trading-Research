"""Charts for the discovery screen (2020-22, minute-path proxy, not engine fills)."""
import sys, numpy as np, pandas as pd, plotly.graph_objects as go
sys.path.insert(0, "research/moonshot/moon_rx")
from sim import load, sim
df = load([2020, 2021, 2022]); df = df[df.gap >= 0.0]
df["gb"] = pd.cut(df.gap, [0, 0.15, 0.3, 0.45, 0.6, 0.8, 1.0, 1.5, 100])
r = sim(df, "short", entry_min=np.full(len(df), 331)); df["net"] = r.net * 1e4; df["mfe"] = r.mfe * 1e4; df["mae"] = r.mae * 1e4
fig = go.Figure()
for k, g in df.groupby("gb", observed=True):
    x = g.net.dropna()
    fig.add_trace(go.Box(y=x, name=f"{k}<br>n={len(x)} tk={g.ticker.nunique()}<br>mean={x.mean():.0f}", boxmean=True, boxpoints="outliers"))
fig.update_layout(title="Short at 09:31, cover 15:55, net bp (spread + retail fees + 2c locate), by opening gap; discovery 2020-22, minute-path screen<br>"
                  "NOTE gap<30% rows lean on the archive's RTH-high selection (they must still reach +30%): not tradable evidence", yaxis_title="net bp", height=700)
fig.write_html("research/moonshot/moon_rx/charts/disc_gapfade_by_gap.html", include_plotlyjs="cdn")
g = df[df.gap >= 0.6]
fig = go.Figure(go.Scatter(x=g.mae, y=g.mfe, mode="markers", marker=dict(color=g.net, colorscale="RdBu", cmid=0, showscale=True, colorbar=dict(title="net bp")),
                           text=g.ticker + " " + g.d.dt.strftime("%Y-%m-%d")))
fig.update_layout(title=f"gap>=60% short: worst adverse (MAE, bp, ask-side proxy) vs best favourable (MFE) excursion to 15:55, n={len(g)}, discovery 2020-22",
                  xaxis_title="MAE bp (negative = price rose against the short)", yaxis_title="MFE bp", height=700)
fig.write_html("research/moonshot/moon_rx/charts/disc_gapfade_mfe_mae.html", include_plotlyjs="cdn")
print("ok")
