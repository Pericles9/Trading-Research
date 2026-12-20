"""E1 charts (Plotly standalone HTML, one chart per file, shared offline plotly.min.js in the folder). Contract table: results/databento_mbo/book_cost_risk/REPORT_E1.md section 11."""
from __future__ import annotations

import shutil
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

warnings.filterwarnings("ignore")
sys.dont_write_bytecode = True
ART = Path("E:/Trading Research/results/databento_mbo/book_cost_risk/e1_artifacts")
CH = Path("E:/Trading Research/results/databento_mbo/book_cost_risk/e1_charts")
TESTS = ["C_half_h10", "C_half_h60", "C_walk5k_h10", "C_walk5k_h60", "C_walk20k_h10", "C_walk20k_h60"]
BLUE, ORANGE, GREEN, GREY = "#0072B2", "#E69F00", "#009E73", "#999999"
CAP = "Sample: spine momentum event-days, 2020-22 (298 event-days, 258 tickers) and 2023 (120, 112); 10 s lattice, regular session, gates G1 and G2 (plan section 4); Nasdaq-only walk; intervals are ticker-cluster bootstrap 95%. Plan: results/databento_mbo/book_cost_risk/e1_PLAN.md; config book_cost_risk.json (pre-registration of 2026-12-16)."


def save(fig, name, caption):
    fig.update_layout(template="plotly_white", margin=dict(l=70, r=30, t=70, b=200),
                      annotations=list(fig.layout.annotations) + [dict(text=caption, xref="paper", yref="paper", x=0, y=-0.36, showarrow=False, xanchor="left", yanchor="top", font=dict(size=10), align="left")])
    fig.write_html(CH / name, include_plotlyjs="directory", full_html=True)


def calib():
    from research.databento_mbo.resting_orders import stats as ST
    for t in TESTS:
        p = pd.read_parquet(ART / f"e1_pred_check_{t}.parquet")
        fig = go.Figure()
        rng = np.random.default_rng(1)
        s = p.sample(min(20000, len(p)), random_state=1)
        s = s[(s.y > 0) & (s.pf > 0)]
        fig.add_trace(go.Scattergl(x=s.pf, y=s.y, mode="markers", marker=dict(size=2, color=GREY, opacity=0.15), name=f"raw rows (random 20,000 of n={len(p):,}; non-positive values not drawable on a log axis)"))
        for lab, col, colr in (("baseline + candidate terms", "pf", BLUE), ("baseline only", "pb", ORANGE)):
            b = ST.bin_means(p[col].to_numpy(), p["y"].to_numpy(), p["ticker"].to_numpy(), q=10)
            b = b.dropna(subset=["rate"])
            fig.add_trace(go.Scatter(x=b["x_med"], y=b["rate"], mode="markers", marker=dict(size=9, color=colr),
                                     error_y=dict(type="data", symmetric=False, array=(b["hi"] - b["rate"]).to_numpy(), arrayminus=(b["rate"] - b["lo"]).to_numpy()), name=f"decile mean realised, {lab}",
                                     text=[f"n={int(n):,} rows, {int(k)} tickers" for n, k in zip(b["n_rows"], b["n_tickers"])], hovertemplate="predicted (bin median) %{x:.1f} bp<br>realised mean %{y:.1f} bp<br>%{text}<extra></extra>"))
        fig.add_trace(go.Scatter(x=[1, 5000], y=[1, 5000], mode="lines", line=dict(color="black", dash="dot"), name="realised = predicted"))
        for v, lab in ((71, "71 bp stack of record"), (50, "about 50 bp median quoted spread")):
            fig.add_trace(go.Scatter(x=[1, 5000], y=[v, v], mode="lines", line=dict(color=GREEN, dash="dash", width=1), name=lab))
        fig.update_xaxes(type="log", range=[0, 3.9], title="model-predicted cost (bp), 2023 rows, predictions fitted on 2020-22 (axes open on 1-8,000 bp; every point stays in the figure, double-click to autorange)")
        fig.update_yaxes(type="log", range=[0, 3.9], title="realised cost (bp), decile mean (95% CI)")
        fig.update_layout(legend=dict(orientation="h", y=-0.15), title=f"01 {t}: predicted vs realised cost, 2023 (n = {len(p):,} rows, {p.ticker.nunique()} tickers; n per decile in hover)")
        save(fig, f"01_calibration_{t}.html", CAP)


