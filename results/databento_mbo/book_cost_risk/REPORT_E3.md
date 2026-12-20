# E3: the 09:25 premarket Nasdaq book against the open's range and cost

Written 2026-12-17. Pre-registration of record: `config/book_cost_risk.json`, experiment `E3_premarket_book` (unchanged). Plan written before any outcome was computed: `results/databento_mbo/book_cost_risk/e3_PLAN.md`. Code: `research/databento_mbo/book_cost_risk/e3_*.py`. Artifacts: `results/databento_mbo/book_cost_risk/e3_artifacts/`, charts `e3_charts/`. Copy of this report: `results/reports/databento_mbo_book_cost_risk_E3_report.md`.

**Read this first (applies to every number below).**
- **Measurement, not a strategy.** Non-directional cost and risk question (D43, D26): nothing here is an entry, exit or timing signal and no short side is specified. Nothing was backtested.
- **Nasdaq's book only** (Nasdaq-routed prints were 7-44% of SIP prints on the pilot days). Orders resting on other venues are not in the data.
- **Selection.** Every event-day is a spine momentum event (selected on a >= 30% regular-hours move); the 09:25 book is conditional on that. Premarket snapshots are valid on only about a third of event-days (section 2); results are conditional on validity.
- **The valid n is small** (105 and 43 event-days in the registered sample; 210 and 138 in an enlarged sample declared in advance). Intervals are wide and are reported as they are. The registered rule (valid n below about 100 in a slice means descriptive only) is applied literally and labelled.
- Slices: 2020-22 develop (ticker-blocked folds), 2023 check, first-seen tickers repeated. **2024 not read, 2025 sealed** (latest event date read: 2023-12-29). No trade signing, no CVD / OFI / flow, no spine OHLC/volume column (D4); the ranked-sample columns used are selection flags only (`key`, `rank`, `over_ticker_cap`, `heavy_tail`, `first_seen`). Offline; nothing written to D:; nothing committed.

## 1. Questions and pre-specified outcomes

**Q.** Does the 09:25 Nasdaq book (thickness, aged/young mix, order count, Nasdaq mid versus consolidated) predict the open's range and the cost of trading the open, beyond previous-session dollar volume, premarket traded dollars and the 09:25 premarket spread?
- **T1, P_range5:** (high - low) of the consolidated mid over 09:30:00-09:35:00, bp of the 09:30:00 mid.
- **T2, P_opencost:** consolidated half-spread, bp, averaged over 09:30:00-09:31:00.
- Statistic: out-of-sample change in R-squared and rank-correlation increment (fit on 2020-22 ticker-blocked, evaluated on 2023), ticker-clustered bootstrap CI. Failure: no lift over the baseline, or valid n below 100 event-days. Controls: cross-day derangement of the candidate terms (negative), 09:25 spread predicts P_opencost (positive). Family size 14 (E1 6 + E2 6 + E3 2).

## 2. Data, event selection and the validity filter (reported before any result)

Event lists. **Primary (registered)**: the resting-order study's own `stage2` (299 unique event-days, 2020-22) and `stage3` (120, 2023). **Enlarged (DEVIATION D-E3-1, declared in `e3_PLAN.md` before any outcome)**: primary plus the next 300 positions of the same pool (rule of `resting_orders/events.py`, same flags and order) for 2020-22 and for 2023, fixed before n was seen. Every table is given for both; the primary sample is the registered one. (Enlarged rows below are cumulative: they include the primary rows.)

Validity rule (features only, fixed before any outcome): the raw MBO file reads; a consolidated mid and sigma exist at 09:25 (>= 60 finite 1 s changes in the 300 s before); both Nasdaq touches exist; |Nasdaq mid - consolidated mid| <= 100 bp; near-band depth > 0; a previous-session tape with >= 1 trade; a finite 09:25 spread. Reasons overlap (a missing sigma also empties the sigma-defined near band); the per-reason columns count every event-day that has the reason; VALID is what remains.

