"""Accelerating rise in, imbalance out, step 3: charts.   python -m research.databento_mbo.accel_imbalance.charts [png-folder]

| # | File | Question | Encoding | n shown | Looks like this if wrong |
|---|------|----------|----------|---------|--------------------------|
| 01 | 01_against_random.html | Does the rule earn more than random trades? | rows = the rule and its three random versions, x = mean bp with 95% interval, one column per window; top before the spread, bottom after it; colour = half | panel titles | the rule sits on or left of the random rows |
| 02 | 02_distribution.html | Are the rule's trades spread differently from random ones? | cumulative share of trades by net bp, rule against random, one panel per window | on the panel | the lines lie on each other |
| 03 | 03_opening_half_hour.html | Is the 09:30-10:00 lead real? | rows = the rule, random moments on its days, on every day; x = mean bp before the spread; one column per window | panel titles | the rule sits on or left of the random rows |"""
import hashlib
import json
import sys
import warnings

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from .run import C, OUT, RES, WS

HASH = hashlib.sha256((C.REPO / "config" / "accel_imbalance.json").read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:12]
BLUE, ORANGE, GREY = "#2a78d6", "#d95f0e", "#9a9a94"
CAP = "2,973 event-days of 2023 with a bought Nasdaq order file (every one had a +30% day), entries 08:00-15:30 ET, spread 100 bp or less, bought at the ask and sold at the bid, no fees. Bars are 95% intervals with whole tickers as the unit. 100 bp = 1%."


def finish(fig, name, title, cap, h, pngs):
    lines = [""]
    for x in (CAP + " " + cap + f" Config accel_imbalance.json, hash {HASH}.").split(" "):
        if len(lines[-1]) + len(x) > 175:
            lines.append("")
        lines[-1] += x + " "
    fig.update_layout(title=dict(text=title, x=0, xref="paper", y=1, yref="container", yanchor="top", pad=dict(t=12), font=dict(size=17)), font=dict(family="Segoe UI, sans-serif", size=13, color="#0b0b0b"), template="plotly_white", height=h, width=1200,
                      margin=dict(l=230, r=30, t=110, b=80 + 16 * len(lines)), legend=dict(orientation="h", y=1 - 40 / h, yref="container", yanchor="top", x=0, xref="paper"))
    fig.add_annotation(text="<br>".join(lines), xref="paper", yref="paper", x=0, y=0, yshift=-52, yanchor="top", xanchor="left", xshift=-170, align="left", showarrow=False, font=dict(size=11, color="#52514e"))
    (RES / "charts").mkdir(exist_ok=True); fig.write_html(RES / "charts" / f"{name}.html", include_plotlyjs="directory", full_html=True)
    if pngs:
        fig.write_image(f"{pngs}/{name}.png", scale=1)


