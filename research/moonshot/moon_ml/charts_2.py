"""moon_ml chart: per-trade net bp of the four 2023 discovery runs (box + all points, outliers shown, symlog-like via sign*log10(1+|x|) axis), n trades/events/tickers per box."""
import json, glob
import numpy as np, pandas as pd
import plotly.graph_objects as go
runs = {"941a6e9c0c73": "GB forecast short k=3", "53472c2decd6": "GB forecast long k=3", "2e894cd485ae": "flow rule short", "138390209e34": "flow rule long"}
T = []
for cf, pref in (("calls_tr.json", "out_tr"), ("calls_tr2.json", "out_tr2")):
    calls = json.load(open(f"research/moonshot/moon_ml/{cf}"))
    for k, (tool, a) in enumerate(calls):
        d = json.load(open(f"research/moonshot/moon_ml/{pref}_{k}_get_trades.json"))
        if not d.get("ok"): continue
        t = pd.DataFrame(d["result"]["trades"]); t["run"] = a["run_hash"]
        T.append(t)
T = pd.concat(T).drop_duplicates(["run", "ticker", "date", "entry_t"])
fig = go.Figure()
for h, name in runs.items():
    t = T[T.run == h]
    if t.empty: continue
    y = np.sign(t.net_bp) * np.log10(1 + t.net_bp.abs())
    fig.add_trace(go.Box(y=y, name=f"{name}<br>n={len(t)}, ev={t.groupby(['ticker','date']).ngroups}, tk={t.ticker.nunique()}<br>mean {t.net_bp.mean():.0f} bp",
                         boxpoints="all", jitter=0.4, pointpos=0, marker_size=3, customdata=t.net_bp, hovertemplate="%{customdata:.0f} bp"))
ticks = [-3000, -1000, -300, -100, -30, 0, 30, 100, 300, 1000, 3000]
fig.update_layout(title="moon_ml 2023 discovery (sample 1000 events, seed 11): per-trade net bp after spread, retail fees, 2c locate on shorts<br>axis sign*log10(1+|bp|); every trade shown, none clipped",
                  yaxis=dict(tickvals=[np.sign(v) * np.log10(1 + abs(v)) for v in ticks], ticktext=[str(v) for v in ticks], title="net bp per trade"), height=700)
fig.write_html("research/moonshot/moon_ml/charts/moon_ml_discovery_2023_net_bp.html", include_plotlyjs=True)
print(T.groupby("run").size())
