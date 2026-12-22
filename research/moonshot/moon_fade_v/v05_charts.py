"""moon_fade_v charts: (1) 2024 net bp per trade of the frozen open and crack shorts, split by SSR state at entry (proxy) - one point per trade, n per bucket;
(2) approximate gross bp of the shorts on the 2023-24 events the Terminal's event sets drop by the whole-day flag_trades_mom_outlier. Symlog-like y via asinh."""
from pathlib import Path
import numpy as np, pandas as pd, plotly.graph_objects as go
H = Path(__file__).parent
j = pd.read_parquet(H / "out" / "v01_trades_joined.parquet")
fig = go.Figure()
for run in ("open24", "crack24"):
    g = j[j.run == run]
    for lab, m in (("not SSR", ~g.ssr_any), ("SSR (fell 10% below prior close earlier today or on T-1)", g.ssr_any)):
        s = g[m]
        fig.add_trace(go.Box(y=np.arcsinh(s.net_bp / 100), x=[run] * len(s), name=f"{lab}", legendgroup=lab, offsetgroup=lab, boxpoints="all", jitter=0.4, pointpos=0,
                             marker=dict(size=3), text=[f"{a} {b} net {c:.0f} bp" for a, b, c in zip(s.ticker, s.date, s.net_bp)],
                             showlegend=run == "open24"))
        fig.add_annotation(x=run, y=np.arcsinh(110), text=f"{lab[:7]} n={len(s)} mean={s.net_bp.mean():.0f}", showarrow=False, xshift=-80 if lab == "not SSR" else 80, font=dict(size=10))
ticks = [-20000, -5000, -1000, -100, 0, 100, 1000, 5000]
fig.update_layout(boxmode="group", title="moon_fade 2024 confirmation trades: net bp by SSR state at entry (runs 9ab0448b152e, 9d3cbac6b2b3)",
                  yaxis=dict(title="net bp (asinh scale)", tickvals=[np.arcsinh(t / 100) for t in ticks], ticktext=[str(t) for t in ticks]))
fig.write_html(H / "charts" / "moon_fade_v_ssr_split_2024.html", include_plotlyjs=True)

x = pd.read_csv(H / "out" / "v03_excluded_outliers.csv").replace([np.inf, -np.inf], np.nan)
fig = go.Figure()
for k in ("open_gross_bp", "crack_gross_bp"):
    s = x.dropna(subset=[k])
    fig.add_trace(go.Box(y=np.arcsinh(s[k] / 100), name=f"{k.split('_')[0]} n={len(s)} median={s[k].median():.0f}", boxpoints="all", jitter=0.4, pointpos=0,
                         text=[f"{a} {b} {c:.0f} bp" for a, b, c in zip(s.ticker, s.date, s[k])]))
fig.update_layout(title="Approx. gross bp of the fade shorts on the 47 hindsight-excluded 2023-24 outlier events (plain loop, no lag/fees)",
                  yaxis=dict(title="gross bp (asinh scale)", tickvals=[np.arcsinh(t / 100) for t in ticks], ticktext=[str(t) for t in ticks]))
fig.write_html(H / "charts" / "moon_fade_v_excluded_outliers.html", include_plotlyjs=True)
print("ok")
