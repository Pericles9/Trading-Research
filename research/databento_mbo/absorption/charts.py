"""Bid absorption charts (Plotly, standalone HTML, one chart per file, a shared offline plotly.min.js in results/databento_mbo/absorption/charts/).

Chart contract, written before any chart was drawn:

| # | File | Question | Encoding | n shown | Looks like this if wrong |
|---|------|----------|----------|---------|--------------------------|
| 01 | charts/01_day_contrast_by_slice.html | Is the per-event-day (absorption minus broken bid) 60 s mid markout centred above 0 in H1, H2 and H2 first-seen? | x = slice, y = contrast (bp), box + every event-day as a point, mean and ticker-clustered 95% CI as a marker | event-days and tickers in each x label | boxes and CIs straddle 0, or the slices disagree in sign |
| 02 | charts/02_contrast_by_horizon.html | Does the contrast differ across 5 / 30 / 60 / 300 s? | x = horizon, y = contrast (bp), box + points, mean/CI marker; H1 and H2 as two side-by-side panels sharing y | per box | every horizon centred on 0 |
| 03 | charts/03_sweep.html | Does the contrast depend on the window (5/10/30 s) and ratio (0.5/1/2) thresholds? | x = cell, y = contrast (bp), box per cell and half, mean/CI marker; primary cell marked | per box | all cells straddle 0, or the primary cell alone differs |
| 04 | charts/04_controls.html | Does the real contrast stand apart from the 900 s placebo, and do the planted (+30) and oracle controls come out as built? | x = real / placebo / deranged+30 / oracle, y = contrast (bp), box + points, per half | per box | real looks like the placebo; planted not near +30 |
| 05 | charts/05_trading.html | Where do absorption firings' 60 s round trips sit against 0? | ECDF of the realised crossing round trip and of the mid markout minus the 70.98 bp stack, per half | n firings and tickers in legend | most of the mass below 0 |
| 07 | charts/07_contrast_by_firings_per_day.html | ADDED AFTER THE READ (exploratory, disclosed): does the per-event-day contrast depend on how many firings the day had? | x = tercile of firings per event-day, y = contrast (bp), box + points, per half | days and median firings per box | (exploratory: no failure appearance was registered) |
| 06 | charts/06_gates.html | How many firings does each gate remove, per slice and kind? | grouped bars of counts (counts, not means) | the counts are the bars | (descriptive) |

Every caption states the sample, the filters and the config hash. Heavy tails: the y range opens on the 1st-99th percentile; every point stays in the figure (double-click
autoranges) and the out-of-view count is in the caption.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

sys.path.insert(0, str(Path(__file__).parent))
import analysis as A   # noqa: E402

OUT = A.OUT / "charts"
COL = {"H1": "#1f77b4", "H2": "#d62728", "H2_first_seen": "#f4a582"}
H = A.PRIMARY_H


def save(fig, name):
    fig.update_xaxes(tickangle=0, tickfont=dict(size=10))
    fig.write_html(OUT / f"{name}.html", include_plotlyjs="directory", full_html=True)


def wrap(text, width=150):
    out = []
    for para in text.split("<br>"):
        line = ""
        for w in para.split(" "):
            if len(line) + len(w) + 1 > width and line:
                out.append(line)
                line = w
            else:
                line = f"{line} {w}".strip()
        out.append(line)
    return "<br>".join(out)


def caption(fig, text):
    text = wrap(text)
    fig.add_annotation(text=text, xref="paper", yref="paper", x=0, y=-0.36, showarrow=False, align="left", font=dict(size=10), xanchor="left")


def zoom(vals):
    v = np.concatenate([np.asarray(x, float) for x in vals if len(x)]) if any(len(x) for x in vals) else np.array([0.0])
    lo, hi = np.nanpercentile(v, [1, 99])
    pad = 0.1 * (hi - lo + 1e-9)
    out = int(((v < lo - pad) | (v > hi + pad)).sum())
    return [lo - pad, hi + pad], out


def boxes(fig, groups, row=None, col=None, showlegend=True):
    """groups: list of (x label, values, ticker-cluster summary dict, color)."""
    for lab, v, s, c in groups:
        kw = dict(row=row, col=col) if row else {}
        fig.add_trace(go.Box(y=v, name=lab, boxpoints="all", jitter=0.4, pointpos=0, marker=dict(size=3, color=c, opacity=0.45), line=dict(color=c),
                             showlegend=False), **kw)
        if s and s.get("mean") is not None:
            fig.add_trace(go.Scatter(x=[lab], y=[s["mean"]], mode="markers", marker=dict(symbol="diamond", size=11, color="black"),
                                     error_y=dict(type="data", symmetric=False, array=[s["hi"] - s["mean"]], arrayminus=[s["mean"] - s["lo"]], thickness=2, width=8),
                                     name="mean, ticker-clustered 95% CI", showlegend=showlegend), **kw)
            showlegend = False


def main(name: str):
    OUT.mkdir(parents=True, exist_ok=True)
    for f in OUT.glob("*.html"):
        f.unlink()
    rep = json.loads((A.OUT / "read.json").read_text(encoding="utf-8"))
    df = A.load(name)
    dead = A.dead_times(df)
    sl = A._slices(df)
    fi = A.gates(A.firings(df, 10, 1.0), dead, 10)
    tag = f"pool: 2023 Nasdaq-book event-days bought 2026-12-20 (results/databento_mbo/absorption/pool.json); dataset {name}; config {A.CONFIG_SHA}; " \
          f"firings 0-1800 s after the +30% crossing, gates: valid Nasdaq book, Nasdaq mid within 1% of consolidated, no halt"

    def dc(x, label=A.MID[H]):
        return A.day_contrast(x, label)

    # 01
    fig = go.Figure()
    g, allv = [], []
    for s, f in sl.items():
        d = dc(f(fi))
        su = rep["contrast"][f"{s}_h{H}"]
        g.append((f"{s}<br>n={su['n_event_days']} days, {su['n_tickers']} tickers", d["contrast"].to_numpy(), su, COL[s]))
        allv.append(d["contrast"].to_numpy())
    boxes(fig, g)
    fig.add_hline(y=0, line_dash="dot", line_color="grey")
    rng, n_out = zoom(allv)
    fig.update_yaxes(range=rng, title="absorption minus broken bid, 60 s consolidated mid markout (bp)")
    fig.update_layout(template="plotly_white", height=600, margin=dict(t=80, b=250), title="01 Per-event-day contrast at 60 s, by slice")
    caption(fig, tag + f"<br>Each point is one event-day with both kinds of firing (10 s window, ratio 1). {n_out} points outside the opening view; double-click to show all.")
    save(fig, "01_day_contrast_by_slice")

    # 02
    fig = make_subplots(rows=1, cols=2, shared_yaxes=True, subplot_titles=("H1", "H2"))
    allv = []
    for ci, s in enumerate(("H1", "H2"), start=1):
        g = []
        for h in A.HORIZONS:
            d = dc(sl[s](fi), A.MID[h])
            su = rep["contrast"][f"{s}_h{h}"]
            g.append((f"{h} s<br>n={su['n_event_days']}", d["contrast"].to_numpy(), su, COL[s]))
            allv.append(d["contrast"].to_numpy())
        boxes(fig, g, 1, ci, showlegend=(ci == 1))
    fig.add_hline(y=0, line_dash="dot", line_color="grey")
    rng, n_out = zoom(allv)
    fig.update_yaxes(range=rng, title_text="contrast (bp)", row=1, col=1)
    fig.update_layout(template="plotly_white", height=600, margin=dict(t=80, b=250), title="02 Contrast by horizon")
    caption(fig, tag + f"<br>n = event-days with both kinds and a label at that horizon. {n_out} points outside the opening view.")
    save(fig, "02_contrast_by_horizon")

    # 03
    fig = make_subplots(rows=1, cols=2, shared_yaxes=True, subplot_titles=("H1", "H2"))
    allv = []
    for ci, s in enumerate(("H1", "H2"), start=1):
        g = []
        for w in (5, 10, 30):
            for r in (0.5, 1.0, 2.0):
                cell = f"w{w}_r{r:g}"
                x = fi if (w, r) == (10, 1.0) else A.gates(A.firings(df, w, r), dead, w)
                d = dc(sl[s](x))
                su = rep["sweep"][cell][s]
                lab = f"{w}s x{r:g}{' *' if (w, r) == (10, 1.0) else ''}<br>n={su['n_event_days']}"
                g.append((lab, d["contrast"].to_numpy(), su, COL[s]))
                allv.append(d["contrast"].to_numpy())
        boxes(fig, g, 1, ci, showlegend=(ci == 1))
    fig.add_hline(y=0, line_dash="dot", line_color="grey")
    rng, n_out = zoom(allv)
    fig.update_yaxes(range=rng, title_text="contrast at 60 s (bp)", row=1, col=1)
    fig.update_layout(template="plotly_white", height=620, margin=dict(t=80, b=250), title="03 Null-parameter sweep: window x ratio (* = registered primary)")
    caption(fig, tag + f"<br>Every cell drawn; none chosen. {n_out} points outside the opening view.")
    save(fig, "03_sweep")

    # 04
    pl = A.gates(A.firings(df, 10, 1.0, shift_s=A.SHIFT_S), dead, 10)
    fig = make_subplots(rows=1, cols=2, shared_yaxes=True, subplot_titles=("H1", "H2"))
    allv = []
    for ci, s in enumerate(("H1", "H2"), start=1):
        x = sl[s](fi)
        dr = A.derange(x, A.MID[H], np.random.default_rng([A.SEED, 11, len(s)]))
        dr.loc[dr["kind"] == "absorb", A.MID[H]] += 30.0
        orc = x[~((x["kind"] == "absorb") & ~(x[A.MID[H]] >= 0))]
        g = []
        for lab, d, su in (("real", dc(x), rep["contrast"][f"{s}_h{H}"]), ("placebo<br>-900 s", dc(sl[s](pl)), rep["placebo_shift900"][s]),
                           ("deranged<br>+30", dc(dr), rep["planted30"][s]), ("oracle", dc(orc), rep["oracle"][s])):
            g.append((f"{lab}<br>n={su['n_event_days']}", d["contrast"].to_numpy(), su, COL[s]))
            allv.append(d["contrast"].to_numpy())
        boxes(fig, g, 1, ci, showlegend=(ci == 1))
    fig.add_hline(y=0, line_dash="dot", line_color="grey")
    fig.add_hline(y=30, line_dash="dash", line_color="#888", annotation_text="+30 planted")
    rng, n_out = zoom(allv)
    fig.update_yaxes(range=rng, title_text="contrast at 60 s (bp)", row=1, col=1)
    fig.update_layout(template="plotly_white", height=620, margin=dict(t=80, b=250), title="04 Controls")
    caption(fig, tag + "<br>Placebo: detection on the row 900 s earlier, outcome from the real row (decision rows tau..tau+1200 s). Deranged +30: labels shuffled within each "
            f"event-day, +30 bp added to absorption. Oracle: absorption firings whose own 60 s label is >= 0 (reads the future on purpose). {n_out} points outside view.")
    save(fig, "04_controls")

    # 05
    fig = make_subplots(rows=1, cols=2, shared_yaxes=True, subplot_titles=("H1", "H2"))
    xs = []
    for ci, s in enumerate(("H1", "H2"), start=1):
        a = sl[s](fi)
        a = a[a["passes"] & (a["kind"] == "absorb")]
        for lab, v, c in (("realised crossing round trip", a[A.CROSS[H]].dropna().to_numpy(), "#1f77b4"),
                          ("mid markout - 70.98 bp stack", (a[A.MID[H]] - A.STACK_BP).dropna().to_numpy(), "#ff7f0e")):
            v = np.sort(v)
            xs.append(v)
            fig.add_trace(go.Scatter(x=v, y=np.arange(1, len(v) + 1) / max(len(v), 1), mode="lines", line=dict(color=c, shape="hv"),
                                     name=f"{s} {lab} (n={len(v)}, {a['ticker'].nunique()} tickers)"), row=1, col=ci)
        fig.add_vline(x=0, line_dash="dot", line_color="grey", row=1, col=ci)
    rng, n_out = zoom(xs)
    fig.update_xaxes(range=rng, title_text="bp, 60 s")
    fig.update_yaxes(title_text="share of absorption firings at or below", row=1, col=1)
    fig.update_layout(template="plotly_white", height=600, margin=dict(t=150, b=250), title="05 Absorption firings: 60 s round trips (ECDF)", legend=dict(orientation="h", y=1.18, font=dict(size=10)))
    caption(fig, tag + f"<br>Crossing: buy at the ask 500 ms after the decision, sell at the bid 60 s later, no fees. {n_out} firings outside the opening view.")
    save(fig, "05_trading")

    # 06
    fig = go.Figure()
    for k, c in (("removed_venue", "#ff7f0e"), ("removed_halt", "#9467bd"), ("removed_book", "#8c564b"), ("kept", "#2ca02c")):
        xl, yv = [], []
        for s in sl:
            for kind in ("absorb", "broken"):
                xl.append(f"{s} {kind}")
                yv.append(rep["gates"][s][kind][k])
        fig.add_trace(go.Bar(x=xl, y=yv, name=k, marker_color=c, text=yv, textposition="outside"))
    fig.update_layout(barmode="group", template="plotly_white", height=560, margin=dict(t=80, b=250), title="06 Firings removed by each gate (counts)", yaxis_title="firings")
    caption(fig, tag + "<br>A firing can fail more than one gate, so the removed counts can overlap.")
    save(fig, "06_gates")

    # 07 (added after the read; exploratory)
    fig = make_subplots(rows=1, cols=3, shared_yaxes=True, subplot_titles=tuple(sl))
    allv = []
    for ci, s in enumerate(sl, start=1):
        d = dc(sl[s](fi))
        n = d["n_absorb"] + d["n_broken"]
        d["t"] = pd.qcut(n.rank(method="first"), 3, labels=["few", "mid", "many"])
        g = []
        for lab, gg in d.groupby("t", observed=True):
            g.append((f"{lab}<br>{len(gg)} d, med {int(n[gg.index].median())}", gg["contrast"].to_numpy(), None, COL[s]))
            allv.append(gg["contrast"].to_numpy())
        boxes(fig, g, 1, ci, showlegend=False)
    fig.add_hline(y=0, line_dash="dot", line_color="grey")
    rng, n_out = zoom(allv)
    fig.update_yaxes(range=rng, title_text="contrast at 60 s (bp)", row=1, col=1)
    fig.update_layout(template="plotly_white", height=600, margin=dict(t=80, b=250), title="07 (exploratory, added after the read) Contrast by firings per event-day")
    caption(fig, tag + f"<br>Not registered; no p-values. Terciles of (absorption + broken firings) per paired event-day. {n_out} points outside the opening view.")
    save(fig, "07_contrast_by_firings_per_day")
    print(sorted(p.name for p in OUT.glob("*.html")))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "mbo_absorption_pool")