| sample | slice | listed event-days | tickers | first-seen listed | VALID | valid % | valid tickers | valid first-seen | no valid quote | no mid or sigma | no Nasdaq touch | gap > 100 bp | near band empty / undefined | no T-1 tape | error |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| primary | 2020-22 | 299 | 259 | 79 | **105** | 35.1 | 98 | 16 | 3 | 84 | 0 | 96 | 169 | 2 | 0 |
| primary | 2023 | 120 | 112 | 12 | **43** | 35.8 | 42 | 4 | 0 | 32 | 0 | 37 | 73 | 0 | 0 |
| enlarged | 2020-22 | 599 | 471 | 153 | **210** | 35.1 | 187 | 34 | 7 | 171 | 1 | 190 | 345 | 3 | 0 |
| enlarged | 2023 | 420 | 356 | 48 | **138** | 32.9 | 131 | 15 | 0 | 112 | 0 | 138 | 259 | 0 | 0 |

Outcome rule (valid quote as of 09:30:00 and >= 50% finite points in both windows): removed 0 of the 348 feature-valid event-days. The registered n >= 100 rule: **primary 2020-22 has 105 (passes, barely), primary 2023 has 43 (below 100: descriptive only); enlarged has 210 and 138 (pass)**. First-seen valid n: primary 16 (2020-22) and 4 (2023); enlarged 34 and 15; first-seen statistics are only computed with at least 10 event-days and are sign checks (thin tickers, uncalibrated intervals). No row-cap-flagged previous session among valid event-days (0 of 348).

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

| sample | outcome | slice | real delta R2 | placebo mean | placebo 2.5-97.5% | share of 500 placebos >= real |
|---|---|---|---|---|---|---|
| primary | P_range5 | 2020-22 | +0.027 (n=105) | -0.044 | [-0.122, +0.036] | 0.036 |
| primary | P_range5 | 2023 | +0.000 (n=43) | -0.040 | [-0.210, +0.064] | 0.292 |
| primary | P_opencost | 2020-22 | -0.020 (n=105) | -0.027 | [-0.075, +0.013] | 0.390 |
| primary | P_opencost | 2023 | +0.013 (n=43) | -0.030 | [-0.182, +0.066] | 0.224 |
| enlarged | P_range5 | 2020-22 | +0.115 (n=210) | -0.024 | [-0.065, +0.018] | 0.000 |
| enlarged | P_range5 | 2023 | +0.050 (n=138) | -0.016 | [-0.079, +0.021] | 0.000 |
| enlarged | P_opencost | 2020-22 | +0.008 (n=210) | -0.015 | [-0.039, +0.008] | 0.026 |
| enlarged | P_opencost | 2023 | +0.026 (n=138) | -0.011 | [-0.049, +0.015] | 0.002 |

Placebo delta R2 is centred below zero (overfit penalty), as expected. The real value exceeds the placebo 97.5th percentile in: enlarged P_range5 2020-22, enlarged P_range5 2023, enlarged P_opencost 2020-22, enlarged P_opencost 2023. In the other cells it lies inside the placebo band. A real value above the placebo band while its own bootstrap CI includes zero means the lift is small relative to the sampling noise of the whole pipeline; it is not a replication. Chart: `e3_charts/e3_04_*_placebo.html`.

**Positive (the 09:25 spread predicts P_opencost):**

| sample | slice | n (tickers) | Spearman(spread 09:25, P_opencost) | 95% CI | delta R2 of adding the spread to {prev $vol, premarket $} for P_opencost (OOS) | 95% CI |
|---|---|---|---|---|---|---|
| primary | 2020-22 | 105 (98) | +0.641 | [+0.476, +0.758] | +0.170 | [-0.047, +0.391] |
| primary | 2023 | 43 (42) | +0.499 | [+0.225, +0.686] | -0.283 | [-1.143, +0.052] |
| enlarged | 2020-22 | 210 (187) | +0.624 | [+0.521, +0.707] | +0.054 | [-0.033, +0.131] |
| enlarged | 2023 | 138 (131) | +0.467 | [+0.300, +0.601] | +0.027 | [-0.073, +0.101] |

The rank correlation passes everywhere (positive, CI above zero, 0.47-0.64): the measurement can see that a wider premarket spread goes with a wider open spread. The out-of-sample increment of the spread over the other two baseline terms is positive in 3 of 4 slices but its CIs include zero and in primary 2023 (n=43) it is negative: the baseline already carries part of the spread information through premarket dollars, so the control passes as a rank association (and as a partial coefficient, section 6.4) and not as a clean out-of-sample increment. Chart `e3_06_*`.

## 6. Findings

All cells are shown; none is selected. Delta R2 on the log10(1+bp) scale. Cost floor beside every effect: round-trip stack of record 71 bp / 2.5 cents; median quoted spread about 50 bp. In this sample the open's half-spread has median 36 bp (2020-22) and 43 bp (2023) (the full spread about twice that), and the 5-minute range has median 764 and 956 bp (enlarged; n in section 7), so the range is more than ten times the stack.