def main():
    warnings.filterwarnings("ignore"); pngs = sys.argv[1] if len(sys.argv) > 1 else None; R = json.load(open(RES / "results_2023.json")); O = json.load(open(RES / "open_check_2023.json")); halves = (("H1", "Jan-Jun 2023", BLUE, .12), ("H2", "Jul-Dec 2023", ORANGE, -.12))
    tr = lambda v: (v["mean"], v["lo"], v["hi"]) if isinstance(v, dict) else v
    def bars(fig, v, off, c, nm, row, col, show):
        v = [tr(x) for x in v]; ok = [(i, x) for i, x in enumerate(v) if x]
        fig.add_scatter(x=[x[0] for _, x in ok], y=[i + off for i, _ in ok], mode="markers", marker=dict(color=c, size=8), error_x=dict(array=[x[2] - x[0] for _, x in ok], arrayminus=[x[0] - x[1] for _, x in ok], width=0), name=nm, legendgroup=nm, showlegend=show, hovertemplate="%{x:.1f} bp", row=row, col=col)
    n = lambda w: " / ".join(f"{R['tests'][f'{w}s {h}']['bid']['n']:,}" for h in ("H1", "H2"))
    fig = make_subplots(2, 3, shared_yaxes=True, horizontal_spacing=.03, vertical_spacing=.17, subplot_titles=[f"{w} s, before the spread (n {n(w)})" for w in WS] + [f"{w} s, after the spread" for w in WS])
    for b, w in enumerate(WS):
        for h, nm, c, off in halves:
            g, t = R["gross"][f"{w}s {h}"], R["tests"][f"{w}s {h}"]["bid"]; bars(fig, [g["rule"], g["random_day"], g["random_near"]], off, c, nm, 1, b + 1, b == 0); bars(fig, [t["net"], t["entry"]["random_day_level"], t["entry"]["random_near_level"], t["exit_level"]], off, c, nm, 2, b + 1, False)
    lab = ["the rule", "random buy, same day", "random buy, soon after", "same buy, shuffled exit"]
    fig.update_yaxes(tickvals=[0, 1, 2], ticktext=lab[:3], range=[2.5, -.5], row=1); fig.update_yaxes(tickvals=[0, 1, 2, 3], ticktext=lab, range=[3.5, -.5], row=2); fig.update_xaxes(range=[0, 22], row=1); fig.update_xaxes(range=[-80, 0], title_text="mean bp per trade", row=2)
    finish(fig, "01_against_random", "The rule and its random versions", "Sold at the bid. The shuffled exit is not available before the spread.", 720, pngs)
    d = pd.read_parquet(OUT / "2023_trades.parquet"); D = np.load(OUT / "2023.npz")["D"]; Q = np.r_[0, .001, .005, np.arange(.01, .995, .01), .995, .999, 1]; fig = make_subplots(1, 3, shared_yaxes=True, horizontal_spacing=.03, subplot_titles=[f"{w} s" for w in WS]); o = 0
    for b, w in enumerate(WS):
        m = (d.w == w).to_numpy()
        for j, (v, c, nm) in enumerate(((d.bid[m].to_numpy(), BLUE, "the rule"), (D[m][:, 0, :, 0].ravel(), GREY, "random buy, same day"), (D[m][:, 1, :, 0].ravel(), "#0b0b0b", "random buy, soon after"))):
            v = v[np.isfinite(v)]; o += int((np.abs(v) > 400).sum()); fig.add_scatter(x=np.quantile(v, Q), y=Q, mode="lines", line=dict(color=c, width=1.8), name=nm, legendgroup=nm, showlegend=b == 0, hovertemplate="%{x:.0f} bp, %{y:.0%}", row=1, col=b + 1)
            fig.add_annotation(text=f"{nm}: n {len(v):,}", x=390, y=.05 + .05 * j, xanchor="right", showarrow=False, font=dict(size=11, color=c), row=1, col=b + 1)
        fig.add_vline(x=0, line=dict(color=GREY, width=1), row=1, col=b + 1)
    fig.update_xaxes(range=[-400, 400], title_text="net bp per trade"); fig.update_yaxes(tickformat=".0%"); fig.update_yaxes(title_text="share at or below", col=1)
    finish(fig, "02_distribution", "Every trade, the rule against random", f"Both halves together. Drawn at quantiles including the smallest and largest; {o:,} trades lie outside the opening view (double-click).", 580, pngs)
    fig = make_subplots(1, 3, shared_yaxes=True, horizontal_spacing=.03, subplot_titles=[f"{w} s (n {O[f'{w}s H1']['n']:,} / {O[f'{w}s H2']['n']:,})" for w in WS])
    for b, w in enumerate(WS):
        for h, nm, c, off in halves:
            q = O[f"{w}s {h}"]; bars(fig, [q["rule"], q["same_days"], q["all_days"]], off, c, nm, 1, b + 1, b == 0)
    fig.update_yaxes(tickvals=[0, 1, 2], ticktext=["the rule", "random buy, the rule's days", "random buy, every day"], range=[2.5, -.5]); fig.update_xaxes(range=[0, 62], title_text="mean bp before the spread")
    finish(fig, "03_opening_half_hour", "09:30-10:00: the rule and random buys in the same half hour", "Looked at after the main read; a check, not a registered test.", 430, pngs)


if __name__ == "__main__":
    main()
