"""b_charts.py: Plotly standalone charts of agent B (one per file, shared offline plotly.min.js, n per level on every chart, intervals not just centres, no smoothing).
Reads artifacts/levels_B.csv, tests_B*.csv, controls_B_*.csv, b_calib_boot.csv. Run after b_report.py has written tests_B.csv.
Colours: Okabe-Ito, at most 3 slots per chart (exception: the sweep charts 09a/09b draw one line per axis, 12 colours) (develop #0072B2, check #D55E00, placebo / reference #999999); the project palette validator was not run, so no adjacent-pair claim is made."""
from __future__ import annotations

import textwrap

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

import b_data as D
import b_samples as S

ART = D.ART
CH = D.RES / "charts_B"
COL = {"dev": "#0072B2", "chk": "#D55E00", "ref": "#999999", "fs": "#009E73"}
CAP = "Sample: level-crossings frozen lists S1 (2020-22 develop) and S2 (2023 check), ask side, Nasdaq book only; regime labels stage 1 v1; B=1000 ticker-cluster bootstrap; 2024 not read, 2025 sealed. Config: config/regimes.json sha256 82ef0c70f9dd."
STAT_TITLE = {"S4": "S4 stall share, heavy minus empty (matched strata)", "S5": "S5(i) reach, high minus low tercile of ask size in the way / last-minute traded $ (as in the report)",
              "S5_matched": "S5(ii) reach, same contrast matched within deciles of last-minute traded $", "S5_abs": "S5(iii) reach, high minus low tercile of ask size in the way in absolute $", "S6": "S6 retest rate after a held break, heavy minus empty"}


def write(fig, name, caption, height=None):
    CH.mkdir(parents=True, exist_ok=True)
    caption = caption.replace("$", " USD")
    fig.update_layout(template="plotly_white", margin=dict(l=70, r=30, t=70, b=190))
    if height:
        fig.update_layout(height=height)
    fig.add_annotation(text="<br>".join(textwrap.wrap(caption + " " + CAP, 175)), xref="paper", yref="paper", x=0, y=-80.0 / (height or 700), showarrow=False, align="left",
                       font=dict(size=10), xanchor="left", yanchor="top")
    fig.write_html(CH / f"{name}.html", include_plotlyjs="directory", full_html=True)
    try:
        (CH / "png").mkdir(exist_ok=True)
        fig.write_image(CH / "png" / f"{name}.png", width=1200, height=int(fig.layout.height or 700), scale=1)
        return True
    except Exception as ex:  # noqa: BLE001
        print("PNG render failed", name, repr(ex)[:100])
        return False


