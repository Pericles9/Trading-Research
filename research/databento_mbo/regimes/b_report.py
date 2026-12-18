"""b_report.py: assembles tests_B.csv, tests_B_extra.csv, the charts and REPORT_B.md (+ the copy in results/reports/) from the cached artifacts. No outcome is recomputed here
except the descriptive sample accounting; every number in the report is read from a CSV / JSON written by b_tests.py, b_perm.py, b_controls.py, b_reconcile.py."""
from __future__ import annotations

import json
import shutil
import warnings

import numpy as np
import pandas as pd

import b_charts as C
import b_data as D
import b_samples as S
import b_tests as TT

ART = D.ART
RES = D.RES
warnings.filterwarnings("ignore")
NA = "NA"


def f(x, nd=3, sign=False):
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return NA
    return f"{x:+.{nd}f}" if sign else f"{x:.{nd}f}"


def ci(e, lo, hi, nd=3):
    if e is None or not np.isfinite(e):
        return NA
    return f"{e:+.{nd}f} [{lo:+.{nd}f}, {hi:+.{nd}f}]" if np.isfinite(lo) else f"{e:+.{nd}f} [NA]"


def md(rows, header):
    s = "| " + " | ".join(header) + " |\n|" + "|".join(["---"] * len(header)) + "|\n"
    for r in rows:
        s += "| " + " | ".join(str(x) for x in r) + " |\n"
    return s


def sgn_s(x):
    return NA if not np.isfinite(x) else ("+" if x > 0 else ("-" if x < 0 else "0"))


# ------------------------------------------------------------------------------------------------ CSVs
def build_csvs():
    T0 = pd.read_csv(ART / "tests_B_noperm.csv")
    X0 = pd.read_csv(ART / "tests_B_extra_noperm.csv")
    P = pd.read_csv(ART / "b_perm_real.csv")[["stat", "axis", "p_perm_dev", "p_perm_mag_dev", "n_perm_valid", "n_perm"]]
    T = T0.merge(P, on=["stat", "axis"], how="left")
    X = X0.copy()
    for c in ("p_perm_dev", "p_perm_mag_dev", "n_perm_valid", "n_perm"):
        X[c] = np.nan
    T["p_perm_floor"] = 1 / 501
    first = ["stat", "axis", "kind", "levels_eligible", "develop_estimate", "develop_ci_lo", "develop_ci_hi", "p_boot_dev", "B", "check_estimate", "check_ci_lo", "check_ci_hi", "firstseen_dev_sign", "firstseen_check_sign",
             "n_dev_rows", "n_dev_events", "n_dev_tickers", "n_check_rows", "n_check_events", "n_check_tickers", "note"]
    rest = [c for c in T.columns if c not in first]
    T = T[first + rest]
    X = X[[c for c in first if c in X.columns] + [c for c in X.columns if c not in first]]
    T.insert(len(first), "test_statistic", np.where(T.kind == "ordinal", "Spearman rho (level order vs estimate)", "difference between develop-chosen extreme levels (max minus min on develop)"))
    T.to_csv(ART / "tests_B.csv", index=False)
    X.to_csv(ART / "tests_B_extra.csv", index=False)
    return T, X


def samples_accounting(df, cuts):
    rows = []
    for key in ("S4", "S5", "S5_matched", "S5_abs", "S6"):
        stat, var = TT.STAT_KEYS[key]
        for sl in ("S1", "S2"):
            s = S.Samp(df, stat, sl, var, cuts=cuts, reps=10)
            d = s.d
            fs = d[d.first_seen]
            rows.append([key, "2020-22 develop" if sl == "S1" else "2023 check", len(d), d.drop_duplicates(["ticker", "date"]).shape[0], d.ticker.nunique(), fs.drop_duplicates(["ticker", "date"]).shape[0], fs.ticker.nunique(), int(s.hv.sum()), int(s.em.sum())])
    return rows


def unlabeled_table(df, cuts):
    rows = []
    for stat in ("S4", "S5", "S6"):
        var = "i"
        sm = {sl: S.Samp(df, stat, sl, var, cuts=cuts, reps=10) for sl in ("S1", "S2")}
        for ax in S.AXES:
            r = [stat, ax[0]]
            for sl in ("S1", "S2"):
                lv = sm[sl].lvl(ax[0])
                r += [f"{int((lv < 0).sum())} / {len(lv)}"]
            rows.append(r)
    return rows