### 6.1 The two registered tests

| sample | outcome | slice | n (tickers) | R2 baseline | R2 full | **delta R2** | 95% CI | delta rho | 95% CI | label |
|---|---|---|---|---|---|---|---|---|---|---|
| primary | P_range5 | 2020-22 out-of-fold | 105 (98) | 0.114 | 0.141 | **+0.027** | [-0.086, +0.112] | +0.018 | [-0.093, +0.122] |  |
| primary | P_range5 | 2023 (refit CI) | 43 (42) | 0.162 | 0.162 | **+0.000** | [-0.349, +0.245] | +0.021 | [-0.292, +0.253] | DESCRIPTIVE ONLY (valid n < 100) |
| primary | P_range5 | 2023 (test-only CI) | 43 (42) | 0.162 | 0.162 | **+0.000** | [-0.159, +0.176] | +0.021 | [-0.165, +0.210] | DESCRIPTIVE ONLY (valid n < 100) |
| primary | P_range5 | 2020-22 first-seen (OOF rows) | 16 (16) | 0.218 | 0.310 | +0.092 | [-0.157, +0.244] (fixed predictions) | +0.065 | | sign check, thin |
| primary | P_range5 | 2023 first-seen | 4 | | | not evaluated (<10 event-days) | | | | |
| primary | P_opencost | 2020-22 out-of-fold | 105 (98) | 0.518 | 0.498 | **-0.020** | [-0.075, +0.034] | -0.018 | [-0.062, +0.022] |  |
| primary | P_opencost | 2023 (refit CI) | 43 (42) | 0.193 | 0.206 | **+0.013** | [-0.324, +0.261] | -0.018 | [-0.219, +0.088] | DESCRIPTIVE ONLY (valid n < 100) |
| primary | P_opencost | 2023 (test-only CI) | 43 (42) | 0.193 | 0.206 | **+0.013** | [-0.090, +0.172] | -0.018 | [-0.084, +0.042] | DESCRIPTIVE ONLY (valid n < 100) |
| primary | P_opencost | 2020-22 first-seen (OOF rows) | 16 (16) | 0.586 | 0.514 | -0.073 | [-0.172, +0.016] (fixed predictions) | -0.068 | | sign check, thin |
| primary | P_opencost | 2023 first-seen | 4 | | | not evaluated (<10 event-days) | | | | |
| enlarged | P_range5 | 2020-22 out-of-fold | 210 (187) | 0.013 | 0.128 | **+0.115** | [+0.031, +0.210] | +0.097 | [-0.005, +0.199] |  |
| enlarged | P_range5 | 2023 (refit CI) | 138 (131) | 0.170 | 0.220 | **+0.050** | [-0.103, +0.139] | +0.103 | [-0.081, +0.249] |  |
| enlarged | P_range5 | 2023 (test-only CI) | 138 (131) | 0.170 | 0.220 | **+0.050** | [-0.023, +0.116] | +0.103 | [-0.001, +0.214] |  |
| enlarged | P_range5 | 2020-22 first-seen (OOF rows) | 34 (34) | 0.075 | 0.255 | +0.180 | [+0.027, +0.292] (fixed predictions) | +0.230 | | sign check, thin |
| enlarged | P_range5 | 2023 first-seen | 15 (15) | 0.086 | 0.189 | +0.103 | [-0.157, +0.247] (fixed predictions) | +0.064 | | sign check, thin |
| enlarged | P_opencost | 2020-22 out-of-fold | 210 (187) | 0.443 | 0.451 | **+0.008** | [-0.029, +0.048] | -0.008 | [-0.037, +0.019] |  |
| enlarged | P_opencost | 2023 (refit CI) | 138 (131) | 0.437 | 0.463 | **+0.026** | [-0.081, +0.103] | +0.036 | [-0.035, +0.103] |  |
| enlarged | P_opencost | 2023 (test-only CI) | 138 (131) | 0.437 | 0.463 | **+0.026** | [-0.018, +0.082] | +0.036 | [-0.006, +0.079] |  |
| enlarged | P_opencost | 2020-22 first-seen (OOF rows) | 34 (34) | 0.536 | 0.538 | +0.003 | [-0.067, +0.060] (fixed predictions) | +0.004 | | sign check, thin |
| enlarged | P_opencost | 2023 first-seen | 15 (15) | 0.678 | 0.743 | +0.066 | [-0.027, +0.343] (fixed predictions) | +0.086 | | sign check, thin |