def forest(L, key, num):
    d = L[(L.stat == key) & (~L.first_seen_only)].copy()
    axes = [a[0] for a in S.AXES]
    cats = []
    for ax in axes:
        for lv in S.AXIS[ax][4]:
            cats.append((ax, lv))
    fig = go.Figure()
    for sl, nm, c in (("develop 2020-22", "develop 2020-22", COL["dev"]), ("check 2023", "check 2023", COL["chk"])):
        dd = d[d.slice == sl]
        xs, ys, lo, hi, txt, sym = [], [], [], [], [], []
        for ax, lv in cats:
            r = dd[(dd.axis == ax) & (dd.level == lv)]
            if r.empty or not np.isfinite(r.estimate.iloc[0]):
                continue
            r = r.iloc[0]
            lab = f"{ax.split('_')[0]} {lv}"
            ys.append(lab)
            xs.append(r.estimate)
            lo.append(r.estimate - r.ci_lo)
            hi.append(r.ci_hi - r.estimate)
            txt.append(f"{ax} | {lv} | {sl}<br>n rows {int(r.n_rows)}, events {int(r.n_events)}, tickers {int(r.n_tickers)}; arms {int(r.n_arm1)} / {int(r.n_arm2)}<br>{r.eligibility}")
            sym.append("circle" if r.eligibility == "eligible" else "x")
        fig.add_trace(go.Scatter(x=xs, y=ys, mode="markers", name=nm, marker=dict(color=c, size=8, symbol=sym), error_x=dict(type="data", symmetric=False, array=hi, arrayminus=lo, thickness=1.2, color=c),
                                 text=txt, hoverinfo="text+x"))
    # n per level on the axis label (develop rows / tickers)
    ticks = []
    for ax, lv in cats:
        r = d[(d.slice == "develop 2020-22") & (d.axis == ax) & (d.level == lv)]
        r2 = d[(d.slice == "check 2023") & (d.axis == ax) & (d.level == lv)]
        n1 = int(r.n_rows.iloc[0]) if len(r) else 0
        t1 = int(r.n_tickers.iloc[0]) if len(r) else 0
        n2 = int(r2.n_rows.iloc[0]) if len(r2) else 0
        t2 = int(r2.n_tickers.iloc[0]) if len(r2) else 0
        ticks.append((f"{ax.split('_')[0]} {lv}", f"{ax.split('_')[0]} {lv}  [dev n={n1}/{t1}t; chk n={n2}/{t2}t]"))
    order = [t[0] for t in ticks]
    fig.update_yaxes(categoryorder="array", categoryarray=order[::-1], tickmode="array", tickvals=[t[0] for t in ticks], ticktext=[t[1] for t in ticks], tickfont=dict(size=9))
    fig.add_vline(x=0, line_dash="dot", line_color="#555")
    fig.update_layout(title=f"{num} Per-level estimates across the 12 axes: {STAT_TITLE[key]}", xaxis_title="estimate (difference of shares / rates, 95% ticker-clustered interval)", legend=dict(orientation="h", y=1.04))
    return write(fig, f"{num}_forest_{key}", f"Each point is one regime level (rows: sample rows in the level, t = tickers). 'x' markers = levels with fewer than 20 develop tickers (sign-check only, not in any test); rows missing = not estimable (arm < 5 rows). Per-level estimates are descriptive and are not tested individually.", height=1500)


def three_versions(L):
    d = L[(L.stat.isin(["S5", "S5_matched", "S5_abs"])) & (~L.first_seen_only) & (L.slice == "develop 2020-22")]
    cats = [(a[0], lv) for a in S.AXES for lv in a[4]]
    fig = go.Figure()
    names = {"S5": ("(i) as in the report", COL["dev"]), "S5_matched": ("(ii) matched on traded $", COL["fs"]), "S5_abs": ("(iii) absolute $", COL["chk"])}
    for k, (nm, c) in names.items():
        xs, ys, lo, hi, txt = [], [], [], [], []
        for ax, lv in cats:
            r = d[(d.stat == k) & (d.axis == ax) & (d.level == lv)]
            if r.empty or not np.isfinite(r.estimate.iloc[0]):
                continue
            r = r.iloc[0]
            ys.append(f"{ax.split('_')[0]} {lv}  [n={int(r.n_rows)}/{int(r.n_tickers)}t]")
            xs.append(r.estimate)
            lo.append(r.estimate - r.ci_lo)
            hi.append(r.ci_hi - r.estimate)
            txt.append(f"{k} {ax} {lv}: n {int(r.n_rows)}, tickers {int(r.n_tickers)}, {r.eligibility}")
        fig.add_trace(go.Scatter(x=xs, y=ys, mode="markers", name=nm, marker=dict(color=c, size=7), error_x=dict(type="data", symmetric=False, array=hi, arrayminus=lo, thickness=1, color=c), text=txt, hoverinfo="text+x"))
    fig.update_yaxes(autorange="reversed", tickfont=dict(size=9))
    fig.add_vline(x=0, line_dash="dot", line_color="#555")
    fig.update_layout(title="06 S5 reach gradient (high minus low tercile of ask size in the way) in three versions, every regime level, develop 2020-22", xaxis_title="P(reach within 600 s | high) minus P(reach | low), 95% ticker-clustered interval")
    return write(fig, "06_s5_three_versions", "Same levels, same rows, three definitions of the contrast: (i) ratio to last-minute traded $ (the report), (ii) the same ratio contrast compared within deciles of last-minute traded $, (iii) resting ask $ in the way without any denominator. n and tickers per level on the axis label (same rows in all three; arm sizes differ by version).", height=1500)


