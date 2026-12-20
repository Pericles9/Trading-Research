"""E2 charts (Plotly, standalone HTML, one chart per file, shared offline plotly.min.js in the charts folder). Reads e2_results.json and the decision-time tables."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go

sys.path.insert(0, str(Path(__file__).parent))
import e2_analyze as A   # noqa: E402

OUT = A.ART.parent / "e2_charts"
OUT.mkdir(parents=True, exist_ok=True)
R = json.load(open(A.ART / "e2_results.json"))
X = R["X"]
CUTS = R["cuts"]
COL = {"2020-22": "#1f77b4", "2020-22 first-seen": "#6baed6", "2023": "#d62728", "2023 first-seen": "#f4a582"}
NAME = {"minexc": "O_minexc", "rvratio": "O_rvratio", "spreadw": "O_spreadw"}
FILES = []


def save(fig, name):
    fig.write_html(OUT / f"{name}.html", include_plotlyjs="directory", full_html=True)
    FILES.append(name)


def layout(fig, title, x=None, y=None, h=520):
    fig.update_layout(title=dict(text=title, font=dict(size=14)), xaxis_title=x, yaxis_title=y, template="plotly_white", height=h, margin=dict(t=90, l=70, r=30, b=70),
                      legend=dict(orientation="h", y=-0.2))


def c01_distributions():
    for which, label in (("develop", "2020-22"), ("check", "2023")):
        tab = A.Tab(which)
        alarm = A.book_alarm(tab, X)
        for tid, nm, h in A.TESTS:
            o = tab.d[f"{nm}{h}"]
            ok = tab.valid & np.isfinite(o)
            val = -o if nm == "minexc" else o                       # adverse excursion in bp (positive); ratios as they are
            zero = (val <= 0) if nm == "minexc" else (val <= 0)
            pos = val[ok & ~zero]
            lo, hi = np.quantile(pos, 0.0005), pos.max()
            edges = np.logspace(np.log10(max(lo, 1e-3)), np.log10(hi), 60)
            fig = go.Figure()
            for lab, sel, color in (("alarm", ok & alarm, "#d62728"), ("no alarm", ok & ~alarm, "#1f77b4")):
                x = val[sel]
                nz = int((x <= 0).sum())
                cnt, _ = np.histogram(x[x > 0], bins=edges)
                p = cnt / len(x)
                xs = np.repeat(edges, 2)[1:-1]
                ys = np.repeat(p, 2)
                fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", line=dict(color=color, width=1.6), name=f"{lab} (n={len(x):,}; {nz / len(x):.1%} exactly {'0 bp' if nm == 'minexc' else '0'})"))
            cut = -CUTS[f"{nm}{h}"] if nm == "minexc" else CUTS[f"{nm}{h}"]
            fig.add_vline(x=cut, line_dash="dash", line_color="black", annotation_text=f"2020-22 worst-decile cut {cut:.3g}", annotation_position="top")
            fig.update_xaxes(type="log")
            fig.update_yaxes(type="log")
            xl = "adverse excursion = -O_minexc (bp, log axis)" if nm == "minexc" else f"{NAME[nm]} (ratio, log axis)"
            layout(fig, f"{tid} {NAME[nm]} h={h}s, {label}: share of lattice points per bin, alarm vs no alarm (n shown in legend; exact zeros counted in the legend, not plotted)<br><sup>No smoothing; 60 log bins; alarm = near-band depth down >= {X}% over 5 s</sup>",
                   xl, "share of points in the group per bin (log)")
            save(fig, f"e2_c01_{nm}_h{h}_{label}")


def interval_chart(rows, key, ci_key, title, name, ref=None, ylab=""):
    fig = go.Figure()
    d = pd.DataFrame(rows)
    for i, sl in enumerate(A.SLICES):
        s = d[d["slice"] == sl].sort_values("test")
        lo = [c[0] if isinstance(c, list) else np.nan for c in s[ci_key]]
        hi = [c[1] if isinstance(c, list) else np.nan for c in s[ci_key]]
        fig.add_trace(go.Scatter(x=[f"{t} {o} {h}s" for t, o, h in zip(s["test"], s["outcome"], s["h"])], y=s[key], mode="markers", marker=dict(color=COL[sl], size=9),
                                 error_y=dict(type="data", symmetric=False, array=np.array(hi) - s[key].to_numpy(), arrayminus=s[key].to_numpy() - np.array(lo), color=COL[sl]),
                                 name=sl, text=[f"n={n:,}; {c} tickers; {a:,} alarm pts" for n, c, a in zip(s["n"], s["n_clusters"], s["n_alarm_book"])], hovertemplate="%{x}<br>%{y:.4f}<br>%{text}<extra>" + sl + "</extra>",
                                 offsetgroup=sl))
    for v, lab in (ref or []):
        fig.add_hline(y=v, line_dash="dash", line_color="black", annotation_text=lab)
    layout(fig, title, "test", ylab, h=560)
    fig.update_xaxes(categoryorder="array", categoryarray=[f"{t} {o} {h}s" for t, o, h in [(a, b, c) for a, b, c in A.TESTS]])
    save(fig, name)


def c02_c03():
    rows = R["rows"]
    interval_chart(rows, "lift", "lift_ci", "AUC lift = AUC(book alarm) - AUC(trailing-volatility-only alarm at the same alarm rate); ticker-clustered 95% intervals; pre-registered line 0.02<br><sup>n per point in hover (points, tickers, alarm points)</sup>",
                   "e2_c02_auc_lift", [(0.02, "0.02 (pre-registered)"), (0.0, "0")], "AUC lift")
    interval_chart(rows, "diff", "diff_ci", "Tail-probability difference: P(worst decile | alarm) - P(worst decile | no alarm); ticker-clustered 95% intervals<br><sup>n per point in hover</sup>",
                   "e2_c03_tail_difference", [(0.0, "0")], "probability difference")
    interval_chart(rows, "auc_book_vs_half", "auc_book_vs_half_ci", "AUC of the book alarm alone minus 0.5 (chance); ticker-clustered 95% intervals",
                   "e2_c04_book_alarm_auc_vs_chance", [(0.0, "chance")], "AUC - 0.5")
    fig = go.Figure()
    d = pd.DataFrame(rows)
    for who, key, cik, color in (("book alarm", "auc_book", "auc_book_ci", "#d62728"), ("trailing-vol alarm (same rate)", "auc_vol", "auc_vol_ci", "#1f77b4")):
        s = d[d["slice"] == "2023"].sort_values("test")
        lo = np.array([c[0] for c in s[cik]]); hi = np.array([c[1] for c in s[cik]])
        fig.add_trace(go.Scatter(x=[f"{t} {o} {h}s" for t, o, h in zip(s["test"], s["outcome"], s["h"])], y=s[key], mode="markers", marker=dict(color=color, size=9),
                                 error_y=dict(type="data", symmetric=False, array=hi - s[key].to_numpy(), arrayminus=s[key].to_numpy() - lo, color=color), name=who,
                                 text=[f"n={n:,}; {c} tickers; {a:,} alarm pts" for n, c, a in zip(s["n"], s["n_clusters"], s["n_alarm_book"])]))
    fig.add_hline(y=0.5, line_dash="dash", line_color="black", annotation_text="chance")
    layout(fig, "2023: AUC of each alarm for 'outcome in its worst decile' (the two ingredients of the lift)<br><sup>trailing volatility is anti-predictive for O_rvratio because it sits in that ratio's denominator</sup>", "test", "AUC")
    save(fig, "e2_c05_auc_book_vs_vol_2023")


def c06_calibration():
    X_ = X
    fig = go.Figure()
    for which, label in (("develop", "2020-22"), ("check", "2023")):
        tab = A.Tab(which)
        alarm = A.book_alarm(tab, X_)
        v = tab.valid.reshape(tab.n_ev, A.NLAT).sum(1)
        a = alarm.reshape(tab.n_ev, A.NLAT).sum(1)
        ok = v >= 100
        rate = a[ok] / v[ok]
        fig.add_trace(go.Histogram(x=rate, xbins=dict(start=0, end=0.4, size=0.01), name=f"{label}: {ok.sum()} event-days with >= 100 valid points (of {tab.n_ev}); pooled rate {alarm.sum() / tab.valid.sum():.2%}", opacity=0.6,
                                   marker_color=COL[label], histnorm=""))
    fig.add_vline(x=0.05, line_dash="dash", line_color="black", annotation_text="5% target")
    fig.update_layout(barmode="overlay")
    layout(fig, f"Alarm-rate calibration: per event-day alarm rate (alarm = near-band depth down >= {X_}% over 5 s; X frozen on 2020-22)", "alarm rate of the event-day", "event-days (count)")
    save(fig, "e2_c06_alarm_rate_by_event_day")
    fig = go.Figure()
    for which, label in (("develop", "2020-22"), ("check", "2023")):
        tab = A.Tab(which)
        alarm = A.book_alarm(tab, X_)
        half = (tab.k // 180)                                          # 30-minute bins
        vv = np.bincount(half[tab.valid], minlength=13)
        aa = np.bincount(half[alarm], minlength=13)
        x = [f"{9 + (30 + 30 * i) // 60:02d}:{(30 + 30 * i) % 60:02d}" for i in range(13)]
        fig.add_trace(go.Bar(x=x, y=aa / np.maximum(vv, 1), name=label, marker_color=COL[label], text=[f"n={v:,}" for v in vv], textposition="outside"))
    fig.add_hline(y=0.05, line_dash="dash", line_color="black", annotation_text="5% target")
    fig.update_layout(barmode="group")
    layout(fig, "Alarm rate by time of day (30-minute bins; n valid lattice points per bar)", "bin start (ET)", "alarm rate")
    save(fig, "e2_c07_alarm_rate_by_time_of_day")


def c08_controls():
    c = pd.DataFrame(R["controls"])
    real = pd.DataFrame(R["rows"])
    for sl in ("2020-22", "2023"):
        fig = go.Figure()
        for kind, color in (("time-shift placebo", "#2ca02c"), ("blind (other event's book, same clock time)", "#9467bd")):
            s = c[(c["slice"] == sl) & (c["kind"] == kind)]
            fig.add_trace(go.Box(x=[f"{t}" for t in s["test"]], y=s["auc"], name=f"{kind} (50 repetitions)", marker_color=color, boxpoints="all", jitter=0.4, pointpos=0, marker_size=3))
        r = real[real["slice"] == sl].sort_values("test")
        lo = np.array([c_[0] for c_ in r["auc_book_vs_half_ci"]]) + 0.5; hi = np.array([c_[1] for c_ in r["auc_book_vs_half_ci"]]) + 0.5
        fig.add_trace(go.Scatter(x=list(r["test"]), y=r["auc_book"], mode="markers", marker=dict(color="#d62728", size=11, symbol="diamond"),
                                 error_y=dict(type="data", symmetric=False, array=hi - r["auc_book"].to_numpy(), arrayminus=r["auc_book"].to_numpy() - lo, color="#d62728"), name="real book alarm (ticker-clustered 95%)"))
        fig.add_hline(y=0.5, line_dash="dash", line_color="black")
        layout(fig, f"{sl}: AUC for 'worst decile' of the real alarm vs the time-shift placebo and the blindness control (each of 50 repetitions a point; n per test in the report table)<br>"
                    f"<sup>placebo/blind alarm rates are about 3-4% because a shifted or borrowed alarm falls on points the gate removed</sup>", "test", "AUC of the alarm against the event")
        fig.update_layout(boxmode="group")
        save(fig, f"e2_c08_controls_{sl}")
    pos = pd.DataFrame(R["positive"])
    fig = go.Figure()
    for sl in A.SLICES:
        s = pos[pos["slice"] == sl].sort_values("test")
        if not len(s):
            continue
        lo = np.array([c_[0] for c_ in s["auc_ci"]]); hi = np.array([c_[1] for c_ in s["auc_ci"]])
        fig.add_trace(go.Scatter(x=[f"{t} O_spreadw {h}s" for t, h in zip(s["test"], s["h"])], y=s["auc"], mode="markers", marker=dict(color=COL[sl], size=9),
                                 error_y=dict(type="data", symmetric=False, array=hi - s["auc"].to_numpy(), arrayminus=s["auc"].to_numpy() - lo, color=COL[sl]), name=sl,
                                 text=[f"n={n:,}; {k} tickers; {a:,} alarm pts" for n, k, a in zip(s["n"], s["n_clusters"], s["n_alarm"])]))
    fig.add_hline(y=0.5, line_dash="dash", line_color="black", annotation_text="chance")
    layout(fig, "Positive control: spread-widening alarm (spread doubled in 5 s) against O_spreadw worst decile; AUC with ticker-clustered 95% intervals", "test", "AUC")
    save(fig, "e2_c09_positive_control_spread_alarm")


def c10_magnitude():
    m = pd.DataFrame(R["magnitude"])
    fig = go.Figure()
    for sl in A.SLICES:
        s = m[m["slice"] == sl].sort_values("h")
        lo = np.array([c_[0] for c_ in s["mean_diff_ci"]]); hi = np.array([c_[1] for c_ in s["mean_diff_ci"]])
        fig.add_trace(go.Scatter(x=[f"h={h}s" for h in s["h"]], y=s["mean_diff_alarm_minus_no"], mode="markers", marker=dict(color=COL[sl], size=9),
                                 error_y=dict(type="data", symmetric=False, array=hi - s["mean_diff_alarm_minus_no"].to_numpy(), arrayminus=s["mean_diff_alarm_minus_no"].to_numpy() - lo, color=COL[sl]), name=sl,
                                 text=[f"n alarm={a:,}; n no alarm={b:,}; {k} tickers" for a, b, k in zip(s["n_alarm"], s["n_noalarm"], s["n_clusters"])]))
    fig.add_hline(y=0, line_color="black")
    fig.add_hline(y=-71, line_dash="dash", line_color="grey", annotation_text="-71 bp round-trip stack of record")
    fig.add_hline(y=-50, line_dash="dot", line_color="grey", annotation_text="-50 bp median quoted spread")
    layout(fig, "Mean O_minexc (bp), thinning alarm minus no alarm, beside the cost floor; ticker-clustered 95% intervals<br><sup>risk magnitude only: nothing here is a timing signal or a stand-aside rule</sup>", "horizon", "mean difference of the lowest mid over the next h s (bp)", h=520)
    save(fig, "e2_c10_minexc_mean_difference_vs_cost_floor")
    fig = go.Figure()
    for sl in ("2020-22", "2023"):
        s = m[m["slice"] == sl].sort_values("h")
        for g, color, dash in (("alarm", "#d62728", "solid"), ("noalarm", "#1f77b4", "solid"), ("volalarm", "#2ca02c", "solid")):
            fig.add_trace(go.Bar(x=[f"{sl} h={h}s" for h in s["h"]], y=s[f"p10_{g}"], name={"alarm": "book alarm", "noalarm": "no book alarm", "volalarm": "same-rate vol alarm"}[g], marker_color=color,
                                 text=[f"n={n:,}" for n in s[f"n_{g}"]], textposition="outside", legendgroup=g, showlegend=(sl == "2020-22")))
    layout(fig, "10th percentile of O_minexc (bp) by group (n above bars)", "slice and horizon", "10th percentile of the lowest mid (bp)")
    fig.update_layout(barmode="group")
    save(fig, "e2_c11_minexc_p10_by_group")


if __name__ == "__main__":
    c01_distributions()
    c02_c03()
    c06_calibration()
    c08_controls()
    c10_magnitude()
    json.dump(FILES, open(OUT / "e2_chart_index.json", "w"), indent=1)
    print(len(FILES), "charts")
