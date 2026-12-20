# Regime swarm, stage 2, agent A (resting orders: S1, S2, S3): analysis plan

Written 2026-12-17 **before any regime-split outcome was read or computed**. What had been read at writing: `config/regimes.json`, `STAGE2_BRIEF.md`, `LABELS.md`, `labels_meta.json`, `decisions_2026-12-16.md`, D43, and the committed resting-orders report / code (pooled numbers only). No per-level hazard, contrast or coefficient exists yet. Code: `research/databento_mbo/regimes/a_*.py`. Nothing in the studies, the Terminal, `_mbo.py` or `config/regimes.json` is modified. 2024 is not read (only `stage2` and `stage3` of the resting-orders event list are ever opened), 2025 is sealed.

## 1. The 36 tests

3 statistics x 12 axes. Axis labels as built in stage 1 (`labels_resting_orders_snapshot.parquet`), with the coordinator's rulings.

| id | axis | kind | levels (ordered as pre-registered) |
|---|---|---|---|
| R1 | `r1_phase` | ordinal | pre, open, mid, late |
| R2 | `r2_since_tau` | ordinal | <5m, 5-30m, 30-120m, >=120m |
| R3 | `r3_price` | ordinal | <2, 2-5, 5-10, 10-20, >=20 |
| R4 | `r4_momentum` | ordinal | 30-50, 50-100, 100+ |
| R5 | `r5_year` | nominal | 2020, 2021, 2022 (develop) ; 2023 (check-only level) |
| R6 | `r6_attention` | ordinal | low, mid, high |
| R7 | `r7_venue` | nominal | XNAS primary, other primary |
| R8a | `r8a_spread` | ordinal | low, mid, high |
| R8b | `r8b_vol` | ordinal | low, mid, high |
| R9 | `r9_halt` (causal; "inside a halt" folded into "earlier halt, not within 5 min of a reopen") | nominal | no halt known today, halt known today (incl. inside), within 5 min after a reopen |
| R10a | `r10a_first_seen` | nominal | first-seen ticker, repeat ticker |
| R10b | `r10b_eth_dominant` | nominal | not ETH-dominant, ETH-dominant t0 |

`r9_halt_dayflag` (literal wording) is run as a **sensitivity only** (3 more rows in `tests_A_sensitivity.csv`, not counted among the 72).

Statistics (all weighted / clustered exactly as the committed study):

* **S1** = pull hazard per 10 s of **young** orders (age < 10 s) minus **aged** orders (age >= 3600 s), both at vol-normalised distance in [0, 0.5) sigma-minutes (the report's "within 0.5 sigma-minutes" bin; orders priced through the mid, dist_vol < 0, are not in it), in percentage points. Weighted by the study's inverse-sampling weights `w` after its seeded 25,000-rows-per-event-day thinning (identical thinning rule: CRC32 of the event key). Per level: `100 * (rate_young - rate_aged)`.
* **S2** = LARGE orders (remaining USD >= 5,000 and remaining USD / traded USD over 60 s >= 0.25) at dist_vol in [0, 0.5): pull hazard "approaching" minus "flat" (approach state as in the study, +-0.5), standardised over phase with the study's `stratified_diff` weighting (weights = the approaching group's weight share across phase strata, fixed across resamples), in percentage points. Report section 5.2's headline (+0.95) standardises over phase x distance bin across ALL distances >= 0; the pre-registration restricts to within 0.5 sigma-minutes, so S2 as tested is the within-0.5 version. The all-distance version is used for **reconciliation only** (and is shown as an extra descriptive column; it is not a test).
* **S3** = coefficient of `bid_b0_aged` (share of bid-side USD within 0.5 sigma-minutes that is older than 60 s) on the 60 s forward return, bp of outcome per 1 SD of the feature, with the study's baselines (`ret60, imb1, imbq, logsig, logspr, logflow, tod, tod2`) and event-day fixed effects (everything demeaned within event-day inside the cell), valid-snapshot gate as `q3.frame` (`valid`), **outcome winsorized at the 1st / 99th percentile (primary)**; raw outcome reported beside. Winsorization cut points = the slice's pooled valid RTH snapshots (the committed robustness definition), fixed for every level and axis of that slice (including premarket snapshots of R1). Feature SD is the within-event-day SD inside the cell, as in the study.

Population: for every axis except R1, the study's headline **regular-session** (open, mid, late) rows / snapshots; for **R1** all phases (premarket rows and snapshots, 04:05-16:00) because the "pre" level only exists there. Premarket pooled values are shown beside the R1 levels. (A premarket-inclusive population for the other axes is not run; offered as an option.)

## 2. Join and eligibility