def tests_overview(T, perm=True):
    fig = go.Figure()
    for st, sym in (("S4", "circle"), ("S5", "square"), ("S6", "diamond")):
        d = T[T.stat == st]
        d = d[np.isfinite(d.p_boot_dev)]
        fig.add_trace(go.Scatter(x=d.p_boot_dev, y=d.p_perm_dev, mode="markers+text", name=st, marker=dict(symbol=sym, size=9), text=d.axis.str.split("_").str[0], textposition="top center", textfont=dict(size=8),
                                 hovertext=[f"{r.stat} {r.axis}: dev {r.develop_estimate:.3f}, p_boot {r.p_boot_dev:.3f}, p_perm {r.p_perm_dev:.3f}; levels {r.levels_eligible}" for r in d.itertuples()], hoverinfo="text"))
    fig.add_hline(y=0.10, line_dash="dot", line_color="#555")
    fig.add_vline(x=0.10, line_dash="dot", line_color="#555")
    fig.update_xaxes(type="log", title="p_boot_dev (percentile bootstrap of the heterogeneity statistic; floor 1/1001)", range=[-3.1, 0.05])
    fig.update_yaxes(type="log", title="p_perm_dev (ticker-block permutation null of |rho| or |difference|; floor 1/501)", range=[-2.8, 0.05])
    fig.update_layout(title="07 The 33 estimable develop tests: bootstrap p against permutation p (log axes, dotted lines at 0.10)")
    return write(fig, "07_p_boot_vs_p_perm", f"n = {int(np.isfinite(T.p_boot_dev).sum())} estimable tests (3 R10b rows are not estimable and absent). Each marker is one test (label = axis). A 3-level Spearman statistic takes only the values -1, -0.5, 0, 0.5, 1.")


def placebo_chart(PT, rec):
    pool = PT[PT.axis == "POOLED"]
    fig = go.Figure()
    keys = ["S4", "S5", "S5_matched", "S5_abs", "S6"]
    for mode, c, nm in (("same_ticker", COL["ref"], "placebo: other day of the same ticker (pre-registered; thin)"), ("cross_ticker", COL["fs"], "placebo: other ticker's day (extra)")):
        for k in keys:
            d = pool[(pool.stat == k) & (pool["mode"] == mode)]
            fig.add_trace(go.Box(y=d.est, x=[k] * len(d), name=nm, legendgroup=mode, showlegend=(k == "S4"), marker_color=c, boxpoints="all", jitter=0.5, offsetgroup=mode))
    fig.add_trace(go.Scatter(x=keys, y=[rec[k] for k in keys], mode="markers", name="real pooled develop estimate", marker=dict(color=COL["dev"], size=11, symbol="diamond"),
                             error_y=dict(type="data", symmetric=False, array=[rec[k + "_hi"] - rec[k] for k in keys], arrayminus=[rec[k] - rec[k + "_lo"] for k in keys])))
    fig.add_hline(y=0, line_dash="dot", line_color="#555")
    fig.update_layout(title="08 Negative control: pooled develop statistic, real versus 10 cross-day derangement draws (every draw plotted)", yaxis_title="statistic (difference)", boxmode="group")
    return write(fig, "08_placebo_pooled", "Placebo = the heaviness / path state of each develop row replaced by that of a different event-day (rank-matched), outcomes and regime labels kept. Same-ticker pairing is available for few rows (see report: rows without a donor are in neither arm); the cross-ticker version is an extra control. 10 draws each, B=200 for the placebo intervals.")


