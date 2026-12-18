"""Assemble REPORT_E3.md from e3_artifacts (tables from the JSON; prose is fixed text)."""
import sys, json, shutil
import numpy as np, pandas as pd
sys.path.insert(0, "E:/Trading Research")
from research.databento_mbo.book_cost_risk import e3_common as C

R = json.load(open(C.ART / "e3_results.json")); D = json.load(open(C.ART / "e3_descriptive.json")); S = json.load(open(C.ART / "e3_fold_seed_stability.json"))
F = pd.read_parquet(C.ART / "e3_features.parquet"); M = pd.read_parquet(C.ART / "e3_frame.parquet")
f3 = lambda x: f"{x:+.3f}"
ci = lambda c: f"[{c[0]:+.3f}, {c[1]:+.3f}]"
SL = {"dev": "2020-22", "chk": "2023"}
pe, ee = R["primary"], R["enlarged"]


def funnel():
    L = ["| sample | slice | listed event-days | tickers | first-seen listed | VALID | valid % | valid tickers | valid first-seen | no valid quote | no mid or sigma | no Nasdaq touch | gap > 100 bp | near band empty / undefined | no T-1 tape | error |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for samp in ("primary", "enlarged"):
        for sl in ("dev", "chk"):
            g = F[(F.slice == sl) & ((F["sample"] == "primary") if samp == "primary" else True)]
            ok = g[g.status == "ok"]; rs = g.reasons.str.split("|").explode().value_counts().to_dict()
            err = int((g.status == "error").sum())
            L.append(f"| {samp} | {SL[sl]} | {len(g)} | {g.ticker.nunique()} | {int(g.first_seen.sum())} | **{len(ok)}** | {100*len(ok)/len(g):.1f} | {ok.ticker.nunique()} | {int(ok.first_seen.sum())} | " + " | ".join(str(rs.get(k, 0)) for k in ("no_valid_quote_before_0925", "no_mid_or_sigma", "no_nasdaq_touch_on_a_side", "nasdaq_mid_gap_gt_100bp", "near_band_empty_or_undefined", "no_previous_session_tape")) + f" | {err} |")
    return "\n".join(L)


def tests_table():
    L = ["| sample | outcome | slice | n (tickers) | R2 baseline | R2 full | **delta R2** | 95% CI | delta rho | 95% CI | label |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for samp in ("primary", "enlarged"):
        for o in ("P_range5", "P_opencost"):
            r = R[samp][o]
            for key, nm, cik, rk in (("dev", "2020-22 out-of-fold", "d_r2_ci", "d_rho_ci"), ("chk", "2023 (refit CI)", "d_r2_ci", "d_rho_ci"), ("chk", "2023 (test-only CI)", "d_r2_ci_testonly", "d_rho_ci_testonly")):
                x = r[key]; lab = "DESCRIPTIVE ONLY (valid n < 100)" if x["n"] < 100 else ""
                L.append(f"| {samp} | {o} | {nm} | {x['n']} ({x['tickers']}) | {x['r2_base']:.3f} | {x['r2_full']:.3f} | **{f3(x['d_r2'])}** | {ci(x[cik])} | {f3(x['d_rho'])} | {ci(x[rk])} | {lab} |")
            for key, nm in (("dev_fs", "2020-22 first-seen (OOF rows)"), ("chk_fs", "2023 first-seen")):
                x = r.get(key, {"n": 0})
                if "d_r2" not in x:
                    L.append(f"| {samp} | {o} | {nm} | {x['n']} | | | not evaluated (<10 event-days) | | | | |"); continue
                c = x.get("d_r2_ci", x.get("d_r2_ci_testonly"))
                L.append(f"| {samp} | {o} | {nm} | {x['n']} ({x['tickers']}) | {x['r2_base']:.3f} | {x['r2_full']:.3f} | {f3(x['d_r2'])} | {ci(c)} (fixed predictions) | {f3(x['d_rho'])} | | sign check, thin |")
    return "\n".join(L)


def fs_text(r, key):
    x = r.get(key, {"n": 0})
    if "d_r2" not in x:
        return f"not evaluated (n={x['n']})"
    return f"{'yes' if x['d_r2'] > 0 else 'no'} (n={x['n']})"


def raw_table():
    L = ["| sample | outcome | slice | n | MAE baseline (bp) | MAE full (bp) | change (bp) | median outcome (bp) | delta R2 on raw bp, back-transformed | delta R2, direct OLS on raw bp |", "|---|---|---|---|---|---|---|---|---|---|"]
    for samp in ("primary", "enlarged"):
        for o in ("P_range5", "P_opencost"):
            r = R[samp][o]
            for rk, dk, nm in (("raw_backtransformed_dev", "raw_direct_dev", "2020-22"), ("raw_backtransformed_chk", "raw_direct_chk", "2023")):
                x = r[rk]; med = D[f"{samp}/{nm}"][o]["median"]
                dd = r[dk]; extra = f" {ci(dd['d_r2_ci'])}" if "d_r2_ci" in dd else ""
                L.append(f"| {samp} | {o} | {nm} | {x['n']} | {x['mae_base']:.1f} | {x['mae_full']:.1f} | {x['mae_full']-x['mae_base']:+.1f} | {med:.0f} | {f3(x['d_r2'])} | {f3(dd['d_r2'])}{extra} |")
    return "\n".join(L)


def ctrl_table():
    L = ["| sample | outcome | slice | real delta R2 | placebo mean | placebo 2.5-97.5% | share of 500 placebos >= real |", "|---|---|---|---|---|---|---|"]
    beyond = []
    for samp in ("primary", "enlarged"):
        for o in ("P_range5", "P_opencost"):
            for k in ("dev", "chk"):
                p = R[samp][o]["placebo"][k]; real = R[samp][o][k]["d_r2"]
                if real > p["q975"]: beyond.append(f"{samp} {o} {SL[k]}")
                L.append(f"| {samp} | {o} | {SL[k]} | {f3(real)} (n={R[samp][o][k]['n']}) | {f3(p['mean'])} | [{p['q025']:+.3f}, {p['q975']:+.3f}] | {p['share_ge_real']:.3f} |")
    return "\n".join(L), beyond


def pos_table():
    L = ["| sample | slice | n (tickers) | Spearman(spread 09:25, P_opencost) | 95% CI | delta R2 of adding the spread to {prev $vol, premarket $} for P_opencost (OOS) | 95% CI |", "|---|---|---|---|---|---|---|"]
    for samp in ("primary", "enlarged"):
        pc = R[samp]["positive_control"]
        for k, kk in (("dev", "dev_dr2"), ("chk", "chk_dr2")):
            L.append(f"| {samp} | {SL[k]} | {pc[k]['n']} ({pc[k]['tickers']}) | {pc[k]['spearman']:+.3f} | {ci(pc[k]['ci'])} | {f3(pc[kk]['d_r2'])} | {ci(pc[kk]['ci'])} |")
    return "\n".join(L)


def partial_table():
    L = ["| sample | outcome | term | percent change in (1 + outcome bp) per +1 SD | 95% CI (ticker-clustered, refit) |", "|---|---|---|---|---|"]
    lab = dict(b1="b1 previous-session $ volume (log)", b2="b2 premarket traded $ (log)", b3="b3 09:25 spread (log)", c1="c1 near-band depth (log)", c2="c2 aged share", c3="c3 near-band order count (log)", c4="c4 Nasdaq-consolidated gap (log)")
    pc = lambda v: (10 ** v - 1) * 100
    for samp in ("primary", "enlarged"):
        for o in ("P_range5", "P_opencost"):
            for k, v in R[samp][o]["partial"].items():
                L.append(f"| {samp} (n={R[samp]['n_dev']}) | {o} | {lab[k]} | {pc(v['per_sd']):+.1f}% | [{pc(v['ci'][0]):+.1f}%, {pc(v['ci'][1]):+.1f}%] |")
    return "\n".join(L)


def desc_table(samp):
    L = ["| quantity (09:25 unless noted) | slice | n | p05 | p25 | median | p75 | p95 |", "|---|---|---|---|---|---|---|---|"]
    names = [("near_usd", "Nasdaq near-band depth, USD, both sides"), ("near_n", "near-band alive orders, both sides"), ("near_aged_share", "aged (>60 s) share of near-band USD"), ("young_share", "young share"),
             ("depth2_usd", "Nasdaq depth within 2% of mid, USD"), ("n_alive", "all alive Nasdaq orders"), ("gap_bp", "Nasdaq mid minus consolidated mid, bp (signed)"), ("abs_gap", "absolute gap, bp"),
             ("spread_bp", "consolidated quoted spread, bp"), ("pm_usd", "premarket traded USD to 09:25"), ("prev_usd", "previous-session traded USD"), ("sigma_bp", "sigma, bp per sqrt(s)"),
             ("P_range5", "P_range5, bp (outcome)"), ("P_opencost", "P_opencost, bp (outcome)")]
    for c, nm in names:
        for sl in ("2020-22", "2023"):
            x = D[f"{samp}/{sl}"][c]
            L.append(f"| {nm} | {sl} | {x['n']} | {x['p05']:.4g} | {x['p25']:.4g} | {x['median']:.4g} | {x['p75']:.4g} | {x['p95']:.4g} |")
    return "\n".join(L)


def bh_rows():
    out = []
    for samp in ("primary", "enlarged"):
        for o in ("P_range5", "P_opencost"):
            r = R[samp][o]
            out.append(f"| {samp} | {o} | {f3(r['dev']['d_r2'])} {ci(r['dev']['d_r2_ci'])} | {r['dev']['p_le0']:.4f} | {f3(r['chk']['d_r2'])} {ci(r['chk']['d_r2_ci_testonly'])} | {ci(r['chk']['d_r2_ci'])} | 2020-22: {fs_text(r, 'dev_fs')}; 2023: {fs_text(r, 'chk_fs')} |")
    return "\n".join(out)


ctab, beyond = ctrl_table()
n_noprev = int(F.reasons.str.contains("no_previous_session_tape").sum())
rep = f"""# E3: the 09:25 premarket Nasdaq book against the open's range and cost

Written 2026-12-17. Pre-registration of record: `config/book_cost_risk.json`, experiment `E3_premarket_book` (unchanged). Plan written before any outcome was computed: `results/databento_mbo/book_cost_risk/e3_PLAN.md`. Code: `research/databento_mbo/book_cost_risk/e3_*.py`. Artifacts: `results/databento_mbo/book_cost_risk/e3_artifacts/`, charts `e3_charts/`. Copy of this report: `results/reports/databento_mbo_book_cost_risk_E3_report.md`.

**Read this first (applies to every number below).**
- **Measurement, not a strategy.** Non-directional cost and risk question (D43, D26): nothing here is an entry, exit or timing signal and no short side is specified. Nothing was backtested.
- **Nasdaq's book only** (Nasdaq-routed prints were 7-44% of SIP prints on the pilot days). Orders resting on other venues are not in the data.
- **Selection.** Every event-day is a spine momentum event (selected on a >= 30% regular-hours move); the 09:25 book is conditional on that. Premarket snapshots are valid on only about a third of event-days (section 2); results are conditional on validity.
- **The valid n is small** (105 and 43 event-days in the registered sample; 210 and 138 in an enlarged sample declared in advance). Intervals are wide and are reported as they are. The registered rule (valid n below about 100 in a slice means descriptive only) is applied literally and labelled.
- Slices: 2020-22 develop (ticker-blocked folds), 2023 check, first-seen tickers repeated. **2024 not read, 2025 sealed** (latest event date read: {F.date.max()}). No trade signing, no CVD / OFI / flow, no spine OHLC/volume column (D4); the ranked-sample columns used are selection flags only (`key`, `rank`, `over_ticker_cap`, `heavy_tail`, `first_seen`). Offline; nothing written to D:; nothing committed.

## 1. Questions and pre-specified outcomes

**Q.** Does the 09:25 Nasdaq book (thickness, aged/young mix, order count, Nasdaq mid versus consolidated) predict the open's range and the cost of trading the open, beyond previous-session dollar volume, premarket traded dollars and the 09:25 premarket spread?
- **T1, P_range5:** (high - low) of the consolidated mid over 09:30:00-09:35:00, bp of the 09:30:00 mid.
- **T2, P_opencost:** consolidated half-spread, bp, averaged over 09:30:00-09:31:00.
- Statistic: out-of-sample change in R-squared and rank-correlation increment (fit on 2020-22 ticker-blocked, evaluated on 2023), ticker-clustered bootstrap CI. Failure: no lift over the baseline, or valid n below 100 event-days. Controls: cross-day derangement of the candidate terms (negative), 09:25 spread predicts P_opencost (positive). Family size 14 (E1 6 + E2 6 + E3 2).

## 2. Data, event selection and the validity filter (reported before any result)

Event lists. **Primary (registered)**: the resting-order study's own `stage2` (299 unique event-days, 2020-22) and `stage3` (120, 2023). **Enlarged (DEVIATION D-E3-1, declared in `e3_PLAN.md` before any outcome)**: primary plus the next 300 positions of the same pool (rule of `resting_orders/events.py`, same flags and order) for 2020-22 and for 2023, fixed before n was seen. Every table is given for both; the primary sample is the registered one. (Enlarged rows below are cumulative: they include the primary rows.)

Validity rule (features only, fixed before any outcome): the raw MBO file reads; a consolidated mid and sigma exist at 09:25 (>= 60 finite 1 s changes in the 300 s before); both Nasdaq touches exist; |Nasdaq mid - consolidated mid| <= 100 bp; near-band depth > 0; a previous-session tape with >= 1 trade; a finite 09:25 spread. Reasons overlap (a missing sigma also empties the sigma-defined near band); the per-reason columns count every event-day that has the reason; VALID is what remains.

{funnel()}

Outcome rule (valid quote as of 09:30:00 and >= 50% finite points in both windows): removed 0 of the {len(M)} feature-valid event-days. The registered n >= 100 rule: **primary 2020-22 has 105 (passes, barely), primary 2023 has 43 (below 100: descriptive only); enlarged has 210 and 138 (pass)**. First-seen valid n: primary 16 (2020-22) and 4 (2023); enlarged 34 and 15; first-seen statistics are only computed with at least 10 event-days and are sign checks (thin tickers, uncalibrated intervals). No row-cap-flagged previous session among valid event-days (0 of {len(M)}).

## 3. Definitions

- **Snapshot** u = 09:25:00.000 ET, on the resting-order study's own 10 s grid. State = per-order replay (`resting_orders/replay.py`, imported unchanged) after every message with `ts_recv <= u`; consolidated mid, sigma and 60 s traded dollars from `build.grid_arrays` (imported unchanged) using quotes and trades stamped `<= u` only. Decision lag (0.5 s signal + 0.5 s order latency) is respected and not binding: outcomes start at 09:30:00. **Cut-at-clock check:** my single-snapshot rows (built from data truncated at u) were compared column by column with the resting-order study's full-day cached snapshot rows for 6 event-days (all snapshot columns, rtol 1e-9): identical (`e3_test_reconcile.py`).
- **Near band** = within 1 sigma-minute of the consolidated mid (replay vol-bands 0 and 1), both sides; aged = resting longer than 60 s.
- **Baseline:** b1 = log10 previous-session dollar volume (all trades 04:00-20:00 ET of the previous XNYS session, `data/filtered`, repair siblings unioned); b2 = log10(1 + premarket traded USD to 09:25); b3 = log10(consolidated spread at 09:25, bp).
- **Candidate:** c1 = log10(1 + near-band USD); c2 = aged share of near-band USD (young = 1 - c2); c3 = log10(1 + near-band alive orders); c4 = log10(1 + |Nasdaq mid - consolidated mid|, bp).
- **Outcomes** on the 1 s consolidated mid (last valid quote 0 < bid <= ask): P_range5 over the 301 seconds 09:30:00..09:35:00; P_opencost over the 60 seconds 09:30:00..09:30:59 (half-spread / mid). **Modelled scale (D-E3-3): y = log10(1 + bp)**; the registered raw-bp scale is shown beside it (section 6.3).

## 4. Methods

OLS with intercept and the named terms only (baseline 3 terms; full 3 + 4). 2020-22 valid event-days: tickers assigned to 5 folds (seed 20261216, greedy balance), each event-day predicted by the fit on the other four folds; OOS R2 = 1 - SSE / sum (y - training-fold mean)^2. 2023: fit on all valid 2020-22 event-days, evaluate once on 2023 valid event-days (benchmark = the 2020-22 mean). Delta R2 = full minus baseline; rank increment = Spearman(full prediction, y) - Spearman(baseline prediction, y). Ticker-clustered bootstrap, 2000 resamples (seed 20261216): 2020-22 resamples tickers of the out-of-fold predictions (fit variability not included); 2023 gets two intervals, **test-only** (2023 tickers, predictions fixed) and **refit** (tickers of both slices, OLS refit each time; wider and the more honest). One-sided bootstrap p for "delta R2 <= 0" (resolution 1/2001). No ML scorer, no feature search.

## 5. Controls and what they showed

**Negative (cross-day derangement of the 4 candidate terms as one block; no event-day receives a block from the same ticker (0 same-ticker pairs left in any derangement); 500 derangements, whole pipeline repeated):**

{ctab}

Placebo delta R2 is centred below zero (overfit penalty), as expected. The real value exceeds the placebo 97.5th percentile in: {', '.join(beyond) if beyond else 'no cell'}. In the other cells it lies inside the placebo band. A real value above the placebo band while its own bootstrap CI includes zero means the lift is small relative to the sampling noise of the whole pipeline; it is not a replication. Chart: `e3_charts/e3_04_*_placebo.html`.

**Positive (the 09:25 spread predicts P_opencost):**

{pos_table()}

The rank correlation passes everywhere (positive, CI above zero, 0.47-0.64): the measurement can see that a wider premarket spread goes with a wider open spread. The out-of-sample increment of the spread over the other two baseline terms is positive in 3 of 4 slices but its CIs include zero and in primary 2023 (n=43) it is negative: the baseline already carries part of the spread information through premarket dollars, so the control passes as a rank association (and as a partial coefficient, section 6.4) and not as a clean out-of-sample increment. Chart `e3_06_*`.

## 6. Findings

All cells are shown; none is selected. Delta R2 on the log10(1+bp) scale. Cost floor beside every effect: round-trip stack of record 71 bp / 2.5 cents; median quoted spread about 50 bp. In this sample the open's half-spread has median {D['enlarged/2020-22']['P_opencost']['median']:.0f} bp (2020-22) and {D['enlarged/2023']['P_opencost']['median']:.0f} bp (2023) (the full spread about twice that), and the 5-minute range has median {D['enlarged/2020-22']['P_range5']['median']:.0f} and {D['enlarged/2023']['P_range5']['median']:.0f} bp (enlarged; n in section 7), so the range is more than ten times the stack.

### 6.1 The two registered tests

{tests_table()}

**Reading, shape and location only.**
- **Registered sample (primary).** T1 P_range5: 2020-22 delta R2 {f3(pe['P_range5']['dev']['d_r2'])} {ci(pe['P_range5']['dev']['d_r2_ci'])} (n={pe['n_dev']}); 2023 {f3(pe['P_range5']['chk']['d_r2'])} {ci(pe['P_range5']['chk']['d_r2_ci'])} (n={pe['n_chk']}, descriptive only). T2 P_opencost: 2020-22 {f3(pe['P_opencost']['dev']['d_r2'])} {ci(pe['P_opencost']['dev']['d_r2_ci'])}; 2023 {f3(pe['P_opencost']['chk']['d_r2'])} {ci(pe['P_opencost']['chk']['d_r2_ci'])} (n={pe['n_chk']}, descriptive only). All four intervals include zero; the 2023 refit intervals are about 0.6 wide. By the registered failure criterion this is a failure on both counts (no lift distinguishable from zero; valid n of 43 below 100 in 2023).
- **Enlarged sample (deviation).** T1 P_range5: 2020-22 {f3(ee['P_range5']['dev']['d_r2'])} {ci(ee['P_range5']['dev']['d_r2_ci'])} (n={ee['n_dev']}, one-sided p {ee['P_range5']['dev']['p_le0']:.4f}); 2023 {f3(ee['P_range5']['chk']['d_r2'])}, test-only {ci(ee['P_range5']['chk']['d_r2_ci_testonly'])}, refit {ci(ee['P_range5']['chk']['d_r2_ci'])} (n={ee['n_chk']}). The sign repeats on 2023 and on first-seen tickers in both slices, but **both 2023 intervals include zero**, so it is not replicated by the family rule. The rank increment is {f3(ee['P_range5']['dev']['d_rho'])} (2020-22, CI {ci(ee['P_range5']['dev']['d_rho_ci'])}) and {f3(ee['P_range5']['chk']['d_rho'])} (2023, test-only {ci(ee['P_range5']['chk']['d_rho_ci_testonly'])}, refit {ci(ee['P_range5']['chk']['d_rho_ci'])}). T2 P_opencost: 2020-22 {f3(ee['P_opencost']['dev']['d_r2'])} {ci(ee['P_opencost']['dev']['d_r2_ci'])}; 2023 {f3(ee['P_opencost']['chk']['d_r2'])}, test-only {ci(ee['P_opencost']['chk']['d_r2_ci_testonly'])}; rank increment {f3(ee['P_opencost']['dev']['d_rho'])} (2020-22) and {f3(ee['P_opencost']['chk']['d_rho'])} (2023): no lift distinguishable from zero.
- **Stability across fold assignments** (40 other seeds, same terms, 2020-22): primary P_range5 median {S['primary/P_range5']['median']:+.3f} (range {S['primary/P_range5']['min']:+.3f} to {S['primary/P_range5']['max']:+.3f}, positive in {100*S['primary/P_range5']['share_positive']:.0f}% of seeds); primary P_opencost median {S['primary/P_opencost']['median']:+.3f} (positive in {100*S['primary/P_opencost']['share_positive']:.0f}%); enlarged P_range5 median {S['enlarged/P_range5']['median']:+.3f} ({S['enlarged/P_range5']['min']:+.3f} to {S['enlarged/P_range5']['max']:+.3f}, positive in {100*S['enlarged/P_range5']['share_positive']:.0f}% of seeds); enlarged P_opencost median {S['enlarged/P_opencost']['median']:+.3f} (positive in {100*S['enlarged/P_opencost']['share_positive']:.0f}%). Point estimates move with the fold draw by several hundredths.

### 6.2 The 2 raw intervals and the BH inputs (family size fixed at 14, q = 0.10)

| sample | test | 2020-22 delta R2 [95% CI] | one-sided bootstrap p (delta R2 <= 0) | 2023 delta R2, test-only CI | 2023 refit CI | sign repeats on first-seen |
|---|---|---|---|---|---|---|
{bh_rows()}

BH thresholds at m = 14, q = 0.10: rank 1 -> 0.00714, rank 2 -> 0.01429, rank 3 -> 0.02143 (k x 0.10 / 14); the coordinator pools the ranks across E1, E2 and E3. Of the four cells only enlarged P_range5 (p = {ee['P_range5']['dev']['p_le0']:.4f}) is below the rank-1 threshold on 2020-22, and it does not replicate on 2023 (CI includes zero), so by the family's own rule no E3 finding counts as replicated under either sample. Two samples are two looks at the same 2 tests; the registered family has 2 E3 tests, and the enlarged cells are a declared deviation, not additional family members. Both samples are shown so that neither is selected.

### 6.3 Effect size in bp, beside the cost floor

{raw_table()}

Mean absolute error of the back-transformed prediction, in bp of the outcome (back-transform not bias-corrected). Enlarged P_range5: adding the book changes MAE by about -15 bp (2020-22) and -18 bp (2023) against a median range of {D['enlarged/2020-22']['P_range5']['median']:.0f} and {D['enlarged/2023']['P_range5']['median']:.0f} bp (2-4% of the typical range; the range is more than ten times the 71 bp stack). Enlarged P_opencost: +0.4 bp (2020-22, worse) and -1.9 bp (2023) against a median half-spread of {D['enlarged/2020-22']['P_opencost']['median']:.0f} and {D['enlarged/2023']['P_opencost']['median']:.0f} bp; raw-scale R2 changes for P_opencost are negative or inside noise. Tick-resolution range sensitivity: delta R2 enlarged {f3(ee['sens_tick_range']['dev']['d_r2'])} (2020-22) and {f3(ee['sens_tick_range']['chk']['d_r2'])} (2023), primary {f3(pe['sens_tick_range']['dev']['d_r2'])} and {f3(pe['sens_tick_range']['chk']['d_r2'])}: the same as the 1 s version.

### 6.4 Partial effects (DESCRIPTIVE, not tests)

Full-model coefficients on the 2020-22 slice, per +1 SD of each term, as percent change of (1 + outcome in bp):

{partial_table()}

In the enlarged P_range5 fit the order count (c3) has a positive partial effect and depth (c1) a negative one; the two terms move together, so their separate signs are not individually interpretable, and neither is a statement about direction. The spread (b3) has a positive partial effect on P_opencost in both samples, which is the positive control seen as a coefficient. Chart `e3_07_partial_effects.html`.

## 7. DESCRIPTIVE: what the 09:25 book looks like on the valid event-days (not tests, not part of the family)

Distributions of the valid event-days, enlarged sample first, then the registered sample. n beside every row. Charts `e3_05a-e` (depth, order count, aged share, Nasdaq versus consolidated mid, spread) and `e3_02a/b` (outcomes with the 71 bp and 50 bp lines).

{desc_table('enlarged')}

Registered (primary) sample:

{desc_table('primary')}

Described, not interpreted: the near-band Nasdaq book at 09:25 is thin and rests on a handful of orders (median 5 orders and roughly USD 5-8 thousand within one sigma-minute) with a wide consolidated spread (median about 54-72 bp across slices, tail to several hundred bp); its depth is young-skewed (median aged share about 0.26-0.32, with many event-days whose near-band depth is entirely young or entirely aged); the Nasdaq mid equals the consolidated mid on at least a quarter of event-days (absolute gap p25 about 0) and is about 13-19 bp away at the median. The open itself is wide: the share of event-days with open half-spread above 50 bp is {D['enlarged/2020-22']['share_P_opencost_gt_50']:.2f} (2020-22) and {D['enlarged/2023']['share_P_opencost_gt_50']:.2f} (2023), above 71 bp {D['enlarged/2020-22']['share_P_opencost_gt_71']:.2f} and {D['enlarged/2023']['share_P_opencost_gt_71']:.2f}; the 5-minute range exceeds 71 bp on {100*D['enlarged/2020-22']['share_P_range5_gt_71']:.1f}% and {100*D['enlarged/2023']['share_P_range5_gt_71']:.1f}% of event-days.

## 8. Every configuration tried

- Two event-list definitions (primary, enlarged), each with both tests; all four cells reported.
- Two modelled scales for each test: log10(1 + bp) (primary scale) and raw bp (back-transformed predictions, and a direct OLS); both reported.
- Two intervals for 2023 (test-only, refit); one interval for 2020-22.
- One range definition on the 1 s mid (primary) and one tick-resolution sensitivity (point estimates only).
- Fold assignment: one seed (20261216) for every headline; 40 other seeds as a stability read (`e3_fold_seed_stability.json`).
- Negative control 500 derangements per sample x test x slice; positive control as above.
- Nothing else was tried: no other term sets, band widths (the near band was fixed at 1 sigma-minute before any outcome), outcome windows, thresholds or models. Extra terms would be a new family.
- Development history: the feature pass ran once for all {len(F)} listed event-days with no outcome read; the outcome and analysis scripts ran once each on the full tables; the only rerun was a label fix in chart 5e.

## 9. Deviations from the pre-registration and plan

| id | deviation | why | n affected |
|---|---|---|---|
| D-E3-1 | enlarged sample (next 300 pool positions per slice) added beside the registered lists | the registered lists give valid n of 105 / 43, short of the registered n >= 100 rule for 2023 | adds {len(F)-419} listed event-days, {len(M)-148} valid |
| D-E3-2 | spread enters as log10(bp), not bp | outcomes are modelled in logs | all |
| D-E3-3 | outcomes modelled as log10(1 + bp); registered scale shown beside | multiplicative, heavy-tailed outcomes at n of hundreds | all |
| D-E3-4 | own pyarrow loader (event folder, repair siblings unioned, sorted by timestamp and sequence) replaces `DayStore` for the 09:25 tape | `DayStore` loaded whole days (130 s for one event on the loaded machine); the replay snapshot row was verified identical to the study's cache | all |
| D-E3-5 | previous-session dollars from the candidate folder within 5 days of that date with the most rows in the 04:00-20:00 window (not the `FolderIndex.pick` folder) | overlapping copies of a session are subsets of the fullest; `pick` can return a folder lacking that day | {n_noprev} listed event-days had no previous-session tape and are invalid |
| D-E3-6 | the planned cut-at-clock test is implemented as reconciliation against the study's full-day cached snapshot rows (6 event-days) | same property: nothing after u in the features | 6 |
| D-E3-7 | first-seen statistics only with >= 10 event-days | n of 4 gives nothing | primary 2023: 4, not evaluated |

## 10. Limitations

- Nasdaq-only book; the premarket participant mix differs from the regular session (retail and ECN heavy, wide and stale quotes); the near band is defined by a sigma estimated from sparse premarket quotes, which is also why the snapshot is valid on only about a third of event-days.
- Validity is itself selective: valid event-days have a live consolidated quote history, both Nasdaq touches within 100 bp of the consolidated mid and resting orders near the mid, i.e. relatively active premarkets. Results do not extend to the other two thirds.
- Archive selection to names that went on to move >= 30% in regular hours (D4 A13: the rejected population is not on disk); every outcome is conditional on that day type.
- n is event-days in the low hundreds with up to 3 events per ticker; intervals are wide (the refit 2023 interval for delta R2 is about 0.24 wide in the enlarged sample and about 0.6 in the primary) and the fixed-prediction intervals leave out fit variability.
- The enlarged slices contain the primary slices; 2023 is evaluated once per sample definition; the near-band width and terms were fixed before outcomes but were not tested on an untouched replication set.
- Previous-session dollar volume uses all prints 04:00-20:00 of the prior session; row-cap flags were 0 among valid event-days. No cross-session ratio is computed, so D4 A12 does not apply to the log-dollar terms.
- The MBO is Confirmed as delivered and only pilot-reconciled; replaces appear as cancel + add, so the age of a replaced order restarts (young share is inflated by re-quoting).

## 11. What this does NOT show

It does not show that any book feature predicts price direction or any return, that anything is tradable, that the open's range or cost can be timed, or anything about 2024 or 2025. It does not show that the null holds: with intervals this wide a modest true lift cannot be excluded. It reopens nothing in D24, D25, D26 or D43.

## 12. Options for Cooper (not verdicts)

1. Leave E3 as it stands: no pre-registered lift is demonstrated and no E3 finding replicates.
2. Decide whether the enlarged sample may stand as the E3 sample in the pooled family (a numbered decision, since the registered lists give 43 valid event-days in 2023): the one cell below the BH rank-1 threshold, enlarged P_range5, still fails replication on 2023.
3. If a replication is wanted for P_range5 (risk-side, non-directional), a fresh pre-registered test on further 2020-23 event-days not read here (the pool holds roughly 500 further 2023 and 2,400 further 2020-22 raw-file event-days) would give a calibrated interval; 2024 is spent and 2025 is sealed.
4. Drop the open-cost question for this book: the rank-increment is about zero in both samples and the 09:25 spread carries the association.

## 13. Reproduction (Windows; `PYTHONPATH=E:/Trading Research`, `.venv/Scripts/python.exe`; at most 2 workers)

| step | command | runtime on the loaded machine |
|---|---|---|
| snapshot reconciliation test | `-m research.databento_mbo.book_cost_risk.e3_test_reconcile` | about 1 min |
| feature pass, resumable (1019 event-days) | `-m research.databento_mbo.book_cost_risk.e3_features --workers 2 --sample all` | 1,089 s |
| validity table | `research/databento_mbo/book_cost_risk/e3_table.py` | seconds |
| outcome pass (348 valid event-days) | `research/databento_mbo/book_cost_risk/e3_outcomes.py` | 69 s |
| analysis (tests, controls) | `research/databento_mbo/book_cost_risk/e3_analysis.py` | 31 s |
| fold-seed stability | `research/databento_mbo/book_cost_risk/e3_seeds.py` | not separately timed (under 2 min) |
| charts and descriptive tables | `research/databento_mbo/book_cost_risk/e3_charts.py` | not separately timed (under 2 min) |
| this report | `research/databento_mbo/book_cost_risk/e3_report.py` | seconds |
"""
(C.OUT / "REPORT_E3.md").write_text(rep, encoding="utf-8")
(C.ROOT / "results" / "reports").mkdir(exist_ok=True)
shutil.copyfile(C.OUT / "REPORT_E3.md", C.ROOT / "results/reports/databento_mbo_book_cost_risk_E3_report.md")
print("written", len(rep), "beyond placebo:", beyond)