* Labels join to per-order rows R and to the snapshot table S on `(ticker, date, snap)`; every label is looked up from a block array `[event-day, snap]`. Check `src_sha1` against the sha1 of each `<T>_<D>.v2.npz` (first 12 hex) and stop on any mismatch. Unlabelled snapshots (None) are excluded from the level's test and counted per axis in the coverage table. SNDL 2021-11-12 has no tape (not in the 418 event-days).
* Slices: **develop** = 2020-22 (stage2 list, 298 event-days), **check** = 2023 (stage3, 120 event-days). First-seen = the study's event flag `first_seen`.
* **Eligibility (develop).** A level is eligible for the heterogeneity test of a statistic only if (i) it is not on the `labels_meta.json` thin list (fewer than 20 develop tickers in the level) AND (ii) the statistic's own cell has at least 20 develop tickers in each arm it needs (S1: young and aged; S2: approaching and flat; S3: tickers with usable snapshots). Condition (ii) is this agent's operationalisation of the brief's "fewer than 20 develop tickers" at the cell the statistic is computed on (a level can have 150 tickers and 8 with large approaching orders); it is stated here before any outcome. Ineligible levels are still estimated and reported with n ("sign-check only"), never in a trend or as an extreme. First-seen reads with fewer than 20 tickers are sign-check only; all 2023 first-seen reads are sign-check only.
* An ordinal axis needs >= 2 eligible levels (exactly 2 gives a +-1 rank trend, flagged `degenerate_2_levels`; its bootstrap p is then a sign-flip test of the difference); fewer than 2 -> `not testable`, recorded with empty estimate and p = NaN (the coordinator must treat as p = 1). A nominal axis needs >= 2 eligible levels.

## 3. The test and its p-value