def sweep_chart(SW, keys, name, title, xlab, caption, logx):
    fig = make_subplots(rows=len(keys), cols=1, shared_xaxes=True, vertical_spacing=0.07, subplot_titles=[STAT_TITLE[k][:70] for k in keys])
    palette = ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#999999", "#F0E442", "#000000", "#882255", "#44AA99", "#117733"]
    for i, k in enumerate(keys, 1):
        for j, ax in enumerate([a[0] for a in S.AXES]):
            d = SW[(SW.stat == k) & (SW.axis == ax)].sort_values("param")
            d = d[np.isfinite(d.diff_ext)]
            if d.empty:
                continue
            fig.add_trace(go.Scatter(x=d.param, y=d.diff_ext, mode="markers+lines", name=ax.split("_")[0], legendgroup=ax, showlegend=(i == 1), line=dict(width=1, dash="dot", color=palette[j]), marker=dict(color=palette[j], size=6),
                                     text=[f"{ax} param {p}: {v:.3f}; n arm1 {a1}, arm2 {a2}" for p, v, a1, a2 in zip(d.param, d.diff_ext, d.n_arm1, d.n_arm2)], hoverinfo="text"), row=i, col=1)
        fig.add_hline(y=0, line_dash="dot", line_color="#555", row=i, col=1)
    if logx:
        fig.update_xaxes(type="log")
    fig.update_xaxes(title_text=xlab, row=len(keys), col=1)
    fig.update_yaxes(title_text="end-level difference")
    fig.update_layout(title=title, height=900 if len(keys) == 2 else 1100)
    return write(fig, name, caption, height=900 if len(keys) == 2 else 1150)


def positive_chart(PC):
    d = PC[PC.slice == "S1"]
    fig = go.Figure()
    for col, nm, c in (("rho_a_occupied", "(a) resting $ vs Nasdaq print $ at the exact price, occupied levels", COL["dev"]), ("rho_a_all", "(a) same, all levels incl. empty", COL["fs"]), ("rho_b_h1_vs_time_to_break", "(b) H1 vs time to break, occupied levels", COL["chk"])):
        ys = [f"{r.axis.split('_')[0]} {r.level} [n={int(r.n_a_occ) if col != 'rho_b_h1_vs_time_to_break' else int(r.n_b)}]" for r in d.itertuples()]
        fig.add_trace(go.Scatter(x=d[col], y=ys, mode="markers", name=nm, marker=dict(color=c, size=7), hovertext=[f"{r.axis} {r.level}: {getattr(r, col):.3f}, n_a_occ {r.n_a_occ}, n_b {r.n_b}, thin {r.thin}" for r in d.itertuples()], hoverinfo="text"))
    fig.update_yaxes(autorange="reversed", tickfont=dict(size=9))
    fig.add_vline(x=0, line_dash="dot", line_color="#555")
    fig.update_layout(title="10 Positive controls by regime level, develop 2020-22: Spearman rho (expected positive in every level)", xaxis_title="Spearman rho (no interval: rank correlation over thousands of rows; n on the label)")
    return write(fig, "10_positive_controls", "(a) resting $ at the level at contact - 0.5 s against Nasdaq print $ at that exact price in the 60 s after contact; (b) H1 against time from contact to break among breaks at occupied levels. Primary ask sample.", height=1500)


def blind_chart(CB, T):
    fig = go.Figure()
    fig.add_trace(go.Histogram(x=CB.p_boot, xbins=dict(start=0, end=1, size=0.05), name="p_boot, 40 label-permuted worlds (n = %d tests)" % int(CB.p_boot.notna().sum()), marker_color=COL["ref"], histnorm="probability"))
    real = T.p_boot_dev.dropna()
    fig.add_trace(go.Histogram(x=real, xbins=dict(start=0, end=1, size=0.05), name="p_boot, real labels (n = %d tests)" % len(real), marker_color=COL["dev"], histnorm="probability", opacity=0.6))
    fig.add_vline(x=0.10, line_dash="dot", line_color="#555")
    fig.update_layout(title="11 Blindness: distribution of the bootstrap p-value when regime labels are permuted across tickers (grey) and with the real labels (blue)", xaxis_title="p_boot_dev", yaxis_title="share of tests", barmode="overlay")
    return write(fig, "11_blindness_p_distribution", f"Grey: 40 worlds x up to 33 estimable tests, B=200 bootstrap each. Blue: the real 33 tests, B=1000. Under a calibrated p-value the grey histogram is flat at 0.05 per bin (0.10 below the dotted line). Share of shuffled tests with p < 0.10 = {float((CB.p_boot.dropna() < 0.10).mean()):.3f}.")
