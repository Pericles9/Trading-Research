"""Bid absorption by regime: charts (Plotly, standalone HTML, one chart per file, shared offline plotly.min.js in results/databento_mbo/absorption/regimes/charts/).

Chart contract, written before any regime outcome was read:

| # | File | Question | Encoding | n shown | Looks like this if wrong |
|---|------|----------|----------|---------|--------------------------|
| 01-12 | charts/NN_level_<axis>.html | Does the absorption-minus-broken 60 s contrast differ across this axis's levels, the same way in H1, H2 and H2 first-seen? | x = level, panels = slice, box + every paired event-day's contrast as a point; diamond = event-day fixed-effect contrast with ticker 95% CI | event-days, tickers and firings per level in the x label | levels overlap with CIs straddling one another, or H1 and H2 order the levels differently |
| 13 | charts/13_replication.html | For each axis, does the H1-chosen extreme pair keep its sign and clear 0 on H2? | x = axis, y = pair difference (bp), point + ticker 95% CI per slice | level pair named in the x label; per-slice n in hover | H2 intervals straddle 0 for every axis |
| 14 | charts/14_shuffle_null.html | How many axes 'replicate' when regime labels are shuffled, against the real count? | histogram of replicating axes over 200 shuffle runs; vertical line = real count; placebo count in caption | runs on the y axis | the real count sits inside the shuffle histogram |
| 15 | charts/15_trading_by_level.html | Is there any regime level where buying after an absorption firing and selling 60 s later makes money? | y = axis|level, x = realised crossing round trip (bp), horizontal box + points per half; mean and ticker 95% CI marker | firings and tickers per level in hover and the label | every level's box and CI sit below 0 |
| 16 | charts/16_joint_trend_offhigh.html | Does the contrast differ across trend x distance-below-high cells (descriptive)? | heatmap of the fixed-effect contrast per cell, text = mean [CI] and n days, panels = H1, H2 | n days per cell in the text | no consistent pattern across H1 and H2 |
| 17 | charts/17_controls.html | Do the planted +30 bp (on 'rising') and the 2 s lag behave as built? | point + CI per level: real, planted, lag 2 s, for A1-A3 | n days per point in hover | planted not recovered at +30 on 'rising'; lag reorders levels |

Captions state the sample, the filters and both config hashes. Heavy tails: the opening y range is the 1st-99th percentile, every point stays in the figure.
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
import charts as C     # noqa: E402
import regimes as R    # noqa: E402

OUT = R.OUT / "charts"
SL = ("H1", "H2", "H2_first_seen")


def esc(t):
    return str(t).replace("<", "&lt;").replace(">", "&gt;").replace("$", "&#36;")


def save(fig, name):
    fig.update_xaxes(tickangle=0, tickfont=dict(size=10))
    fig.write_html(OUT / f"{name}.html", include_plotlyjs="directory", full_html=True)


def ci_marker(fig, x, s, name, color, showlegend, row=None, col=None, hover=None):
    if not s or s.get("mean") is None:
        return
    kw = dict(row=row, col=col) if row else {}
    fig.add_trace(go.Scatter(x=[x], y=[s["mean"]], mode="markers", marker=dict(symbol="diamond", size=11, color=color),
                             error_y=dict(type="data", symmetric=False, array=[s["hi"] - s["mean"]], arrayminus=[s["mean"] - s["lo"]], thickness=2, width=8),
                             name=name, showlegend=showlegend, hovertext=hover), **kw)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for f in OUT.glob("*.html"):
        f.unlink()
    rep = json.loads((R.OUT / "regimes.json").read_text(encoding="utf-8"))
    fi = pd.read_parquet(R.OUT / "firings_labelled.parquet")
    k = fi[fi["passes"] & fi[R.Y].notna()]
    sl = R.slices(k)
    tag = (f"pool: 2023 Nasdaq-book event-days (results/databento_mbo/absorption/pool.json); datasets mbo_absorption_pool + mbo_absorption_regime_pool; "
           f"registration {A.CONFIG_SHA}, regime registration {R.CONFIG_SHA}; firings 0-1800 s after the +30% crossing, 10 s window, ratio 1, lag 500 ms; "
           f"gates: valid Nasdaq book, Nasdaq mid within 1% of consolidated, no halt. Tercile cuts from H1 firings without outcomes.")
    family = [a for a in R.AXES if a not in rep["dropped_axes_coverage"]]

    # 01-12
    for i, a in enumerate(family, start=1):
        levels = R.AXES[a][1]
        fig = make_subplots(rows=1, cols=3, shared_yaxes=True, subplot_titles=SL)
        allv = []
        for ci, s in enumerate(SL, start=1):
            g = []
            for lv in levels:
                pdd = R._per_day(sl[s][sl[s][a] == lv], R.Y)
                t = rep["levels"][a][s][lv]
                cd = t["C_day"]["mean"]
                lab = f"{esc(lv)}<br>{t['n_days']} d, {t['n_tickers']} t<br>{t['n_absorb']}/{t['n_broken']} f"
                g.append((lab, pdd["d"].to_numpy(), t["C_fe"], C.COL[s]))
                allv.append(pdd["d"].to_numpy())
            C.boxes(fig, g, 1, ci, showlegend=(ci == 1))
        fig.add_hline(y=0, line_dash="dot", line_color="grey")
        rng, n_out = C.zoom(allv)
        fig.update_yaxes(range=rng, title_text="absorption minus broken, 60 s mid markout (bp)", row=1, col=1)
        rule = rep["heterogeneity"][a]
        fig.update_layout(template="plotly_white", height=650, margin=dict(t=90, b=270),
                          title=f"{i:02d} {a}: contrast by level (diamond = event-day fixed-effect weight)<br><sup>H1-chosen pair {esc(rule.get('pair_hi_lo'))}; "
                                f"replicates on H2: {rule.get('replicates')}</sup>")
        C.caption(fig, tag + f"<br>Points: each paired event-day's unweighted contrast inside the level (d = days, t = tickers, f = absorption/broken firings). "
                             f"{n_out} points outside the opening view.")
        save(fig, f"{i:02d}_level_{a}")

    # 13
    fig = go.Figure()
    for s in SL:
        xs, ys, lo, hi = [], [], [], []
        for a in family:
            r = rep["heterogeneity"][a]
            if not r.get("pair_hi_lo") or r[s]["diff"] is None:
                continue
            xs.append(f"{a.split('_')[0]}<br>{esc(r['pair_hi_lo'][0])}<br>minus<br>{esc(r['pair_hi_lo'][1])}")
            ys.append(r[s]["diff"]); lo.append(r[s]["diff"] - r[s]["lo"]); hi.append(r[s]["hi"] - r[s]["diff"])
        fig.add_trace(go.Scatter(x=xs, y=ys, mode="markers", name=s, marker=dict(size=10, color=C.COL[s]),
                                 error_y=dict(type="data", symmetric=False, array=hi, arrayminus=lo, thickness=2, width=6)))
    fig.add_hline(y=0, line_dash="dot", line_color="grey")
    fig.update_layout(template="plotly_white", height=760, margin=dict(t=80, b=380), scattermode="group",
                      title=f"13 H1-chosen extreme-pair difference per axis, and its replication ({rep['n_replicating_axes']} of {len(family)} axes replicate)",
                      yaxis_title="difference in fixed-effect contrast, higher minus lower H1 level (bp)")
    cap13 = (tag + "<br>A1 trend, A2 off high, A3 activity, A4 volatility, A5 attention, A6 session, A7 since crossing, A8 price, A9 spread, A10 Nasdaq share, A11 prior halt, A12 firings so far today. Pair chosen on H1 (largest |difference|), so H1 is biased away from 0 by construction; H2 and H2 first-seen are the test.")
    fig.add_annotation(text=C.wrap(cap13), xref="paper", yref="paper", x=0, y=-0.62, showarrow=False, align="left", font=dict(size=10), xanchor="left")
    save(fig, "13_replication")

    # 14
    sh = rep["control_label_shuffle"]
    fig = go.Figure(go.Histogram(x=sh["counts"], xbins=dict(start=-0.5, end=len(family) + 0.5, size=1), marker_color="#888", name="shuffled labels"))
    fig.add_vline(x=rep["n_replicating_axes"], line_color="black", line_width=3, annotation_text=f"real: {rep['n_replicating_axes']}")
    fig.update_layout(template="plotly_white", height=550, margin=dict(t=80, b=230), title="14 Axes that 'replicate' with shuffled regime labels (200 runs) vs real",
                      xaxis_title="axes replicating", yaxis_title="runs")
    C.caption(fig, tag + f"<br>Shuffle: mean {sh['mean_replicating']:.2f}, 95th percentile {sh['p95']:.0f}, runs with any {sh['share_runs_with_any']:.2f}. "
                         f"900 s time-shift placebo: {rep['control_placebo900']['n_replicating']} axes replicate.")
    save(fig, "14_shuffle_null")

    # 15
    ab = fi[fi["passes"] & (fi["kind"] == "absorb")]
    asl = R.slices(ab)
    fig = go.Figure()
    allv, shown = [], set()
    for s in ("H1", "H2"):
        for a in family:
            for lv in R.AXES[a][1]:
                v = asl[s].loc[asl[s][a] == lv, A.CROSS[A.PRIMARY_H]].dropna().to_numpy()
                t = rep["trading"][f"{a}|{lv}"][s]["cross"]
                lab = f"{a} | {esc(lv)}"
                fig.add_trace(go.Box(x=v, y=[lab] * len(v), name=s, orientation="h", boxpoints="outliers", marker=dict(size=2, color=C.COL[s]), line=dict(color=C.COL[s]),
                                     legendgroup=s, showlegend=s not in shown, offsetgroup=s,
                                     hovertext=f"{s} {lab}: n={t.get('n_firings')} firings, {t.get('n_tickers')} tickers, mean {t.get('mean')}"))
                shown.add(s)
                allv.append(v)
    fig.add_vline(x=0, line_dash="dot", line_color="black")
    rng, n_out = C.zoom(allv)
    fig.update_xaxes(range=rng, title_text="buy at the ask 500 ms after the decision, sell at the bid 60 s later (bp, no fees)")
    fig.update_layout(template="plotly_white", height=1900, boxmode="group", margin=dict(t=80, b=200, l=260),
                      title=f"15 Absorption firings' 60 s round trip by regime level ({rep['n_trading_pass_levels']} levels pass the trading gate)")
    C.caption(fig, tag + f"<br>Boxes show quartiles; points are outliers only (every firing is in the box statistics). {n_out} firings outside the opening view.")
    save(fig, "15_trading_by_level")

    # 16
    l1, l2 = R.AXES["A1_trend"][1], R.AXES["A2_off_high"][1]
    fig = make_subplots(rows=1, cols=2, subplot_titles=("H1", "H2"))
    for ci, s in enumerate(("H1", "H2"), start=1):
        z, txt = [], []
        for a2 in l2:
            zr, tr = [], []
            for a1 in l1:
                c = rep["joint_A1_A2"][f"{s}|{a1}|{a2}"]
                m = c["C_fe"]["mean"]
                zr.append(m)
                tr.append("n/a" if m is None else f"{m:+.1f}<br>[{c['C_fe']['lo']:+.0f}, {c['C_fe']['hi']:+.0f}]<br>{c['n_days']} d")
            z.append(zr); txt.append(tr)
        fig.add_trace(go.Heatmap(z=z, x=list(l1), y=list(l2), text=txt, texttemplate="%{text}", colorscale="RdBu", zmid=0, zmin=-80, zmax=80,
                                 showscale=(ci == 2), colorbar=dict(title="bp")), row=1, col=ci)
    fig.update_xaxes(title_text="5-minute trend (A1)")
    fig.update_yaxes(title_text="distance below the day's high (A2)", row=1, col=1)
    fig.update_layout(template="plotly_white", height=600, margin=dict(t=80, b=230), title="16 Contrast by trend x distance below the high (descriptive)")
    C.caption(fig, tag + "<br>Cell = event-day fixed-effect contrast at 60 s with ticker 95% CI and paired event-days; descriptive, decides nothing.")
    save(fig, "16_joint_trend_offhigh")

    # 17
    fig = make_subplots(rows=1, cols=3, subplot_titles=("A1_trend", "A2_off_high", "A3_activity"), shared_yaxes=True)
    for ci, a in enumerate(("A1_trend", "A2_off_high", "A3_activity"), start=1):
        for s, colr in (("H1", C.COL["H1"]), ("H2", C.COL["H2"])):
            for src, sym, lev in (("real", "diamond", rep["levels"][a][s]), ("lag 2 s", "circle-open", rep["control_lag2000"]["levels"][a][s]),
                                  ("planted +30 on rising", "x", rep["control_planted_rising30"]["levels"][s] if a == "A1_trend" else None)):
                if lev is None:
                    continue
                for lv in R.AXES[a][1]:
                    t = lev[lv]["C_fe"]
                    if t["mean"] is None:
                        continue
                    fig.add_trace(go.Scatter(x=[f"{lv}<br>{s}"], y=[t["mean"]], mode="markers", marker=dict(symbol=sym, size=10, color=colr),
                                             error_y=dict(type="data", symmetric=False, array=[t["hi"] - t["mean"]], arrayminus=[t["mean"] - t["lo"]]),
                                             name=f"{src}", legendgroup=src, showlegend=False, hovertext=f"{src}, {s}, {lv}: {lev[lv]['n_days']} event-days"),
                                  row=1, col=ci)
    for src, sym in (("real", "diamond"), ("lag 2 s", "circle-open"), ("planted +30 on rising", "x")):
        fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers", marker=dict(symbol=sym, size=10, color="black"), name=src))
    fig.add_hline(y=0, line_dash="dot", line_color="grey")
    fig.update_yaxes(title_text="fixed-effect contrast at 60 s (bp)", row=1, col=1)
    fig.update_layout(template="plotly_white", height=600, margin=dict(t=110, b=250), scattermode="group", legend=dict(orientation="h", y=1.15),
                      title="17 Controls: planted +30 bp on 'rising' (deranged kinds), and the 2 s lag")
    C.caption(fig, tag + f"<br>Planted recovered: {rep['control_planted_rising30']['recovered']}.")
    save(fig, "17_controls")
    print(sorted(p.name for p in OUT.glob("*.html")))


if __name__ == "__main__":
    main()
