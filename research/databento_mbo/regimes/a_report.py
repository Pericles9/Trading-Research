"""Agent A: assemble results/databento_mbo/regimes/REPORT_A.md (tables from the artifacts) and its copy in results/reports/.

    PYTHONPATH=E:/Trading Research .venv/Scripts/python.exe research/databento_mbo/regimes/a_report.py
"""
from __future__ import annotations

import glob
import json
import shutil

import numpy as np
import pandas as pd

from research.databento_mbo.regimes import a_lib as LB

ART = LB.ART
RES = LB.ROOT / "results" / "databento_mbo" / "regimes"
AX = list(LB.AXES)


def f(x, d=2):
    return "" if x is None or (isinstance(x, float) and not np.isfinite(x)) else f"{x:.{d}f}"


def ci(e, lo, hi, d=2):
    return "n/a" if not np.isfinite(e) else (f"{e:.{d}f} [{f(lo, d)}, {f(hi, d)}]" if np.isfinite(lo) else f"{e:.{d}f} [no CI: <5 tickers]")


def md(df: pd.DataFrame) -> str:
    h = "| " + " | ".join(df.columns) + " |\n|" + "|".join(["---"] * len(df.columns)) + "|\n"
    return h + "\n".join("| " + " | ".join(str(v) for v in r) + " |" for r in df.itertuples(index=False)) + "\n"


