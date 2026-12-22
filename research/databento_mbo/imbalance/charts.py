"""When and where order imbalance predicts, step 3: the addition made after the read (three signals agreeing) and the charts.

    python -m research.databento_mbo.imbalance.charts [png-folder]

| # | File | Question | Encoding | n shown | Looks like this if wrong |
|---|------|----------|----------|---------|--------------------------|
| 01 | 01_horizons.html | Does strong buying differ from strong selling afterwards, and for how long? | x = seconds ahead, y = difference in the following mid move (bp) with 95% interval, one panel per signal; grey = the same signal from 30 minutes earlier | rows on hover, totals in caption | the colours sit on the grey at zero |
| 02 | 02_distribution.html | How far apart are the two groups of moves, not only their means? | cumulative distribution of the 60 s mid move, after strong buying / strong selling / the three agreeing | rows in legend | the lines lie on each other |
| 03 | 03_where.html | Where is it strongest? | rows = condition, columns = signal, colour and number = difference at 30 s (bp), one panel per half | smallest group per cell on hover | pale everywhere, or the halves disagree |
| 04 | 04_worth.html | What is it worth to someone buying, and to someone already holding? | x = seconds ahead, y = mean return (bp) with 95% interval; left buy at the ask and sell at the bid, right bid against bid | in legend | (left) anything above zero would be a trade |
| 05 | 05_leg_start.html | Is a leg up more likely to start soon after strong buying? | x = rise already made from the 10-minute low, y = share with a leg confirmed in 5 minutes, colour = side, panel = half | rows on hover | the two sides on each other |"""
import hashlib
import json
import sys

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from .analyze import AX, CFG, HZ, LAB, OUT, RES, SIG, Boot, C, side

DIR = RES / "charts"; HASH = hashlib.sha256((C.REPO / "config" / "imbalance_when_where.json").read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:12]
BLUE, ORANGE, GREY = "#2a78d6", "#d95f0e", "#9a9a94"
NAME = {"take1": "Net buying, last 1 s", "take10": "Net buying, last 10 s", "take60": "Net buying, last 60 s", "flow10": "Order flow, last 10 s", "flow60": "Order flow, last 60 s", "depth": "Resting bids against asks"}
POOL = "2023 event-days with a bought Nasdaq order file (every one had a +30% day), 08:00-16:00 ET, one moment every 10 s with an order message and a spread of 5% or less. Strong = imbalance beyond 60% to one side."


def finish(fig, name, title, cap, h, pngs):
    lines = [""]
    for x in (cap + f" Config imbalance_when_where.json, hash {HASH}.").split(" "):
        if len(lines[-1]) + len(x) > 175:
            lines.append("")
        lines[-1] += x + " "
    fig.update_layout(title=dict(text=title, x=0, xref="paper", y=1, yref="container", yanchor="top", pad=dict(t=12), font=dict(size=17)), font=dict(family="Segoe UI, sans-serif", size=13, color="#0b0b0b"), template="plotly_white", height=h, width=1200,
                      margin=dict(l=90, r=30, t=105, b=80 + 16 * len(lines)), legend=dict(orientation="h", y=1 - 40 / h, yref="container", yanchor="top", x=0, xref="paper"))
    fig.add_annotation(text="<br>".join(lines), xref="paper", yref="paper", x=0, y=0, yshift=-52, yanchor="top", xanchor="left", align="left", showarrow=False, font=dict(size=11, color="#52514e"))
    DIR.mkdir(parents=True, exist_ok=True); fig.write_html(DIR / f"{name}.html", include_plotlyjs="directory", full_html=True)
    if pngs:
        fig.write_image(f"{pngs}/{name}.png", scale=1)


