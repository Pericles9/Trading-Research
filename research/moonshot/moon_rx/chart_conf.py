"""Engine confirmation charts (2023-24, run 3d5e75671723): net bp distribution, by year, cumulative P&L in time order."""
import pandas as pd, numpy as np, plotly.graph_objects as go
t = pd.read_parquet("Terminal/replay_terminal/user/backtests/3d5e75671723/trades.parquet").sort_values(["date", "entry_t"])
fig = go.Figure()
for y, g in t.groupby("year"):
    fig.add_trace(go.Box(y=g.net_bp, name=f"{y}<br>n={len(g)} tk={g.ticker.nunique()}<br>mean={g.net_bp.mean():.0f}", boxmean=True, boxpoints="all", jitter=0.4, pointpos=0, marker_size=3))
fig.update_layout(title="moon_rx_gapfade engine confirmation 2023-24 (run 3d5e75671723): net bp per trade (short, touch fills, retail fees, 2c locate), all points, no clipping",
                  yaxis_title="net bp", height=700)
fig.write_html("research/moonshot/moon_rx/charts/conf_gapfade_netbp_by_year.html", include_plotlyjs="cdn")
fig = go.Figure(go.Scatter(x=pd.to_datetime(t.date), y=t.pnl_usd.cumsum(), mode="lines+markers", marker_size=3, text=t.ticker))
fig.update_layout(title=f"moon_rx_gapfade 2023-24 cumulative P&L, $2,000 per short, n={len(t)} trades, {t.ticker.nunique()} tickers (independent fixed-size bets)", yaxis_title="USD", height=600)
fig.write_html("research/moonshot/moon_rx/charts/conf_gapfade_cum_pnl.html", include_plotlyjs="cdn")
print("ok")
