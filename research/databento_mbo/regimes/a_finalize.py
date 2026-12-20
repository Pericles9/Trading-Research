"""Agent A: merge the blindness / placebo controls into the test table, write tests_A.csv, the control summaries and the Plotly charts.

    PYTHONPATH=E:/Trading Research .venv/Scripts/python.exe research/databento_mbo/regimes/a_finalize.py
"""
from __future__ import annotations

import glob
import json

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from research.databento_mbo.regimes import a_lib as LB, a_pipeline as PL

ART = LB.ART
CH = LB.ROOT / "results" / "databento_mbo" / "regimes" / "charts_A"
CH.mkdir(parents=True, exist_ok=True)
CFG_HASH = json.load(open(ART / "labels_meta.json"))["regimes_json_sha256"][:12]
BLUE, ORANGE, GREEN, GREY = "#0072B2", "#E69F00", "#009E73", "#999999"
CAP = f"Sample: resting-orders study event-days 2020-22 (develop, 298) and 2023 (check, 120), Nasdaq book only, regular session except R1. Config regimes.json sha256 {CFG_HASH}; plan a_PLAN.md."
STAT_NAME = {"S1": "S1 pull hazard, young (<10 s) minus aged (>=1 h), dist < 0.5 sigma-min (pp per 10 s)",
             "S2": "S2 large orders, approaching minus flat pull hazard, dist < 0.5 sigma-min (pp per 10 s)",
             "S3": "S3 bid-side aged near-band share -> 60 s forward return, winsorized (bp per SD)"}


def load_controls():
    perm = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(str(ART / "a_controls/perm_*.csv")))], ignore_index=True)
    der = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(str(ART / "a_controls/derange_[0-9]*.csv")))], ignore_index=True)
    dany = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(str(ART / "a_controls/derange_any_*.csv")))], ignore_index=True)
    return perm, der, dany