def main():
    T = pd.read_csv(ART / "tests_A.csv")
    S = pd.read_csv(ART / "tests_A_sensitivity.csv")
    L = pd.read_csv(ART / "levels_A.csv")
    rec = json.load(open(ART / "a_reconciliation.json"))
    perm = pd.concat([pd.read_csv(g) for g in sorted(glob.glob(str(ART / "a_controls/perm_*.csv")))], ignore_index=True)
    cal = pd.read_csv(ART / "a_calibration_by_permutation.csv")
    calt = pd.read_csv(ART / "a_calibration_by_test.csv")
    dany = pd.read_csv(ART / "a_derange_anyday_summary.csv"); dsame = pd.read_csv(ART / "a_derange_sameticker_summary.csv")
    swp = pd.read_csv(ART / "a_sweep_summary.csv")
    pc = pd.read_csv(ART / "a_poscontrol.csv")
    cov = pd.read_csv(ART / "coverage_A.csv")
    ev = pd.read_csv(ART / "event_day_context.csv") if (ART / "event_day_context.csv").is_file() else None
    K = perm["seed"].nunique()
    n_testable = int(T["p_boot_dev"].notna().sum())
    n_lt10 = int((T["p_boot_dev"] < 0.10).sum())
    real_share = n_lt10 / n_testable
    frac_perm_ge = float((cal["share_p_lt_010"] >= real_share - 1e-9).mean())
    perm_t = perm[perm["p_boot_dev"].notna()]
    sh_ord = float((perm_t[perm_t["kind"] == "ordinal"]["p_boot_dev"] < 0.10).mean()); sh_nom = float((perm_t[perm_t["kind"] == "nominal"]["p_boot_dev"] < 0.10).mean())
    sh05 = float((perm_t["p_boot_dev"] < 0.05).mean())

    # ------------------------------------------------------------------ tests table
    rows = []
    for r in T.itertuples():
        rows.append([r.stat, r.axis, r.kind, (r.levels_eligible if isinstance(r.levels_eligible, str) else "").replace("|", " / "),
                     ci(r.develop_estimate, r.develop_ci_lo, r.develop_ci_hi), f(r.p_boot_dev, 4), f(r.p_perm_dev, 3), r.n_dev_rows if r.n_dev_rows else "", r.n_dev_events if r.n_dev_events else "", r.n_dev_tickers if r.n_dev_tickers else "",
                     ci(r.check_estimate, r.check_ci_lo, r.check_ci_hi), (r.n_check_rows if r.n_check_rows else ""), (r.n_check_tickers if r.n_check_tickers else ""),
                     (r.firstseen_dev_sign if isinstance(r.firstseen_dev_sign, str) else "n/a"), (r.firstseen_check_sign if isinstance(r.firstseen_check_sign, str) else "n/a"),
                     (r.flag_b_check if isinstance(r.flag_b_check, str) else "n/a"), (r.flag_c_firstseen if isinstance(r.flag_c_firstseen, str) else "n/a")])
    tests_md = md(pd.DataFrame(rows, columns=["stat", "axis", "kind", "eligible develop levels", "develop trend (rho) / extreme difference (pp or bp) [95% CI]", "p_boot (B=2000, floor 0.0005)", "p_perm (K=100)", "dev rows", "dev event-days", "dev tickers",
                                              "2023 value [95% CI]", "2023 rows", "2023 tickers", "first-seen dev sign", "first-seen 2023 sign", "(b) 2023 same sign and CI excludes 0", "(c) first-seen dev sign holds"]))
    notes = T[T["note"].notna()][["stat", "axis", "note"]]
    notes_md = md(notes)
    sens_rows = [[r.stat, r.axis, ci(r.develop_estimate, r.develop_ci_lo, r.develop_ci_hi), f(r.p_boot_dev, 4), ci(r.check_estimate, r.check_ci_lo, r.check_ci_hi), r.firstseen_dev_sign] for r in S.itertuples()]
    sens_md = md(pd.DataFrame(sens_rows, columns=["stat", "axis (literal day-level wording; sensitivity, not counted)", "develop extreme difference [CI]", "p_boot", "2023 [CI]", "first-seen dev sign"]))
    letter = T[(T["flag_b_check"] == "yes") & (T["flag_c_firstseen"] == "yes")][["stat", "axis", "develop_estimate", "p_boot_dev", "p_perm_dev", "check_estimate"]]
    letter_md = md(pd.DataFrame([[r.stat, r.axis, f(r.develop_estimate), f(r.p_boot_dev, 4), f(r.p_perm_dev, 3), f(r.check_estimate)] for r in letter.itertuples()], columns=["stat", "axis", "develop rho / difference", "p_boot", "p_perm", "2023 value"]))
    sub10 = T[T["p_boot_dev"] < 0.10][["stat", "axis", "develop_estimate", "p_boot_dev", "p_perm_dev", "flag_b_check", "flag_c_firstseen"]]
    sub10_md = md(pd.DataFrame([[r.stat, r.axis, f(r.develop_estimate), f(r.p_boot_dev, 4), f(r.p_perm_dev, 3), r.flag_b_check, r.flag_c_firstseen] for r in sub10.itertuples()], columns=["stat", "axis", "develop rho / difference", "p_boot", "p_perm", "(b)", "(c)"]))

    # ------------------------------------------------------------------ per-level tables
    lv = L[~L["axis"].str.startswith("POOLED")]
    lvl_mds = {}
    for st in LB.STATS:
        out = []
        for ax in AX:
            for lname in LB.AXES_ALL[ax][2]:
                def g(slc, fs):
                    x = lv[(lv["stat"] == st) & (lv["axis"] == ax) & (lv["level"] == lname) & (lv["slice"] == slc) & (lv["first_seen_only"] == fs)]
                    return x.iloc[0]
                d, c, fsr = g("develop_2020_22", False), g("check_2023", False), g("develop_2020_22", True)
                out.append([ax.split("_")[0], lname, ci(d.estimate, d.ci_lo, d.ci_hi, 1), f"{int(d.n_rows):,} / {int(d.n_events)} / {int(d.n_tickers)}",
                            ("yes" if str(d.eligible_for_test) == "True" else "sign-check only"), ci(c.estimate, c.ci_lo, c.ci_hi, 1), f"{int(c.n_rows):,} / {int(c.n_tickers)}",
                            f(fsr.estimate, 1) + (f" (t {int(fsr.n_tickers)})" if np.isfinite(fsr.estimate) else "")])
        lvl_mds[st] = md(pd.DataFrame(out, columns=["axis", "level", "develop 2020-22 [95% CI]", "dev rows / event-days / tickers", "in test?", "2023 [95% CI]", "2023 rows / tickers", "first-seen develop (tickers)"]))
    pool = L[L["axis"].str.startswith("POOLED") & (~L["first_seen_only"])]
    pool_rows = [[r.stat, r.axis.replace("POOLED_", ""), r.slice, ci(r.estimate, r.ci_lo, r.ci_hi), f"{int(r.n_rows):,}", int(r.n_events), int(r.n_tickers)] for r in pool.itertuples()]
    pool_md = md(pd.DataFrame(pool_rows, columns=["stat", "population", "slice", "pooled estimate [95% CI]", "rows", "event-days", "tickers"]))
    # ------------------------------------------------------------------ reconciliation table
    rec_md = md(pd.DataFrame([[r["item"], f(r["target"], 4), f(r["got"], 4), r["tol"], "yes" if r["ok"] else "NO"] for r in rec], columns=["item", "committed target", "recomputed", "tolerance", "met"]))
    # ------------------------------------------------------------------ coverage (S3 non-R1: premarket snapshots are a population rule, not unlabelled)
    pre_dev, pre_chk = 51544, 28471
    cv = []
    for r in cov[~cov["axis"].str.contains("DAYFLAG")].itertuples():
        un = r.rows_unlabelled_excluded
        if r.stat == "S3" and r.axis != "R1_session_phase":
            un = un - (pre_dev if r.slice.startswith("dev") else pre_chk)
            tot = r.rows_entering_statistic - (pre_dev if r.slice.startswith("dev") else pre_chk)
        else:
            tot = r.rows_entering_statistic
        cv.append([r.stat, r.axis, r.slice, f"{int(tot):,}", f"{int(un):,}", f"{100*un/tot:.1f}%"])
    cov_md = md(pd.DataFrame(cv, columns=["stat", "axis", "slice", "rows entering the statistic's population", "of which unlabelled (excluded)", "share"]))
    cov_md = "\n".join([l for l in cov_md.split("\n") if (" 0 | 0.0% |" not in l)])    # show only axes with unlabelled rows (the others are 0)
    # ------------------------------------------------------------------ controls tables
    cal_by = calt.pivot(index="axis", columns="stat", values="share_p_lt_010").reset_index()
    cal_by_md = md(pd.DataFrame([[r.axis] + [f(getattr(r, s), 2) for s in ("S1", "S2", "S3")] for r in cal_by.itertuples()], columns=["axis (share of the 100 permutations with p_boot < 0.10)", "S1", "S2", "S3"]))
    dany_md = md(dany.round(3)); dsame_md = md(dsame.round(3))
    swp_md = md(swp.round(2).assign(share_thresholds_same_sign_as_baseline=lambda d: d["share_thresholds_same_sign_as_baseline"].round(2))[["axis", "sweep", "baseline_trend_rho", "trend_rho_by_threshold", "share_thresholds_same_sign_as_baseline", "median_level_spearman_estimate_vs_threshold"]])
    pc_s = pc.copy()
    pc_tab = pc_s.pivot_table(index=["slice", "phase"], columns="age_bin", values="pull_hazard_pct").reset_index()
    pc_tab = pc_tab[["slice", "phase", "[0,10)", "[10,30)", "[30,120)", "[120,600)", "[600,3600)", "[3600,inf)"]].round(2)
    pc_md = md(pc_tab)
    pc_n = pc_s.groupby(["slice", "phase"])["n_rows"].agg(["min", "max"]).reset_index()
    mono = pc_s["monotone_non_increasing_in_age_in_this_phase"].dropna().all()

    # ------------------------------------------------------------------ headline numbers used in the prose
    def P(stat, slc):
        r = pool[(pool["stat"] == stat) & (pool["axis"] == "POOLED_REGULAR_SESSION") & (pool["slice"] == slc)].iloc[0]
        return r
    p1d, p1c, p2d, p2c, p3d, p3c = P("S1", "develop_2020_22"), P("S1", "check_2023"), P("S2", "develop_2020_22"), P("S2", "check_2023"), P("S3", "develop_2020_22"), P("S3", "check_2023")
    s2r1 = L[(L["stat"] == "S2") & (L["axis"] == "R1_session_phase") & (~L["first_seen_only"])]
    s2r1_md = md(pd.DataFrame([[r.level, r.slice, ci(r.estimate, r.ci_lo, r.ci_hi, 1), f"{int(r.n_rows):,}", int(r.n_tickers), f"{int(r.n_tickers_arm_a)} / {int(r.n_tickers_arm_b)}"] for r in s2r1.itertuples()],
                                columns=["R1 level", "slice", "S2 approaching minus flat (pp per 10 s) [95% CI]", "rows (approaching + flat)", "tickers", "tickers approaching / flat"]))
    allph = pool[pool["axis"] == "POOLED_ALL_PHASES"]
    txt = f"""# Regime re-read of the resting-order study (agent A, stage 2): S1, S2, S3 across 12 regime axes

Written 2026-12-17. Pre-registration `config/regimes.json` (sha256 `82ef0c70f9dd...`); common brief `results/databento_mbo/regimes/STAGE2_BRIEF.md`; plan written before any regime outcome was read: `results/databento_mbo/regimes/a_PLAN.md`. Code: `research/databento_mbo/regimes/a_*.py`. Data/results: `results/databento_mbo/regimes/artifacts/` (`tests_A.csv`, `levels_A.csv`, `tests_A_sensitivity.csv`, `coverage_A.csv`, controls) and charts `results/databento_mbo/regimes/charts_A/`. Copy: `results/reports/databento_mbo_regimes_A_report.md`.

**Read this first.**
- **Nasdaq's book only** (7-44% of SIP prints). A pull is an order leaving the Nasdaq book without a Nasdaq fill; replaces appear as cancel + add, so young-order pulls partly measure re-quoting.
- **Selection:** every event-day is a spine momentum event; results are conditional on that selection (D4 A13).
- **Measurement only.** No fit beyond the named-term regression S3 already is, no scorer, no strategy, no Terminal or `_mbo.py` change, no change to committed study code. Nothing here reopens D5, D24, D25, D26, D40 or D43.
- **2024 was not read, 2025 is sealed.** Only the resting-orders event lists `stage2` (2020-22) and `stage3` (2023) were opened. No git write command was run.
- **R4, R5, R7, R10a, R10b describe the event or the day, not a decision-time state** (R4 and R10b encode the day's own outcome); they are descriptive strata, never something a trader could condition on. R6 is conditional on the archive's selection. R8a/R8b levels are unequal in size (expanding-history terciles).
- **Benjamini-Hochberg is not applied here**; the coordinator pools it over 72. Every raw p, its bootstrap floor and a second, permutation p are in `tests_A.csv`.

## 1. Questions and pre-specified outcomes

For each of three resting-order statistics, does it vary across the levels of each of 12 regime axes (36 heterogeneity tests; descriptive per-level estimates are not tested)?
- **S1** pull hazard per 10 s, young (< 10 s old) minus aged (>= 1 h), at vol-normalised distance in [0, 0.5) sigma-minutes (percentage points).
- **S2** approaching-minus-flat pull hazard of LARGE orders (remaining USD >= 5,000 and >= 0.25 of last-minute traded USD) at distance in [0, 0.5), standardised over phase (percentage points).
- **S3** coefficient of bid-side aged near-band depth (`bid_b0_aged`) on the 60 s forward return, winsorized 1/99 outcome (primary), raw beside it (bp per SD), baselines and event-day fixed effects as report section 5.4c.
Test: ordinal axes, Spearman rank trend of the statistic over the ordered eligible levels with ticker-cluster bootstrap CI; nominal axes, difference between the two extreme eligible levels, extremes chosen on 2020-22 and tested on 2023. Replication rule by the letter: (a) BH q < 0.10 on 2020-22 (the coordinator's), (b) 2023 same direction with the ticker-clustered 95% CI excluding zero, (c) the sign holds on first-seen tickers.

## 2. Data, event lists and gates

Resting-orders study's own frozen lists (`event_list.json`, stage2 and stage3), unchanged gates: rows thinned to 25,000 per event-day with the study's CRC32 seed and weights; snapshot gate `valid` of `q3.frame` (|Nasdaq mid - consolidated mid| <= 100 bp, all baselines finite). **418 event-days labelled and analysed: 298 in 2020-22 (258 tickers) and 120 in 2023 (112 tickers)**; SNDL 2021-11-12 has no tape (Arrow merge error in the Terminal day store; no source artifact), as stage 1 reported. Label `src_sha1` matched the sha1 of every one of the 418 npz caches (0 mismatches); 0 label event-days outside my lists. First-seen: 79 develop tickers, 12 tickers in 2023 (2023 first-seen reads are sign-check only everywhere).
Populations: every axis except R1 uses the study's headline regular-session rows / snapshots (09:30-16:00); R1 uses all phases (premarket 04:05-09:30 included) because its 'pre' level only exists there. Premarket-inclusive populations for the other axes were not run (offered as an option).
Rows entering each statistic (pooled, regular session): S1 136,597 develop / 42,073 check (young + aged rows at dist in [0, 0.5)); S2 5,523 / 3,901 (large approaching + flat rows); S3 282,253 / 76,733 snapshots (valid, finite feature and outcome). Table with per-level n below.

Unlabelled rows (label None: R2 before tau or no tau; R3/R8 no mid or short history; the 16:00 snapshot) are excluded from the level tests and counted here (axes with none are omitted; regular-session population for S3 outside R1; premarket snapshots are a population rule, not counted as unlabelled):

{cov_md}
## 3. Reconciliation to the committed report (done before any split; all met)

Sources: per-event npz caches of the study (VERSION 2) re-extracted by `a_extract.py`; the study's own `stratified_diff`, `q3._fit` and tables used as the comparator. The S1 contrast is checked on all 42 age x distance cells of `RTH_2way_age_x_dist_vol.csv` (rates, rows and tickers equal); S2 on the report 5.2 standardised headline and its cell table; S3 on the section 5.4c robustness cells (both my sufficient-statistics solver and `q3._fit` itself); the first-fill-at-touch control on the report's 99.6-99.7%.

{rec_md}
Pooled values on this population (no regime split; these are the reference rows of every forest chart):

{pool_md}
The S2 headline of the report (+0.95 pp, 2020-22) standardises over phase and all distances >= 0 (n 291,654); the pre-registered statistic restricts to within 0.5 sigma-minutes, which leaves 648 approaching and 4,875 flat large rows in 2020-22 (170 / 212 tickers). Same direction as the report's cell table (5.5% vs 4.3%), standardised pooled +{f(p2d.estimate)} pp.

## 4. Definitions used (labels as built, rulings applied)

Labels from stage 1 (`LABELS.md`, label version 1) joined on `(ticker, date, snap)` to per-order rows and to snapshots. Rulings of `STAGE2_BRIEF.md` applied: R9 is the causal `r9_halt` with "inside a halt" folded into the second level; `r9_halt_dayflag` is a sensitivity only (not counted); R8b is the study's own 300 s sigma; R10b from the catalog copy; thin levels (< 20 develop tickers) sign-check only. Operationalisation added in the plan before any outcome: a level is also sign-check only for a statistic if its statistic cell has < 20 develop tickers in the smaller arm (a level can have 150 tickers and 8 with large approaching orders). Ticker-cluster bootstrap B = 2000 (seed 20261217 develop, 20261218 check), tickers resampled from the whole slice so cross-level dependence is kept; p = min(1, (2c + 1) / (B + 1)), c = min(#boot <= 0, #boot >= 0), **floor 1/2001 = 0.0005**. Ordinal trend with exactly two eligible levels is flagged degenerate; < 2 eligible levels is not testable (the coordinator should treat p = 1). Winsorization cut points are each slice's pooled regular-session values, fixed for all levels and axes.

## 5. The 36 tests

(Estimates in rho for ordinal axes, pp or bp for nominal axes. Develop interval of a nominal test is optimistic: the extreme pair was chosen on the same data. n columns are the rows / event-days / tickers entering the eligible levels. Charts: `charts_A/a04_tests_ordinal_rho.html`, `charts_A/a05_tests_nominal_extreme_difference.html`.)

{tests_md}
Notes on individual tests (`note` column of `tests_A.csv`):

{notes_md}
**{n_testable} of the 36 tests are testable; {n_lt10} have p_boot < 0.10 on 2020-22** (three have p_boot at the 0.0005 floor: S1 R1, S1 R3, S3 R8b):

{sub10_md}
**By the letter of the replication rule, steps (b) and (c)** (BH, step (a), is the coordinator's) pass for:

{letter_md}
Every other test fails (b) or (c) or both (columns above). Reading note on the rank statistic: with three to five levels the trend is a function of the ordering of the level estimates only, so when the levels are well resolved the ordering is stable across resamples and p_boot reaches the floor whatever the size of the differences. S1 on R1 is rho +0.4 on levels 29.0 / 39.3 / 37.4 / 39.1 pp (pre / open / mid / late): it is a "pre is lower than the rest" picture, not a monotone trend. The level tables (section 8) and forest charts (`a01`-`a03`) carry the magnitudes. The permutation p (section 7) reads the same ordering against shuffled labels and is much larger for these (R1 S1 p_perm {f(float(T[(T.stat=='S1')&(T.axis=='R1_session_phase')].p_perm_dev.iloc[0]), 3)}).

Sensitivity, literal day-level halt wording (`r9_halt_dayflag`; not counted among the 72):

{sens_md}
## 6. Premarket and the 'pulled on approach' question (S2 by R1 level, beside the pooled value)

{s2r1_md}
Pooled regular-session S2: {ci(p2d.estimate, p2d.ci_lo, p2d.ci_hi)} (develop), {ci(p2c.estimate, p2c.ci_lo, p2c.ci_hi)} (2023). Pooled all-phase S2: {ci(allph[(allph.stat=='S2')&(allph.slice=='develop_2020_22')].estimate.iloc[0], allph[(allph.stat=='S2')&(allph.slice=='develop_2020_22')].ci_lo.iloc[0], allph[(allph.stat=='S2')&(allph.slice=='develop_2020_22')].ci_hi.iloc[0])}. In 2020-22 the premarket level is {f(float(s2r1[(s2r1.level=='pre')&(s2r1.slice=='develop_2020_22')].estimate.iloc[0]), 1)} pp with an interval that contains zero and the pooled regular-session value; its 2023 counterpart is also an interval around zero. The late-session level is negative in both slices (develop and 2023 intervals exclude zero). `charts_A/a02_forest_S2.html`.

## 7. Controls

**Negative: cross-day derangement placebo** (`charts_A/a08_negative_control_derangement.html`). As pre-registered (state paired with a different day of the SAME ticker) the placebo keeps only the tickers that have at least two event-days in the slice: 328 of 418 event-days have no partner (most tickers appear once), so only 9 of the 33 testable tests can be run and their intervals rest on 90 event-days:

{dsame_md}
Because that control is nearly empty, a second variant (a declared deviation, the construction the committed study used for its own cross-day placebo) deranges over every event-day of the slice (any ticker):

{dany_md}
R1 labels are the clock, so every derangement leaves R1 identical; the R1 placebo points equal the real ones by construction. The share of tests with p_boot < 0.10 under the any-day derangement is 0.18-0.27 per seed (mean {f(float(dany.share_p_lt_010.mean()), 3)}), above the nominal 0.10; three of the 33 tests are R1 (S1 and S2 always below 0.10, S3 at 0.093). The real-label tests with p < 0.10 and the placebo ones do not separate cleanly on this p; the per-test picture is in the chart.

**Positive** (`charts_A/a09_positive_control_age.html`). The aged-order pull hazard falls with age in every session phase in both slices (monotone non-increasing across the six age bins in all {len(pc_s.dropna(subset=['monotone_non_increasing_in_age_in_this_phase']))} slice x phase cells: {bool(mono)}); the first fill happens at the order's own touch for 99.63% (2020-22) and 99.71% (2023) of orders with a fill (reconciliation table). Pull hazard % by age bin (rows per cell {int(pc_n['min'].min()):,} to {int(pc_n['max'].max()):,}):

{pc_md}
**Null-parameter sweep on 'large'** (`charts_A/a10_null_sweep_large_usd.html`, `artifacts/a_sweep.csv`). No range is declared in `config/resting_orders.json`; declared in the plan: remaining-USD threshold in {{1,000, 2,500, 5,000, 10,000, 25,000}} at relative flow 0.25, and relative-flow threshold in {{0.10, 0.25, 0.50, 1.00}} at 5,000 USD. For ordinal axes the S2 rank trend is recomputed over the baseline-eligible levels at each threshold; for nominal axes the baseline extreme pair's difference (pp). The level estimates move by several pp across the sweep (their develop intervals are 5-20 pp wide, see section 8), mostly non-monotonically; the table lists how the axis-level finding behaves:

{swp_md}
**Blindness: ticker-block label permutation** (K = {K}; `charts_A/a06_calibration_shuffled_labels.html`, `a07_calibration_by_test.html`). Each permutation reassigns whole tickers' label arrays to other tickers within the slice (R1, which is the clock and cannot be permuted across event-days, uses a random circular time shift per ticker block) and re-runs eligibility, estimates and a B = 500 bootstrap for all 36 tests (about 33 testable). **Share of testable tests with p_boot < 0.10 under shuffled labels: mean {f(float(cal.share_p_lt_010.mean()), 3)}** (SD {f(float(cal.share_p_lt_010.std()), 3)}, range {f(float(cal.share_p_lt_010.min()), 3)} to {f(float(cal.share_p_lt_010.max()), 3)}; ordinal tests {f(sh_ord, 3)}, nominal {f(sh_nom, 3)}), against the nominal 0.10; share with p_boot < 0.05: {f(sh05, 3)} against 0.05. The bootstrap p is therefore anti-conservative by a factor of about 1.5 on these tests (the nominal-axis p also carries the optimism of choosing the extreme pair on the same data). On the real labels {n_lt10} of {n_testable} tests ({f(real_share, 3)}) have p_boot < 0.10; {f(100*frac_perm_ge, 0)}% of the permutations reach that share. By axis, share of the 100 permutations with p_boot < 0.10:

{cal_by_md}
A number of time-varying axes (R8a, R8b in particular) show p < 0.10 more often than 10% under shuffled labels for S2 and S3: their labels carry a time-of-day structure that survives swapping the label arrays between tickers, so a trend across them can arise from the clock alone. The permutation p (`p_perm_dev`) reads the observed develop statistic against these shuffled statistics (floor 1/101); for the statistics above, the tests with p_perm < 0.10 are: {', '.join(f"{r.stat} {r.axis.split('_')[0]} ({r.p_perm_dev:.3f})" for r in T[T['p_perm_dev'] < 0.10].itertuples())}.

## 8. Per-level descriptive tables (not tested individually)

Forest plots: `charts_A/a01_forest_S1.html`, `a02_forest_S2.html`, `a03_forest_S3.html` (develop, 2023, first-seen develop; n in the axis labels and hover). Estimates in pp (S1, S2) and bp per SD (S3, winsorized; the raw-outcome coefficient is in `levels_A.csv`, columns `estimate_raw_outcome`). 95% intervals resample whole tickers of the slice (whole-slice ticker universe, so a level with few tickers gets a wide interval). "in test?" = eligible by the plan; a level with fewer than 5 tickers in the check slice has no interval.

### S1 young minus aged pull hazard (pp per 10 s), dist in [0, 0.5) sigma-minutes
{lvl_mds['S1']}
### S2 large orders, approaching minus flat (pp per 10 s), dist in [0, 0.5)
{lvl_mds['S2']}
### S3 bid-side aged near-band share, 60 s forward return, winsorized (bp per SD)
{lvl_mds['S3']}
## 9. Every configuration tried

- Real labels, 36 tests + 3 sensitivity tests (day-level halt), B = 2000. Pooled references on the regular-session population and (for R1) the all-phase population.
- Controls: same-ticker derangement (5 seeds, 9 testable tests), any-day derangement (5 seeds), ticker-block permutation / R1 circular shift (K = 100, B = 500), null sweep on 'large' (8 threshold configurations x 12 axes x 2 slices), positive control (6 age bins x 4 phases x 2 slices).
- Reconciliation also run on S2 all-distance and S1 age x distance cells (not used as tests).
- No threshold, level, axis or statistic was changed after an outcome was read. The two first-pass choices that changed after outcomes were seen: (i) the permutation null for R1 (the first permutation run left R1 unchanged because the label is the clock, giving a spurious "always significant"; replaced by a ticker-block time shift before any calibration number was used); (ii) the any-day derangement variant was added after the same-ticker placebo was found to retain 90 event-days. Both are controls, not tests; neither changes a p_boot.

## 10. Deviations from the pre-registration and the brief

1. S2 is the within-0.5-sigma-minutes version; the report's +0.95 headline (all distances) is reconciled but not tested.
2. Eligibility also requires 20 develop tickers in the statistic's smaller arm (plan section 2).
3. R1 uses premarket + regular session; other axes the regular session.
4. R5: the check slice contains only the 2023 level, so rule (b) cannot be assessed for R5 by the letter (marked n/a). R10b has one eligible level in develop (the ETH-dominant level has 5 develop tickers): not testable, p = 1 for pooling. R10a is static by construction: the first-seen sign (rule c) is not defined (n/a), and its S2 check is n/a.
5. A same-ticker derangement is almost empty at this event count; the any-day variant is an addition; R1 cannot be deranged or permuted by label, so the R1 blindness null is a circular time shift.
6. Charts show ticker-cluster bootstrap intervals, not per-ticker strips (ticker-level strips of each level x statistic would be 114 panels); the contract's distribution-first rule is met by the interval plus n, not the full distribution (deviation recorded). Okabe-Ito palette, at most three series per chart; no accessibility validator was available offline. Charts a01, a02, a04, a06, a08, a10 were rendered to PNG with kaleido; a01, a06 and a08 were inspected.
7. Extra columns in `tests_A.csv` after the brief's: `p_perm_dev`, `n_perm_valid`, `K_perm`, `p_check_boot`, rule (b)/(c) flags, `p_floor`, extremes, derangement p. The permutation p is an addition for calibration; it replaces nothing.

## 11. Limitations

- Nasdaq-only; replaces are invisible; young-order pulls partly re-quoting; 25,000-row thinning per event-day (point estimates unbiased, intervals slightly wide).
- Event-level axes are hindsight strata; R6 carries the archive's selection; R8a/R8b/R2 have unlabelled stretches (premarket start, before tau), which differ by axis, so the populations behind two axes are not the same rows.
- Few levels per axis: the Spearman trend over 3-5 levels takes a handful of values and its bootstrap interval is coarse; a stable non-monotone ordering produces a small p.
- Thin cells: S2 has 5,523 rows in 2020-22; most levels have 30-200 tickers in the smaller arm and intervals of 5-20 pp; first-seen reads are sign checks in most levels; 2023 first-seen reads have 12 tickers.
- Extremes of nominal axes are chosen on develop; 2023 is the test. The 2023 slice has 112 tickers, overlapping with develop tickers (repeat names).
- The bootstrap p is anti-conservative (section 7); the permutation p has its own limitation for time-varying labels (the shuffled labels keep their time-of-day structure).

## 12. What this does NOT show

It does not show a regime in which any resting-order property is tradeable or that reopens D24/D25 (no trade, cost or fill was simulated); it does not show a mechanism for any level difference; it does not test the level-crossing statistics (agent B); it does not read 2024 or 2025; it says nothing about other venues' books. A test with a small p is a statement about a rank ordering of level estimates, not about an effect size: the level tables hold the sizes (most S3 levels lie between about -1.5 and -7 bp per SD against a median spread of about 50 bp and the 71 bp stack of record).

## 13. Options for Cooper (not recommendations)

1. **Which p to pool for BH.** (a) p_boot as pre-registered (anti-conservative by about 1.5x on shuffled labels); (b) p_perm (calibrated by construction against shuffled labels, but time-varying labels keep their clock structure); (c) both, BH run twice. The two disagree most for R1, R8b and R3.
2. **S2 definition.** The within-0.5 version is thin (5,523 rows pooled). Option: also run the report's all-distance S2 (291,654 rows) as a separate, labelled family, or loosen the 'large' threshold range declared by the sweep.
3. **Population for non-R1 axes.** Premarket-inclusive runs for R2 (time since tau), R3, R8, R9 could be added as a separate labelled family.
4. **Same-ticker derangement** is not feasible at this event count; the any-day variant and the permutation are the usable negative controls. Option: accept them as the pre-registered control, or add events.
5. **R5 check.** Option: redefine the R5 check as 2023 versus the develop pooled value (a new, separately logged test), or leave R5 as not satisfiable by the letter.

## 14. Reproduction

```
set PYTHONPATH=E:/Trading Research   (interpreter E:/Trading Research/.venv/Scripts/python.exe)
python research/databento_mbo/regimes/a_extract.py jobs 2        # per-event caches, resumable, ~25 s with the studies' npz caches in place (SNDL 2021-11-12 errors by design)
python research/databento_mbo/regimes/a_reconcile.py             # ~7 s; writes artifacts/a_reconciliation.json
python research/databento_mbo/regimes/a_run_main.py              # ~35 s: 36 + 3 tests, levels, sweep, positive control
python research/databento_mbo/regimes/a_run_controls.py 2 100    # ~4 min with 2 workers: derangements and K = 100 permutations
python research/databento_mbo/regimes/a_finalize.py              # tests_A.csv, calibration, charts (~20 s)
python research/databento_mbo/regimes/a_report.py                # this file
```
Data load for any script about 20 s (418 caches, 994,127 kept rows, 837,027 valid snapshots).
"""
    (RES / "REPORT_A.md").write_text(txt, encoding="utf-8")
    shutil.copy(RES / "REPORT_A.md", LB.ROOT / "results" / "reports" / "databento_mbo_regimes_A_report.md")
    print("report written", len(txt))


if __name__ == "__main__":
    main()
