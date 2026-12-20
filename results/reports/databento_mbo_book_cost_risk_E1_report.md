# E1: does age-split Nasdaq bid depth predict the realised cost of a marketable sell better than spread and volatility alone?

Written 2026-12-17. Experiment E1 of three (`config/book_cost_risk.json`, pre-registered 2026-12-16; unchanged). Plan, written before any E1 outcome was computed: `results/databento_mbo/book_cost_risk/e1_PLAN.md`. Code: `research/databento_mbo/book_cost_risk/e1_{ladder,build,analysis,tables,charts}.py`. Artifacts: `results/databento_mbo/book_cost_risk/e1_artifacts/`; charts: `.../e1_charts/`. Copy of this report: `results/reports/databento_mbo_book_cost_risk_E1_report.md`. Nothing is committed.

**Read this first.**
- **Measurement, not a strategy.** The "sell" is the hypothetical exit of a long position (D5; nothing short is specified). No return, no signal, no backtest, no reopening of D24 / D25 / D26. No trade signing anywhere (no CVD / OFI / flow; order sides are the resting order's own side).
- **Nasdaq's book only** (7-44% of SIP prints on the pilot days). Every `C_walk` number is a walk down the Nasdaq bid ladder against the consolidated mid, labelled Nasdaq-only. Hidden / reserve orders, queue position and fees are not modelled.
- **Selection:** every event-day is a spine momentum event (>= 30% regular-hours move), and all results are conditional on that selection (D4 Amendment A13).
- Develop = 2020-22, check = 2023, first-seen tickers repeated everywhere. 2024 was not read (seen slice) and 2025 is sealed (D40). Intervals resample whole tickers (D38). n is beside every number.
- Cost floor, as in the pre-registration: the stack of record is about 71 bp / 2.5 cents round trip; the median quoted spread is about 50 bp. On the gated rows here the median consolidated half-spread at the fill time is 28.7 bp (2020-22) and 45.8 bp (2023), i.e. a full spread of about 57 bp and 92 bp.

## 1. Questions and pre-specified outcomes

Question (config): does age-split book depth predict the realised cost of a marketable sell better than spread and volatility alone? Six declared tests: `C_half`, `C_walk5k`, `C_walk20k`, each at h = 10 s and 60 s. Statistic: out-of-sample change in R-squared (dR2) and in MAE from adding the candidate terms to the baseline; fit on 2020-22 with ticker-blocked folds, evaluate on 2023; ticker-clustered bootstrap CI. Failure: dR2 below 0.02 with the 2023 CI including zero, or sign or size not repeated on first-seen tickers. All definitions below are those of the plan.

## 2. Data and event selection

| Item | Value |
|---|---|
| Event lists | the resting-order study's frozen lists (`results/databento_mbo/resting_orders/artifacts/event_list.json`, `stage2` and `stage3` keys only; the file also lists 2024, which was not used) |
| Develop, 2020-22 | 299 listed (one duplicate row), SNDL 2021-11-12 has no cached tables (it failed in that study's DayStore merge, logged again here) = **298 event-days, 258 tickers, 79 first-seen tickers** |
| Check, 2023 | **120 event-days, 112 tickers, 12 first-seen** |
| Lattice | the study's 10 s snapshot grid, 09:30 <= u and u + 61 s <= 16:00: 2,334 rows per event-day, **695,532 develop rows and 280,080 check rows** (975,612 in all) |
| Regime labels | not used |

Gating (plan section 4). G1 at the decision time: finite consolidated mid and sigma, both Nasdaq touches, Nasdaq mid within 100 bp of the consolidated mid, every term finite. G2 at the fill time: valid consolidated quote, both Nasdaq touches, Nasdaq mid within 100 bp of the consolidated mid. Walk tests also drop blank walks (the Nasdaq bid ladder above 50% of the mid cannot absorb the size).

| slice | h | lattice rows | fail G1 | pass G1 | fail G2 (among G1) | pass G1+G2 (= C_half n) | C_walk5k n (blank) | C_walk20k n (blank) | event-days / tickers (first-seen tickers) |
|---|---|---|---|---|---|---|---|---|---|
| 2020-22 | 10 | 695,532 | 118,382 (17.0%) | 577,150 | 7,235 | 569,915 | 569,167 (748) | 543,787 (26,128) | 298 / 258 (79) |
| 2020-22 | 60 | 695,532 | 118,382 | 577,150 | 15,740 | 561,410 | 560,744 (666) | 536,872 (24,538) | 298 / 258 (79) |
| 2023 | 10 | 280,080 | 57,152 (20.4%) | 222,928 | 4,044 | 218,884 | 215,732 (3,152) | 193,965 (24,919) | 120 / 112 (12) |
| 2023 | 60 | 280,080 | 57,152 | 222,928 | 8,644 | 214,284 | 211,310 (2,974) | 190,291 (23,993) | 120 / 112 (12) |

(`e1_gating_funnel.csv`. Blank walks are rows where the Nasdaq bid ladder above 50% of the mid holds fewer shares than the order: 4.6% of $20k walks in 2020-22 and about 11% in 2023, 0.1% / 1.4% of $5k walks. Rows with a blank walk are absent from that test only.) The blank walks are not random: they are thin books, so the walk tests are conditional on the ladder being deep enough to absorb the order.

Outcome distributions, gated rows (`e1_outcome_distribution.csv`, chart `04_outcome_ecdf.html`), bp: median / 90th percentile / 99th percentile.

| outcome | 2020-22 (n) | 2023 (n) |
|---|---|---|
| C_half h=10 | 28.7 / 116 / 391 (569,915) | 45.8 / 170 / 411 (218,884) |
| C_walk5k h=10 | 82.7 / 479 / 1,467 (569,167) | 219.7 / 779 / 1,611 (215,732) |
| C_walk20k h=10 | 159.5 / 791 / 1,978 (543,787) | 423.5 / 1,355 / 2,754 (193,965) |

The h = 60 distributions are within a few percent of these. 2023 costs are about 1.6-2.7 times the 2020-22 medians (a shift in the population, and a reason the 2023 baseline R2 is lower than 2020-22).

## 3. Definitions (as run; plan sections 2, 3, 5)

- **Timing.** Snapshot u on the study's 10 s grid; terms are as of u; decision t = u + 0.5 s (signal lag); fill F_h = t + h + 0.5 s order latency = u + h + 1.0 s, h = 10 s or 60 s (h read as a delay between decision and fill).
- **Outcomes** (bp, at F_h). `C_half` = consolidated half-spread (last valid quote, 0 < bid <= ask) over the consolidated mid. `C_walk5k` / `C_walk20k` = shortfall of selling X / mid shares ($5,000 / $20,000) down the Nasdaq bid ladder from the Nasdaq best bid against the consolidated mid at F_h, levels above 50% of the mid only, blank if not absorbed. The ladder comes from `e1_ladder.py`, a numba kernel with the verified message semantics of `resting_orders/replay.py` (the committed replay stores band sums, not the price ladder, and F_h is off its grid).
- **Baseline terms:** `spread` (consolidated, bp), `sigmin` (sigma x sqrt 60, the study's 300 s estimator), `logflow` (ln of last-60 s traded USD, floor 100), `nas_share` (Nasdaq shares at the consolidated bid and ask prices over the consolidated bid + ask size, clipped to [0, 1]), `tod`, `tod2`.
- **Candidate terms** (bid side, "near band" = bid orders within 1 sigma-minute of the consolidated mid, the study's bands 0 and 1): `aged_near` = ln(1 + USD in orders older than 60 s), `young_near` = ln(1 + USD in orders 60 s old or younger), `n_near` = ln(1 + order count), `add30`, `can30` = ln(1 + count of near-band bid adds / cancel-ended entries in (u - 30, u]).
- **Mechanical ties to the ladder.** `aged_near`, `young_near`, `n_near` are stocks of the same Nasdaq bid book the walk consumes (measured h + 1 s earlier); `add30`, `can30` are the flows that built it. All five are linked to the walk outcomes; none is linked to `C_half`, which is computed from consolidated quotes.
- **Fit and statistic.** OLS with an intercept, terms standardised on the training rows. Five ticker-blocked folds inside 2020-22 (out-of-fold predictions); the 2023 predictions come from the model fitted on all of 2020-22. dR2 = (SSE_baseline - SSE_full) / SST about the evaluation set's mean; dMAE = MAE_baseline - MAE_full (bp; positive means the candidate terms help). Interval: 4,000 ticker-cluster bootstrap resamples of the evaluation set, predictions held fixed (the interval reflects evaluation sampling, not refitting). The one-sided p (bootstrap dR2 <= 0) has a floor of 1/4001 = 0.00025.

## 4. Findings for the 6 declared tests

Headline table: dR2 [95% ticker-cluster CI], n rows / tickers. Chart `02_delta_r2_by_test.html` (dR2 with intervals beside the 0.02 line), `05_delta_mae_by_test.html` (dMAE), `01_calibration_<test>.html` (predicted vs realised in deciles, n per decile in hover).

| test | 2020-22 out-of-fold | 2020-22 first-seen (79 t) | **2023** | 2023 first-seen (12 t, sign check only) | dMAE 2023, bp (MAE of baseline) |
|---|---|---|---|---|---|
| C_half h=10 | 0.0000 [0.0000, 0.0001] n=569,915/258 | 0.0000 [-0.0000, 0.0000] n=137,729/79 | **0.0001 [0.0001, 0.0001]** n=218,884/112 | 0.0001 [-0.0000, 0.0002] n=20,285/12 | -0.06 [-0.07, -0.04] (10.3) |
| C_half h=60 | 0.0003 [0.0002, 0.0004] n=561,410/258 | 0.0002 [0.0000, 0.0003] n=135,457/79 | **0.0007 [0.0004, 0.0010]** n=214,284/112 | 0.0006 [-0.0001, 0.0020] n=19,824/12 | -0.07 [-0.12, -0.02] (20.7) |
| C_walk5k h=10 | 0.0140 [0.0082, 0.0202] n=569,167/257 | -0.0006 [-0.0089, 0.0113] n=137,587/79 | **0.0167 [0.0086, 0.0248]** n=215,732/112 | 0.0226 [-0.0048, 0.0501] n=20,285/12 | +3.69 [2.34, 4.95] (170.1) |
| C_walk5k h=60 | 0.0093 [0.0047, 0.0142] n=560,744/257 | -0.0022 [-0.0089, 0.0069] n=135,324/79 | **0.0116 [0.0054, 0.0180]** n=211,310/112 | 0.0154 [-0.0049, 0.0347] n=19,824/12 | +2.44 [1.33, 3.48] (169.5) |
| C_walk20k h=10 | 0.0200 [0.0124, 0.0278] n=543,787/254 | 0.0118 [-0.0077, 0.0337] n=131,703/75 | **0.0227 [0.0140, 0.0350]** n=193,965/107 | 0.0194 [-0.0009, 0.0491] n=20,265/12 | +9.26 [6.68, 11.77] (310.8) |
| C_walk20k h=60 | 0.0160 [0.0090, 0.0229] n=536,872/254 | 0.0082 [-0.0103, 0.0279] n=129,684/75 | **0.0186 [0.0108, 0.0295]** n=190,291/107 | 0.0170 [0.0066, 0.0404] n=19,805/12 | +7.40 [5.05, 9.74] (307.1) |

What the table shows (description, not interpretation):
- **C_half:** the baseline alone has R2 0.94 (h=10) and 0.85 (h=60) out-of-fold, 0.91 and 0.78 in 2023, because the consolidated spread at u is the same quantity measured 11 or 61 s earlier. The candidate terms add 0.0000-0.0007 of R2, two to three orders of magnitude below the 0.02 line (the 2023 CIs exclude zero but sit at 0.0001-0.0010). dMAE is slightly negative (OLS minimises squared error, not absolute error; the MAE gets about 0.06-0.07 bp worse, against an MAE of 10-21 bp).
- **C_walk5k / C_walk20k:** dR2 is 0.012-0.023 in 2023 (CIs excluding zero, point estimates below 0.02 in three of four cells and above it in `C_walk20k` h=10), and 0.009-0.020 out-of-fold in 2020-22. dMAE in 2023 is +2.4 to +9.3 bp against baseline MAEs of 170 bp ($5k) and 307-311 bp ($20k): about 1.5-3% of the baseline's absolute error.
- **First-seen tickers:** for the walk tests the 2020-22 first-seen out-of-fold dR2 is -0.0006 and -0.0022 ($5k) and +0.012 / +0.008 ($20k), all with CIs that include zero (75-79 tickers); the 2023 first-seen point estimates (12 tickers) have the 2023 sign, with CIs that include zero in five of six cells.
- **Scale beside the cost floor.** The walk shortfalls are large against the 71 bp stack: the median $5k walk is 83 bp (2020-22) and 220 bp (2023) and the median $20k walk 160 and 424 bp (Nasdaq-only, one venue). The lift from the candidate terms is a few bp of MAE. In 2023 the mean predicted cost of the full model is 76.1 bp against a realised 76.2 bp for `C_half` (h=10), but 268 bp against 330 bp for `C_walk5k` (h=10) and 435 bp against 608 bp for `C_walk20k` (h=10): the 2020-22 fit under-predicts 2023 walk costs on average (the population shift in section 2; chart `01_calibration_C_walk20k_h60.html` shows the decile means above the diagonal).

### 4.1 Pre-registered failure criterion, applied as written (`e1_verdicts.csv`)

A = dR2(2023) < 0.02 and the 2023 CI includes 0. B = on 2020-22 first-seen (out-of-fold) dR2 <= 0 or < half the 2023 point estimate, or 2023 first-seen has the opposite sign (the operationalisation fixed in the plan). FAILS = A or B.

| test | dR2 2023 [CI] | >= 0.02? | A fires | dR2 2020-22 first-seen | dR2 2023 first-seen | B fires | FAILS |
|---|---|---|---|---|---|---|---|
| C_half h=10 | 0.0001 [0.0001, 0.0001] | no | no (CI excludes 0 at 4 decimals) | 0.0000 | 0.0001 | yes | **yes** |
| C_half h=60 | 0.0007 [0.0004, 0.0010] | no | no | 0.0002 | 0.0006 | yes | **yes** |
| C_walk5k h=10 | 0.0167 [0.0086, 0.0248] | no | no | -0.0006 | 0.0226 | yes | **yes** |
| C_walk5k h=60 | 0.0116 [0.0054, 0.0180] | no | no | -0.0022 | 0.0154 | yes | **yes** |
| C_walk20k h=10 | 0.0227 [0.0140, 0.0350] | yes | no | 0.0118 | 0.0194 | no | **no** |
| C_walk20k h=60 | 0.0186 [0.0108, 0.0295] | no | no | 0.0082 | 0.0170 | yes | **yes** |

Five of the six tests meet the failure criterion; the sixth (`C_walk20k` h=10) does not fail on it, with margins that are thin (2020-22 first-seen dR2 0.0118 against half the 2023 estimate, 0.01135; its first-seen CI [-0.0077, 0.0337] includes zero). "Does not fail" is not "works". Clause A as literally written does not fire for any test because every 2023 CI excludes zero; for `C_half` that is a statement about the bootstrap resolution at a dR2 of 0.0001-0.0007, not about a usable lift, which is why the size column is shown.

### 4.2 Raw p-values, intervals and the Benjamini-Hochberg reading (family of 14 fixed)

Raw intervals are in 4 (2020-22 out-of-fold and 2023). One-sided p for dR2 > 0 on 2020-22 out-of-fold (bootstrap floor 0.00025): C_half h=10 0.0005, C_half h=60 0.00025, C_walk5k h=10 0.00025, C_walk5k h=60 0.00025, C_walk20k h=10 0.00025, C_walk20k h=60 0.00025 (`e1_bh.csv`). BH at q = 0.10 with the pre-registered family size 14: threshold of rank k is k / 14 x 0.10 (0.0071, 0.0143, 0.0214, 0.0286, 0.0357, 0.0429 for k = 1..6). The siblings' 8 p-values are unknown to me; assuming they are all larger than mine (my 6 occupy ranks 1-6, the most favourable assignment for my tests), all six clear their thresholds. If any sibling p-value is smaller than mine, my ranks and thresholds rise, so the six still clear; the pooled BH is the coordinator's. Under the family rule a finding is "replicated" only if it also repeats with a 2023 CI excluding zero and keeps its sign on first-seen tickers: the 2023 CIs exclude zero for all six, and the first-seen sign is kept in 2023 (12 tickers) in all six but not on 2020-22 first-seen out-of-fold for `C_walk5k` (h=10, h=60). Because p is bounded below by the bootstrap resolution, the p ranking among the tests carries no information; the sizes in section 4 do.

## 5. Controls (what they showed)

Tables in section 14 (`e1_tables.md`); charts `03_negative_control_2023.html`, `03b_positive_control.html`.

- **Negative (cross-day derangement of the candidate terms).** Same ticker, a different day (same lattice index), only tickers with at least two event-days in the slice: 34 tickers / about 120,000 rows (2020-22) and 7-8 tickers / about 25,000 rows (2023): thin. On the same rows the placebo terms give dR2 -0.0001 to +0.004 for the `C_half` and `C_walk20k` tests (CIs include zero) and **-0.0097 [-0.0173, -0.0021] and -0.0096 [-0.0171, -0.0022]** for `C_walk5k` out-of-fold (worse than baseline); in 2023 they give 0.0000 for `C_half` and 0.0023 for `C_walk5k` and 0.0222-0.0223 [-0.0046, 0.0489] for `C_walk20k`, whose interval includes zero but whose point estimate is on the 0.02 line (7 tickers). Real terms on the same rows: 0.0000-0.0019 (`C_half`), 0.032-0.043 (`C_walk5k`, 2023), 0.043-0.052 (`C_walk20k`, 2023). The extra cross-ticker derangement (all rows, 254-258 tickers; an extra control, not counted among the 14) gives -0.0044 to +0.0005 for every test while the real terms on the same rows give 0.0000-0.0231: the real terms are above the placebo in the walk tests and in `C_half` h=60 (placebo about zero or slightly negative), and for `C_half` h=10 both are about zero (0.0001 against -0.0000 in 2023).
- **Positive (raw total bid depth predicts the walk).** Baseline + ln(1 + Nasdaq bid USD within 2%) gives dR2 0.0955-0.1206 out-of-fold and 0.1065-0.1213 in 2023 (CIs 0.074-0.157, n 190,291-215,732 rows, 107-112 tickers) with the coefficient negative (more depth, lower shortfall: -133 to -218 bp per SD, CIs excluding zero). Passes; the measurement is not broken. In first-seen tickers it is 0.038-0.095 (75-79 tickers) and 0.041-0.100 (12 tickers).
- **Ladder-depth tautology.** (i) The outcome not computed from the ladder, `C_half`, is the two tests with the smallest lift (<= 0.0007). (ii) Secondary, not counted: the walk tests with only the flow terms (`add30`, `can30`) added give dR2 0.0012-0.0017 ($5k; CIs include zero) and 0.0035-0.0045 ($20k; CIs 0.0000-0.0106) in 2023 and out-of-fold. So the lift sits in the terms that are stocks of the ladder the walk consumes; the added raw depth within 2% (a different, wider term) adds about 5-10 times more than the near-band age split (0.11-0.12 against 0.012-0.023 in 2023). These are different term sets, so this is a description, not a ranking of mechanisms.
- **Kernel fidelity.** The kernel's Nasdaq best bid, best ask and touch size at the lattice times against the cached `replay.run` snapshots: 975,612 rows, 0 mismatches in value or in NaN pattern for all three fields (`e1_kernel_fidelity.csv`).

## 6. Secondary reads (logged, none counted among the 14, no verdict changed)

- **Winsorised outcome (1st / 99th percentile of 2020-22).** 2023 dR2: 0.0016 / 0.0012 (`C_half`), 0.0180 / 0.0131 ($5k), 0.0283 / 0.0243 ($20k), all with CIs excluding zero except `C_half` h=60. Winsorising raises the 2023 walk dR2 above 0.02 for $20k at both horizons.
- **C_half with G1 only (no fill-time gate).** dR2 -0.0000 [-0.0001, 0.0001] and 0.0000 [-0.0000, 0.0001] (h=10; n 577,150 and 222,928): the small positive `C_half` lift in the primary sample disappears when the fill-time gate is dropped (h=60: -0.0001 [-0.0005, 0.0003] out-of-fold and 0.0001 [-0.0004, 0.0006] in 2023).
- **2023 splits** (descriptive, same predictions): dR2 by phase (open / mid / late) is similar for each test (e.g. `C_walk5k` h=10: 0.0180, 0.0172, 0.0136); by spread tercile it is larger in the tightest two terciles (`C_walk5k` h=10: 0.040, 0.038 against 0.013 in the widest; `C_walk20k` h=10: 0.052, 0.038, 0.022). Coefficients of the full model on 2020-22 (descriptive): for the walks the stock terms carry negative coefficients (e.g. `C_walk20k` h=10, bp per SD: aged_near -28.6 [-34.6, -23.1], young_near -39.1 [-52.9, -26.2], n_near -32.0 [-46.7, -20.1]), `add30` positive (+49.0) and `can30` negative (-48.3); for `C_half` all candidate coefficients are within about 1 bp per SD of zero except `young_near` (+0.75 [0.56, 0.94]).

## 7. Every configuration tried

Primary (6 tests) x 4 evaluation slices. Secondaries: winsorised outcome (6 tests), `C_half` G1-only (2), flow-only terms (4 walk tests), positive control (4), same-ticker placebo real-vs-placebo (6 x 2), cross-ticker placebo real-vs-placebo (6 x 2), 2023 splits (6 tests x 6 subsets), coefficient tables (6 + 4). All are in `e1_results_all.csv`, `e1_check_2023_splits.csv`, `e1_coefficients_develop.csv`. No term, test, window or detector was added or dropped after the plan; no configuration was run and discarded.

## 8. Deviations from the plan and the config

| # | What | n affected / effect |
|---|---|---|
| P1 | `nas_share` = Nasdaq share of the consolidated top-of-book size, because consolidated depth within 2% is not on disk | a baseline term, all rows |
| P2 | `sigmin` uses the study's 300 s window scaled to a minute | all rows |
| P3 | walk = fixed share count at the consolidated mid, levels above 50% of the mid only, blank otherwise | blanks: 0.1-1.4% of $5k and 4.6-11% of $20k walks (section 2) |
| P4 | SNDL 2021-11-12 excluded (no cached tables) | 1 event-day |
| P5 | h read as a delay between decision and fill | definition |
| P6 | "near band" fixed at within 1 sigma-minute | definition |
| F1 | one fill-time gate G2 is applied to all six tests; its n removed is in section 2 | 1.3-3.9% of G1-passing rows |
| F2 | dMAE for `C_half` is slightly negative in every slice (OLS fits squared error) | reported as found, not corrected |
| F3 | the same-ticker placebo has few tickers (34 develop, 7-8 check) because few tickers repeat; the cross-ticker placebo was run as the planned extra | section 5 |
| F4 | the session was interrupted by a usage limit after the build had started; the build is resumable per event-day and no result was read between the interruption and the resumption; analysis code was written while the build ran and was first run on the complete table | none |

## 9. Limitations

- **Nasdaq only, with no hidden or reserve volume and no queue.** The walk shortfall is the cost of taking Nasdaq's displayed bids, not of routing across venues; consolidated costs are lower or equal at best. The Nasdaq book sits outside the NBBO at 0-25% of checkpoints on some days; rows where the Nasdaq mid is more than 1% from the consolidated mid are gated out (17-20% of lattice rows at the decision time).
- **Resolution.** The decision lattice is 10 s; the fill-time book is exact to the message (the kernel), the consolidated state is as-of the second.
- **Heavy tails and shifts.** Costs are heavy-tailed (99th percentile 391 bp for the half-spread), 2023 costs sit well above 2020-22, and the 2020-22 fit under-predicts them. The 2023 test is on repeat tickers (the model saw those tickers in 2020-22); only the 12 first-seen tickers are clean, and that is too few for an interval to be calibrated.
- **Intervals hold the predictions fixed** (evaluation sampling only); they do not include the uncertainty of the fit.
- **Rows are 10 s apart within an event-day and strongly autocorrelated;** the ticker-cluster bootstrap handles this, but the effective sample is far smaller than the row counts.
- **Archive selection (A13):** spine-selected momentum days only; the rejected population is not on disk.
- Gating on the state at F_h conditions on a quantity measured after the decision (the `C_half` G1-only read in section 6 shows the lift is sensitive to it).

## 10. What this does NOT show

- It does not show that any book term is tradeable or reduces cost in an order router; no order was simulated, no queue, no fee, no net statement, no timing signal (D26), no reopening of D24 / D25.
- It does not show a mechanism. The terms are stocks and flows of the ladder the walk consumes; that the walk is predicted by them is partly arithmetic.
- It does not show results for other venues' books, other populations, 2024 (not read) or 2025 (sealed).
- It does not show that the near-band age split matters for cost beyond total depth: the age-split terms and the raw depth within 2% are different term sets and no head-to-head test was pre-registered.

## 11. Chart contract

All charts: Plotly standalone HTML, one per file, shared offline `plotly.min.js` in `e1_charts/`; n per bucket in hover text or the legend; intervals are ticker-cluster 95%; no smoothing; log axes for the cost axes. Captions carry sample, gates and the plan / config reference (the config hash: sha256 of `config/book_cost_risk.json` begins 2b60f7c9033a751ae932). PNG export through kaleido was checked for `01_calibration_*` (two files), `02` and `04` during development; the others were not exported. No automated palette validator was available offline; palette is the Okabe-Ito subset used by the resting-order study, at most four series per chart.

| # | File | Question | Encoding | n shown | Looks like this if wrong |
|---|---|---|---|---|---|
| 01 | `01_calibration_<test>.html` (6 files) | Does the predicted cost line up with the realised cost, with and without the candidate terms? | decile mean of realised cost with ticker-cluster CI against the decile median of predicted cost, 2023, baseline and full model, 20,000 raw rows behind, log-log, 71 bp and 50 bp lines | rows and tickers per decile (hover) | deciles flat in predicted, or far from the diagonal |
| 02 | `02_delta_r2_by_test.html` | Does dR2 clear 0.02, and is it repeated on first-seen tickers? | dR2 with CI per test, four slices, 0.02 line | rows / tickers per point (hover) | intervals straddling zero or far below 0.02 |
| 03 | `03_negative_control_2023.html` | Do candidate terms from another day or ticker give the same lift? | dR2 with CI, real vs two placebos, per test | rows / tickers per point | placebo dR2 equal to the real |
| 03b | `03b_positive_control.html` | Does raw bid depth predict the walk outcomes? | dR2 with CI per walk test and slice | rows / tickers per point | dR2 about zero |
| 04 | `04_outcome_ecdf.html` | What do the costs look like, beside 50 and 71 bp? | ECDF of the three outcomes at h=10, two slices, log x | n in legend | not a check, a context chart |
| 05 | `05_delta_mae_by_test.html` | How much absolute error (bp) do the terms remove? | dMAE with CI per test and slice | rows / tickers per point | negative or zero |

## 12. Reproduction and runtimes

```
set PYTHONPATH=E:/Trading Research ; interpreter E:/Trading Research/.venv/Scripts/python.exe
python -m research.databento_mbo.book_cost_risk.e1_build --shard 0 2 &  python -m research.databento_mbo.book_cost_risk.e1_build --shard 1 2   # per-event caches, resumable, 2 workers; about 12 s for a large event-day, 1-2 s for a small one; 418 event-days in roughly 30-45 min wall on the loaded machine (not timed exactly because of the interruption)
python -m research.databento_mbo.book_cost_risk.e1_analysis      # 3 min 54 s; tables and predictions in e1_artifacts/
python -m research.databento_mbo.book_cost_risk.e1_tables        # about 1 s; e1_tables.md, e1_verdicts.csv, e1_bh.csv
python -m research.databento_mbo.book_cost_risk.e1_charts        # about 6 s
```
Seeds: folds, derangements and bootstrap 20261216. The event-list file `resting_orders/artifacts/event_list.json` has sha256 beginning 77702f970a29ccfe4820. No file dated 2024 or later was opened (the build raises on any date >= 2024-01-01).

## 13. Options for Cooper (not recommendations)

1. Leave the near-band age split as a descriptive control (D-B already treats it so): on the pre-registered criterion five of six tests fail, and the sixth is marginal.
2. If an exit-cost model is ever wanted, the raw Nasdaq bid depth within 2% (the positive control) carries about 5-10 times the lift of the age-split terms; testing it, and a consolidated-depth term, would be a new, separately pre-registered family, not one of these 14.
3. The 2023 population is costlier than 2020-22; a regime stratification (the regime swarm's labels) of these same tests is available as a descriptive follow-up without new data.

## 14. Full tables (generated: `e1_artifacts/e1_tables.md`)

### Main table: dR2 (candidate terms added to the baseline), ticker-cluster 95% CI; dMAE in bp (positive = candidate terms help)

| test | slice | n rows | tickers | R2 base | R2 full | dR2 [95% CI] | dMAE bp [95% CI] | MAE base bp | one-sided p |
|---|---|---|---|---|---|---|---|---|---|
| C_half_h10 | develop_oof | 569,915 | 258 | 0.9395 | 0.9395 | 0.0000 [0.0000, 0.0001] | -0.07 [-0.08, -0.06] | 7.9 | 0.0005 |
| C_half_h10 | develop_oof_first_seen | 137,729 | 79 | 0.9685 | 0.9685 | 0.0000 [-0.0000, 0.0000] | -0.08 [-0.10, -0.06] | 7.3 | 0.0707 |
| C_half_h10 | check_2023 | 218,884 | 112 | 0.9148 | 0.9149 | 0.0001 [0.0001, 0.0001] | -0.06 [-0.07, -0.04] | 10.3 | 0.0002 |
| C_half_h10 | check_2023_first_seen | 20,285 | 12 | 0.9159 | 0.9160 | 0.0001 [-0.0000, 0.0002] | -0.09 [-0.16, -0.01] | 8.8 | 0.0925 |
| C_half_h60 | develop_oof | 561,410 | 258 | 0.8455 | 0.8457 | 0.0003 [0.0002, 0.0004] | -0.10 [-0.13, -0.07] | 14.7 | 0.0002 |
| C_half_h60 | develop_oof_first_seen | 135,457 | 79 | 0.9040 | 0.9042 | 0.0002 [0.0000, 0.0003] | -0.11 [-0.17, -0.06] | 14.8 | 0.0120 |
| C_half_h60 | check_2023 | 214,284 | 112 | 0.7845 | 0.7851 | 0.0007 [0.0004, 0.0010] | -0.07 [-0.12, -0.02] | 20.7 | 0.0002 |
| C_half_h60 | check_2023_first_seen | 19,824 | 12 | 0.7902 | 0.7909 | 0.0006 [-0.0001, 0.0020] | -0.17 [-0.38, 0.04] | 17.4 | 0.0550 |
| C_walk5k_h10 | develop_oof | 569,167 | 257 | 0.4004 | 0.4143 | 0.0140 [0.0082, 0.0202] | 0.68 [-0.39, 1.74] | 114.9 | 0.0002 |
| C_walk5k_h10 | develop_oof_first_seen | 137,587 | 79 | 0.5270 | 0.5264 | -0.0006 [-0.0089, 0.0113] | -0.89 [-2.85, 1.23] | 112.7 | 0.5311 |
| C_walk5k_h10 | check_2023 | 215,732 | 112 | 0.3340 | 0.3507 | 0.0167 [0.0086, 0.0248] | 3.69 [2.34, 4.95] | 170.1 | 0.0002 |
| C_walk5k_h10 | check_2023_first_seen | 20,285 | 12 | 0.5532 | 0.5758 | 0.0226 [-0.0048, 0.0501] | 2.83 [-2.59, 7.48] | 94.8 | 0.0477 |
| C_walk5k_h60 | develop_oof | 560,744 | 257 | 0.3886 | 0.3980 | 0.0093 [0.0047, 0.0142] | 0.15 [-0.70, 1.03] | 113.0 | 0.0002 |
| C_walk5k_h60 | develop_oof_first_seen | 135,324 | 79 | 0.5176 | 0.5154 | -0.0022 [-0.0089, 0.0069] | -0.98 [-2.61, 0.76] | 110.9 | 0.7083 |
| C_walk5k_h60 | check_2023 | 211,310 | 112 | 0.3235 | 0.3351 | 0.0116 [0.0054, 0.0180] | 2.44 [1.33, 3.48] | 169.5 | 0.0002 |
| C_walk5k_h60 | check_2023_first_seen | 19,824 | 12 | 0.5490 | 0.5644 | 0.0154 [-0.0049, 0.0347] | 2.13 [-2.03, 5.82] | 93.4 | 0.0565 |
| C_walk20k_h10 | develop_oof | 543,787 | 254 | 0.3846 | 0.4046 | 0.0200 [0.0124, 0.0278] | 2.18 [0.03, 4.29] | 184.2 | 0.0002 |
| C_walk20k_h10 | develop_oof_first_seen | 131,703 | 75 | 0.4873 | 0.4991 | 0.0118 [-0.0077, 0.0337] | 0.63 [-3.38, 4.90] | 156.2 | 0.1202 |
| C_walk20k_h10 | check_2023 | 193,965 | 107 | 0.2328 | 0.2555 | 0.0227 [0.0140, 0.0350] | 9.26 [6.68, 11.77] | 310.8 | 0.0002 |
| C_walk20k_h10 | check_2023_first_seen | 20,265 | 12 | 0.5640 | 0.5834 | 0.0194 [-0.0009, 0.0491] | 9.11 [1.16, 16.82] | 172.7 | 0.0292 |
| C_walk20k_h60 | develop_oof | 536,872 | 254 | 0.3797 | 0.3956 | 0.0160 [0.0090, 0.0229] | 1.07 [-0.82, 2.95] | 180.5 | 0.0002 |
| C_walk20k_h60 | develop_oof_first_seen | 129,684 | 75 | 0.4827 | 0.4908 | 0.0082 [-0.0103, 0.0279] | -0.01 [-3.70, 3.98] | 153.0 | 0.1847 |
| C_walk20k_h60 | check_2023 | 190,291 | 107 | 0.2324 | 0.2511 | 0.0186 [0.0108, 0.0295] | 7.40 [5.05, 9.74] | 307.1 | 0.0002 |
| C_walk20k_h60 | check_2023_first_seen | 19,805 | 12 | 0.5748 | 0.5918 | 0.0170 [0.0066, 0.0404] | 7.69 [0.78, 14.81] | 168.6 | 0.0035 |

### Pre-registered failure criterion, applied literally

A = dR2(2023) < 0.02 and the 2023 CI includes 0; B = on 2020-22 first-seen (out-of-fold) dR2 <= 0 or < half the 2023 point estimate, or the 2023 first-seen dR2 has the opposite sign. FAILS = A or B.

| test | dR2 2023 [CI] | dR2 >= 0.02? | A fires | dR2 2020-22 first-seen OOF | dR2 2023 first-seen | B fires | FAILS |
|---|---|---|---|---|---|---|---|
| C_half_h10 | 0.0001 [0.0001, 0.0001] | no | False | 0.0000 | 0.0001 | True | True |
| C_half_h60 | 0.0007 [0.0004, 0.0010] | no | False | 0.0002 | 0.0006 | True | True |
| C_walk5k_h10 | 0.0167 [0.0086, 0.0248] | no | False | -0.0006 | 0.0226 | True | True |
| C_walk5k_h60 | 0.0116 [0.0054, 0.0180] | no | False | -0.0022 | 0.0154 | True | True |
| C_walk20k_h10 | 0.0227 [0.0140, 0.0350] | yes | False | 0.0118 | 0.0194 | False | False |
| C_walk20k_h60 | 0.0186 [0.0108, 0.0295] | no | False | 0.0082 | 0.0170 | True | True |

### Benjamini-Hochberg, family size fixed at 14, q = 0.10, on the 2020-22 out-of-fold one-sided p; siblings' 8 p-values unknown (assumed all larger than mine)

| rank | test | p (2020-22 OOF, one-sided; bootstrap floor = 1/4001) | threshold rank/14 x 0.10 | rejected (step-up) |
|---|---|---|---|---|
| 1 | C_half_h60 | 0.00025 | 0.00714 | True |
| 2 | C_walk5k_h10 | 0.00025 | 0.01429 | True |
| 3 | C_walk5k_h60 | 0.00025 | 0.02143 | True |
| 4 | C_walk20k_h10 | 0.00025 | 0.02857 | True |
| 5 | C_walk20k_h60 | 0.00025 | 0.03571 | True |
| 6 | C_half_h10 | 0.00050 | 0.04286 | True |

### Controls (dR2 [CI]; n rows / tickers in brackets)

Negative: candidate terms replaced by the same ticker's other event-day (same lattice index; only tickers with >= 2 event-days) and, as an extra, by another ticker's event-day. 'real' = the real candidate terms on exactly the same rows.

| test | control | slice | real terms dR2 | placebo terms dR2 | n / tickers |
|---|---|---|---|---|---|
| C_half_h10 | negctl_same_ticker_other_day | develop_oof | 0.0000 [-0.0000, 0.0001] | -0.0000 [-0.0000, 0.0000] | 120,915 / 34 |
| C_half_h10 | negctl_same_ticker_other_day | check_2023 | 0.0002 [0.0001, 0.0003] | 0.0000 [-0.0000, 0.0000] | 25,278 / 8 |
| C_half_h10 | negctl_cross_ticker | develop_oof | 0.0000 [0.0000, 0.0001] | -0.0000 [-0.0000, 0.0000] | 508,118 / 258 |
| C_half_h10 | negctl_cross_ticker | check_2023 | 0.0001 [0.0001, 0.0001] | -0.0000 [-0.0000, 0.0000] | 192,701 / 112 |
| C_half_h60 | negctl_same_ticker_other_day | develop_oof | 0.0002 [-0.0000, 0.0004] | -0.0001 [-0.0002, 0.0000] | 118,766 / 34 |
| C_half_h60 | negctl_same_ticker_other_day | check_2023 | 0.0019 [0.0008, 0.0037] | 0.0000 [-0.0001, 0.0002] | 24,583 / 8 |
| C_half_h60 | negctl_cross_ticker | develop_oof | 0.0003 [0.0002, 0.0004] | -0.0000 [-0.0001, 0.0000] | 500,312 / 258 |
| C_half_h60 | negctl_cross_ticker | check_2023 | 0.0007 [0.0004, 0.0010] | -0.0000 [-0.0001, 0.0000] | 188,569 / 112 |
| C_walk5k_h10 | negctl_same_ticker_other_day | develop_oof | 0.0114 [0.0013, 0.0238] | -0.0097 [-0.0173, -0.0021] | 120,532 / 34 |
| C_walk5k_h10 | negctl_same_ticker_other_day | check_2023 | 0.0431 [0.0161, 0.0718] | 0.0023 [-0.0027, 0.0084] | 24,714 / 8 |
| C_walk5k_h10 | negctl_cross_ticker | develop_oof | 0.0133 [0.0076, 0.0195] | 0.0005 [-0.0011, 0.0019] | 507,371 / 257 |
| C_walk5k_h10 | negctl_cross_ticker | check_2023 | 0.0161 [0.0079, 0.0246] | -0.0022 [-0.0041, -0.0000] | 190,222 / 112 |
| C_walk5k_h60 | negctl_same_ticker_other_day | develop_oof | 0.0072 [-0.0005, 0.0167] | -0.0096 [-0.0171, -0.0022] | 118,415 / 34 |
| C_walk5k_h60 | negctl_same_ticker_other_day | check_2023 | 0.0321 [0.0108, 0.0541] | 0.0023 [-0.0016, 0.0071] | 24,035 / 8 |
| C_walk5k_h60 | negctl_cross_ticker | develop_oof | 0.0090 [0.0041, 0.0139] | 0.0004 [-0.0011, 0.0019] | 499,646 / 257 |
| C_walk5k_h60 | negctl_cross_ticker | check_2023 | 0.0111 [0.0045, 0.0177] | -0.0021 [-0.0039, -0.0001] | 186,233 / 112 |
| C_walk20k_h10 | negctl_same_ticker_other_day | develop_oof | 0.0194 [0.0012, 0.0364] | 0.0037 [-0.0063, 0.0122] | 109,367 / 34 |
| C_walk20k_h10 | negctl_same_ticker_other_day | check_2023 | 0.0515 [0.0210, 0.0980] | 0.0223 [-0.0046, 0.0489] | 21,981 / 7 |
| C_walk20k_h10 | negctl_cross_ticker | develop_oof | 0.0194 [0.0117, 0.0270] | -0.0020 [-0.0042, 0.0001] | 483,926 / 254 |
| C_walk20k_h10 | negctl_cross_ticker | check_2023 | 0.0231 [0.0141, 0.0359] | -0.0043 [-0.0060, -0.0027] | 170,701 / 107 |
| C_walk20k_h60 | negctl_same_ticker_other_day | develop_oof | 0.0143 [-0.0023, 0.0287] | 0.0043 [-0.0061, 0.0131] | 108,019 / 34 |
| C_walk20k_h60 | negctl_same_ticker_other_day | check_2023 | 0.0428 [0.0178, 0.0811] | 0.0222 [-0.0039, 0.0483] | 21,405 / 7 |
| C_walk20k_h60 | negctl_cross_ticker | develop_oof | 0.0156 [0.0085, 0.0225] | -0.0020 [-0.0042, 0.0001] | 477,580 / 254 |
| C_walk20k_h60 | negctl_cross_ticker | check_2023 | 0.0190 [0.0110, 0.0306] | -0.0044 [-0.0060, -0.0028] | 167,384 / 107 |

Positive control: baseline + ln(1 + Nasdaq bid USD within 2% of the mid) on the walk outcomes.

| test | slice | dR2 [CI] | dMAE bp [CI] | n / tickers |
|---|---|---|---|---|
| C_walk5k_h10 | develop_oof | 0.1093 [0.0859, 0.1337] | 15.76 [12.42, 19.12] | 569,167 / 257 |
| C_walk5k_h10 | check_2023 | 0.1213 [0.0862, 0.1567] | 22.95 [18.23, 28.00] | 215,732 / 112 |
| C_walk5k_h10 | develop_oof_first_seen | 0.0410 [0.0083, 0.0884] | 13.50 [7.26, 19.95] | 137,587 / 79 |
| C_walk5k_h10 | check_2023_first_seen | 0.0603 [0.0184, 0.1258] | 10.68 [-0.06, 20.56] | 20,285 / 12 |
| C_walk5k_h60 | develop_oof | 0.0955 [0.0744, 0.1171] | 12.21 [9.17, 15.24] | 560,744 / 257 |
| C_walk5k_h60 | check_2023 | 0.1065 [0.0743, 0.1397] | 18.50 [14.19, 23.17] | 211,310 / 112 |
| C_walk5k_h60 | develop_oof_first_seen | 0.0378 [0.0075, 0.0802] | 11.22 [5.43, 17.28] | 135,324 / 79 |
| C_walk5k_h60 | check_2023_first_seen | 0.0412 [0.0056, 0.0908] | 8.07 [-0.81, 16.73] | 19,824 / 12 |
| C_walk20k_h10 | develop_oof | 0.1206 [0.0959, 0.1471] | 25.44 [19.74, 31.22] | 543,787 / 254 |
| C_walk20k_h10 | check_2023 | 0.1192 [0.0879, 0.1555] | 38.18 [30.41, 46.29] | 193,965 / 107 |
| C_walk20k_h10 | develop_oof_first_seen | 0.0954 [0.0293, 0.1742] | 21.46 [10.32, 33.04] | 131,703 / 75 |
| C_walk20k_h10 | check_2023_first_seen | 0.1002 [0.0130, 0.1717] | 23.97 [2.87, 52.33] | 20,265 / 12 |
| C_walk20k_h60 | develop_oof | 0.1104 [0.0866, 0.1351] | 20.87 [15.54, 26.23] | 536,872 / 254 |
| C_walk20k_h60 | check_2023 | 0.1098 [0.0798, 0.1441] | 33.34 [26.09, 40.82] | 190,291 / 107 |
| C_walk20k_h60 | develop_oof_first_seen | 0.0886 [0.0248, 0.1644] | 18.20 [7.83, 28.88] | 129,684 / 75 |
| C_walk20k_h60 | check_2023_first_seen | 0.0835 [-0.0012, 0.1503] | 19.82 [1.63, 45.05] | 19,805 / 12 |

Tautology check (ii): walk outcomes with only the flow candidates (add30, can30) added.

| test | slice | dR2 [CI] | dMAE bp | n / tickers |
|---|---|---|---|---|
| C_walk5k_h10 | develop_oof | 0.0015 [-0.0006, 0.0037] | -0.87 | 569,167 / 257 |
| C_walk5k_h10 | check_2023 | 0.0016 [-0.0012, 0.0045] | -0.09 | 215,732 / 112 |
| C_walk5k_h10 | develop_oof_first_seen | -0.0032 [-0.0059, 0.0008] | -1.36 | 137,587 / 79 |
| C_walk5k_h10 | check_2023_first_seen | 0.0028 [-0.0144, 0.0151] | -0.34 | 20,285 / 12 |
| C_walk5k_h60 | develop_oof | 0.0012 [-0.0007, 0.0032] | -0.70 | 560,744 / 257 |
| C_walk5k_h60 | check_2023 | 0.0017 [-0.0009, 0.0043] | 0.06 | 211,310 / 112 |
| C_walk5k_h60 | develop_oof_first_seen | -0.0032 [-0.0057, 0.0004] | -1.20 | 135,324 / 79 |
| C_walk5k_h60 | check_2023_first_seen | 0.0030 [-0.0112, 0.0142] | -0.19 | 19,824 / 12 |
| C_walk20k_h10 | develop_oof | 0.0038 [0.0001, 0.0073] | -1.69 | 543,787 / 254 |
| C_walk20k_h10 | check_2023 | 0.0045 [0.0001, 0.0106] | 1.25 | 193,965 / 107 |
| C_walk20k_h10 | develop_oof_first_seen | 0.0020 [-0.0069, 0.0115] | -1.71 | 131,703 / 75 |
| C_walk20k_h10 | check_2023_first_seen | 0.0021 [-0.0117, 0.0143] | 0.46 | 20,265 / 12 |
| C_walk20k_h60 | develop_oof | 0.0035 [0.0000, 0.0069] | -1.50 | 536,872 / 254 |
| C_walk20k_h60 | check_2023 | 0.0045 [0.0002, 0.0104] | 1.40 | 190,291 / 107 |
| C_walk20k_h60 | develop_oof_first_seen | 0.0013 [-0.0074, 0.0103] | -1.62 | 129,684 / 75 |
| C_walk20k_h60 | check_2023_first_seen | 0.0027 [-0.0072, 0.0150] | 0.63 | 19,805 / 12 |

Secondary a: outcome winsorised at the 1st / 99th percentile of the 2020-22 outcome (fit and evaluation).

| test | slice | dR2 [CI] | dMAE bp | n / tickers |
|---|---|---|---|---|
| C_half_h10 | develop_oof | 0.0019 [0.0005, 0.0034] | 0.039 | 569,915 / 258 |
| C_half_h10 | check_2023 | 0.0016 [0.0001, 0.0034] | 0.143 | 218,884 / 112 |
| C_half_h10 | develop_oof_first_seen | 0.0032 [0.0010, 0.0058] | 0.205 | 137,729 / 79 |
| C_half_h10 | check_2023_first_seen | 0.0008 [-0.0013, 0.0047] | 0.409 | 20,285 / 12 |
| C_half_h60 | develop_oof | 0.0012 [-0.0000, 0.0024] | 0.005 | 561,410 / 258 |
| C_half_h60 | check_2023 | 0.0012 [-0.0001, 0.0027] | 0.043 | 214,284 / 112 |
| C_half_h60 | develop_oof_first_seen | 0.0016 [0.0001, 0.0035] | 0.089 | 135,457 / 79 |
| C_half_h60 | check_2023_first_seen | 0.0013 [-0.0012, 0.0052] | 0.227 | 19,824 / 12 |
| C_walk5k_h10 | develop_oof | 0.0127 [0.0081, 0.0176] | 1.239 | 569,167 / 257 |
| C_walk5k_h10 | check_2023 | 0.0180 [0.0112, 0.0246] | 3.825 | 215,732 / 112 |
| C_walk5k_h10 | develop_oof_first_seen | 0.0013 [-0.0055, 0.0104] | -0.230 | 137,587 / 79 |
| C_walk5k_h10 | check_2023_first_seen | 0.0129 [-0.0134, 0.0385] | 2.899 | 20,285 / 12 |
| C_walk5k_h60 | develop_oof | 0.0087 [0.0046, 0.0127] | 0.540 | 560,744 / 257 |
| C_walk5k_h60 | check_2023 | 0.0131 [0.0076, 0.0185] | 2.535 | 211,310 / 112 |
| C_walk5k_h60 | develop_oof_first_seen | -0.0006 [-0.0064, 0.0066] | -0.536 | 135,324 / 79 |
| C_walk5k_h60 | check_2023_first_seen | 0.0114 [-0.0078, 0.0298] | 2.086 | 19,824 / 12 |
| C_walk20k_h10 | develop_oof | 0.0188 [0.0115, 0.0262] | 2.665 | 543,787 / 254 |
| C_walk20k_h10 | check_2023 | 0.0283 [0.0200, 0.0385] | 9.274 | 193,965 / 107 |
| C_walk20k_h10 | develop_oof_first_seen | 0.0122 [-0.0057, 0.0315] | 1.040 | 131,703 / 75 |
| C_walk20k_h10 | check_2023_first_seen | 0.0151 [-0.0063, 0.0405] | 8.931 | 20,265 / 12 |
| C_walk20k_h60 | develop_oof | 0.0152 [0.0085, 0.0220] | 1.493 | 536,872 / 254 |
| C_walk20k_h60 | check_2023 | 0.0243 [0.0168, 0.0333] | 7.435 | 190,291 / 107 |
| C_walk20k_h60 | develop_oof_first_seen | 0.0092 [-0.0077, 0.0267] | 0.322 | 129,684 / 75 |
| C_walk20k_h60 | check_2023_first_seen | 0.0151 [0.0044, 0.0374] | 7.539 | 19,805 / 12 |

Secondary b: C_half with the decision-time gate only (no fill-time gate).

| test | slice | dR2 [CI] | n / tickers |
|---|---|---|---|
| C_half_h10 | develop_oof | -0.0000 [-0.0001, 0.0001] | 577,150 / 258 |
| C_half_h10 | check_2023 | 0.0000 [-0.0000, 0.0001] | 222,928 / 112 |
| C_half_h60 | develop_oof | -0.0001 [-0.0005, 0.0003] | 577,150 / 258 |
| C_half_h60 | check_2023 | 0.0001 [-0.0004, 0.0006] | 222,928 / 112 |

### Coefficients of the full model fitted on 2020-22 (outcome bp per 1 SD of the term; ticker-cluster bootstrap, 300 resamples; descriptive, partial effects)

| test | term | coef per SD [95% CI] | n / tickers |
|---|---|---|---|
| C_half_h10 | spread | 75.25 [74.28, 75.97] | 569,915 / 258 |
| C_half_h10 | sigmin | 0.49 [0.30, 0.80] | 569,915 / 258 |
| C_half_h10 | logflow | -1.66 [-1.89, -1.41] | 569,915 / 258 |
| C_half_h10 | nas_share | -0.15 [-0.25, -0.05] | 569,915 / 258 |
| C_half_h10 | tod | -0.92 [-1.38, -0.50] | 569,915 / 258 |
| C_half_h10 | tod2 | 0.75 [0.39, 1.14] | 569,915 / 258 |
| C_half_h10 | aged_near | 0.01 [-0.07, 0.11] | 569,915 / 258 |
| C_half_h10 | young_near | 0.75 [0.56, 0.94] | 569,915 / 258 |
| C_half_h10 | n_near | 0.15 [-0.09, 0.36] | 569,915 / 258 |
| C_half_h10 | add30 | -0.31 [-0.68, 0.10] | 569,915 / 258 |
| C_half_h10 | can30 | -0.42 [-0.78, -0.13] | 569,915 / 258 |
| C_half_h60 | spread | 67.56 [65.41, 69.16] | 561,410 / 258 |
| C_half_h60 | sigmin | 0.83 [0.39, 1.46] | 561,410 / 258 |
| C_half_h60 | logflow | -4.32 [-5.02, -3.75] | 561,410 / 258 |
| C_half_h60 | nas_share | -0.41 [-0.65, -0.19] | 561,410 / 258 |
| C_half_h60 | tod | -2.08 [-3.09, -1.13] | 561,410 / 258 |
| C_half_h60 | tod2 | 1.68 [0.86, 2.50] | 561,410 / 258 |
| C_half_h60 | aged_near | 0.19 [0.03, 0.37] | 561,410 / 258 |
| C_half_h60 | young_near | 1.90 [1.49, 2.31] | 561,410 / 258 |
| C_half_h60 | n_near | 0.35 [-0.25, 0.78] | 561,410 / 258 |
| C_half_h60 | add30 | -0.34 [-1.13, 0.45] | 561,410 / 258 |
| C_half_h60 | can30 | -1.34 [-2.02, -0.66] | 561,410 / 258 |
| C_walk5k_h10 | spread | 92.32 [76.41, 112.08] | 569,167 / 257 |
| C_walk5k_h10 | sigmin | 37.31 [27.70, 49.44] | 569,167 / 257 |
| C_walk5k_h10 | logflow | -78.10 [-96.29, -62.13] | 569,167 / 257 |
| C_walk5k_h10 | nas_share | -34.90 [-46.90, -25.49] | 569,167 / 257 |
| C_walk5k_h10 | tod | -7.54 [-22.98, 9.98] | 569,167 / 257 |
| C_walk5k_h10 | tod2 | 6.06 [-8.13, 20.37] | 569,167 / 257 |
| C_walk5k_h10 | aged_near | -16.74 [-21.18, -13.06] | 569,167 / 257 |
| C_walk5k_h10 | young_near | -24.62 [-32.68, -16.59] | 569,167 / 257 |
| C_walk5k_h10 | n_near | -18.88 [-27.65, -10.87] | 569,167 / 257 |
| C_walk5k_h10 | add30 | 21.43 [6.60, 36.76] | 569,167 / 257 |
| C_walk5k_h10 | can30 | -14.41 [-33.54, -0.11] | 569,167 / 257 |
| C_walk5k_h10|positive_control_model | lndepth2 | -145.51 [-170.29, -125.34] | 569,167 / 257 |
| C_walk5k_h60 | spread | 88.14 [72.94, 107.23] | 560,744 / 257 |
| C_walk5k_h60 | sigmin | 33.65 [24.66, 44.99] | 560,744 / 257 |
| C_walk5k_h60 | logflow | -81.85 [-99.99, -66.22] | 560,744 / 257 |
| C_walk5k_h60 | nas_share | -31.71 [-43.79, -22.70] | 560,744 / 257 |
| C_walk5k_h60 | tod | -6.97 [-22.41, 8.93] | 560,744 / 257 |
| C_walk5k_h60 | tod2 | 4.83 [-8.87, 18.71] | 560,744 / 257 |
| C_walk5k_h60 | aged_near | -13.32 [-17.42, -9.77] | 560,744 / 257 |
| C_walk5k_h60 | young_near | -17.34 [-24.79, -9.69] | 560,744 / 257 |
| C_walk5k_h60 | n_near | -16.00 [-23.99, -8.65] | 560,744 / 257 |
| C_walk5k_h60 | add30 | 23.08 [9.71, 37.22] | 560,744 / 257 |
| C_walk5k_h60 | can30 | -19.77 [-38.41, -5.41] | 560,744 / 257 |
| C_walk5k_h60|positive_control_model | lndepth2 | -132.71 [-157.00, -112.55] | 560,744 / 257 |
| C_walk20k_h10 | spread | 96.13 [66.50, 137.83] | 543,787 / 254 |
| C_walk20k_h10 | sigmin | 80.71 [60.48, 103.49] | 543,787 / 254 |
| C_walk20k_h10 | logflow | -136.44 [-159.77, -106.39] | 543,787 / 254 |
| C_walk20k_h10 | nas_share | -37.87 [-52.92, -23.63] | 543,787 / 254 |
| C_walk20k_h10 | tod | -8.74 [-41.65, 28.56] | 543,787 / 254 |
| C_walk20k_h10 | tod2 | 10.68 [-19.79, 41.04] | 543,787 / 254 |
| C_walk20k_h10 | aged_near | -28.59 [-34.60, -23.08] | 543,787 / 254 |
| C_walk20k_h10 | young_near | -39.09 [-52.87, -26.18] | 543,787 / 254 |
| C_walk20k_h10 | n_near | -31.99 [-46.67, -20.11] | 543,787 / 254 |
| C_walk20k_h10 | add30 | 49.00 [20.33, 78.58] | 543,787 / 254 |
| C_walk20k_h10 | can30 | -48.31 [-77.44, -21.00] | 543,787 / 254 |
| C_walk20k_h10|positive_control_model | lndepth2 | -218.33 [-246.74, -189.87] | 543,787 / 254 |
| C_walk20k_h60 | spread | 93.61 [65.05, 132.72] | 536,872 / 254 |
| C_walk20k_h60 | sigmin | 76.01 [56.71, 98.12] | 536,872 / 254 |
| C_walk20k_h60 | logflow | -138.95 [-161.96, -109.29] | 536,872 / 254 |
| C_walk20k_h60 | nas_share | -35.22 [-49.74, -21.34] | 536,872 / 254 |
| C_walk20k_h60 | tod | -8.28 [-40.81, 27.83] | 536,872 / 254 |
| C_walk20k_h60 | tod2 | 9.37 [-20.79, 38.36] | 536,872 / 254 |
| C_walk20k_h60 | aged_near | -23.61 [-29.26, -18.09] | 536,872 / 254 |
| C_walk20k_h60 | young_near | -31.72 [-45.01, -19.24] | 536,872 / 254 |
| C_walk20k_h60 | n_near | -29.93 [-44.62, -17.45] | 536,872 / 254 |
| C_walk20k_h60 | add30 | 48.95 [20.52, 79.78] | 536,872 / 254 |
| C_walk20k_h60 | can30 | -51.34 [-80.03, -24.39] | 536,872 / 254 |
| C_walk20k_h60|positive_control_model | lndepth2 | -203.78 [-231.89, -175.65] | 536,872 / 254 |

### 2023 splits (same predictions as the main table; descriptive; spread terciles from the 2020-22 gated spread distribution)

| test | subset | n / tickers | dR2 [CI] |
|---|---|---|---|
| C_half_h10 | phase=open | 16,295 / 111 | 0.0001 [0.0001, 0.0002] |
| C_half_h10 | phase=mid | 168,425 / 112 | 0.0001 [0.0001, 0.0001] |
| C_half_h10 | phase=late | 34,164 / 112 | 0.0001 [0.0000, 0.0002] |
| C_half_h10 | spread<=T1 | 38,219 / 94 | 0.0004 [-0.0011, 0.0018] |
| C_half_h10 | T1<spread<=T2 | 65,516 / 111 | 0.0001 [-0.0007, 0.0010] |
| C_half_h10 | spread>T2 | 115,149 / 110 | 0.0001 [0.0001, 0.0002] |
| C_half_h60 | phase=open | 15,792 / 111 | 0.0006 [0.0003, 0.0009] |
| C_half_h60 | phase=mid | 165,052 / 112 | 0.0007 [0.0004, 0.0010] |
| C_half_h60 | phase=late | 33,440 / 112 | 0.0006 [0.0003, 0.0011] |
| C_half_h60 | spread<=T1 | 37,658 / 91 | 0.0008 [-0.0029, 0.0042] |
| C_half_h60 | T1<spread<=T2 | 63,341 / 110 | 0.0004 [-0.0019, 0.0025] |
| C_half_h60 | spread>T2 | 113,285 / 110 | 0.0009 [0.0006, 0.0013] |
| C_walk5k_h10 | phase=open | 15,754 / 109 | 0.0180 [0.0088, 0.0284] |
| C_walk5k_h10 | phase=mid | 166,037 / 112 | 0.0172 [0.0084, 0.0266] |
| C_walk5k_h10 | phase=late | 33,941 / 112 | 0.0136 [0.0055, 0.0240] |
| C_walk5k_h10 | spread<=T1 | 37,731 / 94 | 0.0400 [0.0273, 0.0679] |
| C_walk5k_h10 | T1<spread<=T2 | 65,372 / 111 | 0.0379 [0.0282, 0.0516] |
| C_walk5k_h10 | spread>T2 | 112,629 / 110 | 0.0133 [0.0032, 0.0245] |
| C_walk5k_h60 | phase=open | 15,269 / 109 | 0.0123 [0.0045, 0.0202] |
| C_walk5k_h60 | phase=mid | 162,815 / 112 | 0.0120 [0.0050, 0.0192] |
| C_walk5k_h60 | phase=late | 33,226 / 112 | 0.0097 [0.0028, 0.0177] |
| C_walk5k_h60 | spread<=T1 | 37,261 / 91 | 0.0277 [0.0187, 0.0455] |
| C_walk5k_h60 | T1<spread<=T2 | 63,150 / 110 | 0.0280 [0.0207, 0.0374] |
| C_walk5k_h60 | spread>T2 | 110,899 / 110 | 0.0088 [0.0009, 0.0176] |
| C_walk20k_h10 | phase=open | 13,830 / 95 | 0.0267 [0.0112, 0.0460] |
| C_walk20k_h10 | phase=mid | 149,739 / 104 | 0.0222 [0.0134, 0.0348] |
| C_walk20k_h10 | phase=late | 30,396 / 105 | 0.0237 [0.0100, 0.0403] |
| C_walk20k_h10 | spread<=T1 | 34,590 / 88 | 0.0524 [0.0327, 0.0845] |
| C_walk20k_h10 | T1<spread<=T2 | 57,345 / 106 | 0.0381 [0.0278, 0.0506] |
| C_walk20k_h10 | spread>T2 | 102,030 / 105 | 0.0221 [0.0111, 0.0396] |
| C_walk20k_h60 | phase=open | 13,407 / 95 | 0.0203 [0.0068, 0.0371] |
| C_walk20k_h60 | phase=mid | 147,019 / 104 | 0.0183 [0.0103, 0.0295] |
| C_walk20k_h60 | phase=late | 29,865 / 105 | 0.0195 [0.0074, 0.0343] |
| C_walk20k_h60 | spread<=T1 | 33,893 / 85 | 0.0420 [0.0254, 0.0684] |
| C_walk20k_h60 | T1<spread<=T2 | 56,497 / 105 | 0.0325 [0.0231, 0.0425] |
| C_walk20k_h60 | spread>T2 | 99,901 / 105 | 0.0179 [0.0078, 0.0336] |