**Reading, shape and location only.**
- **Registered sample (primary).** T1 P_range5: 2020-22 delta R2 +0.027 [-0.086, +0.112] (n=105); 2023 +0.000 [-0.349, +0.245] (n=43, descriptive only). T2 P_opencost: 2020-22 -0.020 [-0.075, +0.034]; 2023 +0.013 [-0.324, +0.261] (n=43, descriptive only). All four intervals include zero; the 2023 refit intervals are about 0.6 wide. By the registered failure criterion this is a failure on both counts (no lift distinguishable from zero; valid n of 43 below 100 in 2023).
- **Enlarged sample (deviation).** T1 P_range5: 2020-22 +0.115 [+0.031, +0.210] (n=210, one-sided p 0.0045); 2023 +0.050, test-only [-0.023, +0.116], refit [-0.103, +0.139] (n=138). The sign repeats on 2023 and on first-seen tickers in both slices, but **both 2023 intervals include zero**, so it is not replicated by the family rule. The rank increment is +0.097 (2020-22, CI [-0.005, +0.199]) and +0.103 (2023, test-only [-0.001, +0.214], refit [-0.081, +0.249]). T2 P_opencost: 2020-22 +0.008 [-0.029, +0.048]; 2023 +0.026, test-only [-0.018, +0.082]; rank increment -0.008 (2020-22) and +0.036 (2023): no lift distinguishable from zero.
- **Stability across fold assignments** (40 other seeds, same terms, 2020-22): primary P_range5 median +0.009 (range -0.054 to +0.063, positive in 68% of seeds); primary P_opencost median -0.035 (positive in 0%); enlarged P_range5 median +0.080 (+0.041 to +0.117, positive in 100% of seeds); enlarged P_opencost median -0.005 (positive in 30%). Point estimates move with the fold draw by several hundredths.

### 6.2 The 2 raw intervals and the BH inputs (family size fixed at 14, q = 0.10)

| sample | test | 2020-22 delta R2 [95% CI] | one-sided bootstrap p (delta R2 <= 0) | 2023 delta R2, test-only CI | 2023 refit CI | sign repeats on first-seen |
|---|---|---|---|---|---|---|
| primary | P_range5 | +0.027 [-0.086, +0.112] | 0.2944 | +0.000 [-0.159, +0.176] | [-0.349, +0.245] | 2020-22: yes (n=16); 2023: not evaluated (n=4) |
| primary | P_opencost | -0.020 [-0.075, +0.034] | 0.7816 | +0.013 [-0.090, +0.172] | [-0.324, +0.261] | 2020-22: no (n=16); 2023: not evaluated (n=4) |
| enlarged | P_range5 | +0.115 [+0.031, +0.210] | 0.0045 | +0.050 [-0.023, +0.116] | [-0.103, +0.139] | 2020-22: yes (n=34); 2023: yes (n=15) |
| enlarged | P_opencost | +0.008 [-0.029, +0.048] | 0.3448 | +0.026 [-0.018, +0.082] | [-0.081, +0.103] | 2020-22: yes (n=34); 2023: yes (n=15) |

BH thresholds at m = 14, q = 0.10: rank 1 -> 0.00714, rank 2 -> 0.01429, rank 3 -> 0.02143 (k x 0.10 / 14); the coordinator pools the ranks across E1, E2 and E3. Of the four cells only enlarged P_range5 (p = 0.0045) is below the rank-1 threshold on 2020-22, and it does not replicate on 2023 (CI includes zero), so by the family's own rule no E3 finding counts as replicated under either sample. Two samples are two looks at the same 2 tests; the registered family has 2 E3 tests, and the enlarged cells are a declared deviation, not additional family members. Both samples are shown so that neither is selected.

### 6.3 Effect size in bp, beside the cost floor

