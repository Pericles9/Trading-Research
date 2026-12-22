"""moon_mbo_v chart: per-trade net bp of moon_mbo_hodshort ($1 floor, stop 8000), 2023 discovery vs 2024 confirmation, by short-sale-restriction state at entry.
Every trade is a point (outliers shown, nothing clipped); n and ticker-clustered 95% CI of the mean per box in the label. Code path: research/moonshot/moon_mbo_v/chart_verify.py
reading out/ssr_<hash>.csv from ssr_borrow.py (trades from get_trades of each saved run)."""
import os
import pandas as pd
import plotly.graph_objects as go
from subset_ci import ci

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = [("2023 absorb 0.5 (4e8733b4f8bc)", "4e8733b4f8bc"), ("2023 absorb 0 (ff117372ab6a)", "ff117372ab6a"),
        ("2024 CONFIRM absorb 0.5 (802ec96149fe)", "802ec96149fe"), ("2024 CONFIRM absorb 0 (642dc497783c)", "642dc497783c")]
fig = go.Figure()
for label, h in RUNS:
    t = pd.read_csv(os.path.join(HERE, "out", f"ssr_{h}.csv"))
    st = pd.Series("no SSR state", index=t.index)
    st[t.ssr_carry.isna()] = "T-1/T-2 tape missing"
    st[t.ssr_carry == 1] = "SSR carried from T-1"
    st[t.ssr_today.fillna(False).astype(bool)] = "SSR triggered earlier today"
    for s in ["no SSR state", "SSR carried from T-1", "SSR triggered earlier today", "T-1/T-2 tape missing", "all"]:
        g = t if s == "all" else t[st == s]
        if len(g) < 2:
            continue
        m, lo, hi = ci(g)
        fig.add_trace(go.Box(y=g.net_bp, x=[f"{s}<br>n={len(g)}, {g.ticker.nunique()} tk<br>mean {m:.0f} [{lo:.0f},{hi:.0f}]"] * len(g),
                             name=label, boxpoints="all", jitter=0.4, pointpos=0, marker=dict(size=3), boxmean=True, offsetgroup=label, legendgroup=label,
                             showlegend=(s == "no SSR state")))
fig.update_layout(boxmode="group", title="moon_mbo_hodshort per-trade net bp (touch fills, lag 500/500, retail fees, 2c locate) by SSR state at entry: 2023 discovery vs 2024 confirmation",
                  yaxis_title="net bp per trade (short)", height=750)
out = os.path.join(HERE, "charts", "moon_mbo_v_net_by_ssr_state.html")
fig.write_html(out, include_plotlyjs=True)
print(out)