def forest(col, name, title, xtitle, ref=None, slices=("develop_oof", "develop_oof_first_seen", "check_2023", "check_2023_first_seen")):
    r = pd.read_csv(ART / "e1_results_all.csv")
    fig = go.Figure()
    colors = {"develop_oof": GREY, "develop_oof_first_seen": ORANGE, "check_2023": BLUE, "check_2023_first_seen": GREEN}
    labels = {"develop_oof": "2020-22 out-of-fold", "develop_oof_first_seen": "2020-22 out-of-fold, first-seen tickers", "check_2023": "2023", "check_2023_first_seen": "2023 first-seen tickers (12 tickers: sign check only)"}
    for sl in slices:
        x = [r[(r.tag == f"{t}|primary") & (r.slice == sl)].iloc[0] for t in TESTS]
        fig.add_trace(go.Scatter(y=TESTS, x=[v[col] for v in x], mode="markers", marker=dict(size=9, color=colors[sl]), name=labels[sl],
                                 error_x=dict(type="data", symmetric=False, array=[v[col + "_hi"] - v[col] for v in x], arrayminus=[v[col] - v[col + "_lo"] for v in x]),
                                 text=[f"n={int(v.n):,} rows, {int(v.tickers)} tickers" for v in x], hovertemplate="%{y}<br>%{x:.4f}<br>%{text}<extra></extra>"))
    if ref is not None:
        fig.add_vline(x=ref, line=dict(color="red", dash="dash"), annotation_text=f"{ref} (pre-registered line)")
    fig.add_vline(x=0, line=dict(color="black", width=1))
    fig.update_yaxes(autorange="reversed", title="test")
    fig.update_xaxes(title=xtitle)
    fig.update_layout(title=title)
    save(fig, name, CAP)