| sample | outcome | slice | n | MAE baseline (bp) | MAE full (bp) | change (bp) | median outcome (bp) | delta R2 on raw bp, back-transformed | delta R2, direct OLS on raw bp |
|---|---|---|---|---|---|---|---|---|---|
| primary | P_range5 | 2020-22 | 105 | 432.3 | 432.3 | -0.0 | 814 | +0.016 | -0.011 [-0.125, +0.074] |
| primary | P_range5 | 2023 | 43 | 496.3 | 467.4 | -28.9 | 1039 | +0.048 | +0.076 |
| primary | P_opencost | 2020-22 | 105 | 32.4 | 32.6 | +0.2 | 39 | +0.043 | -0.044 [-0.198, +0.012] |
| primary | P_opencost | 2023 | 43 | 45.7 | 42.0 | -3.7 | 48 | +0.040 | +0.009 |
| enlarged | P_range5 | 2020-22 | 210 | 414.1 | 399.0 | -15.1 | 764 | +0.094 | +0.102 [+0.028, +0.173] |
| enlarged | P_range5 | 2023 | 138 | 453.3 | 435.6 | -17.7 | 956 | +0.042 | +0.047 |
| enlarged | P_opencost | 2020-22 | 210 | 31.2 | 31.5 | +0.4 | 36 | -0.027 | -0.014 [-0.151, +0.041] |
| enlarged | P_opencost | 2023 | 138 | 34.7 | 32.9 | -1.9 | 43 | -0.004 | -0.044 |

Mean absolute error of the back-transformed prediction, in bp of the outcome (back-transform not bias-corrected). Enlarged P_range5: adding the book changes MAE by about -15 bp (2020-22) and -18 bp (2023) against a median range of 764 and 956 bp (2-4% of the typical range; the range is more than ten times the 71 bp stack). Enlarged P_opencost: +0.4 bp (2020-22, worse) and -1.9 bp (2023) against a median half-spread of 36 and 43 bp; raw-scale R2 changes for P_opencost are negative or inside noise. Tick-resolution range sensitivity: delta R2 enlarged +0.116 (2020-22) and +0.052 (2023), primary +0.023 and +0.008: the same as the 1 s version.

### 6.4 Partial effects (DESCRIPTIVE, not tests)

Full-model coefficients on the 2020-22 slice, per +1 SD of each term, as percent change of (1 + outcome in bp):

| sample | outcome | term | percent change in (1 + outcome bp) per +1 SD | 95% CI (ticker-clustered, refit) |
|---|---|---|---|---|
| primary (n=105) | P_range5 | b1 previous-session $ volume (log) | -10.7% | [-21.1%, +0.7%] |
| primary (n=105) | P_range5 | b2 premarket traded $ (log) | +13.5% | [-0.0%, +37.2%] |
| primary (n=105) | P_range5 | b3 09:25 spread (log) | -5.8% | [-18.1%, +6.3%] |
| primary (n=105) | P_range5 | c1 near-band depth (log) | -18.7% | [-31.8%, -6.6%] |
| primary (n=105) | P_range5 | c2 aged share | -1.3% | [-13.8%, +11.1%] |
| primary (n=105) | P_range5 | c3 near-band order count (log) | +32.2% | [+12.7%, +56.9%] |
| primary (n=105) | P_range5 | c4 Nasdaq-consolidated gap (log) | +1.1% | [-10.2%, +14.3%] |
| primary (n=105) | P_opencost | b1 previous-session $ volume (log) | -7.3% | [-17.1%, +5.7%] |
| primary (n=105) | P_opencost | b2 premarket traded $ (log) | -20.6% | [-44.0%, -2.7%] |
| primary (n=105) | P_opencost | b3 09:25 spread (log) | +48.2% | [+16.8%, +95.4%] |
| primary (n=105) | P_opencost | c1 near-band depth (log) | +8.9% | [-3.1%, +30.2%] |
| primary (n=105) | P_opencost | c2 aged share | -7.1% | [-18.6%, +4.8%] |
| primary (n=105) | P_opencost | c3 near-band order count (log) | -9.1% | [-22.1%, +6.7%] |
| primary (n=105) | P_opencost | c4 Nasdaq-consolidated gap (log) | +6.7% | [-6.7%, +20.4%] |
| enlarged (n=210) | P_range5 | b1 previous-session $ volume (log) | -5.9% | [-13.9%, +3.1%] |
| enlarged (n=210) | P_range5 | b2 premarket traded $ (log) | +4.2% | [-8.3%, +27.4%] |
| enlarged (n=210) | P_range5 | b3 09:25 spread (log) | +2.5% | [-8.5%, +11.4%] |
| enlarged (n=210) | P_range5 | c1 near-band depth (log) | -9.5% | [-19.9%, +0.9%] |
| enlarged (n=210) | P_range5 | c2 aged share | -7.8% | [-15.5%, +1.1%] |
| enlarged (n=210) | P_range5 | c3 near-band order count (log) | +31.7% | [+18.7%, +48.4%] |
| enlarged (n=210) | P_range5 | c4 Nasdaq-consolidated gap (log) | -0.1% | [-8.6%, +9.1%] |
| enlarged (n=210) | P_opencost | b1 previous-session $ volume (log) | -12.8% | [-20.0%, -2.6%] |
| enlarged (n=210) | P_opencost | b2 premarket traded $ (log) | -26.3% | [-41.4%, -14.0%] |
| enlarged (n=210) | P_opencost | b3 09:25 spread (log) | +28.7% | [+14.1%, +52.8%] |
| enlarged (n=210) | P_opencost | c1 near-band depth (log) | +7.0% | [-5.2%, +19.7%] |
| enlarged (n=210) | P_opencost | c2 aged share | -3.1% | [-11.1%, +4.9%] |
| enlarged (n=210) | P_opencost | c3 near-band order count (log) | -5.0% | [-15.1%, +6.5%] |
| enlarged (n=210) | P_opencost | c4 Nasdaq-consolidated gap (log) | +11.9% | [+0.6%, +24.1%] |

