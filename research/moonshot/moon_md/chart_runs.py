"""moon_md engine-run chart: per configuration and year, the distribution of net bp per trade (signed log10(1+|bp|) axis, all points, mean line), n trades / tickers in the label.
usage: python chart_runs.py out.html LABEL=HASH ..."""
import sys, pathlib, numpy as np, pandas as pd, plotly.graph_objects as go
D = pathlib.Path(__file__).resolve().parent
BT = D.parents[2] / "Terminal" / "replay_terminal" / "user" / "backtests"
fig = go.Figure()
for arg in sys.argv[2:]:
    lab, h = arg.split("=")
    t = pd.read_parquet(BT / h / "trades.parquet"); t = t[t.status == "closed"]
    y = np.sign(t.net_bp) * np.log10(1 + t.net_bp.abs())
    fig.add_trace(go.Box(y=y, name=f"{lab} [{h}]<br>n={len(t)} tk={t.ticker.nunique()}<br>mean {t.net_bp.mean():.0f} bp, med {t.net_bp.median():.0f}", boxpoints="all", jitter=0.4, pointpos=0, boxmean=True,
                         marker=dict(size=3), customdata=np.c_[t.ticker, t.date.astype(str), t.net_bp.round(0)], hovertemplate="%{customdata[0]} %{customdata[1]}: %{customdata[2]} bp<extra></extra>"))
fig.update_layout(title="moon_md engine runs: net bp per trade after spread, fees (retail), locate 2c, borrow (overnight). Axis sign(x)*log10(1+|x|); dashed = mean", height=750,
                  yaxis_title="sign(net bp) * log10(1 + |net bp|)", showlegend=False)
fig.write_html(sys.argv[1], include_plotlyjs=True)
print("wrote", sys.argv[1])
