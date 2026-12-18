# Level crossings across regimes: stall (S4), reach (S5), retest (S6) in 12 regime axes (stage 2, agent B)

*Written 2026-12-17 by agent B. Pre-registration `config/regimes.json`; common brief `results/databento_mbo/regimes/STAGE2_BRIEF.md`; plan written before any regime outcome was read `results/databento_mbo/regimes/b_PLAN.md`. Measurement only: no fitting, no scorer, no strategy, no Terminal change. Long-only context (D5). 2024 not read, 2025 sealed. Nothing here reopens D5, D24, D25, D26 or D40. No git command that writes was run; files are uncommitted.*

**Nasdaq's book only** (7-44% of SIP prints, about 26% on the level-crossings sample): every statement about what rests at a level is about Nasdaq's resting orders, and an 'empty' level is empty on Nasdaq. Price, spread and outcomes are the consolidated tape. Regime labels R4, R5, R7, R10a, R10b describe the event or the day (hindsight): they are strata for a descriptive question and are never information available at decision time.

## 0. What the measurements show (description; options for Cooper in section 11)

1. **Reconciliation passed for all three pooled statistics before any split** (section 3): S4 stall difference +0.1527 [+0.0742, +0.2303] (n heavy 913, empty 18715, develop) and +0.1276 [+0.0485, +0.2511] (2023) are bit-identical to the study's `matched_diff` with the same seed; the B-path reach table reproduces cell by cell (n exact, values and intervals identical); the post-break retest group means reproduce to the printed decimal (heavy 13.3% / empty 33.3% develop, 21.5% / 32.5% in 2023). One committed number could not be found in the printed report: its 2023 B-path table is in `tables_s2.md`, not in `REPORT.md` (the report prints 2020-22 and 2024); I reconciled to `tables_s2.md` and say so.

2. **The 36 heterogeneity tests.** 33 are estimable; 3 (R10b ETH-dominant, one eligible level for every statistic) are not. By the pre-registered bootstrap p (B = 1000, floor 1/1001), 13 of 33 have p_boot_dev < 0.10; by the ticker-block permutation null of the same statistic 3 of 33 have p < 0.10, and by its magnitude companion 8. These two p-values disagree for the 3-level axes because a 3-level Spearman statistic only takes five values (section 5.3, chart `07_p_boot_vs_p_perm.html`). BH is not applied here (the coordinator pools 72).