In the enlarged P_range5 fit the order count (c3) has a positive partial effect and depth (c1) a negative one; the two terms move together, so their separate signs are not individually interpretable, and neither is a statement about direction. The spread (b3) has a positive partial effect on P_opencost in both samples, which is the positive control seen as a coefficient. Chart `e3_07_partial_effects.html`.

## 7. DESCRIPTIVE: what the 09:25 book looks like on the valid event-days (not tests, not part of the family)

Distributions of the valid event-days, enlarged sample first, then the registered sample. n beside every row. Charts `e3_05a-e` (depth, order count, aged share, Nasdaq versus consolidated mid, spread) and `e3_02a/b` (outcomes with the 71 bp and 50 bp lines).

| quantity (09:25 unless noted) | slice | n | p05 | p25 | median | p75 | p95 |
|---|---|---|---|---|---|---|---|
| Nasdaq near-band depth, USD, both sides | 2020-22 | 210 | 238.9 | 1996 | 7664 | 3.009e+04 | 1.423e+05 |
| Nasdaq near-band depth, USD, both sides | 2023 | 138 | 57.72 | 1090 | 4876 | 1.408e+04 | 3.963e+04 |
| near-band alive orders, both sides | 2020-22 | 210 | 1 | 2 | 5 | 11 | 37.55 |
| near-band alive orders, both sides | 2023 | 138 | 1 | 3 | 5 | 11 | 29.15 |
| aged (>60 s) share of near-band USD | 2020-22 | 210 | 0 | 0.001314 | 0.2681 | 0.7821 | 1 |
| aged (>60 s) share of near-band USD | 2023 | 138 | 0 | 0.04956 | 0.3163 | 0.8133 | 1 |
| young share | 2020-22 | 210 | 0 | 0.2179 | 0.7319 | 0.9987 | 1 |
| young share | 2023 | 138 | 0 | 0.1867 | 0.6837 | 0.9504 | 1 |
| Nasdaq depth within 2% of mid, USD | 2020-22 | 210 | 490.2 | 7099 | 3.064e+04 | 8.875e+04 | 5.91e+05 |
| Nasdaq depth within 2% of mid, USD | 2023 | 138 | 0 | 1848 | 1.093e+04 | 2.593e+04 | 1.815e+05 |
| all alive Nasdaq orders | 2020-22 | 210 | 37.35 | 119.8 | 309.5 | 667.5 | 2217 |
| all alive Nasdaq orders | 2023 | 138 | 21.55 | 103.5 | 212 | 336.2 | 570.5 |
| Nasdaq mid minus consolidated mid, bp (signed) | 2020-22 | 210 | -67.22 | -14.06 | 0 | 13.14 | 60.42 |
| Nasdaq mid minus consolidated mid, bp (signed) | 2023 | 138 | -59.24 | -18.01 | 0 | 15.3 | 60.39 |
| absolute gap, bp | 2020-22 | 210 | 0 | 2.075e-12 | 13.45 | 33.31 | 81.57 |
| absolute gap, bp | 2023 | 138 | 0 | 1.585e-12 | 15.76 | 41.25 | 83.49 |
| consolidated quoted spread, bp | 2020-22 | 210 | 12.47 | 30.78 | 58.93 | 109.9 | 313.1 |
| consolidated quoted spread, bp | 2023 | 138 | 7.274 | 29.2 | 53.77 | 92.62 | 569.3 |
| premarket traded USD to 09:25 | 2020-22 | 210 | 7.188e+04 | 1.534e+06 | 6.29e+06 | 3.303e+07 | 1.312e+08 |
| premarket traded USD to 09:25 | 2023 | 138 | 1.189e+04 | 2.858e+06 | 9.464e+06 | 2.166e+07 | 5.956e+07 |
| previous-session traded USD | 2020-22 | 210 | 8.618e+04 | 1.407e+06 | 1.677e+07 | 7.952e+07 | 1.01e+09 |
| previous-session traded USD | 2023 | 138 | 2.095e+04 | 3.1e+05 | 2.05e+06 | 2.513e+07 | 3.058e+08 |
| sigma, bp per sqrt(s) | 2020-22 | 210 | 2.232 | 6.415 | 11.25 | 19.38 | 55.83 |
| sigma, bp per sqrt(s) | 2023 | 138 | 3.266 | 8.208 | 14.89 | 25.19 | 57.59 |
| P_range5, bp (outcome) | 2020-22 | 210 | 269.7 | 530.7 | 763.8 | 1164 | 2042 |
| P_range5, bp (outcome) | 2023 | 138 | 203.7 | 626 | 955.9 | 1349 | 2244 |
| P_opencost, bp (outcome) | 2020-22 | 210 | 12.82 | 21.81 | 35.61 | 62.96 | 162.4 |
| P_opencost, bp (outcome) | 2023 | 138 | 14.52 | 30.83 | 43.42 | 70.52 | 178.6 |