* **Ordinal**: Spearman rank correlation between the level order and the level estimates over the eligible levels (develop estimate = rho, in [-1, 1]); CI and p from the ticker-cluster bootstrap (tickers resampled with replacement, whole tickers, B = 2000, seed 20261217, the same resample used for every level of the axis so cross-level dependence is kept; resamples in which any eligible level is inestimable are dropped and counted). 2023 value = the same trend computed on 2023 estimates of the same ordered levels (levels estimable on at least 5 tickers per arm), CI by its own ticker bootstrap.
* **Nominal**: extremes CHOSEN on develop (the eligible levels with the highest and lowest develop estimate); develop difference (high minus low) with bootstrap CI / p for that fixed pair (this is optimistic by construction, the choice used the same data; it is what the blindness control calibrates); **tested on 2023**: the same pair's difference in 2023 with its own ticker-cluster CI. R5 (year): the levels 2020-22 do not exist in the check slice, so the 2023 check of the extremes is `n/a` (the 2023 level itself is reported descriptively); by the letter R5 cannot meet rule (b).
* **p-value**: two-sided bootstrap p = min(1, (2c + 1) / (B + 1)) with c = min(#{boot <= 0}, #{boot >= 0}); **B = 2000, floor = 1 / 2001 = 0.0005** (at c = 0). It is the p on the develop trend / difference and is the p that the coordinator pools. Also written: `p_perm_dev`, the share of the K = 100 ticker-block label permutations whose |statistic| >= |observed| (floor 1/101), for calibration; the bootstrap p is NOT replaced by it.
* **Replication rule by the letter** (the BH step is the coordinator's): flag (b) = the 2023 trend / contrast has the same sign as develop and its 95% CI excludes zero; flag (c) = the sign holds on first-seen develop tickers (first-seen develop trend / difference computed on the same ordered levels or pair). A test is reported "replicated by the letter, pending BH" only if (b) and (c) hold; it also needs BH q < 0.10 at the coordinator's pooling.

## 4. Per-level descriptive tables

Every (axis, level, slice in {develop, check}, all / first-seen, statistic): estimate, ticker-cluster 95% interval (B = 2000), n rows, n event-days, n tickers (and per-arm tickers), eligibility flag and reason. For S3 the raw-outcome coefficient is shown beside the winsorized one. Pooled values (no regime) on the same population are the first row of each table.

## 5. Reconciliation to the committed report (before any split; stop if not met)

Same event lists, same thinning, same gates; sources are the on-disk per-event npz caches (`Terminal/replay_terminal/cache/mbo_orders/<T>_<D>.v2.npz`, VERSION 2).

| statistic | committed target | my recomputation | tolerance |
|---|---|---|---|
| S1 pooled (2020-22 RTH) | age [0,10) and age [3600,inf) hazard at dist_vol [0,0.5), table `q1_stage2/RTH_2way_age_x_dist_vol.csv` (and 2023: `q1_stage3`) | weighted rate per cell from my row extraction | each rate within 0.005 pp, n rows equal |
| S1 one-way | report 5.1: 34.18 / 0.24 (age bins), 25.62 (dist [0,0.5)); n 494,864 / 670,987 / 317,936 | same bins | 0.005 pp, n equal |
| S2 pooled, all distances (report 5.2 headline) | +0.95 [0.64, 1.28], n 291,654, 254 t (2020-22); +0.62 [0.16, 1.20], n 70,701, 103 t (2023) | `stratified_diff` on my rows | point within 0.01 pp, n equal, CI within 0.05 (same seed and code path) |
| S2 pooled, within 0.5 | cells of report 5.2 table: approaching 5.5 (648 rows, 170 t) and flat 4.3 (4,875 rows, 212 t), receding 18.7 | weighted cell rates | 0.05 pp (1 decimal), n equal |
| S3 pooled (2020-22) | bid <0.5 aged, 60 s: raw -7.31 [-10.44, -4.52], winsorized -4.29 [-5.10, -3.39], n 282,253, 254 t; 2023: raw -4.61 [-6.25, -2.80], winsorized -4.13 [-5.58, -2.54], n 76,733, 110 t | my sufficient-statistics solver AND `q3._fit` called on my frame (same bootstrap seed, 300 reps) | point within 0.02 bp, n and tickers equal; `_fit` CI within 0.05 bp; my B = 2000 CI within 0.3 bp (Monte Carlo) |

If any row fails, work stops and the failure is reported without proceeding to any split.

## 6. Controls (pre-registered; all four run through the same 36-test pipeline)

1. **Negative: cross-day derangement.** Each event-day's labels (every axis, every snapshot) replaced by the labels of a different event-day of the SAME ticker at the same snapshot index (a seeded cyclic derangement of that ticker's event-days; tickers with a single event-day in the slice keep no placebo rows and are dropped from the placebo run, counted). The placebo keeps the outcomes and rows, breaks the contemporaneous state. 5 independent derangements (seeds 1-5); reported: placebo trend / difference and p per test for seed 1 beside the real, and over the 5 seeds the share of tests with bootstrap p < 0.10.
2. **Positive:** (a) aged-order pull hazard falls with age in every R1 phase (age-bin hazards per phase, [0,10), [10,30), [30,120), [120,600), [600,3600), [3600,inf), monotone non-increasing check, n per cell); (b) first fill at the order's own touch (pooled, from the order table).
3. **Null-parameter sweep on "large"** (no range is declared in `config/resting_orders.json`; declared here): remaining-USD threshold in {1,000, 2,500, 5,000, 10,000, 25,000} at relative flow 0.25, and relative-flow threshold in {0.10, 0.25, 0.50, 1.00} at 5,000 USD. For each axis, the S2 level estimates and the rank trend at each threshold; "moves monotonically" = the trend's sign stays and the level estimates change monotonically with the threshold (Spearman across the 5 / 4 thresholds, per level). Descriptive; no test added.
4. **Blindness: ticker-block permutation of labels.** K = 100 permutations: whole tickers' label arrays are reassigned to other tickers (blocks of a ticker's event-days; a ticker with n event-days receives the label arrays of the permuted ticker's event-days, cycling), per axis; the whole pipeline (eligibility, estimates, bootstrap with B = 500 for the calibration run) is rerun. Reported: the null distribution of the develop statistic per test, `p_perm_dev`, and the **calibration share: the proportion of the 36 tests with bootstrap p < 0.10 under shuffled labels** (expected 0.10; its distribution over the K permutations), split by ordinal and nominal tests.

## 7. Outputs

`results/databento_mbo/regimes/artifacts/tests_A.csv` (columns as the brief, plus `p_perm_dev, p_check_boot, flag_b_check, flag_c_firstseen, kind_note, sensitivity` at the end), `levels_A.csv`, `tests_A_sensitivity.csv`, control tables and `a_cache_v1/`; charts `results/databento_mbo/regimes/charts_A/` (Plotly, one per file: forest plots per statistic, controls); `results/databento_mbo/regimes/REPORT_A.md` and its copy `results/reports/databento_mbo_regimes_A_report.md`. At most 2 worker processes.

## 8. Known conventions inherited, stated now

Nasdaq book only; the event-level axes R4, R5, R7, R10a, R10b are hindsight strata (R4 and R10b encode the day's own outcome) and are described so; R6 is conditional on the archive's selection (A13); R8a / R8b levels are unequal (expanding-history terciles); the study's own caveats (replaces appear as cancel + add; young orders partly measure re-quoting; thinning to 25,000 rows per event-day) apply to every level. Nothing here is a strategy, fit, scorer or verdict.
