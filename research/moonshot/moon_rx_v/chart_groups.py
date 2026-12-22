"""moon_rx_v: distribution of net bp per trade (run 3d5e75671723, 2023-24 confirmation of moon_rx_gapfade) by adversarial subgroup, n per group."""
import pandas as pd, numpy as np, plotly.graph_objects as go
t = pd.read_parquet("research/moonshot/moon_rx_v/trades_3d5e75671723_ssr.parquet")
groups = [("all", t), ("reverse split 0-3d before", t[t.rs_recent]), ("no recent reverse split", t[~t.rs_recent]),
          ("SSR carried from T-1 (approx)", t[t.ssr_from_t1 == True]), ("no SSR from T-1", t[t.ssr_from_t1 == False]),
          ("entry < $1", t[t.entry_bid < 1]), ("entry $1-5", t[(t.entry_bid >= 1) & (t.entry_bid < 5)]), ("entry >= $5", t[t.entry_bid >= 5]),
          ("entry gap >= 500%", t[t.entry_gap >= 500]), ("entry gap < 500%", t[t.entry_gap < 500])]
fig = go.Figure()
for nm, d in groups:
    fig.add_trace(go.Box(y=np.sign(d.net_bp) * np.log10(1 + d.net_bp.abs()), name=f"{nm}<br>n={len(d)}, tick={d.ticker.nunique()}<br>mean {d.net_bp.mean():.0f} bp", boxpoints="all", jitter=0.4, pointpos=0, marker_size=3, boxmean=True))
fig.update_layout(title="moon_rx_gapfade 2023-24 (run 3d5e75671723): net bp per trade by subgroup (y = sign*log10(1+|bp|); all points shown, none clipped)",
                  yaxis_title="sign(net bp) * log10(1 + |net bp|)", showlegend=False, height=700)
fig.write_html("research/moonshot/moon_rx_v/charts/conf_netbp_by_subgroup.html", include_plotlyjs=True)
print("ok")