def main():
    real = pd.read_csv(ART / "tests_A_prelim.csv")
    perm, der, dany = load_controls()
    K = perm["seed"].nunique()
    # ---- permutation p per test (statistic = develop estimate; ordinal two-sided on |rho|, nominal one-sided on max-min difference which is >= 0)
    pp, nvalid = [], []
    for r in real.itertuples():
        g = perm[(perm["axis"] == r.axis) & (perm["stat"] == r.stat)]["develop_estimate"].dropna().to_numpy()
        if not np.isfinite(r.develop_estimate) or len(g) == 0:
            pp.append(np.nan); nvalid.append(len(g)); continue
        ge = (np.abs(g) >= abs(r.develop_estimate) - 1e-12).sum()
        pp.append((1 + ge) / (len(g) + 1)); nvalid.append(len(g))
    real["p_perm_dev"] = pp; real["n_perm_valid"] = nvalid; real["K_perm"] = K
    # ---- derangement p (seed 1) beside the real
    for nm, df in (("derange_sameticker", der), ("derange_anyday", dany)):
        for sd in (1,):
            g = df[df["seed"] == sd].set_index(["axis", "stat"])
            real[f"p_{nm}_seed{sd}"] = [g["p_boot_dev"].get((r.axis, r.stat), np.nan) for r in real.itertuples()]
            real[f"est_{nm}_seed{sd}"] = [g["develop_estimate"].get((r.axis, r.stat), np.nan) for r in real.itertuples()]
    real["replicated_by_the_letter_pending_BH"] = np.where((real["flag_b_check"] == "yes") & (real["flag_c_firstseen"] == "yes"), "b and c pass (BH q<0.10 still required)", "no")
    cols = PL.TEST_COLS + ["p_perm_dev", "n_perm_valid", "K_perm", "p_check_boot", "flag_b_check", "flag_c_firstseen", "replicated_by_the_letter_pending_BH", "p_floor", "extreme_hi", "extreme_lo",
                           "n_levels_eligible", "n_boot_valid", "p_derange_sameticker_seed1", "p_derange_anyday_seed1"]
    real[cols].to_csv(ART / "tests_A.csv", index=False)
    # ---- calibration under shuffled labels
    perm["testable"] = perm["p_boot_dev"].notna()
    cal = perm.groupby("seed").apply(lambda g: pd.Series(dict(n_testable=int(g["testable"].sum()), share_p_lt_010=(g["p_boot_dev"] < 0.10).sum() / max(g["testable"].sum(), 1),
                                                              share_p_lt_005=(g["p_boot_dev"] < 0.05).sum() / max(g["testable"].sum(), 1))), include_groups=False).reset_index()
    cal.to_csv(ART / "a_calibration_by_permutation.csv", index=False)
    bya = perm[perm["testable"]].groupby(["axis", "stat"]).apply(lambda g: pd.Series(dict(n_perm_testable=len(g), share_p_lt_010=(g["p_boot_dev"] < 0.10).mean())), include_groups=False).reset_index()
    bya.to_csv(ART / "a_calibration_by_test.csv", index=False)
    for nm, df in (("derange_sameticker", der), ("derange_anyday", dany)):
        d2 = df.assign(testable=df["p_boot_dev"].notna()).groupby("seed").apply(
            lambda g: pd.Series(dict(n_testable=int(g["testable"].sum()), share_p_lt_010=(g["p_boot_dev"] < 0.10).sum() / max(g["testable"].sum(), 1), events_dropped=int(g["n_events_dropped_no_partner"].iloc[0]))), include_groups=False).reset_index()
        d2.to_csv(ART / f"a_{nm}_summary.csv", index=False)
    # ---- sweep summary
    sw = pd.read_csv(ART / "a_sweep.csv")
    rows = []
    for ax, g in sw[(sw["slice"] == "develop_2020_22") & (sw["baseline_eligible"]) & sw["axis"].isin([a for a, v in LB.AXES.items() if v[1] == "ordinal"])].groupby("axis"):
        for sweep in ("usd", "rel"):
            cfg = g[(g["sweep"] == sweep) | ((g["usd_threshold"] == 5000) & (g["rel_flow_threshold"] == 0.25))]
            key = "usd_threshold" if sweep == "usd" else "rel_flow_threshold"
            cfg = cfg.drop_duplicates(["level", key])
            levs = []
            for lv, h in cfg.groupby("level"):
                h = h.sort_values(key)
                rho = h["estimate"].corr(h[key], method="spearman") if h["estimate"].notna().sum() >= 3 else np.nan
                levs.append(rho)
            tr = cfg.drop_duplicates(key).sort_values(key)["trend_rho_over_baseline_eligible"].to_numpy()
            base = cfg[(cfg["usd_threshold"] == 5000) & (cfg["rel_flow_threshold"] == 0.25)]["trend_rho_over_baseline_eligible"].iloc[0]
            rows.append(dict(axis=ax, sweep=sweep, n_thresholds=len(tr), baseline_trend_rho=base, trend_rho_by_threshold="; ".join("nan" if not np.isfinite(x) else f"{x:.2f}" for x in tr),
                             share_thresholds_same_sign_as_baseline=float(np.mean([np.sign(x) == np.sign(base) for x in tr if np.isfinite(x)])) if np.isfinite(base) and base != 0 else np.nan,
                             median_level_spearman_estimate_vs_threshold=float(np.nanmedian(levs)) if levs else np.nan, n_levels=len(levs)))
    # nominal axes: the baseline pair's (high minus low) difference at each threshold
    tt = real[real["stat"] == "S2"].set_index("axis")
    for ax in [a for a, v in LB.AXES.items() if v[1] == "nominal"]:
        hi, lo = tt.loc[ax, "extreme_hi"], tt.loc[ax, "extreme_lo"]
        if not isinstance(hi, str):
            continue
        g = sw[(sw["axis"] == ax) & (sw["slice"] == "develop_2020_22")]
        for sweep, key in (("usd", "usd_threshold"), ("rel", "rel_flow_threshold")):
            cfg = g[(g["sweep"] == sweep) | ((g["usd_threshold"] == 5000) & (g["rel_flow_threshold"] == 0.25))].drop_duplicates(["level", key])
            diffs = []
            for kv, h in cfg.groupby(key):
                a = h[h["level"] == hi]["estimate"]; b = h[h["level"] == lo]["estimate"]
                diffs.append((kv, float(a.iloc[0] - b.iloc[0]) if len(a) and len(b) else np.nan))
            base = [d for k, d in diffs if (k == 5000 if sweep == "usd" else k == 0.25)][0]
            rows.append(dict(axis=ax, sweep=sweep, n_thresholds=len(diffs), baseline_trend_rho=base, trend_rho_by_threshold="; ".join(f"{d:.2f}" for k, d in diffs) + "  (extreme-pair difference in pp, not rho)",
                             share_thresholds_same_sign_as_baseline=float(np.mean([np.sign(d) == np.sign(base) for k, d in diffs if np.isfinite(d)])) if np.isfinite(base) and base != 0 else np.nan,
                             median_level_spearman_estimate_vs_threshold=np.nan, n_levels=2))
    pd.DataFrame(rows).to_csv(ART / "a_sweep_summary.csv", index=False)
    charts(real, perm, der, dany, cal, bya, sw)
    print("finalized", len(real), "tests")