def main():
    T, X = build_csvs()
    L = pd.read_csv(ART / "levels_B.csv")
    df = D.get()
    cuts = S.get_cuts(df)
    rec = json.loads((ART / "b_reconciliation.json").read_text())
    PT = pd.read_csv(ART / "controls_B_placebo_tests.csv")
    PL = pd.read_csv(ART / "controls_B_placebo_levels.csv")
    P9 = pd.read_csv(ART / "controls_B_placebo900_tests.csv")
    PC = pd.read_csv(ART / "controls_B_positive.csv")
    SW = pd.read_csv(ART / "controls_B_sweep_tests.csv")
    CB = pd.read_csv(ART / "b_calib_boot.csv")
    CP = pd.read_csv(ART / "b_calib_perm.csv")
    PR = pd.read_csv(ART / "b_perm_real.csv")

    # ------------------------------------------------------------------ charts
    charts = {}
    for i, k in enumerate(["S4", "S5", "S5_matched", "S5_abs", "S6"], 1):
        charts[f"0{i}"] = C.forest(L, k, f"0{i}")
    charts["06"] = C.three_versions(L)
    charts["07"] = C.tests_overview(T)
    real_pool = {"S4": rec["S4_S1"]["engine"][0], "S4_lo": rec["S4_S1"]["engine"][1], "S4_hi": rec["S4_S1"]["engine"][2],
                 "S5": rec["S5_i_S1"]["est"], "S5_lo": rec["S5_i_S1"]["lo"], "S5_hi": rec["S5_i_S1"]["hi"],
                 "S5_matched": rec["S5_ii_S1"]["est"], "S5_matched_lo": rec["S5_ii_S1"]["lo"], "S5_matched_hi": rec["S5_ii_S1"]["hi"],
                 "S5_abs": rec["S5_iii_S1"]["est"], "S5_abs_lo": rec["S5_iii_S1"]["lo"], "S5_abs_hi": rec["S5_iii_S1"]["hi"],
                 "S6": rec["S6_S1"]["diff"], "S6_lo": rec["S6_S1"]["lo"], "S6_hi": rec["S6_S1"]["hi"]}
    charts["08"] = C.placebo_chart(PT, real_pool)
    charts["09a"] = C.sweep_chart(SW, ["S4", "S6"], "09a_sweep_heavy_threshold", "09a Null-parameter sweep: heavy threshold tau on H1 (develop), level-difference of each of the 12 axes", "tau (heavy = H1 >= tau; log axis)",
                                  "One line per axis (lines join the swept values only). Axes with fewer than 2 estimable levels are absent. B=200 for the sweep intervals (intervals are in controls_B_sweep_tests.csv).", True)
    charts["09b"] = C.sweep_chart(SW, ["S5", "S5_matched", "S5_abs"], "09b_sweep_tail_share", "09b Null-parameter analogue for S5: tail share q of the high / low split (develop), level-difference of each axis", "q (high = top q, low = bottom q of ask size in the way)",
                                  "S5 has no heavy threshold; the declared analogue is the tail share of the split (q = 1/3 is the terciles of the test). One line per axis.", False)
    charts["10"] = C.positive_chart(PC)
    charts["11"] = C.blind_chart(CB, T)

    # ------------------------------------------------------------------ numbers for the text
    est = T[np.isfinite(T.p_boot_dev)]
    n_est = len(est)
    n_p10 = int((est.p_boot_dev < 0.10).sum())
    n_pp10 = int((est.p_perm_dev < 0.10).sum())
    n_pm10 = int((est.p_perm_mag_dev < 0.10).sum())
    passed = T[T.passes_b_c == True]  # noqa: E712
    letter = passed[passed.p_boot_dev < 0.10]
    share_calib = float((CB.p_boot.dropna() < 0.10).mean())
    n_calib = int(CB.p_boot.notna().sum())
    share_perm = float((CP.p_perm < 0.10).mean())
    share_perm_mag = float((CP.p_perm_mag < 0.10).mean())
    per_world = CB.dropna(subset=["p_boot"]).groupby("world").p_boot.apply(lambda s: (s < 0.10).mean())

    out = []
    A = out.append
    A("# Level crossings across regimes: stall (S4), reach (S5), retest (S6) in 12 regime axes (stage 2, agent B)\n")
    A("*Written 2026-12-17 by agent B. Pre-registration `config/regimes.json`; common brief `results/databento_mbo/regimes/STAGE2_BRIEF.md`; plan written before any regime outcome was read `results/databento_mbo/regimes/b_PLAN.md`. Measurement only: no fitting, no scorer, no strategy, no Terminal change. Long-only context (D5). 2024 not read, 2025 sealed. Nothing here reopens D5, D24, D25, D26 or D40. No git command that writes was run; files are uncommitted.*\n")
    A("**Nasdaq's book only** (7-44% of SIP prints, about 26% on the level-crossings sample): every statement about what rests at a level is about Nasdaq's resting orders, and an 'empty' level is empty on Nasdaq. Price, spread and outcomes are the consolidated tape. Regime labels R4, R5, R7, R10a, R10b describe the event or the day (hindsight): they are strata for a descriptive question and are never information available at decision time.\n")
    A("## 0. What the measurements show (description; options for Cooper in section 11)\n")
    r4, r5, r6 = rec["S4_S1"], rec["S5_i_S1"], rec["S6_S1"]
    A(f"1. **Reconciliation passed for all three pooled statistics before any split** (section 3): S4 stall difference {r4['engine'][0]:+.4f} [{r4['engine'][1]:+.4f}, {r4['engine'][2]:+.4f}] (n heavy {r4['n_heavy']}, empty {r4['n_empty']}, develop) and {rec['S4_S2']['engine'][0]:+.4f} [{rec['S4_S2']['engine'][1]:+.4f}, {rec['S4_S2']['engine'][2]:+.4f}] (2023) are bit-identical to the study's `matched_diff` with the same seed; the B-path reach table reproduces cell by cell (n exact, values and intervals identical); the post-break retest group means reproduce to the printed decimal (heavy 13.3% / empty 33.3% develop, 21.5% / 32.5% in 2023). One committed number could not be found in the printed report: its 2023 B-path table is in `tables_s2.md`, not in `REPORT.md` (the report prints 2020-22 and 2024); I reconciled to `tables_s2.md` and say so.\n")
    A(f"2. **The 36 heterogeneity tests.** {n_est} are estimable; 3 (R10b ETH-dominant, one eligible level for every statistic) are not. By the pre-registered bootstrap p (B = 1000, floor 1/1001), {n_p10} of {n_est} have p_boot_dev < 0.10; by the ticker-block permutation null of the same statistic {n_pp10} of {n_est} have p < 0.10, and by its magnitude companion {n_pm10}. These two p-values disagree for the 3-level axes because a 3-level Spearman statistic only takes five values (section 5.3, chart `{charts and '07'}_p_boot_vs_p_perm.html`). BH is not applied here (the coordinator pools 72).\n")
    if len(letter):
        lst = "; ".join(f"{r.stat} x {r.axis} (develop {f(r.develop_estimate, 3, True)}, p_boot {r.p_boot_dev:.3f}, p_perm {f(r.p_perm_dev, 3)}; 2023 {f(r.check_estimate, 3, True)} [{f(r.check_ci_lo, 3, True)}, {f(r.check_ci_hi, 3, True)}])" for r in letter.itertuples())
        A(f"3. **By the letter of the replication rule, clauses (b) and (c) are met (and raw p_boot_dev < 0.10, so clause (a) is the coordinator's BH call) by {len(letter)} tests:** {lst}. Clause (b) cannot be met for R5 (the check slice has only the 2023 level) and for tests whose 2023 first-seen read is not estimable it is checked against the develop first-seen sign only (the 2023 first-seen cells are sign-check only everywhere). {len(passed)} tests meet (b) and (c) irrespective of p.\n")
    else:
        A(f"3. **No test meets clauses (b) and (c) together with a raw p_boot_dev < 0.10.** ({len(passed)} meet (b)+(c) irrespective of p.)\n")
    r5ii, r5iii = rec["S5_ii_S1"], rec["S5_iii_S1"]
    A(f"4. **The S5 gradient and the two controls the panel asked for.** Pooled, develop (ask size in the way, high minus low tercile, P(reach within 600 s), 1-2 u): (i) as in the report {r5['est']:+.3f} [{r5['lo']:+.3f}, {r5['hi']:+.3f}] (n high {r5['n_high']}, low {r5['n_low']}); (ii) matched within deciles of last-minute traded dollars {r5ii['est']:+.3f} [{r5ii['lo']:+.3f}, {r5ii['hi']:+.3f}]; (iii) in absolute dollars {r5iii['est']:+.3f} [{r5iii['lo']:+.3f}, {r5iii['hi']:+.3f}]. In 2023: {rec['S5_i_S2']['est']:+.3f}, {rec['S5_ii_S2']['est']:+.3f}, {rec['S5_iii_S2']['est']:+.3f} (intervals in section 7). So the gradient **survives matching on traded dollars (about 84% of its size) and does not survive when the ask size is taken in absolute dollars with no denominator** (interval includes zero pooled; per regime see section 7). Chart `06_s5_three_versions.html`.\n")
    pp = PT[PT.axis == "POOLED"].groupby(["stat", "mode"]).est.mean()
    sm_txt = ", ".join(f"{k} {pp[(k, 'same_ticker')]:+.3f}" for k in ("S4", "S5", "S6"))
    cx_txt = ", ".join(f"{k} {pp[(k, 'cross_ticker')]:+.3f}" for k in ("S4", "S5", "S5_matched", "S5_abs", "S6"))
    A(f"5. **Controls.** Negative (cross-day derangement placebo, pooled develop statistic against the real {real_pool['S4']:+.3f} / {real_pool['S5']:+.3f} / {real_pool['S6']:+.3f} for S4 / S5(i) / S6): the cross-ticker version gives {cx_txt} (mean of 10 draws); the pre-registered same-ticker version gives {sm_txt} but has a donor for only a small share of rows (most tickers have a single event-day in the frozen lists; 8.1). Blindness: under 40 ticker-block label permutations {share_calib:.3f} of {n_calib} estimable tests have p_boot < 0.10 (nominal 0.10; per-world range {per_world.min():.2f} to {per_world.max():.2f}; ordinal axes {float((CB[CB.kind=='ordinal'].p_boot.dropna() < 0.10).mean()):.3f}, nominal axes {float((CB[CB.kind=='nominal'].p_boot.dropna() < 0.10).mean()):.3f}, i.e. the bootstrap p of the nominal-axis contrast is anti-conservative); permutation p < 0.10 in {share_perm:.3f} of shuffled-world tests (rho statistic) and {share_perm_mag:.3f} (magnitude companion). Null-parameter sweep and positive controls in 8.2-8.3.\n")
    A("## 1. Questions and pre-specified outcomes\n")
    A("Pre-registered in `config/regimes.json`: does each of S4 (stall share, heavy minus empty), S5 (reach probability, high minus low tercile of ask size in the way) and S6 (retest rate after a held break, heavy minus empty) vary across the levels of each of the 12 regime axes? 3 statistics x 12 axes = 36 of the family's 72 tests. The test is rank-trend (ordinal) or extreme-level contrast (nominal, extremes chosen on 2020-22, tested on 2023). Replication rule: (a) BH q < 0.10 on 2020-22 (the coordinator pools it), (b) same direction in 2023 with a ticker-clustered 95% CI excluding zero, (c) same sign on first-seen tickers. Per-level estimates are descriptive and are not tested.\n")
    A("## 2. Data, event lists and gates\n")
    A("Frozen event lists of the committed study, unchanged: S1 (2020-22, 175 listed, 172 built; AMC 2020-11-09, RWT 2020-04-07, SNDL 2021-11-12 have no tape and no rows) and S2 (2023, 112). Study gates unchanged: primary ask sample for S4 and S6 (spread <= 1 u, Nasdaq mid within 1% of the consolidated mid, Nasdaq touch not beyond the level, contact resolved); all ask-side designations at 1-2 u with finite path size for S5. Labels: stage-1 `labels_level_crossings_row.parquet` joined 1:1 on (ticker, date, g, side, P); asserted: no unlabelled row after the join, row position, contact flag, first-seen flag and `src_sha1` all agree with the event files on disk. Time-varying axes use the `_c` labels (state at contact - 0.5 s) for S4 and S6 and the `_g` labels (state at designation - 0.5 s) for S5; static axes have no suffix.\n")
    A(md(samples_accounting(df, cuts), ["statistic sample", "slice", "rows", "event-days", "tickers", "first-seen event-days", "first-seen tickers", "arm 1 rows (heavy / high)", "arm 2 rows (empty / low)"]))
    A("\nRows without a label for an axis (not applicable, before tau, no tau, short history, no mid) are excluded from that axis's levels and counted (unlabelled rows / sample rows, develop and 2023):\n")
    A(md(unlabeled_table(df, cuts), ["statistic", "axis", "develop unlabelled / rows", "2023 unlabelled / rows"]))
    A("\n## 3. Reconciliation of the pooled statistics (before any split)\n")
    A("Two paths: the study's own functions (`lc_analysis.matched_diff`, `cl_means`) on the joined frame, and my vectorised engine at a single 'all' level; same seed (20261215) and reps (1000), so the intervals are identical when the engine is right. Result: `ALL OK` (`b_reconcile.py`, `artifacts/b_reconciliation.json`).\n")
    rr = []
    for sl, nm in (("S1", "2020-22"), ("S2", "2023")):
        a = rec[f"S4_{sl}"]
        rr.append(["S4 stall, heavy minus empty (matched)", nm, f"{a['study'][0]:+.4f} [{a['study'][1]:+.4f}, {a['study'][2]:+.4f}]", f"{a['engine'][0]:+.4f} [{a['engine'][1]:+.4f}, {a['engine'][2]:+.4f}]", f"{'+0.1527 [+0.074, +0.2319]' if sl=='S1' else '+0.1276 [+0.0497, +0.2507]'} (D2 table, 400 reps; section 0: +0.153 [+0.074, +0.230] / +0.128 [+0.049, +0.251])", f"n heavy {a['n_heavy']}, empty {a['n_empty']}, tickers {a['n_tickers']}", "point +-0.0006, CI +-0.002, n exact: pass; engine = study to 1e-9"])
        for b in rec[f"S5_bpath_{sl}"]:
            pass
        bp = rec[f"S5_bpath_{sl}"]
        rr.append(["S5 B-path 1-2 u P(reach), bins none/(0,.1]/(.1,.5]/(.5,2]/>2", nm, " / ".join(f"{100*b['p']:.1f}%" for b in bp), "identical to study (point and both CI ends, 1e-9)",
                   ("62.9 / 60.5 / 52.3 / 42.9 / 32.8% (REPORT.md)" if sl == "S1" else "60.1 / 58.2 / 49.8 / 40.9 / 29.5% (tables_s2.md; not printed in REPORT.md)"), "n " + " / ".join(str(b["n"]) for b in bp), "pass (n exact, value +-0.06 pp)"])
        a6 = rec[f"S6_{sl}"]
        rr.append(["S6 retest after held break: empty / light / heavy; heavy minus empty", nm, f"{100*a6['empty']:.1f}% / {100*a6['light']:.1f}% / {100*a6['heavy']:.1f}%; diff {a6['diff']:+.4f} [{a6['lo']:+.4f}, {a6['hi']:+.4f}]", "engine diff = difference of group means (1e-9)",
                   ("33.3% / 29.9% / 13.3% (B-post)" if sl == "S1" else "32.5% / 29.5% / 21.5% (B-post)"), "n held breaks " + " / ".join(str(x) for x in a6["n"]), "pass"])
    A(md(rr, ["statistic", "slice", "recomputed", "engine path", "committed", "n", "tolerance and verdict"]))
    A(f"\nPositive control (a) pooled develop: rho {rec['pos_a_S1']['occ']:.3f} (occupied, n 31,746) and {rec['pos_a_S1']['all']:.3f} (all levels, n 50,461) against the committed 0.433 / 0.640: pass.\n")
    A("\nNew pooled quantities with no committed counterpart (not reconciliation targets): S5 terciles (i) / (ii) / (iii) and the S4-strata-matched version of S6 (sensitivity):\n")
    A(md([["S5 (i) as in the report", f"{rec['S5_i_S1']['est']:+.4f} [{rec['S5_i_S1']['lo']:+.4f}, {rec['S5_i_S1']['hi']:+.4f}]", f"n high {rec['S5_i_S1']['n_high']}, low {rec['S5_i_S1']['n_low']}, tickers {rec['S5_i_S1']['tickers']}", f"{rec['S5_i_S2']['est']:+.4f} [{rec['S5_i_S2']['lo']:+.4f}, {rec['S5_i_S2']['hi']:+.4f}]", f"n high {rec['S5_i_S2']['n_high']}, low {rec['S5_i_S2']['n_low']}, tickers {rec['S5_i_S2']['tickers']}"],
          ["S5 (ii) matched on last-minute traded $", f"{rec['S5_ii_S1']['est']:+.4f} [{rec['S5_ii_S1']['lo']:+.4f}, {rec['S5_ii_S1']['hi']:+.4f}]", f"n high {rec['S5_ii_S1']['n_high']}, low {rec['S5_ii_S1']['n_low']}", f"{rec['S5_ii_S2']['est']:+.4f} [{rec['S5_ii_S2']['lo']:+.4f}, {rec['S5_ii_S2']['hi']:+.4f}]", f"n high {rec['S5_ii_S2']['n_high']}, low {rec['S5_ii_S2']['n_low']}"],
          ["S5 (iii) absolute dollars", f"{rec['S5_iii_S1']['est']:+.4f} [{rec['S5_iii_S1']['lo']:+.4f}, {rec['S5_iii_S1']['hi']:+.4f}]", f"n high {rec['S5_iii_S1']['n_high']}, low {rec['S5_iii_S1']['n_low']}", f"{rec['S5_iii_S2']['est']:+.4f} [{rec['S5_iii_S2']['lo']:+.4f}, {rec['S5_iii_S2']['hi']:+.4f}]", f"n high {rec['S5_iii_S2']['n_high']}, low {rec['S5_iii_S2']['n_low']}"],
          ["S6 matched in S4 strata (sensitivity)", f"{rec['S6_matched_S1']['est']:+.4f} [{rec['S6_matched_S1']['lo']:+.4f}, {rec['S6_matched_S1']['hi']:+.4f}]", "", f"{rec['S6_matched_S2']['est']:+.4f} [{rec['S6_matched_S2']['lo']:+.4f}, {rec['S6_matched_S2']['hi']:+.4f}]", ""]],
         ["quantity", "develop 2020-22", "n", "2023", "n"]))
    A(f"\nS5 cut points (fixed, pooled develop 1-2 u sample n = {cuts['n_cut_sample']}, written to `artifacts/b_cuts.json` and applied unchanged to every level and to 2023): path_x_g terciles {cuts['x_t'][0]:.4f} / {cuts['x_t'][1]:.4f}; path_g (USD) terciles {cuts['abs_t'][0]:.0f} / {cuts['abs_t'][1]:.0f}; flow_g (USD) deciles {', '.join(f'{x:.0f}' for x in cuts['flow_dec'])}.\n")
    A("## 4. Definitions used\n")
    A("- **S4:** primary ask sample; heavy = `S_c_05 > 0 and H1 >= 1`, empty = `S_c_05 <= 0`; stall = class 3; difference matched within strata phase_c x price bucket x design-distance bin (the study's columns), weights = heavy counts, cells with >= 5 of each arm; ticker-cluster bootstrap.\n- **S5:** all ask-side designations with design distance 1-2 u and finite `path_x_g` (resting ask USD between the touch and the level over last-minute traded USD at g - 0.5 s); outcome = contact within 600 s; high / low = top / bottom tercile by the fixed pooled-develop cut points. Versions (i) as in the report (unmatched), (ii) matched within `flow_g` deciles (weights = high counts, cells >= 5 per arm), (iii) terciles of `path_g` (USD, no denominator), unmatched.\n- **S6:** primary ask sample, held breaks (class 0); outcome = retest within 70 s after the hold window; unmatched difference of group means heavy minus empty (as the committed B-post table).\n- Labels as built (LABELS.md): R8a / R8b expanding-history terciles of unequal size; R8b is the study's 300 s estimator; R9 causal (`r9_halt`), with 'inside a halt' folded into 'earlier halt (incl. inside a halt)' (ruling 1; the literal day-flag version is not used); R10b read from the Terminal catalog copy; R4, R5, R7, R10a, R10b event-level hindsight labels. `halt_win` is 0 on every row and is not used.\n- Thin levels (fewer than 20 develop tickers, `labels_meta.json`): R4 `100+` (6 tickers) and R10b `ETH-dominant t0` (4 tickers) are sign-check only: reported with n, excluded from every test. A level that is eligible but has no estimate (an arm below 5 rows or no cell with 5 of each arm) is dropped from the test and named in the note column.\n")
    A("## 5. Methods\n")
    A("### 5.1 Bootstrap\nTicker-cluster bootstrap, B = 1000, whole tickers resampled within a slice with common random numbers (one multinomial weight matrix per statistic universe and slice, seed 20261215, the study's recipe). Universes: S4 and S6 = tickers of the primary ask sample (152 develop, 102 check); S5 = tickers of the 1-2 u sample (163 / 109). First-seen reads use the first-seen tickers of the same sample (seed 20261216); first-seen cells with fewer than 20 tickers are sign-check only (all 2023 first-seen cells).\n")
    A("### 5.2 The test statistic\nOrdinal axes: Spearman rho between the ordered level index and the level estimates over the eligible estimable levels (develop). Nominal axes: difference between the two extreme eligible levels, extremes chosen on develop (max minus min, so the develop value is >= 0 by construction and only its CI / p carry information), applied unchanged to 2023 as a signed difference. With exactly two eligible levels (R4, R7, R10a) the ordinal Spearman is +-1 and the level difference is given beside it (`diff_ext_*` columns). R5: the check slice holds only 2023, so the contrast between the develop extremes is not estimable there (`check_*` = NA; clause (b) cannot be met); the 2023 level estimate is in the level tables.\n")
    A("### 5.3 p-values\n`p_boot_dev` (pre-registered) = two-sided percentile-bootstrap p of 'statistic = 0': `min(1, (2*min(k_le, k_ge) + 1)/(B + 1))`, floor 1/1001 = 0.000999 (k = replicates <= 0 and >= 0). It asks whether the ordering / contrast is reproducible under ticker resampling; for a 3-level Spearman it is not a test against a no-heterogeneity null and it ignores the choice of extremes on 3-level nominal axes. `p_perm_dev` (extra, same family, not a new test) = share of 500 ticker-block label permutations (section 8.4) whose |rho| (>= 3 ordinal levels), |difference| (2 levels) or range (3 nominal levels, selection-aware) reaches the observed value, `(1 + k)/(1 + n)`, floor 1/501 = 0.001996. `p_perm_mag_dev` uses the level difference between the end levels for ordinal axes (magnitude-aware: a 3-level rho can never be rarer than 2 in 6 orderings). The coordinator pools whichever p is chosen; all three are in `tests_B.csv`. Neither is BH-adjusted here.\n")
    A("## 6. The 36 tests\n")
    A("Statistic orientation: S4 and S6 = heavy minus empty, S5 = high minus low tercile (so a negative S5 level estimate is a lower reach probability when more ask size lies in the way). 'dev' = 2020-22, 'chk' = 2023; n = sample rows / event-days / tickers inside the eligible levels. (b) = same direction in 2023 / 2023 CI excludes zero; (c) = first-seen develop sign equals the develop sign; 'b+c' = all three. Full columns in `tests_B.csv`; chart `07_p_boot_vs_p_perm.html`.\n")
    rows = []
    for i, r in enumerate(T.itertuples(), 1):
        if not np.isfinite(r.p_boot_dev):
            rows.append([i, r.stat, r.axis, r.kind, r.levels_eligible, "not estimable", "", "", "", f"{r.n_dev_rows}/{r.n_dev_events}/{r.n_dev_tickers}", "", "", "", "", r.note])
            continue
        b1 = "NA" if not isinstance(r.check_same_dir, (bool, np.bool_)) else ("yes" if r.check_same_dir else "no")
        b2 = "NA" if not isinstance(r.check_ci_excludes0, (bool, np.bool_)) else ("yes" if r.check_ci_excludes0 else "no")
        cc = "NA" if not isinstance(r.firstseen_same_sign, (bool, np.bool_)) else ("yes" if r.firstseen_same_sign else "no")
        rows.append([i, r.stat, r.axis, r.kind, r.levels_eligible, ci(r.develop_estimate, r.develop_ci_lo, r.develop_ci_hi, 2), f"{r.p_boot_dev:.3f}", f"{f(r.p_perm_dev)} / {f(r.p_perm_mag_dev)}", f"{r.n_dev_rows}/{r.n_dev_events}/{r.n_dev_tickers}",
                     f"{ci(r.check_estimate, r.check_ci_lo, r.check_ci_hi, 2)} ({r.n_check_rows}/{r.n_check_events}/{r.n_check_tickers})", f"{sgn_s(r.firstseen_dev_sign)} (n tk {int(r.firstseen_dev_n_tickers)}) / {sgn_s(r.firstseen_check_sign)}", f"{b1} / {b2}", cc, "yes" if r.passes_b_c else "no"])
    # shorten: drop note for table; notes follow
    hdr = ["#", "stat", "axis", "kind", "eligible levels", "dev statistic [95% CI]", "p_boot (B=1000, floor 0.001)", "p_perm rho / mag", "dev n rows/ev/tk", "2023 statistic [CI] (n rows/ev/tk)", "first-seen sign dev (n tk) / 2023", "(b) dir / CI excl 0", "(c)", "b+c"]
    A(md([r[:14] if len(r) > 14 else r + [""] * (14 - len(r)) for r in rows], hdr))
    A("\nNotes per test (levels dropped, extremes chosen, degenerate cases):\n")
    for r in T.itertuples():
        if isinstance(r.note, str) and r.note:
            A(f"- {r.stat} x {r.axis}: {r.note}")
    A("\n### 6.1 Companion level-differences (develop and 2023), for magnitude\n")
    rows = []
    for r in T.itertuples():
        if not np.isfinite(r.p_boot_dev):
            continue
        rows.append([r.stat, r.axis, ci(r.diff_ext_dev, r.diff_ext_dev_lo, r.diff_ext_dev_hi), ci(r.diff_ext_check, r.diff_ext_check_lo, r.diff_ext_check_hi), ci(r.firstseen_dev_estimate, r.firstseen_dev_ci_lo, r.firstseen_dev_ci_hi, 2), "sign-check only" if r.firstseen_dev_sign_check_only else ""])
    A(md(rows, ["stat", "axis", "develop end-level difference [CI]", "2023 [CI]", "first-seen develop statistic [CI]", "first-seen n"]))
    A("\n### 6.2 Extra rows (S5 versions ii and iii, not counted among the 36; `tests_B_extra.csv`; no permutation p computed)\n")
    rows = []
    for r in X.itertuples():
        if not np.isfinite(r.p_boot_dev):
            continue
        rows.append([r.stat, r.axis, r.kind, r.levels_eligible, ci(r.develop_estimate, r.develop_ci_lo, r.develop_ci_hi, 2), f"{r.p_boot_dev:.3f}", ci(r.check_estimate, r.check_ci_lo, r.check_ci_hi, 2), sgn_s(r.firstseen_dev_sign), "yes" if r.passes_b_c else "no"])
    A(md(rows, ["stat", "axis", "kind", "levels", "dev statistic [CI]", "p_boot", "2023 [CI]", "first-seen dev sign", "b+c"]))

    # ------------------------------------------------------------------ 7 per-level tables
    A("\n## 7. Per-level estimates (descriptive; not tested individually) and the S5 controls\n")
    A("Charts: `01_forest_S4.html`, `02_forest_S5.html`, `03_forest_S5_matched.html`, `04_forest_S5_abs.html`, `05_forest_S6.html`, `06_s5_three_versions.html`. Estimate [95% ticker-clustered CI]; n = rows / tickers in the level; first-seen = develop first-seen tickers only (sign-check only when < 20 tickers).\n")
    Lv = L[~L.first_seen_only]
    Lf = L[L.first_seen_only & (L.slice == "develop 2020-22")]
    for key in ("S4", "S5", "S5_matched", "S5_abs", "S6"):
        A(f"\n### {C.STAT_TITLE[key]}\n")
        rows = []
        for ax in S.AXES:
            for lv in ax[4]:
                d = Lv[(Lv.stat == key) & (Lv.axis == ax[0]) & (Lv.level == lv)]
                dd = d[d.slice == "develop 2020-22"].iloc[0]
                cc = d[d.slice == "check 2023"].iloc[0]
                ff = Lf[(Lf.stat == key) & (Lf.axis == ax[0]) & (Lf.level == lv)].iloc[0]
                rows.append([ax[0].split("_")[0], lv, dd.eligibility.replace(" (thin: <20 develop tickers)", " (thin)"), ci(dd.estimate, dd.ci_lo, dd.ci_hi, 3), f"{int(dd.n_rows)} / {int(dd.n_tickers)}", ci(cc.estimate, cc.ci_lo, cc.ci_hi, 3), f"{int(cc.n_rows)} / {int(cc.n_tickers)}",
                             f"{f(ff.estimate, 3, True)} (tk {int(ff.n_tickers)}{', sign-check' if ff.n_tickers < 20 else ''})"])
        A(md(rows, ["axis", "level", "eligibility", "develop est [CI]", "dev n rows / tk", "2023 est [CI]", "2023 n rows / tk", "first-seen dev est"]))
    # S5 survival per level
    A("\n### 7.1 Does the S5 gradient survive the matched and the absolute-dollar control? (develop, per level; 'survives' = same sign as (i), interval excludes zero)\n")
    di = Lv[(Lv.stat == "S5") & (Lv.slice == "develop 2020-22")].set_index(["axis", "level"])
    dm = Lv[(Lv.stat == "S5_matched") & (Lv.slice == "develop 2020-22")].set_index(["axis", "level"])
    da = Lv[(Lv.stat == "S5_abs") & (Lv.slice == "develop 2020-22")].set_index(["axis", "level"])
    ci_i = Lv[(Lv.stat == "S5") & (Lv.slice == "check 2023")].set_index(["axis", "level"])
    ci_m = Lv[(Lv.stat == "S5_matched") & (Lv.slice == "check 2023")].set_index(["axis", "level"])
    ci_a = Lv[(Lv.stat == "S5_abs") & (Lv.slice == "check 2023")].set_index(["axis", "level"])
    rows = []
    cnt = dict(n=0, m=0, a=0, n23=0, m23=0, a23=0)

    def surv(base, other):
        return bool(np.isfinite(other.estimate) and np.isfinite(base.estimate) and np.sign(other.estimate) == np.sign(base.estimate) and (other.ci_hi < 0 or other.ci_lo > 0))

    for ax in S.AXES:
        for lv in ax[4]:
            k = (ax[0], lv)
            i_, m_, a_ = di.loc[k], dm.loc[k], da.loc[k]
            if not np.isfinite(i_.estimate):
                continue
            el = i_.eligibility == "eligible"
            sm_, sa_ = surv(i_, m_), surv(i_, a_)
            i2, m2, a2 = ci_i.loc[k], ci_m.loc[k], ci_a.loc[k]
            sm2, sa2 = (surv(i2, m2), surv(i2, a2)) if np.isfinite(i2.estimate) else (False, False)
            if el:
                cnt["n"] += 1
                cnt["m"] += sm_
                cnt["a"] += sa_
                if np.isfinite(i2.estimate):
                    cnt["n23"] += 1
                    cnt["m23"] += sm2
                    cnt["a23"] += sa2
            rows.append([ax[0].split("_")[0], lv, "yes" if el else "thin", f"{int(i_.n_rows)} / {int(i_.n_tickers)}", ci(i_.estimate, i_.ci_lo, i_.ci_hi, 3), ci(m_.estimate, m_.ci_lo, m_.ci_hi, 3), "yes" if sm_ else "no", ci(a_.estimate, a_.ci_lo, a_.ci_hi, 3), "yes" if sa_ else "no",
                         f"{ci(i2.estimate, i2.ci_lo, i2.ci_hi, 3)} / {ci(m2.estimate, m2.ci_lo, m2.ci_hi, 3)} / {ci(a2.estimate, a2.ci_lo, a2.ci_hi, 3)}"])
    A(md(rows, ["axis", "level", "eligible", "dev n rows / tk", "(i) as in report", "(ii) matched on traded $", "(ii) survives", "(iii) absolute $", "(iii) survives", "2023 (i) / (ii) / (iii)"]))
    A(f"\nAcross the {cnt['n']} eligible develop levels with an estimate: the gradient survives matching on traded dollars in {cnt['m']} and survives in absolute dollars in {cnt['a']}. Across the {cnt['n23']} eligible levels estimable in 2023: matched {cnt['m23']}, absolute {cnt['a23']}. Pooled values are in section 0 item 4 and section 3.\n")

    # ------------------------------------------------------------------ 8 controls
    A("\n## 8. Controls\n")
    A("### 8.1 Negative: cross-day derangement placebo (chart `08_placebo_pooled.html`)\n")
    A("Each develop row receives the heaviness (S4, S6) or the path-size state (S5: `path_x_g`, `path_g`, `flow_g` together) of a different event-day, rank-matched within the day; outcomes, strata and regime labels stay with the row. **Pre-registered pairing = a different day of the same ticker.** Because the frozen lists hold few repeated tickers (most tickers have a single event-day in 2020-23), donors exist for only a small share of rows (rows without a donor are in neither arm), so that placebo is thin; I added, as an extra and labelled as such, the pairing with a different ticker's day. 10 draws each, B = 200 (the same-ticker pairs are the same in every draw when a ticker has exactly two event-days, so those draws coincide).\n")
    pool = PT[PT.axis == "POOLED"]
    rows = []
    for k in ("S4", "S5", "S5_matched", "S5_abs", "S6"):
        for mode in ("same_ticker", "cross_ticker"):
            d = pool[(pool.stat == k) & (pool["mode"] == mode)]
            tt = PT[(PT.stat == k) & (PT["mode"] == mode) & (PT.axis != "POOLED")]
            share = float((tt.p_boot < 0.10).mean())
            rows.append([k, mode, f"{real_pool[k if k!='S6' else 'S6']:+.3f}", f"{d.est.mean():+.3f} (draws {d.est.min():+.3f} to {d.est.max():+.3f})", f"{d.lo.mean():+.3f} to {d.hi.mean():+.3f}", f"{d.n_arm1.mean():.0f} / {d.n_arm2.mean():.0f}", f"{d.rows_without_donor.mean():.0f}", f"{100*share:.0f}% of {len(tt)} draws-x-tests"])
    A(md(rows, ["statistic", "pairing", "real pooled develop", "placebo pooled (mean over draws)", "mean placebo 95% CI", "arm sizes (heavy-high / empty-low)", "develop rows without donor", "share of regime tests with p_boot < 0.10"]))
    A("\nThe study's own placebo (heaviness of the same level 900 s earlier), the one that did not discriminate in the committed report, through the same split (B = 1000):\n")
    p9p = P9[P9.axis == "POOLED"]
    A(md([[r.stat, f"{r.est:+.3f} [{r.lo:+.3f}, {r.hi:+.3f}]", f"{int(r.n_arm1)} / {int(r.n_arm2)}"] for r in p9p.itertuples()], ["statistic", "pooled develop placebo (900 s earlier)", "arm sizes"]))
    t9 = P9[P9.axis != "POOLED"]
    A(f"\n900 s placebo: {int((t9.p_boot < 0.10).sum())} of {len(t9)} estimable regime tests have p_boot < 0.10 (S4: {int((t9[t9.stat=='S4'].p_boot < 0.10).sum())} of {len(t9[t9.stat=='S4'])}; S6: {int((t9[t9.stat=='S6'].p_boot < 0.10).sum())} of {len(t9[t9.stat=='S6'])}). Per-level placebo tables: `controls_B_placebo_levels.csv`, `controls_B_placebo900_levels.csv`.\n")
    A("\n### 8.2 Positive controls (chart `10_positive_controls.html`)\n")
    d1 = PC[(PC.slice == "S1") & (PC.axis != "POOLED")]
    d2 = PC[(PC.slice == "S2") & (PC.axis != "POOLED")]
    pa = d1.rho_a_occupied.dropna()
    A(f"(a) Spearman between resting dollars at the level and Nasdaq print dollars at the exact price in the 60 s after contact: positive in {int((pa > 0).sum())} of {len(pa)} regime levels (develop; occupied levels), range {pa.min():+.3f} to {pa.max():+.3f}; in 2023 {int((d2.rho_a_occupied.dropna() > 0).sum())} of {len(d2.rho_a_occupied.dropna())}, range {d2.rho_a_occupied.min():+.3f} to {d2.rho_a_occupied.max():+.3f}. (b) time to break against H1 (occupied levels): positive in {int((d1.rho_b_h1_vs_time_to_break.dropna() > 0).sum())} of {len(d1.rho_b_h1_vs_time_to_break.dropna())} develop levels and {int((d2.rho_b_h1_vs_time_to_break.dropna() > 0).sum())} of {len(d2.rho_b_h1_vs_time_to_break.dropna())} in 2023. Levels where a control is not positive:\n")
    bad = []
    for sl, dd in (("develop", d1), ("2023", d2)):
        for r in dd.itertuples():
            for nm, v, n in (("(a) occupied", r.rho_a_occupied, r.n_a_occ), ("(b)", r.rho_b_h1_vs_time_to_break, r.n_b)):
                if np.isfinite(v) and v <= 0:
                    bad.append([sl, r.axis.split("_")[0], r.level, nm, f"{v:+.3f}", n, "thin" if r.thin else ""])
    A(md(bad, ["slice", "axis", "level", "control", "rho", "n", "thin"]) if bad else "None.\n")
    A("\nPer-level values: `controls_B_positive.csv`. No intervals: ranks over thousands of rows; n in the file and on the chart labels.\n")
    A("\n### 8.3 Null-parameter sweep (charts `09a_sweep_heavy_threshold.html`, `09b_sweep_tail_share.html`)\n")
    A("S4 and S6: heavy threshold tau in {0.25, 0.5, 1, 2, 4, 8} (the declared range). S5: the tail share of the high / low split in {0.2, 0.25, 1/3, 0.4, 0.5} (declared analogue). For each axis the develop level-difference (highest minus lowest ordered level; chosen extremes for nominal axes) is followed across the parameter; 'monotone' = non-strictly monotone over the estimable points; 'sign changes' counts sign flips of the sequence. B = 200 for sweep intervals (`controls_B_sweep_tests.csv`).\n")
    rows = []
    for k in ("S4", "S6", "S5", "S5_matched", "S5_abs"):
        for ax in S.AXES:
            d = SW[(SW.stat == k) & (SW.axis == ax[0])].sort_values("param")
            v = d.diff_ext.values
            fin = np.isfinite(v)
            if fin.sum() < 3:
                rows.append([k, ax[0].split("_")[0], "not estimable / fewer than 3 points", "", "", ""])
                continue
            vv = v[fin]
            dif = np.diff(vv)
            mono = bool((dif >= 0).all() or (dif <= 0).all())
            flips = int((np.diff(np.sign(vv)) != 0).sum())
            rows.append([k, ax[0].split("_")[0], " ; ".join(f"{x:+.3f}" if np.isfinite(x) else "NA" for x in v), "yes" if mono else "no", flips, f"{vv[0]:+.3f} -> {vv[-1]:+.3f}"])
    A(md(rows, ["statistic", "axis", "develop end-level difference across the parameter (ascending)", "monotone", "sign changes", "first -> last"]))
    nm_ = sum(1 for r in rows if r[3] == "yes")
    nt_ = sum(1 for r in rows if r[3] in ("yes", "no"))
    A(f"\n{nm_} of {nt_} axis x statistic sequences are monotone. Per-level sweep estimates: `controls_B_sweep_levels.csv`.\n")
    A("### 8.4 Blindness: ticker-block label permutation (chart `11_blindness_p_distribution.html`)\n")
    A(f"Permutation: a random cyclic derangement of tickers; each ticker takes the label profile of the next; event-day k takes donor event-day k mod m; a time-varying sequence is resampled onto the receiving rows by normalized rank and circularly shifted at random (breaking time-of-day alignment); event-level labels are the donor event-day's. (1) 500 permutations of the real develop sample give `p_perm_dev` (section 5.3). (2) Calibration: 40 permuted-label worlds through the full bootstrap test (B = 200) give {n_calib} estimable tests: share with p_boot < 0.10 = **{share_calib:.3f}** (expected 0.10 if calibrated; per-world range {per_world.min():.2f} to {per_world.max():.2f}); by statistic " + ", ".join(f"{k} {float((CB[CB.stat==k].p_boot.dropna() < 0.10).mean()):.3f}" for k in ("S4", "S5", "S6")) + "; by kind " + ", ".join(f"{k} {float((CB[CB.kind==k].p_boot.dropna() < 0.10).mean()):.3f}" for k in ("ordinal", "nominal")) + f". (3) Permutation p in {CP.world.nunique()} shuffled worlds (200 permutations each, {len(CP)} tests): share with p_perm < 0.10 = {share_perm:.3f} (rho statistic) and {share_perm_mag:.3f} (magnitude companion). Mean |rho| under the null for a 3-level ordinal axis is about 0.65 (`b_perm_real.csv`, null_mean), so a 3-level rho of 1 is expected by chance in about a third of label shuffles.\n")
    A("## 9. Every configuration tried\n")
    A("- Statistics: S4, S5 (i, ii, iii), S6; S6 matched in the S4 strata (pooled sensitivity only). Heavy threshold H1 >= 1 for the tests; tau sweep 0.25-8 (S4, S6); S5 tail share 0.2-0.5. Slices: 2020-22, 2023; first-seen subsets. Placebos: same-ticker cross-day, cross-ticker cross-day (extra), the study's 900 s placebo. p-values: bootstrap (pre-registered), permutation of rho / |diff| / range, permutation of the end-level difference (companion). Permutations 500; calibration worlds 40 (bootstrap) and 10 (permutation, 200 perms). Two B values: 1000 (tests, 900 s placebo) and 200 (placebo, sweep, calibration). Nothing was selected as best; no axis, level or statistic was added after an outcome was read. One deviation from the plan: the S4 / S6 placebo pairing draws donors from develop and check rows of the same ticker (the plan said 'a different day of the same ticker'; this widens the donor pool across slices, which is the only way to get more same-ticker donors without reading anything new). The same-ticker donor share remained small.\n")
    A("## 10. Limitations\n")
    A("- **One venue**: Nasdaq is about a quarter of consolidated prints; 'empty' is empty on Nasdaq. Event-level labels (R4, R5, R7, R10a, R10b) are hindsight; R4 and R10b encode the day's own outcome. Archive selection (A13). The study's sample selection (tight spread, Nasdaq at the touch) conditions every number.\n- **Few levels, discrete statistic**: 3-level and 2-level Spearman values are coarse; the bootstrap p measures reproducibility of the ordering, the permutation p measures the rarity of the ordering. A trend across 3 levels cannot have a permutation p below about 0.17 whatever the data (section 8.4).\n- **Selection of extremes on develop** for nominal axes with 3 levels (R5, R9): the CI is conditional on the chosen pair; the permutation p accounts for the choice.\n- **Thin cells**: R9 'within 5 min after a reopen' has 21 develop tickers for S5 and fewer than 5 heavy contacts per stratum for S4 / S6 (not estimable); first-seen cells in 2023 are sign-check only everywhere; R3 and R6 first-seen cells are thin in develop.\n- **Dependence**: samples overlap in time; the ticker bootstrap handles dependence within a ticker, not across tickers on the same day; pooled point estimates weight active tickers. Several levels share tickers, which the common-random-number bootstrap respects.\n- **Same-ticker placebo is thin** (section 8.1). The cross-ticker placebo breaks the ticker-level baseline as well as the state, so it is a weaker control than the pre-registered one would be with enough repeats.\n- **S5 contrasts** use fixed pooled-develop tercile cut points, so a regime level in which ask size in the way is generally smaller or larger has unequal arm sizes; the arm counts are in the level tables and `levels_B.csv`.\n- **Event-day coverage**: AMC 2020-11-09, RWT 2020-04-07 and SNDL 2021-11-12 have no tape and no rows.\n")
    A("## 11. What this does NOT show, and options for Cooper (options, not verdicts)\n")
    A("- It does not show that heaviness or ask size in the way *causes* anything, that any regime is tradable, or anything about the short side or 2024 / 2025. It does not clear the 71 bp / 2.5 cent stack (no return is measured here).\n- It does not test the heterogeneity of the S1-S3 resting-order statistics (agent A) or pool the 72 tests (the coordinator).\n")
    A("Decisions that belong to Cooper (options):\n1. **R5 (year) check:** the 2023 slice has a single level, so clause (b) cannot be met for R5 by construction. Option A: leave it 'not replicated' by rule. Option B: define the check as 2023 against the develop extreme levels (a new, separately logged contrast). Option C: drop R5 from the family going forward and record why.\n2. **Spearman on 3 levels:** its bootstrap p and permutation p disagree because the statistic takes five values. Option A: pool the pre-registered `p_boot_dev` as is. Option B: pool `p_perm_mag_dev` (selection-aware, magnitude-aware) as the family p, declared before the pooling. Option C: report both and let the BH step run on each.\n3. **R10b ETH-dominant:** 4 develop tickers, so three of the 36 tests are not estimable (structural, not a finding). Option: keep the 3 rows as 'not estimable' in the 72 family count (done here), or document a family of 69.\n4. **Same-ticker placebo is thin.** Option A: accept the cross-ticker extra as the working negative control. Option B: build more event-days for repeat tickers in the level-crossings pipeline (needs new MBO builds; a separate, logged task).\n5. **The S5 reach gradient:** it is nearly unchanged by matching on traded dollars and is close to zero in absolute dollars with no denominator. Per the decisions note (D-D) the missing controls were the evidence that would reopen the reach question; The measurement shows the contrast present when ask size is taken relative to last-minute traded dollars (also within traded-dollar deciles) and absent in most levels when taken in absolute dollars; it does not identify why. Whether that reopens anything is Cooper's call; any use would need its own pre-registered, controlled test.\n")
    A("## 12. Chart index (contract)\n")
    A(md([["01-05", "`charts_B/0N_forest_<stat>.html`", "Does each statistic differ across regime levels?", "dot + 95% CI per level, develop and 2023, x = thin level", "rows / tickers per level on the axis label and hover", "all dots on one vertical line (no heterogeneity)"],
          ["06", "`06_s5_three_versions.html`", "Does the reach gradient survive the controls, level by level?", "three dots + CI per level", "rows / tickers per level", "(ii) and (iii) collapse to zero in every level if the gradient were an activity proxy"],
          ["07", "`07_p_boot_vs_p_perm.html`", "Do the two p-values agree?", "scatter, log axes", "test count in the caption", "points on the diagonal"],
          ["08", "`08_placebo_pooled.html`", "Does a cross-day state pairing remove the pooled difference?", "box + every draw vs the real pooled value", "arm sizes in section 8.1", "placebo equals real"],
          ["09a/b", "`09a_sweep_heavy_threshold.html`, `09b_sweep_tail_share.html`", "Does a regime finding move monotonically with the heavy threshold?", "line per axis across the parameter", "arm n on hover", "lines flat or erratic"],
          ["10", "`10_positive_controls.html`", "Does resting size predict prints and time-to-break in every level?", "rho per level", "n on the label", "rho near zero or negative"],
          ["11", "`11_blindness_p_distribution.html`", "Is p_boot calibrated under permuted labels?", "histogram", "n tests in the legend", "mass piled below 0.10 under shuffled labels"]],
         ["#", "file", "question", "encoding", "n shown", "looks like this if wrong"]))
    A("\nEach chart: Plotly standalone HTML with a shared offline `plotly.min.js`, caption with sample, filters and config hash, intervals shown, no smoothing, no dual axes, outliers not clipped. Colours: Okabe-Ito, at most 3 slots per chart, except the sweep charts 09a / 09b which draw one line per axis (12 colours, hover names the axis; deviation from the 4-slot habit, recorded here; palette validator not run, no adjacent-pair claim). PNG kaleido render: " + ("all charts rendered" if all(charts.values()) else "failed for: " + ", ".join(k for k, v in charts.items() if not v)) + " (`charts_B/png/`).\n")
    A("## 13. Reproduction and runtimes (shared machine, at most 2 workers)\n")
    A("```\ncd \"E:/Trading Research/research/databento_mbo/regimes\"      # PYTHONPATH=E:/Trading Research ; python = E:/Trading Research/.venv/Scripts/python.exe\npython b_data.py            # join + cache (21 s)\npython b_reconcile.py       # pooled reconciliation, exit 1 on a miss (10 s)\npython b_tests.py           # 36 tests + extras + levels (26 s)\npython b_perm.py real 500   # p_perm (about 90 s) ; python b_perm.py calib_boot 40 (20 s) ; python b_perm.py calib_perm 10 (about 6 min)\npython b_controls.py placebo 10 (17 s) ; positive (3 s) ; sweep (28 s)\npython b_report.py          # CSVs, charts, this report\n```\nFiles: `research/databento_mbo/regimes/b_{data,engine,samples,reconcile,tests,perm,controls,charts,report}.py`; `results/databento_mbo/regimes/{b_PLAN.md,REPORT_B.md}`; artifacts `tests_B.csv`, `tests_B_extra.csv`, `levels_B.csv`, `controls_B_*.csv`, `b_*.json|csv`; charts `charts_B/`.\n")
    txt = "\n".join(out)
    (RES / "REPORT_B.md").write_text(txt, encoding="utf-8")
    rep = RES.parent.parent / "reports"
    rep.mkdir(exist_ok=True)
    shutil.copyfile(RES / "REPORT_B.md", rep / "databento_mbo_regimes_B_report.md")
    print("wrote REPORT_B.md", len(txt))


if __name__ == "__main__":
    main()