Registered (primary) sample:

| quantity (09:25 unless noted) | slice | n | p05 | p25 | median | p75 | p95 |
|---|---|---|---|---|---|---|---|
| Nasdaq near-band depth, USD, both sides | 2020-22 | 105 | 350.2 | 1992 | 7528 | 2.277e+04 | 8.27e+04 |
| Nasdaq near-band depth, USD, both sides | 2023 | 43 | 36.48 | 478.1 | 4870 | 1.304e+04 | 3.7e+04 |
| near-band alive orders, both sides | 2020-22 | 105 | 1 | 2 | 5 | 11 | 31.8 |
| near-band alive orders, both sides | 2023 | 43 | 1 | 2 | 5 | 11.5 | 28.3 |
| aged (>60 s) share of near-band USD | 2020-22 | 105 | 0 | 0 | 0.2884 | 0.7486 | 1 |
| aged (>60 s) share of near-band USD | 2023 | 43 | 0 | 0.08592 | 0.2604 | 0.8765 | 1 |
| young share | 2020-22 | 105 | 0 | 0.2514 | 0.7116 | 1 | 1 |
| young share | 2023 | 43 | 0 | 0.1235 | 0.7396 | 0.9141 | 1 |
| Nasdaq depth within 2% of mid, USD | 2020-22 | 105 | 68.8 | 5716 | 2.743e+04 | 7.947e+04 | 2.208e+05 |
| Nasdaq depth within 2% of mid, USD | 2023 | 43 | 0.545 | 1560 | 8813 | 1.832e+04 | 3.712e+04 |
| all alive Nasdaq orders | 2020-22 | 105 | 23.2 | 107 | 274 | 629 | 1565 |
| all alive Nasdaq orders | 2023 | 43 | 17.2 | 105.5 | 188 | 288.5 | 538.8 |
| Nasdaq mid minus consolidated mid, bp (signed) | 2020-22 | 105 | -69.3 | -14.43 | 0 | 16.38 | 74.25 |
| Nasdaq mid minus consolidated mid, bp (signed) | 2023 | 43 | -49.01 | -10.03 | 0 | 22.25 | 65.45 |
| absolute gap, bp | 2020-22 | 105 | 0 | 1.738e-12 | 16.05 | 39.47 | 82.37 |
| absolute gap, bp | 2023 | 43 | 0 | 1.585e-12 | 18.55 | 42.25 | 83.31 |
| consolidated quoted spread, bp | 2020-22 | 105 | 16.13 | 29.03 | 60.06 | 116.5 | 438.1 |
| consolidated quoted spread, bp | 2023 | 43 | 9.511 | 36.13 | 71.68 | 131.1 | 766.2 |
| premarket traded USD to 09:25 | 2020-22 | 105 | 6.552e+04 | 1.581e+06 | 5.935e+06 | 2.374e+07 | 7.417e+07 |
| premarket traded USD to 09:25 | 2023 | 43 | 529.3 | 2.484e+06 | 8.115e+06 | 1.718e+07 | 5.112e+07 |
| previous-session traded USD | 2020-22 | 105 | 8.89e+04 | 1.126e+06 | 1.06e+07 | 6.867e+07 | 4.17e+08 |
| previous-session traded USD | 2023 | 43 | 1.458e+04 | 3.384e+05 | 1.978e+06 | 2.207e+07 | 1.486e+08 |
| sigma, bp per sqrt(s) | 2020-22 | 105 | 2.34 | 6.655 | 11.79 | 20.16 | 59.47 |
| sigma, bp per sqrt(s) | 2023 | 43 | 6.151 | 12.65 | 17.24 | 28.17 | 49.23 |
| P_range5, bp (outcome) | 2020-22 | 105 | 310.7 | 570.9 | 814.5 | 1245 | 2052 |
| P_range5, bp (outcome) | 2023 | 43 | 271.1 | 709.3 | 1039 | 1682 | 2226 |
| P_opencost, bp (outcome) | 2020-22 | 105 | 14.04 | 26.1 | 39.06 | 66.47 | 195.8 |
| P_opencost, bp (outcome) | 2023 | 43 | 19.3 | 31.7 | 47.68 | 82.99 | 171.7 |