def controls():
    r = pd.read_csv(ART / "e1_results_all.csv")
    fig = go.Figure()
    for lab, tagf, colr, off in (("candidate terms (primary)", lambda t: f"{t}|primary", BLUE, 0.0),
                                 ("placebo: same ticker, other day", lambda t: f"{t}|negctl_same_ticker_other_day|placebo_terms", ORANGE, 0.0),
                                 ("placebo: other ticker's day", lambda t: f"{t}|negctl_cross_ticker|placebo_terms", GREEN, 0.0)):
        x = [r[(r.tag == tagf(t)) & (r.slice == "check_2023")].iloc[0] for t in TESTS]
        fig.add_trace(go.Scatter(y=TESTS, x=[v.dr2 for v in x], mode="markers", marker=dict(size=9, color=colr), name=lab,
                                 error_x=dict(type="data", symmetric=False, array=[v.dr2_hi - v.dr2 for v in x], arrayminus=[v.dr2 - v.dr2_lo for v in x]),
                                 text=[f"n={int(v.n):,} rows, {int(v.tickers)} tickers" for v in x], hovertemplate="%{y}<br>dR2 %{x:.4f}<br>%{text}<extra></extra>"))
    fig.add_vline(x=0, line=dict(color="black", width=1)); fig.add_vline(x=0.02, line=dict(color="red", dash="dash"), annotation_text="0.02")
    fig.update_yaxes(autorange="reversed"); fig.update_xaxes(title="dR2 on 2023 (placebo rows: same-ticker placebo has only 7-8 tickers)")
    fig.update_layout(title="03 Negative control on 2023: candidate terms against placebo candidate terms")
    save(fig, "03_negative_control_2023.html", CAP)
    fig = go.Figure()
    for sl, colr in (("develop_oof", GREY), ("check_2023", BLUE), ("develop_oof_first_seen", ORANGE), ("check_2023_first_seen", GREEN)):
        x = [r[(r.tag == f"{t}|positive_control_lndepth2") & (r.slice == sl)].iloc[0] for t in TESTS[2:]]
        pr = [r[(r.tag == f"{t}|primary") & (r.slice == sl)].iloc[0] for t in TESTS[2:]]
        fig.add_trace(go.Scatter(y=TESTS[2:], x=[v.dr2 for v in x], mode="markers", marker=dict(size=9, color=colr), name=f"+ raw bid depth within 2%: {sl}",
                                 error_x=dict(type="data", symmetric=False, array=[v.dr2_hi - v.dr2 for v in x], arrayminus=[v.dr2 - v.dr2_lo for v in x]),
                                 text=[f"n={int(v.n):,} rows, {int(v.tickers)} tickers" for v in x], hovertemplate="%{y}<br>dR2 %{x:.4f}<br>%{text}<extra></extra>"))
    fig.add_vline(x=0, line=dict(color="black", width=1)); fig.add_vline(x=0.02, line=dict(color="red", dash="dash"), annotation_text="0.02")
    fig.update_yaxes(autorange="reversed"); fig.update_xaxes(title="dR2 of baseline + ln(1 + Nasdaq bid USD within 2%) over baseline")
    fig.update_layout(title="03b Positive control: raw total bid depth predicts the walk shortfall (it must)")
    save(fig, "03b_positive_control.html", CAP)


def ecdf():
    fig = make_subplots(rows=1, cols=3, subplot_titles=("C_half (h=10)", "C_walk5k (h=10)", "C_walk20k (h=10)"), shared_yaxes=True)
    for j, t in enumerate(("C_half_h10", "C_walk5k_h10", "C_walk20k_h10"), start=1):
        for lab, f, colr in (("2020-22 (out-of-fold file)", "dev", GREY), ("2023", "check", BLUE)):
            p = pd.read_parquet(ART / f"e1_pred_{f}_{t}.parquet")
            y = np.sort(p["y"].to_numpy()); n = len(y)
            idx = np.unique(np.linspace(0, n - 1, 3000).astype(int))
            fig.add_trace(go.Scattergl(x=np.maximum(y[idx], 0.1), y=(idx + 1) / n, mode="lines", line=dict(color=colr, width=1.5), name=f"{lab}, n={n:,}", showlegend=(j == 1)), row=1, col=j)
        for v in (50, 71):
            fig.add_trace(go.Scatter(x=[v, v], y=[0, 1], mode="lines", line=dict(color=GREEN, dash="dash", width=1), showlegend=False, hoverinfo="skip"), row=1, col=j)
    fig.update_xaxes(type="log", title="cost (bp)")
    fig.update_yaxes(title="ECDF", col=1)
    fig.update_layout(title="04 Distribution of the realised costs (all gated rows; green dashes = 50 bp median spread and 71 bp stack of record)")
    save(fig, "04_outcome_ecdf.html", CAP + " Every row drawn through 3,000 quantile points; no clipping, no smoothing.")


def main():
    CH.mkdir(parents=True, exist_ok=True)
    calib()
    forest("dr2", "02_delta_r2_by_test.html", "02 dR2 (candidate terms over baseline) per test and slice, beside the 0.02 line", "dR2 (out-of-sample)", ref=0.02)
    forest("dmae", "05_delta_mae_by_test.html", "05 dMAE in bp (positive = candidate terms reduce the absolute error), per test and slice", "dMAE (bp); cost floor 71 bp / median spread about 50 bp")
    controls()
    ecdf()


if __name__ == "__main__":
    main()
