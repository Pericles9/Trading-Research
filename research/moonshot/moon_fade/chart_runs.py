"""moon_fade chart: per-trade net bp distribution (box + points, symlog-like via signed log10) for every full-tier run in runs.log, n per box; one standalone HTML."""
import re, sys, numpy as np, plotly.graph_objects as go
sys.path.insert(0, 'research/moonshot/moon_fade'); from trades import get
rows = [l for l in open('research/moonshot/moon_fade/runs.log') if l.startswith('FULL') and 'run ' in l and 'ERROR' not in l]
fig = go.Figure()
for l in rows:
    lab = l.split('|')[0].replace('FULL moon_fade ', '').strip(); h = re.search(r'run (\w+)', l).group(1)
    d = get(h); y = np.sign(d.net_bp) * np.log10(1 + np.abs(d.net_bp))
    fig.add_trace(go.Box(y=y, name=f"{lab}<br>n={len(d)} tk={d.ticker.nunique()}<br>mean {d.net_bp.mean():.0f} bp", boxpoints='all', jitter=0.4, pointpos=0, marker=dict(size=3, opacity=0.4), boxmean=True))
fig.update_layout(title="moon_fade: net bp per trade (short, touch fills, lag 500/500, retail fees, locate 2c), every full-tier run<br><sup>y = sign(x)*log10(1+|x|): 2 = 100 bp, 3 = 1000 bp, 4 = 10000 bp; box mean dashed; no clipping</sup>",
                  yaxis_title="signed log10(1+|net bp|)", showlegend=False, height=700)
out = 'research/moonshot/moon_fade/charts/moon_fade_runs_netbp.html'; fig.write_html(out, include_plotlyjs=True); print(out, len(rows))