3. **By the letter of the replication rule, clauses (b) and (c) are met (and raw p_boot_dev < 0.10, so clause (a) is the coordinator's BH call) by 3 tests:** S4 x R7_venue (develop +0.227, p_boot 0.019, p_perm 0.020; 2023 +0.112 [+0.034, +0.253]); S5 x R3_price_bucket (develop +0.900, p_boot 0.005, p_perm 0.106; 2023 +0.700 [+0.400, +1.000]); S5 x R8b_volatility_regime (develop +1.000, p_boot 0.003, p_perm 0.439; 2023 +1.000 [+0.500, +1.000]). Clause (b) cannot be met for R5 (the check slice has only the 2023 level) and for tests whose 2023 first-seen read is not estimable it is checked against the develop first-seen sign only (the 2023 first-seen cells are sign-check only everywhere). 3 tests meet (b) and (c) irrespective of p.

4. **The S5 gradient and the two controls the panel asked for.** Pooled, develop (ask size in the way, high minus low tercile, P(reach within 600 s), 1-2 u): (i) as in the report -0.203 [-0.235, -0.170] (n high 36008, low 36009); (ii) matched within deciles of last-minute traded dollars -0.170 [-0.203, -0.136]; (iii) in absolute dollars -0.027 [-0.071, +0.015]. In 2023: -0.202, -0.173, -0.010 (intervals in section 7). So the gradient **survives matching on traded dollars (about 84% of its size) and does not survive when the ask size is taken in absolute dollars with no denominator** (interval includes zero pooled; per regime see section 7). Chart `06_s5_three_versions.html`.

5. **Controls.** Negative (cross-day derangement placebo, pooled develop statistic against the real +0.153 / -0.203 / -0.200 for S4 / S5(i) / S6): the cross-ticker version gives S4 +0.001, S5 +0.001, S5_matched +0.006, S5_abs +0.001, S6 -0.023 (mean of 10 draws); the pre-registered same-ticker version gives S4 -0.017, S5 +0.023, S6 +0.030 but has a donor for only a small share of rows (most tickers have a single event-day in the frozen lists; 8.1). Blindness: under 40 ticker-block label permutations 0.137 of 1320 estimable tests have p_boot < 0.10 (nominal 0.10; per-world range 0.03 to 0.33; ordinal axes 0.101, nominal axes 0.200, i.e. the bootstrap p of the nominal-axis contrast is anti-conservative); permutation p < 0.10 in 0.079 of shuffled-world tests (rho statistic) and 0.127 (magnitude companion). Null-parameter sweep and positive controls in 8.2-8.3.

## 1. Questions and pre-specified outcomes

Pre-registered in `config/regimes.json`: does each of S4 (stall share, heavy minus empty), S5 (reach probability, high minus low tercile of ask size in the way) and S6 (retest rate after a held break, heavy minus empty) vary across the levels of each of the 12 regime axes? 3 statistics x 12 axes = 36 of the family's 72 tests. The test is rank-trend (ordinal) or extreme-level contrast (nominal, extremes chosen on 2020-22, tested on 2023). Replication rule: (a) BH q < 0.10 on 2020-22 (the coordinator pools it), (b) same direction in 2023 with a ticker-clustered 95% CI excluding zero, (c) same sign on first-seen tickers. Per-level estimates are descriptive and are not tested.

## 2. Data, event lists and gates

Frozen event lists of the committed study, unchanged: S1 (2020-22, 175 listed, 172 built; AMC 2020-11-09, RWT 2020-04-07, SNDL 2021-11-12 have no tape and no rows) and S2 (2023, 112). Study gates unchanged: primary ask sample for S4 and S6 (spread <= 1 u, Nasdaq mid within 1% of the consolidated mid, Nasdaq touch not beyond the level, contact resolved); all ask-side designations at 1-2 u with finite path size for S5. Labels: stage-1 `labels_level_crossings_row.parquet` joined 1:1 on (ticker, date, g, side, P); asserted: no unlabelled row after the join, row position, contact flag, first-seen flag and `src_sha1` all agree with the event files on disk. Time-varying axes use the `_c` labels (state at contact - 0.5 s) for S4 and S6 and the `_g` labels (state at designation - 0.5 s) for S5; static axes have no suffix.

| statistic sample | slice | rows | event-days | tickers | first-seen event-days | first-seen tickers | arm 1 rows (heavy / high) | arm 2 rows (empty / low) |
|---|---|---|---|---|---|---|---|---|
| S4 | 2020-22 develop | 50461 | 161 | 152 | 51 | 51 | 913 | 18715 |
| S4 | 2023 check | 29033 | 104 | 102 | 16 | 16 | 914 | 10016 |
| S5 | 2020-22 develop | 108027 | 172 | 163 | 55 | 55 | 36008 | 36009 |
| S5 | 2023 check | 64204 | 112 | 109 | 18 | 18 | 21100 | 23340 |
| S5_matched | 2020-22 develop | 108027 | 172 | 163 | 55 | 55 | 36008 | 36009 |
| S5_matched | 2023 check | 64204 | 112 | 109 | 18 | 18 | 21100 | 23340 |
| S5_abs | 2020-22 develop | 108027 | 172 | 163 | 55 | 55 | 36009 | 36009 |
| S5_abs | 2023 check | 64204 | 112 | 109 | 18 | 18 | 13028 | 27947 |
| S6 | 2020-22 develop | 25101 | 156 | 148 | 48 | 48 | 480 | 8890 |
| S6 | 2023 check | 13731 | 97 | 95 | 15 | 15 | 349 | 4460 |


Rows without a label for an axis (not applicable, before tau, no tau, short history, no mid) are excluded from that axis's levels and counted (unlabelled rows / sample rows, develop and 2023):

| statistic | axis | develop unlabelled / rows | 2023 unlabelled / rows |
|---|---|---|---|
| S4 | R1_session_phase | 0 / 50461 | 0 / 29033 |
| S4 | R2_time_since_tau | 13946 / 50461 | 5748 / 29033 |
| S4 | R3_price_bucket | 0 / 50461 | 0 / 29033 |
| S4 | R4_momentum_bucket | 0 / 50461 | 0 / 29033 |
| S4 | R5_year | 0 / 50461 | 0 / 29033 |
| S4 | R6_market_attention | 0 / 50461 | 0 / 29033 |
| S4 | R7_venue | 0 / 50461 | 0 / 29033 |
| S4 | R8a_spread_regime | 0 / 50461 | 0 / 29033 |
| S4 | R8b_volatility_regime | 0 / 50461 | 0 / 29033 |
| S4 | R9_halt_context | 0 / 50461 | 0 / 29033 |
| S4 | R10a_first_seen | 0 / 50461 | 0 / 29033 |
| S4 | R10b_eth_dominant | 0 / 50461 | 0 / 29033 |
| S5 | R1_session_phase | 0 / 108027 | 0 / 64204 |
| S5 | R2_time_since_tau | 32793 / 108027 | 12732 / 64204 |
| S5 | R3_price_bucket | 0 / 108027 | 0 / 64204 |
| S5 | R4_momentum_bucket | 0 / 108027 | 0 / 64204 |
| S5 | R5_year | 0 / 108027 | 0 / 64204 |
| S5 | R6_market_attention | 0 / 108027 | 0 / 64204 |
| S5 | R7_venue | 0 / 108027 | 0 / 64204 |
| S5 | R8a_spread_regime | 90 / 108027 | 2 / 64204 |
| S5 | R8b_volatility_regime | 106 / 108027 | 2 / 64204 |
| S5 | R9_halt_context | 0 / 108027 | 0 / 64204 |
| S5 | R10a_first_seen | 0 / 108027 | 0 / 64204 |
| S5 | R10b_eth_dominant | 0 / 108027 | 0 / 64204 |
| S6 | R1_session_phase | 0 / 25101 | 0 / 13731 |
| S6 | R2_time_since_tau | 8157 / 25101 | 3068 / 13731 |
| S6 | R3_price_bucket | 0 / 25101 | 0 / 13731 |
| S6 | R4_momentum_bucket | 0 / 25101 | 0 / 13731 |
| S6 | R5_year | 0 / 25101 | 0 / 13731 |
| S6 | R6_market_attention | 0 / 25101 | 0 / 13731 |
| S6 | R7_venue | 0 / 25101 | 0 / 13731 |
| S6 | R8a_spread_regime | 0 / 25101 | 0 / 13731 |
| S6 | R8b_volatility_regime | 0 / 25101 | 0 / 13731 |
| S6 | R9_halt_context | 0 / 25101 | 0 / 13731 |
| S6 | R10a_first_seen | 0 / 25101 | 0 / 13731 |
| S6 | R10b_eth_dominant | 0 / 25101 | 0 / 13731 |


## 3. Reconciliation of the pooled statistics (before any split)

Two paths: the study's own functions (`lc_analysis.matched_diff`, `cl_means`) on the joined frame, and my vectorised engine at a single 'all' level; same seed (20261215) and reps (1000), so the intervals are identical when the engine is right. Result: `ALL OK` (`b_reconcile.py`, `artifacts/b_reconciliation.json`).

| statistic | slice | recomputed | engine path | committed | n | tolerance and verdict |
|---|---|---|---|---|---|---|
| S4 stall, heavy minus empty (matched) | 2020-22 | +0.1527 [+0.0742, +0.2303] | +0.1527 [+0.0742, +0.2303] | +0.1527 [+0.074, +0.2319] (D2 table, 400 reps; section 0: +0.153 [+0.074, +0.230] / +0.128 [+0.049, +0.251]) | n heavy 913, empty 18715, tickers 152 | point +-0.0006, CI +-0.002, n exact: pass; engine = study to 1e-9 |
| S5 B-path 1-2 u P(reach), bins none/(0,.1]/(.1,.5]/(.5,2]/>2 | 2020-22 | 62.9% / 60.5% / 52.3% / 42.9% / 32.8% | identical to study (point and both CI ends, 1e-9) | 62.9 / 60.5 / 52.3 / 42.9 / 32.8% (REPORT.md) | n 10703 / 45592 / 28665 / 12676 / 10391 | pass (n exact, value +-0.06 pp) |
| S6 retest after held break: empty / light / heavy; heavy minus empty | 2020-22 | 33.3% / 29.9% / 13.3%; diff -0.1996 [-0.2694, -0.1169] | engine diff = difference of group means (1e-9) | 33.3% / 29.9% / 13.3% (B-post) | n held breaks 8890 / 15731 / 480 | pass |
| S4 stall, heavy minus empty (matched) | 2023 | +0.1276 [+0.0485, +0.2511] | +0.1276 [+0.0485, +0.2511] | +0.1276 [+0.0497, +0.2507] (D2 table, 400 reps; section 0: +0.153 [+0.074, +0.230] / +0.128 [+0.049, +0.251]) | n heavy 914, empty 10016, tickers 102 | point +-0.0006, CI +-0.002, n exact: pass; engine = study to 1e-9 |
| S5 B-path 1-2 u P(reach), bins none/(0,.1]/(.1,.5]/(.5,2]/>2 | 2023 | 60.1% / 58.2% / 49.8% / 40.9% / 29.5% | identical to study (point and both CI ends, 1e-9) | 60.1 / 58.2 / 49.8 / 40.9 / 29.5% (tables_s2.md; not printed in REPORT.md) | n 6193 / 28316 / 16135 / 7268 / 6292 | pass (n exact, value +-0.06 pp) |
| S6 retest after held break: empty / light / heavy; heavy minus empty | 2023 | 32.5% / 29.5% / 21.5%; diff -0.1102 [-0.2278, -0.0266] | engine diff = difference of group means (1e-9) | 32.5% / 29.5% / 21.5% (B-post) | n held breaks 4460 / 8922 / 349 | pass |


Positive control (a) pooled develop: rho 0.433 (occupied, n 31,746) and 0.640 (all levels, n 50,461) against the committed 0.433 / 0.640: pass.


New pooled quantities with no committed counterpart (not reconciliation targets): S5 terciles (i) / (ii) / (iii) and the S4-strata-matched version of S6 (sensitivity):

| quantity | develop 2020-22 | n | 2023 | n |
|---|---|---|---|---|
| S5 (i) as in the report | -0.2028 [-0.2347, -0.1700] | n high 36008, low 36009, tickers 163 | -0.2021 [-0.2450, -0.1579] | n high 21100, low 23340, tickers 109 |
| S5 (ii) matched on last-minute traded $ | -0.1701 [-0.2033, -0.1364] | n high 36008, low 36009 | -0.1731 [-0.2182, -0.1285] | n high 21100, low 23340 |
| S5 (iii) absolute dollars | -0.0270 [-0.0711, +0.0151] | n high 36009, low 36009 | -0.0097 [-0.0738, +0.0499] | n high 13028, low 27947 |
| S6 matched in S4 strata (sensitivity) | -0.1644 [-0.2381, -0.0956] |  | -0.1053 [-0.2265, -0.0366] |  |


S5 cut points (fixed, pooled develop 1-2 u sample n = 108027, written to `artifacts/b_cuts.json` and applied unchanged to every level and to 2023): path_x_g terciles 0.0394 / 0.2152; path_g (USD) terciles 2578 / 17342; flow_g (USD) deciles 1230, 5554, 14494, 31308, 63276, 121185, 223640, 422560, 913515.

## 4. Definitions used

- **S4:** primary ask sample; heavy = `S_c_05 > 0 and H1 >= 1`, empty = `S_c_05 <= 0`; stall = class 3; difference matched within strata phase_c x price bucket x design-distance bin (the study's columns), weights = heavy counts, cells with >= 5 of each arm; ticker-cluster bootstrap.
- **S5:** all ask-side designations with design distance 1-2 u and finite `path_x_g` (resting ask USD between the touch and the level over last-minute traded USD at g - 0.5 s); outcome = contact within 600 s; high / low = top / bottom tercile by the fixed pooled-develop cut points. Versions (i) as in the report (unmatched), (ii) matched within `flow_g` deciles (weights = high counts, cells >= 5 per arm), (iii) terciles of `path_g` (USD, no denominator), unmatched.
- **S6:** primary ask sample, held breaks (class 0); outcome = retest within 70 s after the hold window; unmatched difference of group means heavy minus empty (as the committed B-post table).
- Labels as built (LABELS.md): R8a / R8b expanding-history terciles of unequal size; R8b is the study's 300 s estimator; R9 causal (`r9_halt`), with 'inside a halt' folded into 'earlier halt (incl. inside a halt)' (ruling 1; the literal day-flag version is not used); R10b read from the Terminal catalog copy; R4, R5, R7, R10a, R10b event-level hindsight labels. `halt_win` is 0 on every row and is not used.
- Thin levels (fewer than 20 develop tickers, `labels_meta.json`): R4 `100+` (6 tickers) and R10b `ETH-dominant t0` (4 tickers) are sign-check only: reported with n, excluded from every test. A level that is eligible but has no estimate (an arm below 5 rows or no cell with 5 of each arm) is dropped from the test and named in the note column.

## 5. Methods

### 5.1 Bootstrap
Ticker-cluster bootstrap, B = 1000, whole tickers resampled within a slice with common random numbers (one multinomial weight matrix per statistic universe and slice, seed 20261215, the study's recipe). Universes: S4 and S6 = tickers of the primary ask sample (152 develop, 102 check); S5 = tickers of the 1-2 u sample (163 / 109). First-seen reads use the first-seen tickers of the same sample (seed 20261216); first-seen cells with fewer than 20 tickers are sign-check only (all 2023 first-seen cells).

### 5.2 The test statistic
Ordinal axes: Spearman rho between the ordered level index and the level estimates over the eligible estimable levels (develop). Nominal axes: difference between the two extreme eligible levels, extremes chosen on develop (max minus min, so the develop value is >= 0 by construction and only its CI / p carry information), applied unchanged to 2023 as a signed difference. With exactly two eligible levels (R4, R7, R10a) the ordinal Spearman is +-1 and the level difference is given beside it (`diff_ext_*` columns). R5: the check slice holds only 2023, so the contrast between the develop extremes is not estimable there (`check_*` = NA; clause (b) cannot be met); the 2023 level estimate is in the level tables.

### 5.3 p-values
`p_boot_dev` (pre-registered) = two-sided percentile-bootstrap p of 'statistic = 0': `min(1, (2*min(k_le, k_ge) + 1)/(B + 1))`, floor 1/1001 = 0.000999 (k = replicates <= 0 and >= 0). It asks whether the ordering / contrast is reproducible under ticker resampling; for a 3-level Spearman it is not a test against a no-heterogeneity null and it ignores the choice of extremes on 3-level nominal axes. `p_perm_dev` (extra, same family, not a new test) = share of 500 ticker-block label permutations (section 8.4) whose |rho| (>= 3 ordinal levels), |difference| (2 levels) or range (3 nominal levels, selection-aware) reaches the observed value, `(1 + k)/(1 + n)`, floor 1/501 = 0.001996. `p_perm_mag_dev` uses the level difference between the end levels for ordinal axes (magnitude-aware: a 3-level rho can never be rarer than 2 in 6 orderings). The coordinator pools whichever p is chosen; all three are in `tests_B.csv`. Neither is BH-adjusted here.

## 6. The 36 tests

Statistic orientation: S4 and S6 = heavy minus empty, S5 = high minus low tercile (so a negative S5 level estimate is a lower reach probability when more ask size lies in the way). 'dev' = 2020-22, 'chk' = 2023; n = sample rows / event-days / tickers inside the eligible levels. (b) = same direction in 2023 / 2023 CI excludes zero; (c) = first-seen develop sign equals the develop sign; 'b+c' = all three. Full columns in `tests_B.csv`; chart `07_p_boot_vs_p_perm.html`.

| # | stat | axis | kind | eligible levels | dev statistic [95% CI] | p_boot (B=1000, floor 0.001) | p_perm rho / mag | dev n rows/ev/tk | 2023 statistic [CI] (n rows/ev/tk) | first-seen sign dev (n tk) / 2023 | (b) dir / CI excl 0 | (c) | b+c |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | S4 | R1_session_phase | ordinal | pre|open|mid|late | +0.20 [-0.80, +1.00] | 0.692 | 0.964 / 0.667 | 50461/161/152 | +0.80 [-0.50, +1.00] (29033/104/102) | - (n tk 51) / NA | yes / no | no | no |
| 2 | S4 | R2_time_since_tau | ordinal | <5m|5-30m|30-120m|>=120m | +0.80 [+0.32, +1.00] | 0.038 | 0.390 / 0.569 | 36515/150/141 | +1.00 [+0.50, +1.00] (23285/96/94) | - (n tk 46) / NA | yes / yes | no | no |
| 3 | S4 | R3_price_bucket | ordinal | <2|2-5|5-10|10-20|>=20 | -0.80 [-1.00, +0.10] | 0.097 | 0.154 / 0.212 | 50461/161/152 | -1.00 [-1.00, +0.20] (29033/104/102) | + (n tk 51) / NA | yes / no | no | no |
| 4 | S4 | R4_momentum_bucket | ordinal | 30-50|50-100 | +1.00 [-1.00, +1.00] | 0.786 | 0.693 / 0.693 | 45906/154/146 | +1.00 [-1.00, +1.00] (23441/89/87) | - (n tk 50) / NA | yes / no | no | no |
| 5 | S4 | R5_year | nominal | 2020|2021|2022 | +0.25 [-0.06, +0.38] | 0.131 | 0.082 / 0.082 | 50461/161/152 | NA (0/0/0) | - (n tk 51) / NA | NA / NA | no | no |
| 6 | S4 | R6_market_attention | ordinal | low|mid|high | -0.50 [-1.00, +0.50] | 0.223 | 1.000 / 0.140 | 50461/161/152 | -0.50 [-1.00, +0.50] (29033/104/102) | + (n tk 51) / NA | yes / no | no | no |
| 7 | S4 | R7_venue | nominal | XNAS primary|other primary | +0.23 [+0.05, +0.38] | 0.019 | 0.020 / 0.020 | 50461/161/152 | +0.11 [+0.03, +0.25] (29033/104/102) | + (n tk 51) / NA | yes / yes | yes | yes |
| 8 | S4 | R8a_spread_regime | ordinal | low|mid|high | -0.50 [-1.00, -0.50] | 0.002 | 1.000 / 0.525 | 50461/161/152 | -1.00 [-1.00, -0.50] (29033/104/102) | NA (n tk 51) / NA | yes / yes | NA | no |
| 9 | S4 | R8b_volatility_regime | ordinal | low|mid|high | +1.00 [-0.50, +1.00] | 0.061 | 0.375 / 0.150 | 50461/161/152 | -0.50 [-1.00, +0.50] (29033/104/102) | + (n tk 51) / NA | no / no | yes | no |
| 10 | S4 | R9_halt_context | nominal | no halt known today|earlier halt (incl. inside a halt) | +0.05 [-0.30, +0.23] | 0.495 | 0.813 / 0.813 | 50256/159/150 | -0.43 [-0.94, +0.20] (28899/104/102) | + (n tk 50) / NA | no / no | yes | no |
| 11 | S4 | R10a_first_seen | nominal | first-seen ticker|repeat ticker | +0.12 [-0.06, +0.29] | 0.155 | 0.180 / 0.180 | 50461/161/152 | +0.12 [+0.05, +0.29] (29033/104/102) | NA (n tk 51) / NA | yes / yes | NA | no |
| 12 | S4 | R10b_eth_dominant | nominal | not ETH-dominant | not estimable |  |  |  | 49647/157/148 |  |  |  |  |
| 13 | S5 | R1_session_phase | ordinal | pre|open|mid|late | -0.40 [-0.80, +0.20] | 0.273 | 0.774 / 0.301 | 108027/172/163 | +0.20 [-0.80, +0.40] (64204/112/109) | + (n tk 55) / + | no / no | no | no |
| 14 | S5 | R2_time_since_tau | ordinal | <5m|5-30m|30-120m|>=120m | -0.80 [-1.00, +0.80] | 0.770 | 0.407 / 0.663 | 75234/160/151 | +0.20 [-0.40, +0.40] (51472/103/100) | + (n tk 49) / + | no / no | no | no |
| 15 | S5 | R3_price_bucket | ordinal | <2|2-5|5-10|10-20|>=20 | +0.90 [+0.30, +1.00] | 0.005 | 0.106 / 0.002 | 108027/172/163 | +0.70 [+0.40, +1.00] (64204/112/109) | + (n tk 55) / + | yes / yes | yes | yes |
| 16 | S5 | R4_momentum_bucket | ordinal | 30-50|50-100 | -1.00 [-1.00, +1.00] | 0.067 | 0.136 / 0.136 | 102006/165/157 | +1.00 [-1.00, +1.00] (53753/97/94) | - (n tk 54) / + | no / no | yes | no |
| 17 | S5 | R5_year | nominal | 2020|2021|2022 | +0.08 [+0.00, +0.16] | 0.041 | 0.210 / 0.210 | 108027/172/163 | NA (0/0/0) | + (n tk 55) / NA | NA / NA | yes | no |
| 18 | S5 | R6_market_attention | ordinal | low|mid|high | +0.50 [+0.50, +1.00] | 0.009 | 1.000 / 0.018 | 108027/172/163 | +0.50 [-1.00, +1.00] (64204/112/109) | + (n tk 55) / + | yes / no | yes | no |
| 19 | S5 | R7_venue | nominal | XNAS primary|other primary | +0.01 [-0.08, +0.09] | 0.890 | 0.872 / 0.872 | 108027/172/163 | -0.16 [-0.30, +0.04] (64204/112/109) | + (n tk 55) / + | no / no | yes | no |
| 20 | S5 | R8a_spread_regime | ordinal | low|mid|high | -1.00 [-1.00, +0.50] | 0.297 | 0.451 / 0.379 | 107937/172/163 | -0.50 [-1.00, +1.00] (64202/112/109) | - (n tk 55) / + | yes / no | yes | no |
| 21 | S5 | R8b_volatility_regime | ordinal | low|mid|high | +1.00 [+0.50, +1.00] | 0.003 | 0.439 / 0.008 | 107921/172/163 | +1.00 [+0.50, +1.00] (64202/112/109) | + (n tk 55) / + | yes / yes | yes | yes |
| 22 | S5 | R9_halt_context | nominal | no halt known today|earlier halt (incl. inside a halt)|within 5 min after a reopen | +0.13 [-0.08, +0.30] | 0.189 | 0.305 / 0.305 | 108027/172/163 | +0.16 [-0.07, +0.42] (64204/112/109) | + (n tk 55) / - | yes / no | yes | no |
| 23 | S5 | R10a_first_seen | nominal | first-seen ticker|repeat ticker | +0.04 [-0.04, +0.11] | 0.311 | 0.226 / 0.226 | 108027/172/163 | +0.01 [-0.09, +0.11] (64204/112/109) | NA (n tk 55) / NA | yes / no | NA | no |
| 24 | S5 | R10b_eth_dominant | nominal | not ETH-dominant | not estimable |  |  |  | 105071/168/159 |  |  |  |  |
| 25 | S6 | R1_session_phase | ordinal | pre|open|mid|late | -0.20 [-0.80, -0.20] | 0.039 | 0.954 / 0.176 | 25101/156/148 | -0.80 [-1.00, +0.26] (13731/97/95) | - (n tk 48) / NA | yes / no | yes | no |
| 26 | S6 | R2_time_since_tau | ordinal | <5m|5-30m|30-120m|>=120m | +0.00 [-1.00, +1.00] | 0.965 | 1.000 / 0.800 | 16944/145/137 | NA (10663/89/87) | - (n tk 41) / NA | NA / NA | no | no |
| 27 | S6 | R3_price_bucket | ordinal | <2|2-5|5-10|10-20|>=20 | +0.30 [-0.90, +0.90] | 0.762 | 0.661 / 0.022 | 25101/156/148 | +0.30 [-1.00, +0.90] (13731/97/95) | + (n tk 48) / NA | yes / no | yes | no |
| 28 | S6 | R4_momentum_bucket | ordinal | 30-50|50-100 | -1.00 [-1.00, +1.00] | 0.055 | 0.293 / 0.293 | 23169/149/142 | +1.00 [-1.00, +1.00] (11198/83/81) | - (n tk 47) / NA | no / no | yes | no |
| 29 | S6 | R5_year | nominal | 2020|2021|2022 | +0.10 [-0.11, +0.46] | 0.457 | 0.665 / 0.665 | 25101/156/148 | NA (0/0/0) | NA (n tk 48) / NA | NA / NA | NA | no |
| 30 | S6 | R6_market_attention | ordinal | low|mid|high | -0.50 [-1.00, +1.00] | 0.225 | 1.000 / 0.082 | 25101/156/148 | -0.50 [-1.00, +1.00] (13731/97/95) | - (n tk 48) / NA | yes / no | yes | no |
| 31 | S6 | R7_venue | nominal | XNAS primary|other primary | +0.12 [-0.05, +0.26] | 0.159 | 0.188 / 0.188 | 25101/156/148 | -0.27 [-0.39, -0.14] (13731/97/95) | + (n tk 48) / NA | no / yes | yes | no |
| 32 | S6 | R8a_spread_regime | ordinal | low|mid|high | -0.50 [-1.00, +0.50] | 0.725 | 1.000 / 0.921 | 25101/156/148 | +0.50 [-1.00, +1.00] (13731/97/95) | - (n tk 48) / NA | no / no | yes | no |
| 33 | S6 | R8b_volatility_regime | ordinal | low|mid|high | +1.00 [-1.00, +1.00] | 0.788 | 0.323 / 0.820 | 25101/156/148 | +0.50 [-1.00, +1.00] (13731/97/95) | - (n tk 48) / NA | yes / no | no | no |
| 34 | S6 | R9_halt_context | nominal | no halt known today|earlier halt (incl. inside a halt) | +0.13 [-0.17, +0.55] | 0.551 | 0.343 / 0.343 | 25034/156/148 | NA (13690/97/95) | + (n tk 48) / NA | NA / NA | yes | no |
| 35 | S6 | R10a_first_seen | nominal | first-seen ticker|repeat ticker | +0.17 [-0.00, +0.38] | 0.053 | 0.034 / 0.034 | 25101/156/148 | +0.16 [-0.28, +0.41] (13731/97/95) | NA (n tk 48) / NA | yes / no | NA | no |
| 36 | S6 | R10b_eth_dominant | nominal | not ETH-dominant | not estimable |  |  |  | 24762/152/144 |  |  |  |  |


Notes per test (levels dropped, extremes chosen, degenerate cases):

- S4 x R4_momentum_bucket: sign-check only (<20 develop tickers), not in test: 100+; only 2 eligible levels: Spearman is +-1 (see diff_ext columns)
- S4 x R5_year: not estimable / absent in develop: 2023; check slice has only the 2023 level: contrast between the develop extremes not estimable in 2023 (clause b cannot be met); extremes chosen on develop: 2022 minus 2021
- S4 x R7_venue: extremes chosen on develop: XNAS primary minus other primary
- S4 x R9_halt_context: not estimable / absent in develop: within 5 min after a reopen; extremes chosen on develop: no halt known today minus earlier halt (incl. inside a halt)
- S4 x R10a_first_seen: extremes chosen on develop: repeat ticker minus first-seen ticker
- S4 x R10b_eth_dominant: sign-check only (<20 develop tickers), not in test: ETH-dominant t0; NOT ESTIMABLE: fewer than 2 eligible estimable levels
- S5 x R4_momentum_bucket: sign-check only (<20 develop tickers), not in test: 100+; only 2 eligible levels: Spearman is +-1 (see diff_ext columns)
- S5 x R5_year: not estimable / absent in develop: 2023; check slice has only the 2023 level: contrast between the develop extremes not estimable in 2023 (clause b cannot be met); extremes chosen on develop: 2021 minus 2022
- S5 x R7_venue: extremes chosen on develop: other primary minus XNAS primary
- S5 x R9_halt_context: extremes chosen on develop: earlier halt (incl. inside a halt) minus within 5 min after a reopen
- S5 x R10a_first_seen: extremes chosen on develop: first-seen ticker minus repeat ticker
- S5 x R10b_eth_dominant: sign-check only (<20 develop tickers), not in test: ETH-dominant t0; NOT ESTIMABLE: fewer than 2 eligible estimable levels
- S6 x R4_momentum_bucket: sign-check only (<20 develop tickers), not in test: 100+; only 2 eligible levels: Spearman is +-1 (see diff_ext columns)
- S6 x R5_year: not estimable / absent in develop: 2023; check slice has only the 2023 level: contrast between the develop extremes not estimable in 2023 (clause b cannot be met); extremes chosen on develop: 2021 minus 2020
- S6 x R7_venue: extremes chosen on develop: other primary minus XNAS primary
- S6 x R9_halt_context: not estimable / absent in develop: within 5 min after a reopen; extremes chosen on develop: earlier halt (incl. inside a halt) minus no halt known today
- S6 x R10a_first_seen: extremes chosen on develop: first-seen ticker minus repeat ticker
- S6 x R10b_eth_dominant: sign-check only (<20 develop tickers), not in test: ETH-dominant t0; NOT ESTIMABLE: fewer than 2 eligible estimable levels

### 6.1 Companion level-differences (develop and 2023), for magnitude

| stat | axis | develop end-level difference [CI] | 2023 [CI] | first-seen develop statistic [CI] | first-seen n |
|---|---|---|---|---|---|
| S4 | R1_session_phase | +0.100 [-0.262, +0.503] | +0.315 [-0.177, +0.663] | -0.40 [-0.50, +1.00] |  |
| S4 | R2_time_since_tau | +0.147 [+0.008, +0.296] | NA | -1.00 [-1.00, +1.00] |  |
| S4 | R3_price_bucket | -0.175 [-0.329, +0.046] | NA | +0.40 [-0.21, +1.00] |  |
| S4 | R4_momentum_bucket | +0.042 [-0.218, +0.249] | +0.033 [-0.183, +0.386] | -1.00 [-1.00, +1.00] |  |
| S4 | R5_year | +0.246 [-0.059, +0.384] | NA | -0.06 [-0.99, +0.03] |  |
| S4 | R6_market_attention | -0.147 [-0.330, +0.087] | -0.172 [-0.985, +0.304] | +0.50 [-0.50, +1.00] |  |
| S4 | R7_venue | +0.227 [+0.049, +0.384] | +0.112 [+0.034, +0.253] | +0.39 [+0.05, +1.13] |  |
| S4 | R8a_spread_regime | -0.170 [-0.264, -0.085] | -0.206 [-0.342, -0.067] | NA |  |
| S4 | R8b_volatility_regime | +0.179 [-0.013, +0.354] | -0.075 [-0.365, +0.095] | +0.50 [-1.00, +1.00] |  |
| S4 | R9_halt_context | +0.051 [-0.299, +0.233] | -0.430 [-0.936, +0.204] | +0.09 [-0.12, +0.22] |  |
| S4 | R10a_first_seen | +0.116 [-0.059, +0.286] | +0.124 [+0.046, +0.287] | NA |  |
| S5 | R1_session_phase | -0.048 [-0.128, +0.037] | +0.023 [-0.105, +0.157] | +0.20 [-1.00, +0.80] |  |
| S5 | R2_time_since_tau | -0.028 [-0.174, +0.123] | +0.117 [-0.048, +0.266] | +0.80 [-0.80, +1.00] |  |
| S5 | R3_price_bucket | +0.207 [+0.135, +0.268] | +0.136 [+0.071, +0.264] | +0.80 [+0.20, +1.00] |  |
| S5 | R4_momentum_bucket | -0.060 [-0.126, +0.004] | +0.002 [-0.091, +0.096] | -1.00 [-1.00, +1.00] |  |
| S5 | R5_year | +0.079 [+0.002, +0.156] | NA | +0.13 [-0.04, +0.27] |  |
| S5 | R6_market_attention | +0.088 [+0.015, +0.160] | +0.030 [-0.112, +0.144] | +0.50 [-0.50, +1.00] |  |
| S5 | R7_venue | +0.006 [-0.078, +0.092] | -0.158 [-0.300, +0.043] | +0.03 [-0.13, +0.19] |  |
| S5 | R8a_spread_regime | -0.047 [-0.128, +0.044] | -0.020 [-0.163, +0.148] | -0.50 [-1.00, +1.00] |  |
| S5 | R8b_volatility_regime | +0.090 [+0.027, +0.151] | +0.150 [+0.055, +0.230] | +1.00 [+0.50, +1.00] |  |
| S5 | R9_halt_context | +0.126 [-0.084, +0.301] | +0.161 [-0.073, +0.415] | +0.14 [-0.36, +0.34] |  |
| S5 | R10a_first_seen | +0.040 [-0.036, +0.114] | +0.014 [-0.089, +0.108] | NA |  |
| S6 | R1_session_phase | -0.222 [-0.462, -0.031] | -0.299 [-0.608, +0.045] | -0.80 [-1.00, +0.60] |  |
| S6 | R2_time_since_tau | +0.037 [-0.126, +0.236] | NA | -0.50 [-1.00, -0.50] |  |
| S6 | R3_price_bucket | +0.278 [-0.276, +0.736] | +0.382 [-0.260, +0.897] | +0.40 [-1.00, +1.00] |  |
| S6 | R4_momentum_bucket | -0.105 [-0.235, +0.003] | +0.001 [-0.271, +0.185] | -1.00 [-1.00, +1.00] |  |
| S6 | R5_year | +0.095 [-0.113, +0.463] | NA | NA |  |
| S6 | R6_market_attention | -0.163 [-0.487, +0.103] | -0.158 [-0.364, +0.346] | -0.50 [-1.00, +0.50] |  |
| S6 | R7_venue | +0.118 [-0.049, +0.263] | -0.269 [-0.392, -0.142] | +0.26 [-0.14, +0.76] |  |
| S6 | R8a_spread_regime | -0.022 [-0.222, +0.207] | +0.113 [-0.183, +0.791] | -0.50 [-0.50, +0.50] |  |
| S6 | R8b_volatility_regime | +0.022 [-0.166, +0.255] | +0.063 [-0.179, +0.286] | -0.50 [-1.00, +1.00] |  |
| S6 | R9_halt_context | +0.128 [-0.173, +0.551] | NA | +0.25 [-0.26, +0.69] |  |
| S6 | R10a_first_seen | +0.172 [-0.001, +0.382] | +0.160 [-0.280, +0.412] | NA |  |


### 6.2 Extra rows (S5 versions ii and iii, not counted among the 36; `tests_B_extra.csv`; no permutation p computed)

| stat | axis | kind | levels | dev statistic [CI] | p_boot | 2023 [CI] | first-seen dev sign | b+c |
|---|---|---|---|---|---|---|---|---|
| S5_matched | R1_session_phase | ordinal | pre|open|mid|late | -0.40 [-1.00, +0.40] | 0.229 | +0.20 [-0.80, +0.80] | + | no |
| S5_matched | R2_time_since_tau | ordinal | <5m|5-30m|30-120m|>=120m | -1.00 [-1.00, +0.80] | 0.588 | +0.20 [-0.40, +0.40] | + | no |
| S5_matched | R3_price_bucket | ordinal | <2|2-5|5-10|10-20|>=20 | +0.90 [+0.50, +1.00] | 0.001 | +0.70 [+0.30, +0.90] | + | yes |
| S5_matched | R4_momentum_bucket | ordinal | 30-50|50-100 | -1.00 [-1.00, -1.00] | 0.003 | +1.00 [-1.00, +1.00] | - | no |
| S5_matched | R5_year | nominal | 2020|2021|2022 | +0.09 [-0.00, +0.17] | 0.077 | NA | + | no |
| S5_matched | R6_market_attention | ordinal | low|mid|high | +0.50 [+0.50, +1.00] | 0.035 | -0.50 [-1.00, +1.00] | + | no |
| S5_matched | R7_venue | nominal | XNAS primary|other primary | +0.00 [-0.08, +0.08] | 0.968 | -0.08 [-0.19, +0.09] | + | no |
| S5_matched | R8a_spread_regime | ordinal | low|mid|high | -1.00 [-1.00, +1.00] | 0.379 | -0.50 [-1.00, +1.00] | - | no |
| S5_matched | R8b_volatility_regime | ordinal | low|mid|high | +1.00 [-0.50, +1.00] | 0.079 | +1.00 [+0.50, +1.00] | + | yes |
| S5_matched | R9_halt_context | nominal | no halt known today|earlier halt (incl. inside a halt)|within 5 min after a reopen | +0.25 [-0.05, +0.48] | 0.095 | +0.40 [-0.26, +0.87] | NA | no |
| S5_matched | R10a_first_seen | nominal | first-seen ticker|repeat ticker | +0.03 [-0.05, +0.10] | 0.558 | +0.01 [-0.10, +0.11] | NA | no |
| S5_abs | R1_session_phase | ordinal | pre|open|mid|late | +0.20 [-0.80, +0.80] | 0.934 | +0.40 [-0.40, +0.80] | + | no |
| S5_abs | R2_time_since_tau | ordinal | <5m|5-30m|30-120m|>=120m | +0.80 [-0.80, +1.00] | 0.219 | +0.40 [+0.20, +0.80] | + | yes |
| S5_abs | R3_price_bucket | ordinal | <2|2-5|5-10|10-20|>=20 | +0.10 [-0.70, +0.70] | 0.706 | +0.30 [-0.60, +0.90] | 0 | no |
| S5_abs | R4_momentum_bucket | ordinal | 30-50|50-100 | -1.00 [-1.00, +1.00] | 0.285 | +1.00 [-1.00, +1.00] | - | no |
| S5_abs | R5_year | nominal | 2020|2021|2022 | +0.06 [-0.04, +0.16] | 0.221 | NA | + | no |
| S5_abs | R6_market_attention | ordinal | low|mid|high | -1.00 [-1.00, +1.00] | 0.337 | +1.00 [-1.00, +1.00] | + | no |
| S5_abs | R7_venue | nominal | XNAS primary|other primary | +0.06 [-0.06, +0.17] | 0.355 | -0.14 [-0.29, +0.05] | + | no |
| S5_abs | R8a_spread_regime | ordinal | low|mid|high | -1.00 [-1.00, +0.50] | 0.123 | -1.00 [-1.00, +0.50] | + | no |
| S5_abs | R8b_volatility_regime | ordinal | low|mid|high | -0.50 [-1.00, +1.00] | 0.449 | -0.50 [-1.00, +1.00] | - | no |
| S5_abs | R9_halt_context | nominal | no halt known today|earlier halt (incl. inside a halt)|within 5 min after a reopen | +0.47 [+0.18, +0.71] | 0.005 | +0.31 [+0.10, +0.66] | + | yes |
| S5_abs | R10a_first_seen | nominal | first-seen ticker|repeat ticker | +0.02 [-0.08, +0.13] | 0.672 | -0.02 [-0.18, +0.17] | NA | no |


## 7. Per-level estimates (descriptive; not tested individually) and the S5 controls

Charts: `01_forest_S4.html`, `02_forest_S5.html`, `03_forest_S5_matched.html`, `04_forest_S5_abs.html`, `05_forest_S6.html`, `06_s5_three_versions.html`. Estimate [95% ticker-clustered CI]; n = rows / tickers in the level; first-seen = develop first-seen tickers only (sign-check only when < 20 tickers).


### S4 stall share, heavy minus empty (matched strata)

| axis | level | eligibility | develop est [CI] | dev n rows / tk | 2023 est [CI] | 2023 n rows / tk | first-seen dev est |
|---|---|---|---|---|---|---|---|
| R1 | pre | eligible | +0.069 [-0.039, +0.210] | 4407 / 64 | +0.062 [-0.019, +0.325] | 3699 / 44 | -0.101 (tk 14, sign-check) |
| R1 | open | eligible | +0.279 [-0.040, +0.593] | 3778 / 121 | +0.000 [+0.000, +0.000] | 2189 / 74 | +0.167 (tk 38) |
| R1 | mid | eligible | +0.178 [+0.087, +0.263] | 37827 / 146 | +0.143 [+0.050, +0.264] | 20916 / 100 | +0.153 (tk 47) |
| R1 | late | eligible | +0.169 [-0.156, +0.542] | 4449 / 123 | +0.377 [+0.000, +0.726] | 2229 / 70 | -0.240 (tk 41) |
| R2 | <5m | eligible | +0.000 [+0.000, +0.000] | 571 / 82 | NA | 361 / 49 | NA (tk 22) |
| R2 | 5-30m | eligible | -0.118 [-0.286, +0.000] | 2551 / 102 | +0.000 [-0.088, +0.000] | 1591 / 71 | +0.000 (tk 33) |
| R2 | 30-120m | eligible | +0.124 [-0.042, +0.353] | 8366 / 111 | +0.216 [-0.020, +0.621] | 5523 / 69 | -0.026 (tk 36) |
| R2 | >=120m | eligible | +0.147 [+0.004, +0.301] | 25027 / 104 | +0.245 [+0.057, +0.432] | 15810 / 76 | -0.042 (tk 33) |
| R3 | <2 | eligible | +0.173 [-0.047, +0.328] | 7309 / 38 | +0.208 [-0.027, +0.432] | 6310 / 37 | -0.447 (tk 8, sign-check) |
| R3 | 2-5 | eligible | +0.176 [+0.054, +0.308] | 14687 / 49 | +0.120 [+0.033, +0.326] | 8228 / 33 | +0.119 (tk 15, sign-check) |
| R3 | 5-10 | eligible | +0.128 [-0.008, +0.277] | 11550 / 42 | +0.116 [-0.006, +0.299] | 7969 / 28 | -0.008 (tk 16, sign-check) |
| R3 | 10-20 | eligible | -0.008 [-0.100, +0.089] | 9152 / 34 | -0.003 [-0.011, +0.000] | 4847 / 20 | -0.002 (tk 12, sign-check) |
| R3 | >=20 | eligible | -0.002 [-0.006, +0.000] | 7763 / 30 | NA | 1679 / 5 | +0.000 (tk 14, sign-check) |
| R4 | 30-50 | eligible | +0.131 [+0.039, +0.214] | 34887 / 112 | +0.139 [+0.027, +0.261] | 14806 / 58 | +0.069 (tk 43) |
| R4 | 50-100 | eligible | +0.173 [-0.076, +0.344] | 11019 / 38 | +0.172 [-0.004, +0.513] | 8635 / 30 | -0.125 (tk 7, sign-check) |
| R4 | 100+ | sign-check only (thin) | +0.000 [+0.000, +0.000] | 4555 / 6 | -0.003 [-0.015, +0.000] | 5592 / 15 | +0.000 (tk 1, sign-check) |
| R5 | 2020 | eligible | +0.132 [+0.032, +0.222] | 27897 / 80 | NA | 0 / 0 | +0.078 (tk 30) |
| R5 | 2021 | eligible | +0.003 [-0.007, +0.169] | 8387 / 28 | NA | 0 / 0 | -0.015 (tk 8, sign-check) |
| R5 | 2022 | eligible | +0.249 [+0.010, +0.401] | 14177 / 47 | NA | 0 / 0 | -0.077 (tk 13, sign-check) |
| R5 | 2023 | not estimable in develop | NA | 0 / 0 | +0.128 [+0.049, +0.251] | 29033 / 102 | NA (tk 0, sign-check) |
| R6 | low | eligible | +0.203 [+0.027, +0.321] | 17021 / 56 | +0.209 [-0.266, +1.000] | 2364 / 21 | +0.007 (tk 17, sign-check) |
| R6 | mid | eligible | +0.221 [+0.082, +0.345] | 15947 / 61 | +0.289 [+0.126, +0.421] | 15817 / 66 | -0.378 (tk 12, sign-check) |
| R6 | high | eligible | +0.056 [-0.074, +0.194] | 17493 / 67 | +0.036 [-0.017, +0.148] | 10852 / 36 | +0.075 (tk 28) |
| R7 | XNAS primary | eligible | +0.202 [+0.109, +0.289] | 37571 / 110 | +0.131 [+0.049, +0.262] | 25123 / 92 | +0.155 (tk 36) |
| R7 | other primary | eligible | -0.025 [-0.152, +0.128] | 12890 / 42 | +0.019 [+0.000, +0.051] | 3910 / 10 | -0.230 (tk 15, sign-check) |
| R8a | low | eligible | +0.170 [+0.087, +0.257] | 43209 / 151 | +0.148 [+0.058, +0.273] | 24579 / 100 | +0.108 (tk 50) |
| R8a | mid | eligible | -0.020 [-0.104, +0.114] | 6631 / 117 | -0.018 [-0.235, +0.000] | 3736 / 61 | -0.100 (tk 33) |
| R8a | high | eligible | +0.000 [+0.000, +0.000] | 621 / 28 | -0.058 [-0.131, +0.000] | 718 / 19 | NA (tk 7, sign-check) |
| R8b | low | eligible | +0.040 [-0.049, +0.172] | 9758 / 98 | +0.133 [-0.000, +0.423] | 4324 / 47 | -0.015 (tk 32) |
| R8b | mid | eligible | +0.155 [+0.020, +0.273] | 22055 / 139 | +0.217 [+0.065, +0.442] | 12072 / 84 | -0.029 (tk 47) |
| R8b | high | eligible | +0.219 [+0.070, +0.366] | 18648 / 148 | +0.058 [+0.001, +0.156] | 12637 / 100 | +0.227 (tk 47) |
| R9 | no halt known today | eligible | +0.154 [+0.073, +0.232] | 47116 / 147 | +0.120 [+0.039, +0.249] | 27976 / 98 | +0.076 (tk 49) |
| R9 | earlier halt (incl. inside a halt) | eligible | +0.103 [-0.033, +0.400] | 3140 / 18 | +0.550 [-0.011, +1.000] | 923 / 15 | -0.009 (tk 9, sign-check) |
| R9 | within 5 min after a reopen | not estimable in develop | NA | 205 / 16 | NA | 134 / 12 | NA (tk 8, sign-check) |
| R10a | first-seen ticker | eligible | +0.072 [-0.099, +0.226] | 11731 / 51 | +0.010 [-0.044, +0.039] | 2931 / 16 | +0.072 (tk 51) |
| R10a | repeat ticker | eligible | +0.188 [+0.107, +0.258] | 38730 / 107 | +0.134 [+0.050, +0.275] | 26102 / 87 | NA (tk 0, sign-check) |
| R10b | not ETH-dominant | eligible | +0.151 [+0.071, +0.230] | 49647 / 148 | +0.129 [+0.049, +0.256] | 28730 / 98 | +0.054 (tk 49) |
| R10b | ETH-dominant t0 | sign-check only (thin) | +0.076 [+0.056, +0.336] | 814 / 4 | +0.000 [+0.000, +0.000] | 303 / 4 | NA (tk 2, sign-check) |


### S5(i) reach, high minus low tercile of ask size in the way / last-minute traded $ (as in the report)

| axis | level | eligibility | develop est [CI] | dev n rows / tk | 2023 est [CI] | 2023 n rows / tk | first-seen dev est |
|---|---|---|---|---|---|---|---|
| R1 | pre | eligible | -0.212 [-0.270, -0.151] | 14624 / 129 | -0.255 [-0.333, -0.172] | 8964 / 85 | -0.210 (tk 39) |
| R1 | open | eligible | -0.120 [-0.195, -0.043] | 7183 / 158 | -0.059 [-0.143, +0.026] | 4177 / 101 | -0.095 (tk 52) |
| R1 | mid | eligible | -0.201 [-0.235, -0.165] | 78204 / 162 | -0.197 [-0.247, -0.143] | 46262 / 108 | -0.183 (tk 54) |
| R1 | late | eligible | -0.259 [-0.321, -0.188] | 8016 / 159 | -0.232 [-0.327, -0.136] | 4801 / 108 | -0.185 (tk 53) |
| R2 | <5m | eligible | -0.187 [-0.333, -0.037] | 1284 / 130 | -0.356 [-0.493, -0.200] | 791 / 81 | -0.285 (tk 43) |
| R2 | 5-30m | eligible | -0.153 [-0.230, -0.078] | 5650 / 128 | -0.111 [-0.217, -0.013] | 3764 / 82 | -0.185 (tk 43) |
| R2 | 30-120m | eligible | -0.213 [-0.259, -0.165] | 17877 / 127 | -0.170 [-0.248, -0.093] | 11598 / 84 | -0.188 (tk 41) |
| R2 | >=120m | eligible | -0.214 [-0.257, -0.164] | 50423 / 121 | -0.239 [-0.292, -0.181] | 35319 / 91 | -0.154 (tk 38) |
| R3 | <2 | eligible | -0.293 [-0.334, -0.241] | 25940 / 39 | -0.281 [-0.326, -0.221] | 22741 / 39 | -0.251 (tk 8, sign-check) |
| R3 | 2-5 | eligible | -0.137 [-0.185, -0.087] | 23685 / 56 | -0.197 [-0.263, -0.137] | 15831 / 39 | -0.121 (tk 18, sign-check) |
| R3 | 5-10 | eligible | -0.104 [-0.156, -0.060] | 20633 / 49 | -0.084 [-0.151, -0.035] | 12933 / 32 | -0.143 (tk 17, sign-check) |
| R3 | 10-20 | eligible | -0.073 [-0.124, -0.019] | 16932 / 40 | -0.049 [-0.120, +0.015] | 8905 / 22 | -0.031 (tk 12, sign-check) |
| R3 | >=20 | eligible | -0.086 [-0.137, -0.037] | 20837 / 32 | -0.145 [-0.187, -0.028] | 3794 / 6 | -0.071 (tk 15, sign-check) |
| R4 | 30-50 | eligible | -0.192 [-0.232, -0.152] | 75682 / 122 | -0.215 [-0.272, -0.154] | 35118 / 64 | -0.175 (tk 46) |
| R4 | 50-100 | eligible | -0.252 [-0.302, -0.200] | 26324 / 39 | -0.212 [-0.278, -0.140] | 18635 / 31 | -0.179 (tk 8, sign-check) |
| R4 | 100+ | sign-check only (thin) | -0.166 [-0.223, -0.078] | 6021 / 6 | -0.151 [-0.236, -0.014] | 10451 / 15 | -0.117 (tk 1, sign-check) |
| R5 | 2020 | eligible | -0.185 [-0.224, -0.140] | 54486 / 88 | NA | 0 / 0 | -0.169 (tk 33) |
| R5 | 2021 | eligible | -0.167 [-0.213, -0.111] | 20365 / 30 | NA | 0 / 0 | -0.107 (tk 8, sign-check) |
| R5 | 2022 | eligible | -0.246 [-0.302, -0.175] | 33176 / 48 | NA | 0 / 0 | -0.232 (tk 14, sign-check) |
| R5 | 2023 | not estimable in develop | NA | 0 / 0 | -0.202 [-0.245, -0.158] | 64204 / 109 | NA (tk 0, sign-check) |
| R6 | low | eligible | -0.225 [-0.283, -0.169] | 35206 / 63 | -0.242 [-0.323, -0.127] | 6507 / 25 | -0.226 (tk 19, sign-check) |
| R6 | mid | eligible | -0.260 [-0.305, -0.201] | 33319 / 71 | -0.196 [-0.247, -0.142] | 36886 / 74 | -0.253 (tk 15, sign-check) |
| R6 | high | eligible | -0.138 [-0.179, -0.091] | 39502 / 73 | -0.211 [-0.294, -0.120] | 20811 / 40 | -0.129 (tk 30) |
| R7 | XNAS primary | eligible | -0.204 [-0.235, -0.169] | 79417 / 118 | -0.187 [-0.229, -0.140] | 57713 / 98 | -0.183 (tk 38) |
| R7 | other primary | eligible | -0.198 [-0.274, -0.115] | 28610 / 45 | -0.345 [-0.481, -0.147] | 6491 / 11 | -0.155 (tk 17, sign-check) |
| R8a | low | eligible | -0.195 [-0.228, -0.162] | 84831 / 162 | -0.198 [-0.246, -0.152] | 49379 / 109 | -0.187 (tk 54) |
| R8a | mid | eligible | -0.241 [-0.287, -0.185] | 20104 / 156 | -0.247 [-0.303, -0.184] | 11598 / 103 | -0.122 (tk 52) |
| R8a | high | eligible | -0.242 [-0.321, -0.151] | 3002 / 85 | -0.218 [-0.357, -0.060] | 3225 / 43 | -0.211 (tk 27) |
| R8b | low | eligible | -0.262 [-0.319, -0.199] | 19502 / 137 | -0.296 [-0.369, -0.205] | 8783 / 75 | -0.235 (tk 47) |
| R8b | mid | eligible | -0.204 [-0.243, -0.164] | 43441 / 160 | -0.232 [-0.294, -0.166] | 23808 / 103 | -0.183 (tk 54) |
| R8b | high | eligible | -0.171 [-0.204, -0.138] | 44978 / 163 | -0.146 [-0.186, -0.107] | 31611 / 109 | -0.133 (tk 55) |
| R9 | no halt known today | eligible | -0.206 [-0.240, -0.171] | 99543 / 161 | -0.208 [-0.252, -0.160] | 58974 / 109 | -0.199 (tk 54) |
| R9 | earlier halt (incl. inside a halt) | eligible | -0.162 [-0.276, -0.044] | 8118 / 22 | -0.161 [-0.217, -0.091] | 4859 / 16 | -0.069 (tk 11, sign-check) |
| R9 | within 5 min after a reopen | eligible | -0.288 [-0.464, -0.086] | 366 / 21 | -0.323 [-0.572, -0.071] | 371 / 16 | -0.213 (tk 10, sign-check) |
| R10a | first-seen ticker | eligible | -0.177 [-0.237, -0.113] | 29966 / 55 | -0.190 [-0.277, -0.101] | 8858 / 18 | -0.177 (tk 55) |
| R10a | repeat ticker | eligible | -0.217 [-0.252, -0.176] | 78061 / 114 | -0.204 [-0.250, -0.155] | 55346 / 92 | NA (tk 0, sign-check) |
| R10b | not ETH-dominant | eligible | -0.202 [-0.235, -0.169] | 105071 / 159 | -0.207 [-0.250, -0.162] | 61796 / 105 | -0.182 (tk 53) |
| R10b | ETH-dominant t0 | sign-check only (thin) | -0.244 [-0.293, -0.042] | 2956 / 4 | -0.090 [-0.186, +0.020] | 2408 / 4 | -0.158 (tk 2, sign-check) |


### S5(ii) reach, same contrast matched within deciles of last-minute traded $

| axis | level | eligibility | develop est [CI] | dev n rows / tk | 2023 est [CI] | 2023 n rows / tk | first-seen dev est |
|---|---|---|---|---|---|---|---|
| R1 | pre | eligible | -0.181 [-0.243, -0.120] | 14624 / 129 | -0.223 [-0.302, -0.140] | 8964 / 85 | -0.196 (tk 39) |
| R1 | open | eligible | -0.137 [-0.217, -0.062] | 7183 / 158 | -0.075 [-0.166, +0.019] | 4177 / 101 | -0.171 (tk 52) |
| R1 | mid | eligible | -0.173 [-0.212, -0.132] | 78204 / 162 | -0.168 [-0.221, -0.115] | 46262 / 108 | -0.169 (tk 54) |
| R1 | late | eligible | -0.244 [-0.320, -0.161] | 8016 / 159 | -0.183 [-0.265, -0.079] | 4801 / 108 | -0.138 (tk 53) |
| R2 | <5m | eligible | -0.139 [-0.313, +0.030] | 1284 / 130 | -0.396 [-0.597, -0.188] | 791 / 81 | -0.235 (tk 43) |
| R2 | 5-30m | eligible | -0.174 [-0.264, -0.090] | 5650 / 128 | -0.031 [-0.134, +0.069] | 3764 / 82 | -0.250 (tk 43) |
| R2 | 30-120m | eligible | -0.179 [-0.232, -0.121] | 17877 / 127 | -0.122 [-0.222, -0.033] | 11598 / 84 | -0.222 (tk 41) |
| R2 | >=120m | eligible | -0.189 [-0.240, -0.134] | 50423 / 121 | -0.217 [-0.275, -0.154] | 35319 / 91 | -0.118 (tk 38) |
| R3 | <2 | eligible | -0.283 [-0.337, -0.220] | 25940 / 39 | -0.283 [-0.333, -0.222] | 22741 / 39 | -0.257 (tk 8, sign-check) |
| R3 | 2-5 | eligible | -0.145 [-0.192, -0.094] | 23685 / 56 | -0.161 [-0.242, -0.093] | 15831 / 39 | -0.126 (tk 18, sign-check) |
| R3 | 5-10 | eligible | -0.087 [-0.143, -0.041] | 20633 / 49 | -0.112 [-0.190, -0.054] | 12933 / 32 | -0.113 (tk 17, sign-check) |
| R3 | 10-20 | eligible | -0.065 [-0.117, -0.012] | 16932 / 40 | -0.029 [-0.109, +0.036] | 8905 / 22 | -0.076 (tk 12, sign-check) |
| R3 | >=20 | eligible | -0.071 [-0.123, -0.015] | 20837 / 32 | -0.155 [-0.252, -0.043] | 3794 / 6 | -0.063 (tk 15, sign-check) |
| R4 | 30-50 | eligible | -0.147 [-0.185, -0.107] | 75682 / 122 | -0.172 [-0.229, -0.113] | 35118 / 64 | -0.144 (tk 46) |
| R4 | 50-100 | eligible | -0.250 [-0.306, -0.188] | 26324 / 39 | -0.164 [-0.255, -0.086] | 18635 / 31 | -0.187 (tk 8, sign-check) |
| R4 | 100+ | sign-check only (thin) | -0.182 [-0.276, -0.050] | 6021 / 6 | -0.175 [-0.266, -0.040] | 10451 / 15 | -0.279 (tk 1, sign-check) |
| R5 | 2020 | eligible | -0.150 [-0.190, -0.108] | 54486 / 88 | NA | 0 / 0 | -0.139 (tk 33) |
| R5 | 2021 | eligible | -0.139 [-0.198, -0.075] | 20365 / 30 | NA | 0 / 0 | -0.128 (tk 8, sign-check) |
| R5 | 2022 | eligible | -0.224 [-0.284, -0.149] | 33176 / 48 | NA | 0 / 0 | -0.217 (tk 14, sign-check) |
| R5 | 2023 | not estimable in develop | NA | 0 / 0 | -0.173 [-0.218, -0.128] | 64204 / 109 | NA (tk 0, sign-check) |
| R6 | low | eligible | -0.194 [-0.248, -0.138] | 35206 / 63 | -0.186 [-0.281, -0.089] | 6507 / 25 | -0.210 (tk 19, sign-check) |
| R6 | mid | eligible | -0.215 [-0.267, -0.152] | 33319 / 71 | -0.160 [-0.211, -0.106] | 36886 / 74 | -0.255 (tk 15, sign-check) |
| R6 | high | eligible | -0.115 [-0.159, -0.073] | 39502 / 73 | -0.208 [-0.295, -0.116] | 20811 / 40 | -0.113 (tk 30) |
| R7 | XNAS primary | eligible | -0.175 [-0.209, -0.138] | 79417 / 118 | -0.167 [-0.214, -0.120] | 57713 / 98 | -0.168 (tk 38) |
| R7 | other primary | eligible | -0.172 [-0.246, -0.096] | 28610 / 45 | -0.249 [-0.349, -0.082] | 6491 / 11 | -0.159 (tk 17, sign-check) |
| R8a | low | eligible | -0.165 [-0.199, -0.132] | 84831 / 162 | -0.170 [-0.215, -0.124] | 49379 / 109 | -0.182 (tk 54) |
| R8a | mid | eligible | -0.205 [-0.262, -0.140] | 20104 / 156 | -0.225 [-0.286, -0.150] | 11598 / 103 | -0.067 (tk 52) |
| R8a | high | eligible | -0.211 [-0.310, -0.100] | 3002 / 85 | -0.194 [-0.350, -0.024] | 3225 / 43 | -0.185 (tk 27) |
| R8b | low | eligible | -0.207 [-0.264, -0.149] | 19502 / 137 | -0.245 [-0.332, -0.142] | 8783 / 75 | -0.193 (tk 47) |
| R8b | mid | eligible | -0.170 [-0.214, -0.126] | 43441 / 160 | -0.193 [-0.254, -0.131] | 23808 / 103 | -0.137 (tk 54) |
| R8b | high | eligible | -0.151 [-0.187, -0.116] | 44978 / 163 | -0.123 [-0.162, -0.085] | 31611 / 109 | -0.148 (tk 55) |
| R9 | no halt known today | eligible | -0.171 [-0.205, -0.136] | 99543 / 161 | -0.179 [-0.224, -0.132] | 58974 / 109 | -0.159 (tk 54) |
| R9 | earlier halt (incl. inside a halt) | eligible | -0.153 [-0.251, -0.057] | 8118 / 22 | -0.117 [-0.230, -0.044] | 4859 / 16 | -0.112 (tk 11, sign-check) |
| R9 | within 5 min after a reopen | eligible | -0.405 [-0.625, -0.074] | 366 / 21 | -0.514 [-1.000, +0.144] | 371 / 16 | NA (tk 10, sign-check) |
| R10a | first-seen ticker | eligible | -0.155 [-0.216, -0.098] | 29966 / 55 | -0.164 [-0.255, -0.080] | 8858 / 18 | -0.155 (tk 55) |
| R10a | repeat ticker | eligible | -0.181 [-0.220, -0.139] | 78061 / 114 | -0.175 [-0.226, -0.127] | 55346 / 92 | NA (tk 0, sign-check) |
| R10b | not ETH-dominant | eligible | -0.169 [-0.203, -0.135] | 105071 / 159 | -0.178 [-0.224, -0.131] | 61796 / 105 | -0.163 (tk 53) |
| R10b | ETH-dominant t0 | sign-check only (thin) | -0.232 [-0.406, -0.039] | 2956 / 4 | -0.070 [-0.196, +0.018] | 2408 / 4 | -0.138 (tk 2, sign-check) |


### S5(iii) reach, high minus low tercile of ask size in the way in absolute $

| axis | level | eligibility | develop est [CI] | dev n rows / tk | 2023 est [CI] | 2023 n rows / tk | first-seen dev est |
|---|---|---|---|---|---|---|---|
| R1 | pre | eligible | -0.109 [-0.209, -0.017] | 14624 / 129 | +0.003 [-0.095, +0.091] | 8964 / 85 | -0.254 (tk 39) |
| R1 | open | eligible | -0.009 [-0.102, +0.068] | 7183 / 158 | -0.134 [-0.226, -0.033] | 4177 / 101 | -0.146 (tk 52) |
| R1 | mid | eligible | -0.025 [-0.076, +0.025] | 78204 / 162 | -0.016 [-0.095, +0.052] | 46262 / 108 | -0.031 (tk 54) |
| R1 | late | eligible | -0.107 [-0.194, -0.012] | 8016 / 159 | +0.098 [-0.054, +0.226] | 4801 / 108 | -0.116 (tk 53) |
| R2 | <5m | eligible | -0.134 [-0.274, +0.006] | 1284 / 130 | -0.295 [-0.450, -0.132] | 791 / 81 | -0.168 (tk 43) |
| R2 | 5-30m | eligible | -0.055 [-0.152, +0.032] | 5650 / 128 | -0.008 [-0.131, +0.117] | 3764 / 82 | -0.139 (tk 43) |
| R2 | 30-120m | eligible | -0.026 [-0.094, +0.037] | 17877 / 127 | +0.071 [-0.011, +0.145] | 11598 / 84 | -0.136 (tk 41) |
| R2 | >=120m | eligible | -0.037 [-0.096, +0.025] | 50423 / 121 | -0.055 [-0.150, +0.035] | 35319 / 91 | -0.021 (tk 38) |
| R3 | <2 | eligible | -0.134 [-0.199, -0.059] | 25940 / 39 | -0.169 [-0.244, -0.076] | 22741 / 39 | -0.054 (tk 8, sign-check) |
| R3 | 2-5 | eligible | -0.024 [-0.096, +0.053] | 23685 / 56 | -0.087 [-0.200, +0.013] | 15831 / 39 | -0.064 (tk 18, sign-check) |
| R3 | 5-10 | eligible | -0.061 [-0.109, -0.010] | 20633 / 49 | -0.109 [-0.164, -0.045] | 12933 / 32 | -0.078 (tk 17, sign-check) |
| R3 | 10-20 | eligible | -0.102 [-0.161, -0.050] | 16932 / 40 | -0.054 [-0.190, +0.030] | 8905 / 22 | -0.151 (tk 12, sign-check) |
| R3 | >=20 | eligible | -0.071 [-0.137, -0.006] | 20837 / 32 | -0.130 [-0.250, -0.031] | 3794 / 6 | -0.047 (tk 15, sign-check) |
| R4 | 30-50 | eligible | -0.015 [-0.070, +0.036] | 75682 / 122 | -0.003 [-0.094, +0.083] | 35118 / 64 | -0.026 (tk 46) |
| R4 | 50-100 | eligible | -0.067 [-0.151, +0.013] | 26324 / 39 | +0.013 [-0.095, +0.100] | 18635 / 31 | -0.175 (tk 8, sign-check) |
| R4 | 100+ | sign-check only (thin) | -0.098 [-0.203, +0.011] | 6021 / 6 | -0.074 [-0.226, +0.046] | 10451 / 15 | -0.325 (tk 1, sign-check) |
| R5 | 2020 | eligible | -0.006 [-0.063, +0.051] | 54486 / 88 | NA | 0 / 0 | -0.006 (tk 33) |
| R5 | 2021 | eligible | -0.031 [-0.118, +0.055] | 20365 / 30 | NA | 0 / 0 | -0.256 (tk 8, sign-check) |
| R5 | 2022 | eligible | -0.069 [-0.153, +0.016] | 33176 / 48 | NA | 0 / 0 | -0.038 (tk 14, sign-check) |
| R5 | 2023 | not estimable in develop | NA | 0 / 0 | -0.010 [-0.074, +0.050] | 64204 / 109 | NA (tk 0, sign-check) |
| R6 | low | eligible | +0.009 [-0.065, +0.083] | 35206 / 63 | -0.036 [-0.210, +0.084] | 6507 / 25 | -0.021 (tk 19, sign-check) |
| R6 | mid | eligible | -0.036 [-0.123, +0.044] | 33319 / 71 | -0.026 [-0.098, +0.037] | 36886 / 74 | -0.160 (tk 15, sign-check) |
| R6 | high | eligible | -0.038 [-0.095, +0.017] | 39502 / 73 | +0.022 [-0.105, +0.120] | 20811 / 40 | -0.013 (tk 30) |
| R7 | XNAS primary | eligible | -0.013 [-0.057, +0.032] | 79417 / 118 | -0.033 [-0.098, +0.030] | 57713 / 98 | -0.020 (tk 38) |
| R7 | other primary | eligible | -0.071 [-0.181, +0.038] | 28610 / 45 | +0.103 [-0.077, +0.238] | 6491 / 11 | -0.111 (tk 17, sign-check) |
| R8a | low | eligible | -0.026 [-0.073, +0.017] | 84831 / 162 | -0.004 [-0.067, +0.052] | 49379 / 109 | -0.074 (tk 54) |
| R8a | mid | eligible | -0.056 [-0.128, +0.015] | 20104 / 156 | -0.074 [-0.201, +0.080] | 11598 / 103 | +0.030 (tk 52) |
| R8a | high | eligible | -0.099 [-0.187, -0.011] | 3002 / 85 | -0.199 [-0.357, +0.101] | 3225 / 43 | +0.128 (tk 27) |
| R8b | low | eligible | -0.002 [-0.082, +0.082] | 19502 / 137 | +0.031 [-0.150, +0.165] | 8783 / 75 | -0.010 (tk 47) |
| R8b | mid | eligible | -0.034 [-0.092, +0.022] | 43441 / 160 | -0.018 [-0.105, +0.062] | 23808 / 103 | -0.030 (tk 54) |
| R8b | high | eligible | -0.033 [-0.080, +0.012] | 44978 / 163 | -0.011 [-0.073, +0.044] | 31611 / 109 | -0.086 (tk 55) |
| R9 | no halt known today | eligible | -0.024 [-0.068, +0.022] | 99543 / 161 | -0.004 [-0.069, +0.060] | 58974 / 109 | -0.032 (tk 54) |
| R9 | earlier halt (incl. inside a halt) | eligible | -0.039 [-0.180, +0.092] | 8118 / 22 | -0.152 [-0.324, -0.050] | 4859 / 16 | -0.112 (tk 11, sign-check) |
| R9 | within 5 min after a reopen | eligible | -0.492 [-0.720, -0.207] | 366 / 21 | -0.314 [-0.670, -0.119] | 371 / 16 | -0.481 (tk 10, sign-check) |
| R10a | first-seen ticker | eligible | -0.045 [-0.140, +0.043] | 29966 / 55 | +0.008 [-0.179, +0.151] | 8858 / 18 | -0.045 (tk 55) |
| R10a | repeat ticker | eligible | -0.020 [-0.069, +0.031] | 78061 / 114 | -0.014 [-0.082, +0.052] | 55346 / 92 | NA (tk 0, sign-check) |
| R10b | not ETH-dominant | eligible | -0.029 [-0.074, +0.014] | 105071 / 159 | -0.009 [-0.074, +0.054] | 61796 / 105 | -0.050 (tk 53) |
| R10b | ETH-dominant t0 | sign-check only (thin) | -0.021 [-0.124, +0.388] | 2956 / 4 | -0.406 [-0.476, -0.388] | 2408 / 4 | +0.098 (tk 2, sign-check) |


### S6 retest rate after a held break, heavy minus empty

| axis | level | eligibility | develop est [CI] | dev n rows / tk | 2023 est [CI] | 2023 n rows / tk | first-seen dev est |
|---|---|---|---|---|---|---|---|
| R1 | pre | eligible | -0.032 [-0.182, +0.205] | 2047 / 50 | +0.053 [-0.223, +0.355] | 1788 / 36 | -0.024 (tk 12, sign-check) |
| R1 | open | eligible | -0.332 [-0.397, -0.272] | 2139 / 112 | +0.333 [-0.143, +0.598] | 1063 / 70 | -0.307 (tk 31) |
| R1 | mid | eligible | -0.260 [-0.313, -0.190] | 18633 / 144 | -0.184 [-0.292, -0.086] | 9819 / 92 | -0.200 (tk 45) |
| R1 | late | eligible | -0.254 [-0.339, -0.146] | 2282 / 108 | -0.246 [-0.402, -0.019] | 1061 / 57 | -0.341 (tk 34) |
| R2 | <5m | eligible | -0.246 [-0.360, -0.144] | 305 / 57 | NA | 154 / 28 | NA (tk 13, sign-check) |
| R2 | 5-30m | eligible | +0.475 [+0.327, +0.612] | 1237 / 81 | NA | 717 / 54 | +0.319 (tk 19, sign-check) |
| R2 | 30-120m | eligible | -0.252 [-0.377, -0.130] | 3945 / 105 | +0.193 [-0.356, +0.542] | 2538 / 63 | -0.266 (tk 33) |
| R2 | >=120m | eligible | -0.209 [-0.323, -0.045] | 11457 / 99 | -0.236 [-0.341, -0.078] | 7254 / 71 | -0.168 (tk 31) |
| R3 | <2 | eligible | -0.180 [-0.280, -0.007] | 3828 / 38 | -0.023 [-0.327, +0.136] | 2972 / 34 | +0.184 (tk 7, sign-check) |
| R3 | 2-5 | eligible | -0.228 [-0.338, -0.118] | 7191 / 45 | -0.121 [-0.281, -0.027] | 3888 / 31 | -0.101 (tk 13, sign-check) |
| R3 | 5-10 | eligible | -0.047 [-0.282, +0.205] | 5715 / 41 | -0.229 [-0.400, +0.113] | 3807 / 25 | -0.040 (tk 15, sign-check) |
| R3 | 10-20 | eligible | -0.264 [-0.364, -0.065] | 4291 / 32 | -0.061 [-0.389, +0.541] | 2317 / 16 | -0.018 (tk 11, sign-check) |
| R3 | >=20 | eligible | +0.098 [-0.372, +0.561] | 4076 / 30 | +0.359 [-0.286, +0.765] | 747 / 5 | +0.537 (tk 14, sign-check) |
| R4 | 30-50 | eligible | -0.183 [-0.270, -0.081] | 17710 / 109 | -0.116 [-0.248, +0.018] | 7248 / 53 | -0.092 (tk 40) |
| R4 | 50-100 | eligible | -0.288 [-0.367, -0.224] | 5459 / 37 | -0.114 [-0.340, +0.009] | 3950 / 29 | -0.172 (tk 7, sign-check) |
| R4 | 100+ | sign-check only (thin) | NA | 1932 / 6 | -0.078 [-0.415, +0.013] | 2533 / 14 | NA (tk 1, sign-check) |
| R5 | 2020 | eligible | -0.227 [-0.302, -0.153] | 14273 / 77 | NA | 0 / 0 | -0.157 (tk 27) |
| R5 | 2021 | eligible | -0.132 [-0.319, +0.248] | 4008 / 28 | NA | 0 / 0 | NA (tk 8, sign-check) |
| R5 | 2022 | eligible | -0.140 [-0.339, +0.155] | 6820 / 46 | NA | 0 / 0 | +0.149 (tk 13, sign-check) |
| R5 | 2023 | not estimable in develop | NA | 0 / 0 | -0.110 [-0.228, -0.027] | 13731 / 95 | NA (tk 0, sign-check) |
| R6 | low | eligible | -0.026 [-0.270, +0.270] | 8181 / 53 | +0.076 [-0.403, +0.205] | 1122 / 19 | +0.028 (tk 15, sign-check) |
| R6 | mid | eligible | -0.268 [-0.359, -0.136] | 7553 / 56 | -0.225 [-0.328, -0.086] | 7626 / 59 | +0.614 (tk 10, sign-check) |
| R6 | high | eligible | -0.189 [-0.283, -0.099] | 9367 / 66 | -0.082 [-0.239, +0.022] | 4983 / 36 | -0.128 (tk 28) |
| R7 | XNAS primary | eligible | -0.236 [-0.307, -0.127] | 18246 / 107 | -0.098 [-0.210, -0.017] | 11857 / 87 | -0.198 (tk 33) |
| R7 | other primary | eligible | -0.118 [-0.258, -0.000] | 6855 / 41 | -0.367 [-0.447, -0.293] | 1874 / 8 | +0.060 (tk 15, sign-check) |
| R8a | low | eligible | -0.182 [-0.260, -0.087] | 21659 / 147 | -0.110 [-0.243, -0.013] | 11667 / 95 | -0.055 (tk 48) |
| R8a | mid | eligible | -0.320 [-0.400, -0.203] | 3160 / 107 | -0.151 [-0.385, -0.045] | 1680 / 49 | -0.281 (tk 32) |
| R8a | high | eligible | -0.203 [-0.397, +0.031] | 282 / 24 | +0.003 [-0.252, +0.676] | 384 / 16 | -0.095 (tk 3, sign-check) |
| R8b | low | eligible | -0.215 [-0.353, -0.084] | 4819 / 86 | -0.152 [-0.328, +0.017] | 2332 / 39 | -0.082 (tk 27) |
| R8b | mid | eligible | -0.196 [-0.288, -0.074] | 10844 / 131 | -0.088 [-0.289, +0.129] | 5418 / 74 | -0.066 (tk 44) |
| R8b | high | eligible | -0.193 [-0.303, -0.014] | 9438 / 141 | -0.089 [-0.255, +0.069] | 5981 / 95 | -0.159 (tk 42) |
| R9 | no halt known today | eligible | -0.203 [-0.274, -0.124] | 23385 / 144 | -0.120 [-0.239, -0.036] | 13264 / 89 | -0.097 (tk 47) |
| R9 | earlier halt (incl. inside a halt) | eligible | -0.075 [-0.337, +0.334] | 1649 / 18 | NA | 426 / 14 | +0.154 (tk 9, sign-check) |
| R9 | within 5 min after a reopen | not estimable in develop | NA | 67 / 9 | NA | 41 / 7 | NA (tk 3, sign-check) |
| R10a | first-seen ticker | eligible | -0.087 [-0.241, +0.114] | 6077 / 48 | +0.037 [-0.384, +0.258] | 1368 / 15 | -0.087 (tk 48) |
| R10a | repeat ticker | eligible | -0.259 [-0.311, -0.190] | 19024 / 105 | -0.123 [-0.245, -0.037] | 12363 / 81 | NA (tk 0, sign-check) |
| R10b | not ETH-dominant | eligible | -0.197 [-0.268, -0.114] | 24762 / 144 | -0.110 [-0.228, -0.026] | 13557 / 93 | -0.085 (tk 46) |
| R10b | ETH-dominant t0 | sign-check only (thin) | NA | 339 / 4 | NA | 174 / 2 | NA (tk 2, sign-check) |


### 7.1 Does the S5 gradient survive the matched and the absolute-dollar control? (develop, per level; 'survives' = same sign as (i), interval excludes zero)

| axis | level | eligible | dev n rows / tk | (i) as in report | (ii) matched on traded $ | (ii) survives | (iii) absolute $ | (iii) survives | 2023 (i) / (ii) / (iii) |
|---|---|---|---|---|---|---|---|---|---|
| R1 | pre | yes | 14624 / 129 | -0.212 [-0.270, -0.151] | -0.181 [-0.243, -0.120] | yes | -0.109 [-0.209, -0.017] | yes | -0.255 [-0.333, -0.172] / -0.223 [-0.302, -0.140] / +0.003 [-0.095, +0.091] |
| R1 | open | yes | 7183 / 158 | -0.120 [-0.195, -0.043] | -0.137 [-0.217, -0.062] | yes | -0.009 [-0.102, +0.068] | no | -0.059 [-0.143, +0.026] / -0.075 [-0.166, +0.019] / -0.134 [-0.226, -0.033] |
| R1 | mid | yes | 78204 / 162 | -0.201 [-0.235, -0.165] | -0.173 [-0.212, -0.132] | yes | -0.025 [-0.076, +0.025] | no | -0.197 [-0.247, -0.143] / -0.168 [-0.221, -0.115] / -0.016 [-0.095, +0.052] |
| R1 | late | yes | 8016 / 159 | -0.259 [-0.321, -0.188] | -0.244 [-0.320, -0.161] | yes | -0.107 [-0.194, -0.012] | yes | -0.232 [-0.327, -0.136] / -0.183 [-0.265, -0.079] / +0.098 [-0.054, +0.226] |
| R2 | <5m | yes | 1284 / 130 | -0.187 [-0.333, -0.037] | -0.139 [-0.313, +0.030] | no | -0.134 [-0.274, +0.006] | no | -0.356 [-0.493, -0.200] / -0.396 [-0.597, -0.188] / -0.295 [-0.450, -0.132] |
| R2 | 5-30m | yes | 5650 / 128 | -0.153 [-0.230, -0.078] | -0.174 [-0.264, -0.090] | yes | -0.055 [-0.152, +0.032] | no | -0.111 [-0.217, -0.013] / -0.031 [-0.134, +0.069] / -0.008 [-0.131, +0.117] |
| R2 | 30-120m | yes | 17877 / 127 | -0.213 [-0.259, -0.165] | -0.179 [-0.232, -0.121] | yes | -0.026 [-0.094, +0.037] | no | -0.170 [-0.248, -0.093] / -0.122 [-0.222, -0.033] / +0.071 [-0.011, +0.145] |
| R2 | >=120m | yes | 50423 / 121 | -0.214 [-0.257, -0.164] | -0.189 [-0.240, -0.134] | yes | -0.037 [-0.096, +0.025] | no | -0.239 [-0.292, -0.181] / -0.217 [-0.275, -0.154] / -0.055 [-0.150, +0.035] |
| R3 | <2 | yes | 25940 / 39 | -0.293 [-0.334, -0.241] | -0.283 [-0.337, -0.220] | yes | -0.134 [-0.199, -0.059] | yes | -0.281 [-0.326, -0.221] / -0.283 [-0.333, -0.222] / -0.169 [-0.244, -0.076] |
| R3 | 2-5 | yes | 23685 / 56 | -0.137 [-0.185, -0.087] | -0.145 [-0.192, -0.094] | yes | -0.024 [-0.096, +0.053] | no | -0.197 [-0.263, -0.137] / -0.161 [-0.242, -0.093] / -0.087 [-0.200, +0.013] |
| R3 | 5-10 | yes | 20633 / 49 | -0.104 [-0.156, -0.060] | -0.087 [-0.143, -0.041] | yes | -0.061 [-0.109, -0.010] | yes | -0.084 [-0.151, -0.035] / -0.112 [-0.190, -0.054] / -0.109 [-0.164, -0.045] |
| R3 | 10-20 | yes | 16932 / 40 | -0.073 [-0.124, -0.019] | -0.065 [-0.117, -0.012] | yes | -0.102 [-0.161, -0.050] | yes | -0.049 [-0.120, +0.015] / -0.029 [-0.109, +0.036] / -0.054 [-0.190, +0.030] |
| R3 | >=20 | yes | 20837 / 32 | -0.086 [-0.137, -0.037] | -0.071 [-0.123, -0.015] | yes | -0.071 [-0.137, -0.006] | yes | -0.145 [-0.187, -0.028] / -0.155 [-0.252, -0.043] / -0.130 [-0.250, -0.031] |
| R4 | 30-50 | yes | 75682 / 122 | -0.192 [-0.232, -0.152] | -0.147 [-0.185, -0.107] | yes | -0.015 [-0.070, +0.036] | no | -0.215 [-0.272, -0.154] / -0.172 [-0.229, -0.113] / -0.003 [-0.094, +0.083] |
| R4 | 50-100 | yes | 26324 / 39 | -0.252 [-0.302, -0.200] | -0.250 [-0.306, -0.188] | yes | -0.067 [-0.151, +0.013] | no | -0.212 [-0.278, -0.140] / -0.164 [-0.255, -0.086] / +0.013 [-0.095, +0.100] |
| R4 | 100+ | thin | 6021 / 6 | -0.166 [-0.223, -0.078] | -0.182 [-0.276, -0.050] | yes | -0.098 [-0.203, +0.011] | no | -0.151 [-0.236, -0.014] / -0.175 [-0.266, -0.040] / -0.074 [-0.226, +0.046] |
| R5 | 2020 | yes | 54486 / 88 | -0.185 [-0.224, -0.140] | -0.150 [-0.190, -0.108] | yes | -0.006 [-0.063, +0.051] | no | NA / NA / NA |
| R5 | 2021 | yes | 20365 / 30 | -0.167 [-0.213, -0.111] | -0.139 [-0.198, -0.075] | yes | -0.031 [-0.118, +0.055] | no | NA / NA / NA |
| R5 | 2022 | yes | 33176 / 48 | -0.246 [-0.302, -0.175] | -0.224 [-0.284, -0.149] | yes | -0.069 [-0.153, +0.016] | no | NA / NA / NA |
| R6 | low | yes | 35206 / 63 | -0.225 [-0.283, -0.169] | -0.194 [-0.248, -0.138] | yes | +0.009 [-0.065, +0.083] | no | -0.242 [-0.323, -0.127] / -0.186 [-0.281, -0.089] / -0.036 [-0.210, +0.084] |
| R6 | mid | yes | 33319 / 71 | -0.260 [-0.305, -0.201] | -0.215 [-0.267, -0.152] | yes | -0.036 [-0.123, +0.044] | no | -0.196 [-0.247, -0.142] / -0.160 [-0.211, -0.106] / -0.026 [-0.098, +0.037] |
| R6 | high | yes | 39502 / 73 | -0.138 [-0.179, -0.091] | -0.115 [-0.159, -0.073] | yes | -0.038 [-0.095, +0.017] | no | -0.211 [-0.294, -0.120] / -0.208 [-0.295, -0.116] / +0.022 [-0.105, +0.120] |
| R7 | XNAS primary | yes | 79417 / 118 | -0.204 [-0.235, -0.169] | -0.175 [-0.209, -0.138] | yes | -0.013 [-0.057, +0.032] | no | -0.187 [-0.229, -0.140] / -0.167 [-0.214, -0.120] / -0.033 [-0.098, +0.030] |
| R7 | other primary | yes | 28610 / 45 | -0.198 [-0.274, -0.115] | -0.172 [-0.246, -0.096] | yes | -0.071 [-0.181, +0.038] | no | -0.345 [-0.481, -0.147] / -0.249 [-0.349, -0.082] / +0.103 [-0.077, +0.238] |
| R8a | low | yes | 84831 / 162 | -0.195 [-0.228, -0.162] | -0.165 [-0.199, -0.132] | yes | -0.026 [-0.073, +0.017] | no | -0.198 [-0.246, -0.152] / -0.170 [-0.215, -0.124] / -0.004 [-0.067, +0.052] |
| R8a | mid | yes | 20104 / 156 | -0.241 [-0.287, -0.185] | -0.205 [-0.262, -0.140] | yes | -0.056 [-0.128, +0.015] | no | -0.247 [-0.303, -0.184] / -0.225 [-0.286, -0.150] / -0.074 [-0.201, +0.080] |
| R8a | high | yes | 3002 / 85 | -0.242 [-0.321, -0.151] | -0.211 [-0.310, -0.100] | yes | -0.099 [-0.187, -0.011] | yes | -0.218 [-0.357, -0.060] / -0.194 [-0.350, -0.024] / -0.199 [-0.357, +0.101] |
| R8b | low | yes | 19502 / 137 | -0.262 [-0.319, -0.199] | -0.207 [-0.264, -0.149] | yes | -0.002 [-0.082, +0.082] | no | -0.296 [-0.369, -0.205] / -0.245 [-0.332, -0.142] / +0.031 [-0.150, +0.165] |
| R8b | mid | yes | 43441 / 160 | -0.204 [-0.243, -0.164] | -0.170 [-0.214, -0.126] | yes | -0.034 [-0.092, +0.022] | no | -0.232 [-0.294, -0.166] / -0.193 [-0.254, -0.131] / -0.018 [-0.105, +0.062] |
| R8b | high | yes | 44978 / 163 | -0.171 [-0.204, -0.138] | -0.151 [-0.187, -0.116] | yes | -0.033 [-0.080, +0.012] | no | -0.146 [-0.186, -0.107] / -0.123 [-0.162, -0.085] / -0.011 [-0.073, +0.044] |
| R9 | no halt known today | yes | 99543 / 161 | -0.206 [-0.240, -0.171] | -0.171 [-0.205, -0.136] | yes | -0.024 [-0.068, +0.022] | no | -0.208 [-0.252, -0.160] / -0.179 [-0.224, -0.132] / -0.004 [-0.069, +0.060] |
| R9 | earlier halt (incl. inside a halt) | yes | 8118 / 22 | -0.162 [-0.276, -0.044] | -0.153 [-0.251, -0.057] | yes | -0.039 [-0.180, +0.092] | no | -0.161 [-0.217, -0.091] / -0.117 [-0.230, -0.044] / -0.152 [-0.324, -0.050] |
| R9 | within 5 min after a reopen | yes | 366 / 21 | -0.288 [-0.464, -0.086] | -0.405 [-0.625, -0.074] | yes | -0.492 [-0.720, -0.207] | yes | -0.323 [-0.572, -0.071] / -0.514 [-1.000, +0.144] / -0.314 [-0.670, -0.119] |
| R10a | first-seen ticker | yes | 29966 / 55 | -0.177 [-0.237, -0.113] | -0.155 [-0.216, -0.098] | yes | -0.045 [-0.140, +0.043] | no | -0.190 [-0.277, -0.101] / -0.164 [-0.255, -0.080] / +0.008 [-0.179, +0.151] |
| R10a | repeat ticker | yes | 78061 / 114 | -0.217 [-0.252, -0.176] | -0.181 [-0.220, -0.139] | yes | -0.020 [-0.069, +0.031] | no | -0.204 [-0.250, -0.155] / -0.175 [-0.226, -0.127] / -0.014 [-0.082, +0.052] |
| R10b | not ETH-dominant | yes | 105071 / 159 | -0.202 [-0.235, -0.169] | -0.169 [-0.203, -0.135] | yes | -0.029 [-0.074, +0.014] | no | -0.207 [-0.250, -0.162] / -0.178 [-0.224, -0.131] / -0.009 [-0.074, +0.054] |
| R10b | ETH-dominant t0 | thin | 2956 / 4 | -0.244 [-0.293, -0.042] | -0.232 [-0.406, -0.039] | yes | -0.021 [-0.124, +0.388] | no | -0.090 [-0.186, +0.020] / -0.070 [-0.196, +0.018] / -0.406 [-0.476, -0.388] |


Across the 35 eligible develop levels with an estimate: the gradient survives matching on traded dollars in 34 and survives in absolute dollars in 8. Across the 32 eligible levels estimable in 2023: matched 28, absolute 7. Pooled values are in section 0 item 4 and section 3.


## 8. Controls

### 8.1 Negative: cross-day derangement placebo (chart `08_placebo_pooled.html`)

Each develop row receives the heaviness (S4, S6) or the path-size state (S5: `path_x_g`, `path_g`, `flow_g` together) of a different event-day, rank-matched within the day; outcomes, strata and regime labels stay with the row. **Pre-registered pairing = a different day of the same ticker.** Because the frozen lists hold few repeated tickers (most tickers have a single event-day in 2020-23), donors exist for only a small share of rows (rows without a donor are in neither arm), so that placebo is thin; I added, as an extra and labelled as such, the pairing with a different ticker's day. 10 draws each, B = 200 (the same-ticker pairs are the same in every draw when a ticker has exactly two event-days, so those draws coincide).

| statistic | pairing | real pooled develop | placebo pooled (mean over draws) | mean placebo 95% CI | arm sizes (heavy-high / empty-low) | develop rows without donor | share of regime tests with p_boot < 0.10 |
|---|---|---|---|---|---|---|---|
| S4 | same_ticker | +0.153 | -0.017 (draws -0.017 to -0.017) | -0.082 to +0.012 | 114 / 2629 | 42123 | 0% of 80 draws-x-tests |
| S4 | cross_ticker | +0.153 | +0.001 (draws -0.013 to +0.029) | -0.024 to +0.029 | 3122 / 19445 | 0 | 8% of 110 draws-x-tests |
| S5 | same_ticker | -0.203 | +0.023 (draws +0.023 to +0.023) | -0.061 to +0.094 | 5444 / 5740 | 91430 | 9% of 110 draws-x-tests |
| S5 | cross_ticker | -0.203 | +0.001 (draws -0.032 to +0.021) | -0.029 to +0.030 | 40170 / 36724 | 0 | 10% of 110 draws-x-tests |
| S5_matched | same_ticker | -0.170 | +0.004 (draws +0.004 to +0.004) | -0.075 to +0.083 | 5444 / 5740 | 91430 | 18% of 110 draws-x-tests |
| S5_matched | cross_ticker | -0.170 | +0.006 (draws -0.028 to +0.025) | -0.025 to +0.038 | 40170 / 36724 | 0 | 13% of 110 draws-x-tests |
| S5_abs | same_ticker | -0.027 | +0.020 (draws +0.020 to +0.020) | -0.061 to +0.097 | 4673 / 7194 | 91430 | 9% of 110 draws-x-tests |
| S5_abs | cross_ticker | -0.027 | +0.001 (draws -0.045 to +0.047) | -0.044 to +0.045 | 24763 / 48288 | 0 | 15% of 110 draws-x-tests |
| S6 | same_ticker | -0.200 | +0.030 (draws +0.030 to +0.030) | -0.180 to +0.497 | 78 / 1357 | 20791 | 30% of 100 draws-x-tests |
| S6 | cross_ticker | -0.200 | -0.023 (draws -0.076 to +0.053) | -0.096 to +0.051 | 1266 / 9193 | 0 | 15% of 110 draws-x-tests |


The study's own placebo (heaviness of the same level 900 s earlier), the one that did not discriminate in the committed report, through the same split (B = 1000):

| statistic | pooled develop placebo (900 s earlier) | arm sizes |
|---|---|---|
| S4 | +0.208 [+0.127, +0.285] | 823 / 30238 |
| S6 | -0.251 [-0.293, -0.197] | 421 / 14962 |


900 s placebo: 5 of 22 estimable regime tests have p_boot < 0.10 (S4: 4 of 11; S6: 1 of 11). Per-level placebo tables: `controls_B_placebo_levels.csv`, `controls_B_placebo900_levels.csv`.


### 8.2 Positive controls (chart `10_positive_controls.html`)

(a) Spearman between resting dollars at the level and Nasdaq print dollars at the exact price in the 60 s after contact: positive in 37 of 37 regime levels (develop; occupied levels), range +0.013 to +0.622; in 2023 35 of 35, range +0.238 to +0.620. (b) time to break against H1 (occupied levels): positive in 36 of 37 develop levels and 32 of 34 in 2023. Levels where a control is not positive:

| slice | axis | level | control | rho | n | thin |
|---|---|---|---|---|---|---|
| develop | R8a | high | (b) | -0.119 | 225 |  |
| 2023 | R3 | >=20 | (b) | -0.135 | 423 |  |
| 2023 | R10b | ETH-dominant t0 | (b) | -0.035 | 105 | thin |


Per-level values: `controls_B_positive.csv`. No intervals: ranks over thousands of rows; n in the file and on the chart labels.


### 8.3 Null-parameter sweep (charts `09a_sweep_heavy_threshold.html`, `09b_sweep_tail_share.html`)

S4 and S6: heavy threshold tau in {0.25, 0.5, 1, 2, 4, 8} (the declared range). S5: the tail share of the high / low split in {0.2, 0.25, 1/3, 0.4, 0.5} (declared analogue). For each axis the develop level-difference (highest minus lowest ordered level; chosen extremes for nominal axes) is followed across the parameter; 'monotone' = non-strictly monotone over the estimable points; 'sign changes' counts sign flips of the sequence. B = 200 for sweep intervals (`controls_B_sweep_tests.csv`).

| statistic | axis | develop end-level difference across the parameter (ascending) | monotone | sign changes | first -> last |
|---|---|---|---|---|---|
| S4 | R1 | -0.065 ; -0.017 ; +0.100 ; +0.167 ; +0.117 ; +0.038 | no | 1 | -0.065 -> +0.038 |
| S4 | R2 | +0.105 ; +0.160 ; +0.147 ; +0.281 ; +0.305 ; +0.503 | no | 0 | +0.105 -> +0.503 |
| S4 | R3 | -0.127 ; -0.189 ; -0.175 ; -0.205 ; -0.288 ; -0.227 | no | 0 | -0.127 -> -0.227 |
| S4 | R4 | +0.048 ; +0.039 ; +0.042 ; +0.032 ; +0.062 ; -0.037 | no | 1 | +0.048 -> -0.037 |
| S4 | R5 | +0.066 ; +0.101 ; +0.246 ; +0.320 ; +0.379 ; +0.184 | no | 0 | +0.066 -> +0.184 |
| S4 | R6 | -0.016 ; -0.076 ; -0.147 ; -0.242 ; -0.293 ; -0.324 | yes | 0 | -0.016 -> -0.324 |
| S4 | R7 | +0.018 ; +0.079 ; +0.227 ; +0.259 ; +0.205 ; +0.171 | no | 0 | +0.018 -> +0.171 |
| S4 | R8a | +0.153 ; -0.143 ; -0.170 ; -0.205 ; -0.277 ; -0.240 | no | 1 | +0.153 -> -0.240 |
| S4 | R8b | +0.036 ; +0.054 ; +0.179 ; +0.202 ; +0.193 ; +0.208 | no | 0 | +0.036 -> +0.208 |
| S4 | R9 | +0.033 ; +0.086 ; +0.051 ; +0.178 ; +0.209 ; +0.136 | no | 0 | +0.033 -> +0.136 |
| S4 | R10a | +0.030 ; +0.096 ; +0.116 ; +0.139 ; +0.138 ; +0.056 | no | 0 | +0.030 -> +0.056 |
| S4 | R10b | not estimable / fewer than 3 points |  |  |  |
| S6 | R1 | -0.006 ; +0.022 ; -0.222 ; -0.314 ; -0.238 ; -0.205 | no | 2 | -0.006 -> -0.205 |
| S6 | R2 | +0.093 ; +0.072 ; +0.037 ; +0.055 ; +0.222 ; -0.114 | no | 1 | +0.093 -> -0.114 |
| S6 | R3 | -0.108 ; +0.015 ; +0.278 ; +0.843 ; +0.919 ; +0.919 | yes | 1 | -0.108 -> +0.919 |
| S6 | R4 | +0.029 ; -0.026 ; -0.105 ; -0.143 ; -0.100 ; -0.134 | no | 1 | +0.029 -> -0.134 |
| S6 | R5 | +0.025 ; +0.035 ; +0.095 ; +0.228 ; +0.318 ; +0.261 | no | 0 | +0.025 -> +0.261 |
| S6 | R6 | +0.008 ; -0.116 ; -0.163 ; -0.368 ; -0.591 ; -0.904 | yes | 1 | +0.008 -> -0.904 |
| S6 | R7 | +0.063 ; +0.095 ; +0.118 ; +0.138 ; +0.042 ; +0.006 | no | 0 | +0.063 -> +0.006 |
| S6 | R8a | +0.104 ; +0.092 ; -0.022 ; -0.054 ; +0.011 ; +0.024 | no | 2 | +0.104 -> +0.024 |
| S6 | R8b | -0.022 ; -0.003 ; +0.022 ; +0.027 ; +0.158 ; +0.161 | yes | 1 | -0.022 -> +0.161 |
| S6 | R9 | +0.134 ; +0.179 ; +0.128 ; +0.114 ; +0.087 ; NA | no | 0 | +0.134 -> +0.087 |
| S6 | R10a | +0.096 ; +0.091 ; +0.172 ; +0.247 ; +0.130 ; +0.181 | no | 0 | +0.096 -> +0.181 |
| S6 | R10b | not estimable / fewer than 3 points |  |  |  |
| S5 | R1 | -0.076 ; -0.064 ; -0.048 ; -0.026 ; +0.004 | yes | 1 | -0.076 -> +0.004 |
| S5 | R2 | -0.133 ; -0.100 ; -0.028 ; -0.024 ; -0.005 | yes | 0 | -0.133 -> -0.005 |
| S5 | R3 | +0.200 ; +0.204 ; +0.207 ; +0.189 ; +0.180 | no | 0 | +0.200 -> +0.180 |
| S5 | R4 | -0.061 ; -0.061 ; -0.060 ; -0.058 ; -0.059 | no | 0 | -0.061 -> -0.059 |
| S5 | R5 | +0.082 ; +0.081 ; +0.079 ; +0.071 ; +0.075 | no | 0 | +0.082 -> +0.075 |
| S5 | R6 | +0.092 ; +0.085 ; +0.088 ; +0.069 ; +0.060 | no | 0 | +0.092 -> +0.060 |
| S5 | R7 | +0.003 ; +0.006 ; +0.006 ; +0.002 ; +0.002 | no | 0 | +0.003 -> +0.002 |
| S5 | R8a | -0.039 ; -0.050 ; -0.047 ; -0.036 ; -0.034 | no | 0 | -0.039 -> -0.034 |
| S5 | R8b | +0.089 ; +0.096 ; +0.090 ; +0.085 ; +0.074 | no | 0 | +0.089 -> +0.074 |
| S5 | R9 | +0.092 ; +0.134 ; +0.126 ; +0.097 ; +0.063 | no | 0 | +0.092 -> +0.063 |
| S5 | R10a | +0.046 ; +0.040 ; +0.040 ; +0.028 ; +0.018 | yes | 0 | +0.046 -> +0.018 |
| S5 | R10b | not estimable / fewer than 3 points |  |  |  |
| S5_matched | R1 | -0.087 ; -0.083 ; -0.064 ; -0.036 ; -0.004 | yes | 0 | -0.087 -> -0.004 |
| S5_matched | R2 | -0.296 ; -0.185 ; -0.050 ; -0.055 ; -0.002 | no | 0 | -0.296 -> -0.002 |
| S5_matched | R3 | +0.233 ; +0.226 ; +0.212 ; +0.189 ; +0.176 | yes | 0 | +0.233 -> +0.176 |
| S5_matched | R4 | -0.121 ; -0.119 ; -0.103 ; -0.096 ; -0.086 | yes | 0 | -0.121 -> -0.086 |
| S5_matched | R5 | +0.115 ; +0.105 ; +0.086 ; +0.076 ; +0.081 | no | 0 | +0.115 -> +0.081 |
| S5_matched | R6 | +0.093 ; +0.082 ; +0.079 ; +0.061 ; +0.049 | yes | 0 | +0.093 -> +0.049 |
| S5_matched | R7 | +0.008 ; +0.007 ; +0.002 ; +0.006 ; +0.009 | no | 0 | +0.008 -> +0.009 |
| S5_matched | R8a | -0.042 ; -0.053 ; -0.046 ; -0.035 ; -0.031 | no | 0 | -0.042 -> -0.031 |
| S5_matched | R8b | +0.058 ; +0.059 ; +0.056 ; +0.051 ; +0.044 | no | 0 | +0.058 -> +0.044 |
| S5_matched | R9 | +0.675 ; +0.409 ; +0.252 ; +0.192 ; +0.150 | yes | 0 | +0.675 -> +0.150 |
| S5_matched | R10a | +0.031 ; +0.027 ; +0.026 ; +0.018 ; +0.010 | yes | 0 | +0.031 -> +0.010 |
| S5_matched | R10b | not estimable / fewer than 3 points |  |  |  |
| S5_abs | R1 | +0.016 ; +0.022 ; +0.003 ; +0.006 ; +0.005 | no | 0 | +0.016 -> +0.005 |
| S5_abs | R2 | +0.095 ; +0.130 ; +0.097 ; +0.065 ; +0.060 | no | 0 | +0.095 -> +0.060 |
| S5_abs | R3 | +0.119 ; +0.098 ; +0.063 ; +0.040 ; +0.036 | yes | 0 | +0.119 -> +0.036 |
| S5_abs | R4 | -0.063 ; -0.058 ; -0.052 ; -0.034 ; -0.024 | yes | 0 | -0.063 -> -0.024 |
| S5_abs | R5 | +0.092 ; +0.084 ; +0.063 ; +0.049 ; +0.043 | yes | 0 | +0.092 -> +0.043 |
| S5_abs | R6 | -0.013 ; -0.025 ; -0.047 ; -0.048 ; -0.044 | no | 0 | -0.013 -> -0.044 |
| S5_abs | R7 | +0.081 ; +0.075 ; +0.058 ; +0.046 ; +0.044 | yes | 0 | +0.081 -> +0.044 |
| S5_abs | R8a | -0.104 ; -0.085 ; -0.073 ; -0.061 ; -0.054 | yes | 0 | -0.104 -> -0.054 |
| S5_abs | R8b | +0.002 ; -0.017 ; -0.031 ; -0.036 ; -0.037 | yes | 1 | +0.002 -> -0.037 |
| S5_abs | R9 | +0.456 ; +0.456 ; +0.468 ; +0.401 ; +0.328 | no | 0 | +0.456 -> +0.328 |
| S5_abs | R10a | +0.033 ; +0.022 ; +0.025 ; +0.032 ; +0.028 | no | 0 | +0.033 -> +0.028 |
| S5_abs | R10b | not estimable / fewer than 3 points |  |  |  |


19 of 55 axis x statistic sequences are monotone. Per-level sweep estimates: `controls_B_sweep_levels.csv`.

### 8.4 Blindness: ticker-block label permutation (chart `11_blindness_p_distribution.html`)

Permutation: a random cyclic derangement of tickers; each ticker takes the label profile of the next; event-day k takes donor event-day k mod m; a time-varying sequence is resampled onto the receiving rows by normalized rank and circularly shifted at random (breaking time-of-day alignment); event-level labels are the donor event-day's. (1) 500 permutations of the real develop sample give `p_perm_dev` (section 5.3). (2) Calibration: 40 permuted-label worlds through the full bootstrap test (B = 200) give 1320 estimable tests: share with p_boot < 0.10 = **0.137** (expected 0.10 if calibrated; per-world range 0.03 to 0.33); by statistic S4 0.148, S5 0.127, S6 0.136; by kind ordinal 0.101, nominal 0.200. (3) Permutation p in 10 shuffled worlds (200 permutations each, 330 tests): share with p_perm < 0.10 = 0.079 (rho statistic) and 0.127 (magnitude companion). Mean |rho| under the null for a 3-level ordinal axis is about 0.65 (`b_perm_real.csv`, null_mean), so a 3-level rho of 1 is expected by chance in about a third of label shuffles.

## 9. Every configuration tried

- Statistics: S4, S5 (i, ii, iii), S6; S6 matched in the S4 strata (pooled sensitivity only). Heavy threshold H1 >= 1 for the tests; tau sweep 0.25-8 (S4, S6); S5 tail share 0.2-0.5. Slices: 2020-22, 2023; first-seen subsets. Placebos: same-ticker cross-day, cross-ticker cross-day (extra), the study's 900 s placebo. p-values: bootstrap (pre-registered), permutation of rho / |diff| / range, permutation of the end-level difference (companion). Permutations 500; calibration worlds 40 (bootstrap) and 10 (permutation, 200 perms). Two B values: 1000 (tests, 900 s placebo) and 200 (placebo, sweep, calibration). Nothing was selected as best; no axis, level or statistic was added after an outcome was read. One deviation from the plan: the S4 / S6 placebo pairing draws donors from develop and check rows of the same ticker (the plan said 'a different day of the same ticker'; this widens the donor pool across slices, which is the only way to get more same-ticker donors without reading anything new). The same-ticker donor share remained small.

## 10. Limitations

- **One venue**: Nasdaq is about a quarter of consolidated prints; 'empty' is empty on Nasdaq. Event-level labels (R4, R5, R7, R10a, R10b) are hindsight; R4 and R10b encode the day's own outcome. Archive selection (A13). The study's sample selection (tight spread, Nasdaq at the touch) conditions every number.
- **Few levels, discrete statistic**: 3-level and 2-level Spearman values are coarse; the bootstrap p measures reproducibility of the ordering, the permutation p measures the rarity of the ordering. A trend across 3 levels cannot have a permutation p below about 0.17 whatever the data (section 8.4).
- **Selection of extremes on develop** for nominal axes with 3 levels (R5, R9): the CI is conditional on the chosen pair; the permutation p accounts for the choice.
- **Thin cells**: R9 'within 5 min after a reopen' has 21 develop tickers for S5 and fewer than 5 heavy contacts per stratum for S4 / S6 (not estimable); first-seen cells in 2023 are sign-check only everywhere; R3 and R6 first-seen cells are thin in develop.
- **Dependence**: samples overlap in time; the ticker bootstrap handles dependence within a ticker, not across tickers on the same day; pooled point estimates weight active tickers. Several levels share tickers, which the common-random-number bootstrap respects.
- **Same-ticker placebo is thin** (section 8.1). The cross-ticker placebo breaks the ticker-level baseline as well as the state, so it is a weaker control than the pre-registered one would be with enough repeats.
- **S5 contrasts** use fixed pooled-develop tercile cut points, so a regime level in which ask size in the way is generally smaller or larger has unequal arm sizes; the arm counts are in the level tables and `levels_B.csv`.
- **Event-day coverage**: AMC 2020-11-09, RWT 2020-04-07 and SNDL 2021-11-12 have no tape and no rows.

## 11. What this does NOT show, and options for Cooper (options, not verdicts)

- It does not show that heaviness or ask size in the way *causes* anything, that any regime is tradable, or anything about the short side or 2024 / 2025. It does not clear the 71 bp / 2.5 cent stack (no return is measured here).
- It does not test the heterogeneity of the S1-S3 resting-order statistics (agent A) or pool the 72 tests (the coordinator).

Decisions that belong to Cooper (options):
1. **R5 (year) check:** the 2023 slice has a single level, so clause (b) cannot be met for R5 by construction. Option A: leave it 'not replicated' by rule. Option B: define the check as 2023 against the develop extreme levels (a new, separately logged contrast). Option C: drop R5 from the family going forward and record why.
2. **Spearman on 3 levels:** its bootstrap p and permutation p disagree because the statistic takes five values. Option A: pool the pre-registered `p_boot_dev` as is. Option B: pool `p_perm_mag_dev` (selection-aware, magnitude-aware) as the family p, declared before the pooling. Option C: report both and let the BH step run on each.
3. **R10b ETH-dominant:** 4 develop tickers, so three of the 36 tests are not estimable (structural, not a finding). Option: keep the 3 rows as 'not estimable' in the 72 family count (done here), or document a family of 69.
4. **Same-ticker placebo is thin.** Option A: accept the cross-ticker extra as the working negative control. Option B: build more event-days for repeat tickers in the level-crossings pipeline (needs new MBO builds; a separate, logged task).
5. **The S5 reach gradient:** it is nearly unchanged by matching on traded dollars and is close to zero in absolute dollars with no denominator. Per the decisions note (D-D) the missing controls were the evidence that would reopen the reach question; The measurement shows the contrast present when ask size is taken relative to last-minute traded dollars (also within traded-dollar deciles) and absent in most levels when taken in absolute dollars; it does not identify why. Whether that reopens anything is Cooper's call; any use would need its own pre-registered, controlled test.

## 12. Chart index (contract)

| # | file | question | encoding | n shown | looks like this if wrong |
|---|---|---|---|---|---|
| 01-05 | `charts_B/0N_forest_<stat>.html` | Does each statistic differ across regime levels? | dot + 95% CI per level, develop and 2023, x = thin level | rows / tickers per level on the axis label and hover | all dots on one vertical line (no heterogeneity) |
| 06 | `06_s5_three_versions.html` | Does the reach gradient survive the controls, level by level? | three dots + CI per level | rows / tickers per level | (ii) and (iii) collapse to zero in every level if the gradient were an activity proxy |
| 07 | `07_p_boot_vs_p_perm.html` | Do the two p-values agree? | scatter, log axes | test count in the caption | points on the diagonal |
| 08 | `08_placebo_pooled.html` | Does a cross-day state pairing remove the pooled difference? | box + every draw vs the real pooled value | arm sizes in section 8.1 | placebo equals real |
| 09a/b | `09a_sweep_heavy_threshold.html`, `09b_sweep_tail_share.html` | Does a regime finding move monotonically with the heavy threshold? | line per axis across the parameter | arm n on hover | lines flat or erratic |
| 10 | `10_positive_controls.html` | Does resting size predict prints and time-to-break in every level? | rho per level | n on the label | rho near zero or negative |
| 11 | `11_blindness_p_distribution.html` | Is p_boot calibrated under permuted labels? | histogram | n tests in the legend | mass piled below 0.10 under shuffled labels |


Each chart: Plotly standalone HTML with a shared offline `plotly.min.js`, caption with sample, filters and config hash, intervals shown, no smoothing, no dual axes, outliers not clipped. Colours: Okabe-Ito, at most 3 slots per chart, except the sweep charts 09a / 09b which draw one line per axis (12 colours, hover names the axis; deviation from the 4-slot habit, recorded here; palette validator not run, no adjacent-pair claim). PNG kaleido render: all charts rendered (`charts_B/png/`).

## 13. Reproduction and runtimes (shared machine, at most 2 workers)

```
cd "E:/Trading Research/research/databento_mbo/regimes"      # PYTHONPATH=E:/Trading Research ; python = E:/Trading Research/.venv/Scripts/python.exe
python b_data.py            # join + cache (21 s)
python b_reconcile.py       # pooled reconciliation, exit 1 on a miss (10 s)
python b_tests.py           # 36 tests + extras + levels (26 s)
python b_perm.py real 500   # p_perm (about 90 s) ; python b_perm.py calib_boot 40 (20 s) ; python b_perm.py calib_perm 10 (about 6 min)
python b_controls.py placebo 10 (17 s) ; positive (3 s) ; sweep (28 s)
python b_report.py          # CSVs, charts, this report
```
Files: `research/databento_mbo/regimes/b_{data,engine,samples,reconcile,tests,perm,controls,charts,report}.py`; `results/databento_mbo/regimes/{b_PLAN.md,REPORT_B.md}`; artifacts `tests_B.csv`, `tests_B_extra.csv`, `levels_B.csv`, `controls_B_*.csv`, `b_*.json|csv`; charts `charts_B/`.
