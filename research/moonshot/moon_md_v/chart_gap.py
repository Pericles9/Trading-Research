"""moon_md_v chart: per-trade net bp of moon_md G1 (2023 fa031592b8f1, 2024 1e47a02a37e0) by entry price / event-day close ratio. Box + all points, n per bucket, symlog-like y via arcsinh is avoided: linear y, outliers shown."""
import json, numpy as np, pandas as pd, plotly.graph_objects as go
S = pd.read_parquet('../moon_md/screen_events.parquet'); S['date'] = pd.to_datetime(S.d).dt.strftime('%Y-%m-%d')
bins = [0, 1.15, 1.25, 1.4, 1.8, 1e9]; labs = ['<1.15x', '1.15-1.25x', '1.25-1.4x', '1.4-1.8x', '>=1.8x (split-size)']
fig = go.Figure()
for h, f, yr in (('fa031592b8f1', 'scratch/o3_0_get_trades.json', '2023'), ('1e47a02a37e0', 'scratch/o1_7_get_trades.json', '2024')):
    T = pd.DataFrame(json.load(open(f))['result']['trades']).merge(S, on=['ticker', 'date'], how='left')
    T['b'] = pd.cut(T.entry_px / T['0_close'], bins, labels=labs)
    n = T.groupby('b', observed=False).size()
    fig.add_trace(go.Box(x=[f"{b} (n={n[b]})" for b in T.b], y=T.net_bp, name=f'{yr} run {h} (n={len(T)})', boxpoints='all', jitter=0.4, boxmean=True))
fig.update_layout(boxmode='group', title='moon_md G1 short T+1 gap-up open: net bp per trade by entry / event-day close (2024: all P&L in the >=1.8x bucket; rest mean 0 bp, n 197)',
                  yaxis_title='net bp per trade (after spread, retail fees, 2c locate)', xaxis_title='entry price / event-day close (tick prints)')
fig.write_html('charts/moon_md_v_g1_by_gap_ratio.html', include_plotlyjs=True)
print('ok')