def main():
    pngs = sys.argv[1] if len(sys.argv) > 1 else None; R = json.load(open(RES / "results.json")); T = [str(h) for h in HZ]
    d = pd.read_parquet(OUT / "rows.parquet"); d["half"] = np.where(d.date.astype(str) <= CFG["data"]["discovery"][1], "H1", "H2"); tk = d.ticker.astype(str); seen = set(tk[d.half == "H1"]); d["first"] = (d.half == "H2") & ~tk.isin(seen)
    s = {g: side(d[g].to_numpy()) for g in SIG}; agree = np.where((s["take10"] == 1) & (s["flow60"] == 1) & (s["depth"] == 1), 1, np.where((s["take10"] == -1) & (s["flow60"] == -1) & (s["depth"] == -1), -1, 0))
    A = {}
    for nm, q in (("H1", (d.half == "H1").to_numpy()), ("H2", (d.half == "H2").to_numpy()), ("first", d["first"].to_numpy())):
        B = Boot(tk[q].to_numpy())
        for lab, sd in (("agree", agree), ("take10", s["take10"])):
            cell = np.where(sd[q] == 1, 1, np.where(sd[q] == -1, 0, -1))
            for o in ("mid", "enter", "hold"):
                for h in HZ:
                    v = d[f"{o}{h}"].to_numpy()[q].astype(float); m, b, c, t = B.mean(cell, 2, v); lo, hi = np.nanquantile(b, [.025, .975], 0)
                    for k, w in ((1, "buy"), (0, "sell")):
                        r = v[(cell == k) & np.isfinite(v)]; A[f"{nm} {lab} {w} {o} {h}s"] = dict(mean=m[k], lo=lo[k], hi=hi[k], n=int(c[k]), tickers=int(t[k]), median=float(np.median(r)), up=float((r[r != 0] > 0).mean()))
    json.dump({"note": "added after the registered read", "rule": "take10, flow60 and depth all strong on the same side", "cells": A}, open(RES / "agree.json", "w"), indent=0, default=float)
    for nm in ("H1", "H2", "first"):
        for w in ("buy", "sell"):
            print(nm, w, {o: [[round(A[f"{nm} agree {w} {o} {h}s"][k], 1) for k in ("mean", "lo", "hi")] for h in (30, 60, 300)] for o in ("mid", "enter", "hold")}, A[f"{nm} agree {w} mid 60s"])
    fig = make_subplots(2, 3, subplot_titles=[NAME[g] for g in SIG], shared_yaxes=True, vertical_spacing=.14, horizontal_spacing=.03)
    for i, g in enumerate(SIG):
        for key, k, c, nm in (("overall", 0, BLUE, "Jan-Jun"), ("overall", 3, ORANGE, "Jul-Dec"), ("overall_placebo", 0, GREY, "same signal 30 minutes early, Jan-Jun"), ("overall_placebo", 3, "#c9c9c3", "same signal 30 minutes early, Jul-Dec")):
            v = np.array([R[key][f"{g} {h}s"][k:k + 3] for h in HZ]); fig.add_scatter(x=T, y=v[:, 0], error_y=dict(array=v[:, 2] - v[:, 0], arrayminus=v[:, 0] - v[:, 1], width=0), mode="lines+markers", line=dict(color=c, width=1.5), marker=dict(size=7), name=nm, legendgroup=nm, showlegend=i == 0, hovertemplate="%{y:.1f} bp", row=i // 3 + 1, col=i % 3 + 1)
    fig.update_xaxes(type="category"); fig.update_xaxes(title_text="seconds ahead", row=2); fig.update_yaxes(title_text="bp", col=1); n = R["rows"]
    finish(fig, "01_horizons", "Mid move after strong buying minus after strong selling", f"{POOL} Rows: {n['H1'][0]:,} / {n['H2'][0]:,} on {n['H1'][1]} / {n['H2'][1]} tickers. Bars are 95% intervals with whole tickers as the unit. 100 bp = 1%.", 760, pngs)
    fig = go.Figure(); out = 0; Q = np.r_[0, .001, .002, .005, np.arange(.01, .995, .005), .995, .998, .999, 1]
    for nm, q, c, ds in (("strong selling, last 10 s", s["take10"] == -1, ORANGE, "solid"), ("strong buying, last 10 s", s["take10"] == 1, BLUE, "solid"), ("all three selling", agree == -1, ORANGE, "dash"), ("all three buying", agree == 1, BLUE, "dash")):
        v = d.mid60.to_numpy()[q]; v = v[np.isfinite(v)]; fig.add_scatter(x=np.quantile(v, Q), y=Q, mode="lines", line=dict(color=c, dash=ds, width=2), name=f"{nm} (n {len(v):,})"); out += int((np.abs(v) > 400).sum())
    fig.add_vline(x=0, line=dict(color=GREY, width=1)); fig.update_xaxes(range=[-400, 400], title_text="mid move over the next 60 s, bp"); fig.update_yaxes(tickformat=".0%", title_text="share at or below")
    finish(fig, "02_distribution", "The next minute's moves, both halves together", f"{POOL} The three agreeing (net buying 10 s, order flow 60 s, resting orders) was added after the read. Drawn at 205 quantiles including the smallest and largest; {out:,} moves lie outside the opening view (double-click).", 620, pngs)
    X = pd.read_parquet(RES / "cells.parquet"); X = X[X.h == 30]; ax = [("all", "all")] + [(a, l) for a in AX for l in LAB[a]]; nice = {"all": "", "spread": "spread ", "price": "price ", "time": "", "phase": "phase: ", "traded": "traded in 60 s: ", "below_high": "below day's high: "}; yl = [nice[a] + l if a != "all" else "everything" for a, l in ax]
    fig = make_subplots(1, 2, shared_yaxes=True, subplot_titles=["Jan-Jun", "Jul-Dec"], horizontal_spacing=.02); I = X.set_index(["axis", "cell", "signal"])
    for z, h in enumerate(("H1", "H2")):
        M = np.array([[I[f"{h}_diff"].get((a, l, g), np.nan) for g in SIG] for a, l in ax]); N = np.array([[I[f"{h}_n"].get((a, l, g), 0) for g in SIG] for a, l in ax])
        fig.add_heatmap(z=M, x=[NAME[g].replace(", last", "<br>last").replace("bids against", "bids<br>against") for g in SIG], y=yl, customdata=N, texttemplate="%{z:.0f}", colorscale="Blues", zmin=0, zmax=60, showscale=z == 1, colorbar=dict(title="bp"), hovertemplate="%{y}, %{x}: %{z:.1f} bp, smaller group n %{customdata:,.0f}", row=1, col=z + 1)
    fig.update_yaxes(autorange="reversed"); finish(fig, "03_where", "Where it is strongest: difference in the next 30 s, strong buying minus strong selling, bp", f"{POOL} Blank = under 300 rows or 30 tickers on a side. Colour stops at 60 bp; the number is exact.", 980, pngs)
    fig = make_subplots(1, 2, subplot_titles=["Buying now: pay the ask, sell at the bid", "Already holding: bid later against bid now"], horizontal_spacing=.08)
    for z, o in enumerate(("enter", "hold")):
        for lab, ds, t in (("take10", "solid", "net buying 10 s"), ("agree", "dash", "all three agree")):
            for w, c in (("buy", BLUE), ("sell", ORANGE)):
                v = [A[f"H2 {lab} {w} {o} {h}s"] for h in HZ]; fig.add_scatter(x=T, y=[q["mean"] for q in v], error_y=dict(array=[q["hi"] - q["mean"] for q in v], arrayminus=[q["mean"] - q["lo"] for q in v], width=0), mode="lines+markers", line=dict(color=c, dash=ds, width=1.8), name=f"{t}, {'buying' if w == 'buy' else 'selling'} (n {v[3]['n']:,})", legendgroup=lab + w, showlegend=z == 0, row=1, col=z + 1)
        fig.add_hline(y=0, line=dict(color=GREY, width=1), row=1, col=z + 1)
    fig.update_xaxes(type="category", title_text="seconds held"); fig.update_yaxes(title_text="mean return, bp", col=1)
    finish(fig, "04_worth", "What it is worth, July-December", f"{POOL} Prices taken 1 s after the signal; no fees. Bars are 95% intervals with whole tickers as the unit. The three agreeing was added after the read.", 620, pngs)
    fig = make_subplots(1, 2, shared_yaxes=True, subplot_titles=["Jan-Jun", "Jul-Dec"], horizontal_spacing=.04)
    for z, h in enumerate(("H1", "H2")):
        q = R["start"]["flow60"][h]
        for k, c, nm in ((1, BLUE, "strong buying"), (0, ORANGE, "strong selling")):
            fig.add_scatter(x=["0-1%", "1-2%", "2-3%", "3-4%", "over 4%"], y=[r[k] for r in q["by_step"]], mode="markers+lines", line=dict(color=c), marker=dict(size=9), name=nm, legendgroup=nm, showlegend=z == 0, row=1, col=z + 1)
    fig.update_yaxes(tickformat=".0%", rangemode="tozero"); fig.update_yaxes(title_text="leg confirmed within 5 minutes", col=1); fig.update_xaxes(title_text="already above the 10-minute low by"); q = R["start"]["flow60"]
    finish(fig, "05_leg_start", "A leg up is more likely to start after order flow has leaned to the bid for a minute", f"{POOL} Moments not already in a leg. Order flow = placed minus pulled, moved and filled, bids against asks, last 60 s. Rows buying / selling: Jan-Jun {q['H1']['n'][0]:,} / {q['H1']['n'][1]:,}, Jul-Dec {q['H2']['n'][0]:,} / {q['H2']['n'][1]:,}.", 560, pngs)


if __name__ == "__main__":
    main()