def _fig_base(title, h):
    f = go.Figure()
    f.update_layout(title=dict(text=title, font=dict(size=12)), height=h, margin=dict(l=300, r=30, t=90, b=170), font=dict(size=11), template="simple_white", title_x=0.01)
    return f


def _caption(f, extra=""):
    import textwrap
    f.add_annotation(text="<br>".join(textwrap.wrap(CAP + " " + extra, 150)), xref="paper", yref="paper", x=0, y=-62.0 / float(f.layout.height), showarrow=False, align="left", font=dict(size=9), xanchor="left", yanchor="top")


def charts(real, perm, der, dany, cal, bya, sw):
    lv = pd.read_csv(ART / "levels_A.csv")
    lv = lv[lv["axis"].isin(list(LB.AXES))]
    order = {ax: i for i, ax in enumerate(LB.AXES)}
    # ---- 01-03 forest plots per statistic
    for st in LB.STATS:
        d = lv[lv["stat"] == st].copy()
        cats = []
        for ax in LB.AXES:
            for l in LB.AXES_ALL[ax][2]:
                cats.append(f"{ax.split('_')[0]} {l}")
        f = _fig_base(f"{STAT_NAME[st]}:<br>per-level estimates with ticker-cluster 95% intervals", 120 + 21 * len(cats))
        pool = pd.read_csv(ART / "levels_A.csv")
        pool = pool[(pool["axis"] == "POOLED_REGULAR_SESSION") & (pool["stat"] == st) & (~pool["first_seen_only"])]
        for slc, col, off, nm in (("develop_2020_22", BLUE, -0.2, "develop 2020-22, all tickers"), ("check_2023", ORANGE, 0.0, "check 2023, all tickers"), ("develop_2020_22", GREEN, 0.2, "develop 2020-22, first-seen only (sign check where <20 tickers)")):
            fs = nm.startswith("develop 2020-22, first")
            x = d[(d["slice"] == slc) & (d["first_seen_only"] == fs)]
            ys, xs, lo, hi, txt, sym, key = [], [], [], [], [], [], []
            for r in x.itertuples():
                ax_id = r.axis.split("_")[0]
                k = f"{ax_id} {r.level}"
                if k not in cats:
                    continue
                if not np.isfinite(r.estimate):
                    continue
                ys.append(cats.index(k) + off); xs.append(r.estimate)
                lo.append(r.estimate - r.ci_lo if np.isfinite(r.ci_lo) else 0); hi.append(r.ci_hi - r.estimate if np.isfinite(r.ci_hi) else 0)
                elg = (r.eligible_for_test is True) or (str(r.eligible_for_test) == "True")
                sym.append("circle" if (elg or slc == "check_2023" or fs) else "circle-open")
                txt.append(f"{k} | {nm}<br>est {r.estimate:.2f} [{r.ci_lo:.2f}, {r.ci_hi:.2f}]<br>rows {r.n_rows}, event-days {r.n_events}, tickers {r.n_tickers}" + ("" if not r.eligibility_note or str(r.eligibility_note) == "nan" else f"<br>{r.eligibility_note}"))
            f.add_trace(go.Scatter(x=xs, y=ys, mode="markers", name=nm, marker=dict(color=col, symbol=sym, size=7, line=dict(width=1.2, color=col)),
                                   error_x=dict(type="data", symmetric=False, array=hi, arrayminus=lo, color=col, thickness=1.1), text=txt, hoverinfo="text"))
        # n per level on the axis labels: develop tickers / rows
        lab = []
        for k in cats:
            axid, _, l = k.partition(" ")
            row = d[(d["slice"] == "develop_2020_22") & (~d["first_seen_only"]) & (d["axis"].str.startswith(axid + "_")) & (d["level"] == l)]
            lab.append(f"{k}  (dev rows {int(row['n_rows'].iloc[0]):,}, t {int(row['n_tickers'].iloc[0])})" if len(row) else k)
        f.update_yaxes(tickmode="array", tickvals=list(range(len(cats))), ticktext=lab, autorange="reversed", showgrid=True, gridcolor="#eeeeee")
        if len(pool):
            p0 = pool[pool["slice"] == "develop_2020_22"]["estimate"].iloc[0]
            f.add_vline(x=p0, line=dict(color=BLUE, dash="dot", width=1), annotation_text="pooled develop", annotation_position="top")
        f.add_vline(x=0, line=dict(color="#555", width=1))
        f.update_xaxes(title=("pp per 10 s" if st != "S3" else "bp of 60 s return per SD of feature"), zeroline=False)
        f.update_layout(legend=dict(orientation="h", y=1.04, x=0))
        _caption(f, "Hollow circle = level excluded from the heterogeneity test (fewer than 20 develop tickers in the level or statistic cell). Linear axis: the quantity is a signed difference. Intervals not per-ticker strips (deviation, see report).")
        f.write_html(CH / f"a0{LB.STATS.index(st)+1}_forest_{st}.html", include_plotlyjs="directory")
    # ---- 04 tests overview, ordinal (rho) and nominal (extreme difference)
    for kind, fn, unit in (("ordinal", "a04_tests_ordinal_rho.html", "Spearman rho of level order vs estimate"), ("nominal", "a05_tests_nominal_extreme_difference.html", "high-minus-low extreme level difference (develop, pp or bp)")):
        d = real[(real["kind"] == kind) & real["develop_estimate"].notna()].copy()
        d["lab"] = d["stat"] + " " + d["axis"].str.split("_").str[0]
        d = d.sort_values(["stat", "axis"])
        f = _fig_base(f"Heterogeneity tests, {kind} axes: develop estimate with bootstrap CI<br>and the 2023 check ({unit})", 160 + 22 * len(d))
        ys = list(range(len(d)))
        f.add_trace(go.Scatter(x=d["develop_estimate"], y=[y - 0.12 for y in ys], mode="markers", name="develop 2020-22", marker=dict(color=BLUE, size=7),
                               error_x=dict(type="data", symmetric=False, array=d["develop_ci_hi"] - d["develop_estimate"], arrayminus=d["develop_estimate"] - d["develop_ci_lo"], color=BLUE),
                               text=[f"{r.lab}: {r.develop_estimate:.2f} [{r.develop_ci_lo:.2f}, {r.develop_ci_hi:.2f}] p_boot {r.p_boot_dev:.4f}, p_perm {r.p_perm_dev:.3f}<br>dev rows {r.n_dev_rows}, event-days {r.n_dev_events}, tickers {r.n_dev_tickers}" for r in d.itertuples()], hoverinfo="text"))
        c = d[d["check_estimate"].notna()]
        f.add_trace(go.Scatter(x=c["check_estimate"], y=[ys[list(d.index).index(i)] + 0.12 for i in c.index], mode="markers", name="check 2023", marker=dict(color=ORANGE, size=7),
                               error_x=dict(type="data", symmetric=False, array=c["check_ci_hi"] - c["check_estimate"], arrayminus=c["check_estimate"] - c["check_ci_lo"], color=ORANGE),
                               text=[f"{r.lab}: {r.check_estimate:.2f} [{r.check_ci_lo:.2f}, {r.check_ci_hi:.2f}] check rows {r.n_check_rows}, event-days {r.n_check_events}, tickers {r.n_check_tickers}" for r in c.itertuples()], hoverinfo="text"))
        f.update_yaxes(tickmode="array", tickvals=ys, ticktext=[f"{r.lab}  (dev t {r.n_dev_tickers}, p_boot {r.p_boot_dev:.3f})" for r in d.itertuples()], autorange="reversed")
        f.add_vline(x=0, line=dict(color="#555", width=1))
        f.update_xaxes(title=unit)
        _caption(f, "n (dev rows, event-days, tickers) in the hover; p_boot = ticker-cluster bootstrap p, B = 2000, floor 0.0005. Nominal axes: the extremes were chosen on develop, so the develop interval is optimistic.")
        f.write_html(CH / fn, include_plotlyjs="directory")
    # ---- 06 calibration under shuffled labels
    K = perm["seed"].nunique()
    f = _fig_base(f"Blindness: share of tests with bootstrap p < 0.10<br>when labels are shuffled (K = {K} ticker-block permutations)", 480)
    f.update_layout(margin=dict(l=70, b=170))
    f.add_trace(go.Histogram(x=cal["share_p_lt_010"], xbins=dict(start=0, end=0.5, size=0.025), marker_color=BLUE, name="permutations"))
    f.add_vline(x=0.10, line=dict(color="#555", dash="dash"), annotation_text="nominal 0.10")
    f.add_vline(x=float(cal["share_p_lt_010"].mean()), line=dict(color=ORANGE), annotation_text=f"mean {cal['share_p_lt_010'].mean():.3f}", annotation_position="top right")
    real_share = float((real["p_boot_dev"] < 0.10).sum() / real["p_boot_dev"].notna().sum())
    f.add_vline(x=real_share, line=dict(color=GREEN), annotation_text=f"real labels {real_share:.3f}", annotation_position="bottom right")
    f.update_xaxes(title="share of testable tests (of ~33) with p_boot < 0.10 in one permutation"); f.update_yaxes(title="number of permutations (of 100)")
    _caption(f, "Each bar counts permutations; each permutation re-runs eligibility, estimates and a B = 500 bootstrap for all 36 tests; ~33 testable.")
    f.write_html(CH / "a06_calibration_shuffled_labels.html", include_plotlyjs="directory")
    f = _fig_base("Blindness: share of permutations with bootstrap p < 0.10, by test<br>(n = permutations in which the test was testable)", 160 + 22 * len(bya))
    bya = bya.sort_values(["stat", "axis"])
    f.add_trace(go.Bar(y=[f"{r.stat} {r.axis.split('_')[0]} (n={r.n_perm_testable})" for r in bya.itertuples()], x=bya["share_p_lt_010"], orientation="h", marker_color=BLUE,
                       text=[f"{x:.2f}" for x in bya["share_p_lt_010"]], textposition="outside"))
    f.add_vline(x=0.10, line=dict(color="#555", dash="dash"))
    f.update_yaxes(autorange="reversed"); f.update_xaxes(title="share of permutations with p_boot < 0.10", range=[0, 1.05])
    _caption(f, "Bar chart of shares is paired with the per-permutation histogram (a06). R1 uses a ticker-block circular time shift (the label is the clock).")
    f.write_html(CH / "a07_calibration_by_test.html", include_plotlyjs="directory")
    # ---- 08 placebo: bootstrap p of every test, real vs derangement seeds
    f = _fig_base("Negative control: bootstrap p of each test,<br>real labels vs cross-day derangement placebo (5 seeds each)", 160 + 22 * len(real))
    labs = [f"{r.stat} {r.axis.split('_')[0]}" for r in real.itertuples()]
    ys = list(range(len(real)))
    f.add_trace(go.Scatter(x=real["p_boot_dev"].clip(lower=5e-4), y=ys, mode="markers", name="real labels", marker=dict(color=BLUE, size=9, symbol="diamond")))
    for df, nm, col, off in ((dany, "derangement, any other event-day of the slice", ORANGE, -0.15), (der, "derangement, other day of the SAME ticker (n testable shown in report)", GREEN, 0.15)):
        xs, yy = [], []
        for i, r in enumerate(real.itertuples()):
            g = df[(df["axis"] == r.axis) & (df["stat"] == r.stat)]["p_boot_dev"].dropna()
            xs += list(g.clip(lower=5e-4)); yy += [i + off] * len(g)
        f.add_trace(go.Scatter(x=xs, y=yy, mode="markers", name=nm, marker=dict(color=col, size=5)))
    f.update_xaxes(type="log", title="bootstrap p (log axis; floor 0.0005)", range=[np.log10(3e-4), 0.05])
    f.update_yaxes(tickmode="array", tickvals=ys, ticktext=labs, autorange="reversed")
    f.add_vline(x=0.10, line=dict(color="#555", dash="dash"))
    f.update_layout(legend=dict(orientation="h", y=1.04))
    _caption(f, "Untestable tests are absent. R1 is the clock: any derangement keeps it identical, so the R1 placebo points equal the real ones by construction.")
    f.write_html(CH / "a08_negative_control_derangement.html", include_plotlyjs="directory")
    # ---- 09 positive control
    pc = pd.read_csv(ART / "a_poscontrol.csv")
    f = _fig_base("Positive control: pull hazard per 10 s falls with order age in every session phase", 520)
    f.update_layout(margin=dict(l=70, b=170))
    for ph, col in (("pre", GREY), ("open", ORANGE), ("mid", BLUE), ("late", GREEN)):
        for slc, dash in (("develop_2020_22", "solid"), ("check_2023", "dot")):
            x = pc[(pc["phase"] == ph) & (pc["slice"] == slc)]
            f.add_trace(go.Scatter(x=x["age_bin"], y=x["pull_hazard_pct"], mode="lines+markers", name=f"{ph} {slc.split('_')[0]}", line=dict(color=col, dash=dash),
                                   text=[f"rows {n:,}, tickers {t}" for n, t in zip(x["n_rows"], x["n_tickers"])], hoverinfo="text+y"))
    f.update_yaxes(type="log", title="weighted pull hazard, % per 10 s"); f.update_xaxes(title="order age (s)", categoryorder="array", categoryarray=["[0,10)", "[10,30)", "[30,120)", "[120,600)", "[600,3600)", "[3600,inf)"])
    _caption(f, "Rows per age bin in the hover (all distances). Lines join the 6 age bins, no smoothing.")
    f.write_html(CH / "a09_positive_control_age.html", include_plotlyjs="directory")
    # ---- 10 null sweep on 'large'
    ax_list = [a for a in LB.AXES]
    f = make_subplots(rows=4, cols=3, subplot_titles=[a.split("_")[0] for a in ax_list], horizontal_spacing=0.06, vertical_spacing=0.09)
    d = sw[(sw["slice"] == "develop_2020_22") & (sw["baseline_eligible"]) & (sw["sweep"] == "usd") | ((sw["slice"] == "develop_2020_22") & (sw["baseline_eligible"]) & (sw["usd_threshold"] == 5000) & (sw["rel_flow_threshold"] == 0.25))]
    d = d.drop_duplicates(["axis", "level", "usd_threshold"])
    pal = [BLUE, ORANGE, GREEN, GREY, "#CC79A7"]
    for i, ax in enumerate(ax_list):
        g = d[d["axis"] == ax]
        for j, (lvn, h) in enumerate(g.groupby("level", sort=False)):
            h = h.sort_values("usd_threshold")
            f.add_trace(go.Scatter(x=h["usd_threshold"], y=h["estimate"], mode="lines+markers", name=lvn, legendgroup=ax, showlegend=False, line=dict(color=pal[j % 5]),
                                   text=[f"{lvn}: approaching rows {a}, flat rows {b}, min-arm tickers {t}" for a, b, t in zip(h["n_rows_approaching"], h["n_rows_flat"], h["tickers_arm_min"])], hoverinfo="text+y"), row=i // 3 + 1, col=i % 3 + 1)
        f.update_xaxes(type="log", row=i // 3 + 1, col=i % 3 + 1)
    f.update_layout(height=900, title=dict(text="Null-parameter sweep: S2 (large approaching minus flat, pp) vs the 'large' USD threshold (relative-flow threshold 0.25), by level, develop 2020-22", font=dict(size=13)), template="simple_white", margin=dict(t=90, b=130))
    f.add_annotation(text=CAP + " Levels eligible at the baseline threshold only; rows and tickers per point in the hover; colours are levels in axis order. x = remaining-USD threshold (log).", xref="paper", yref="paper", x=0, y=-0.06, showarrow=False, align="left", font=dict(size=9), xanchor="left", yanchor="top")
    f.write_html(CH / "a10_null_sweep_large_usd.html", include_plotlyjs="directory")


if __name__ == "__main__":
    main()
