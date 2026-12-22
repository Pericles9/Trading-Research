"""Chart for the price test: distribution of returns on fading days, before and after costs."""
import pandas as pd, plotly.graph_objects as go
import run as R
f = go.Figure()
for k, n, c in (("A", "2020-22", "#4C78A8"), ("B", "2023-24", "#E45756")):
    d = pd.read_parquet(R.ART / f"price_moments_{k}.parquet")
    for col, lab in (("mid_basket_30", "before costs"), ("net_basket_30", "after costs")):
        v = d[col].dropna(); f.add_trace(go.Box(y=v, name=f"{n}<br>{lab}<br>n={len(v)}", marker_color=c, boxpoints="all", jitter=.4, pointpos=0, marker_size=3, boxmean=True, showlegend=False))
f.add_hline(y=0, line_dash="dash"); f.update_layout(title="Buying the other live names when the leader goes quiet on a fading day, 30-minute hold (every moment; dashed line in box = mean)", yaxis_title="return, bp", template="plotly_white")
f.write_html(R.ROOT / "results/volume_rotation/charts/price_fading_basket_30min.html", include_plotlyjs=True)