Described, not interpreted: the near-band Nasdaq book at 09:25 is thin and rests on a handful of orders (median 5 orders and roughly USD 5-8 thousand within one sigma-minute) with a wide consolidated spread (median about 54-72 bp across slices, tail to several hundred bp); its depth is young-skewed (median aged share about 0.26-0.32, with many event-days whose near-band depth is entirely young or entirely aged); the Nasdaq mid equals the consolidated mid on at least a quarter of event-days (absolute gap p25 about 0) and is about 13-19 bp away at the median. The open itself is wide: the share of event-days with open half-spread above 50 bp is 0.35 (2020-22) and 0.38 (2023), above 71 bp 0.21 and 0.24; the 5-minute range exceeds 71 bp on 99.5% and 99.3% of event-days.

## 8. Every configuration tried

- Two event-list definitions (primary, enlarged), each with both tests; all four cells reported.
- Two modelled scales for each test: log10(1 + bp) (primary scale) and raw bp (back-transformed predictions, and a direct OLS); both reported.
- Two intervals for 2023 (test-only, refit); one interval for 2020-22.
- One range definition on the 1 s mid (primary) and one tick-resolution sensitivity (point estimates only).
- Fold assignment: one seed (20261216) for every headline; 40 other seeds as a stability read (`e3_fold_seed_stability.json`).
- Negative control 500 derangements per sample x test x slice; positive control as above.
- Nothing else was tried: no other term sets, band widths (the near band was fixed at 1 sigma-minute before any outcome), outcome windows, thresholds or models. Extra terms would be a new family.
- Development history: the feature pass ran once for all 1019 listed event-days with no outcome read; the outcome and analysis scripts ran once each on the full tables; the only rerun was a label fix in chart 5e.

## 9. Deviations from the pre-registration and plan

| id | deviation | why | n affected |
|---|---|---|---|
| D-E3-1 | enlarged sample (next 300 pool positions per slice) added beside the registered lists | the registered lists give valid n of 105 / 43, short of the registered n >= 100 rule for 2023 | adds 600 listed event-days, 200 valid |
| D-E3-2 | spread enters as log10(bp), not bp | outcomes are modelled in logs | all |
| D-E3-3 | outcomes modelled as log10(1 + bp); registered scale shown beside | multiplicative, heavy-tailed outcomes at n of hundreds | all |
| D-E3-4 | own pyarrow loader (event folder, repair siblings unioned, sorted by timestamp and sequence) replaces `DayStore` for the 09:25 tape | `DayStore` loaded whole days (130 s for one event on the loaded machine); the replay snapshot row was verified identical to the study's cache | all |
| D-E3-5 | previous-session dollars from the candidate folder within 5 days of that date with the most rows in the 04:00-20:00 window (not the `FolderIndex.pick` folder) | overlapping copies of a session are subsets of the fullest; `pick` can return a folder lacking that day | 3 listed event-days had no previous-session tape and are invalid |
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
