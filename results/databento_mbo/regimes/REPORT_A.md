# Regime re-read of the resting-order study (agent A, stage 2): S1, S2, S3 across 12 regime axes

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

| stat | axis | slice | rows entering the statistic's population | of which unlabelled (excluded) | share |
|---|---|---|---|---|---|
| S1 | R2_time_since_tau | develop_2020_22 | 136,597 | 21,885 | 16.0% |
| S1 | R2_time_since_tau | check_2023 | 42,073 | 4,076 | 9.7% |
| S2 | R2_time_since_tau | develop_2020_22 | 5,523 | 1,206 | 21.8% |
| S2 | R2_time_since_tau | check_2023 | 3,901 | 499 | 12.8% |
| S3 | R2_time_since_tau | develop_2020_22 | 282,253 | 48,419 | 17.2% |
| S3 | R2_time_since_tau | check_2023 | 76,733 | 6,949 | 9.1% |

## 3. Reconciliation to the committed report (done before any split; all met)

Sources: per-event npz caches of the study (VERSION 2) re-extracted by `a_extract.py`; the study's own `stratified_diff`, `q3._fit` and tables used as the comparator. The S1 contrast is checked on all 42 age x distance cells of `RTH_2way_age_x_dist_vol.csv` (rates, rows and tickers equal); S2 on the report 5.2 standardised headline and its cell table; S3 on the section 5.4c robustness cells (both my sufficient-statistics solver and `q3._fit` itself); the first-fill-at-touch control on the report's 99.6-99.7%.

| item | committed target | recomputed | tolerance | met |
|---|---|---|---|---|
| S1 cells age x dist (q1_stage2): max abs rate diff in pp over 42 cells (rows and tickers equal in all) | 0.0000 | 0.0000 | 0.005 | yes |
| S1 pooled contrast young - aged at dist [0,0.5), q1_stage2 (pp) | 37.9248 | 37.9248 | 0.005 | yes |
| S1 cells age x dist (q1_stage3): max abs rate diff in pp over 42 cells (rows and tickers equal in all) | 0.0000 | 0.0000 | 0.005 | yes |
| S1 pooled contrast young - aged at dist [0,0.5), q1_stage3 (pp) | 33.6727 | 33.6727 | 0.005 | yes |
| S2 all-distance standardised approaching-flat (q1_stage2) pp | 0.9500 | 0.9547 | 0.01 | yes |
| S2 all-distance n rows (q1_stage2) | 291654.0000 | 291654.0000 | 0.5 | yes |
| S2 all-distance CI lo (q1_stage2) | 0.6400 | 0.6386 | 0.05 | yes |
| S2 all-distance CI hi (q1_stage2) | 1.2800 | 1.2760 | 0.05 | yes |
| S2 all-distance standardised approaching-flat (q1_stage3) pp | 0.6200 | 0.6168 | 0.01 | yes |
| S2 all-distance n rows (q1_stage3) | 70701.0000 | 70701.0000 | 0.5 | yes |
| S2 all-distance CI lo (q1_stage3) | 0.1600 | 0.1623 | 0.05 | yes |
| S2 all-distance CI hi (q1_stage3) | 1.2000 | 1.1972 | 0.05 | yes |
| S2 cell large, dist [0,0.5), approaching, 2020-22 pull %  | 5.5000 | 5.5000 | 0.05 | yes |
| S2 cell large, dist [0,0.5), flat, 2020-22 pull %  | 4.3000 | 4.3000 | 0.05 | yes |
| S2 cell large, dist [0,0.5), receding, 2020-22 pull %  | 18.7000 | 18.7000 | 0.05 | yes |
| S3 bid<0.5 aged raw slice 0 coef | -7.3100 | -7.3103 | 0.02 | yes |
| S3 n snapshots raw slice 0 | 282253.0000 | 282253.0000 | 0.0 | yes |
| S3 tickers raw slice 0 | 254.0000 | 254.0000 | 0.0 | yes |
| S3 my-bootstrap CI lo raw slice 0 | -10.4400 | -10.6792 | 0.3 | yes |
| S3 my-bootstrap CI hi raw slice 0 | -4.5200 | -4.5971 | 0.3 | yes |
| S3 bid<0.5 aged win slice 0 coef | -4.2900 | -4.2931 | 0.02 | yes |
| S3 n snapshots win slice 0 | 282253.0000 | 282253.0000 | 0.0 | yes |
| S3 tickers win slice 0 | 254.0000 | 254.0000 | 0.0 | yes |
| S3 my-bootstrap CI lo win slice 0 | -5.1000 | -5.2285 | 0.3 | yes |
| S3 my-bootstrap CI hi win slice 0 | -3.3900 | -3.4112 | 0.3 | yes |
| S3 q3._fit raw slice 0 coef | -7.3100 | -7.3103 | 0.02 | yes |
| S3 q3._fit CI lo raw slice 0 | -10.4400 | -10.4398 | 0.05 | yes |
| S3 q3._fit CI hi raw slice 0 | -4.5200 | -4.5202 | 0.05 | yes |
| S3 q3._fit win slice 0 coef | -4.2900 | -4.2931 | 0.02 | yes |
| S3 q3._fit CI lo win slice 0 | -5.1000 | -5.0986 | 0.05 | yes |
| S3 q3._fit CI hi win slice 0 | -3.3900 | -3.3923 | 0.05 | yes |
| S3 bid<0.5 aged raw slice 1 coef | -4.6100 | -4.6086 | 0.02 | yes |
| S3 n snapshots raw slice 1 | 76733.0000 | 76733.0000 | 0.0 | yes |
| S3 tickers raw slice 1 | 110.0000 | 110.0000 | 0.0 | yes |
| S3 my-bootstrap CI lo raw slice 1 | -6.2500 | -6.3183 | 0.3 | yes |
| S3 my-bootstrap CI hi raw slice 1 | -2.8000 | -3.0361 | 0.3 | yes |
| S3 bid<0.5 aged win slice 1 coef | -4.1300 | -4.1331 | 0.02 | yes |
| S3 n snapshots win slice 1 | 76733.0000 | 76733.0000 | 0.0 | yes |
| S3 tickers win slice 1 | 110.0000 | 110.0000 | 0.0 | yes |
| S3 my-bootstrap CI lo win slice 1 | -5.5800 | -5.5812 | 0.3 | yes |
| S3 my-bootstrap CI hi win slice 1 | -2.5400 | -2.7968 | 0.3 | yes |
| S3 q3._fit raw slice 1 coef | -4.6100 | -4.6086 | 0.02 | yes |
| S3 q3._fit CI lo raw slice 1 | -6.2500 | -6.2476 | 0.05 | yes |
| S3 q3._fit CI hi raw slice 1 | -2.8000 | -2.7993 | 0.05 | yes |
| S3 q3._fit win slice 1 coef | -4.1300 | -4.1331 | 0.02 | yes |
| S3 q3._fit CI lo win slice 1 | -5.5800 | -5.5824 | 0.05 | yes |
| S3 q3._fit CI hi win slice 1 | -2.5400 | -2.5369 | 0.05 | yes |
| first fill at own touch share, slice 0 | 0.9965 | 0.9963 | 0.0035 | yes |
| first fill at own touch share, slice 1 | 0.9965 | 0.9971 | 0.0035 | yes |

Pooled values on this population (no regime split; these are the reference rows of every forest chart):

| stat | population | slice | pooled estimate [95% CI] | rows | event-days | tickers |
|---|---|---|---|---|---|---|
| S1 | REGULAR_SESSION | develop_2020_22 | 37.92 [35.53, 40.24] | 136,597 | 296 | 257 |
| S1 | REGULAR_SESSION | check_2023 | 33.67 [31.08, 36.06] | 42,073 | 119 | 111 |
| S2 | REGULAR_SESSION | develop_2020_22 | 0.59 [-2.66, 3.60] | 5,523 | 251 | 224 |
| S2 | REGULAR_SESSION | check_2023 | -2.28 [-3.91, -0.34] | 3,901 | 97 | 90 |
| S3 | REGULAR_SESSION | develop_2020_22 | -4.29 [-5.23, -3.41] | 282,253 | 293 | 254 |
| S3 | REGULAR_SESSION | check_2023 | -4.13 [-5.58, -2.80] | 76,733 | 118 | 110 |
| S1 | ALL_PHASES | develop_2020_22 | 37.00 [34.78, 39.29] | 154,565 | 297 | 257 |
| S1 | ALL_PHASES | check_2023 | 31.76 [29.25, 34.24] | 55,377 | 119 | 111 |
| S2 | ALL_PHASES | develop_2020_22 | 0.69 [-1.81, 2.95] | 6,927 | 265 | 234 |
| S2 | ALL_PHASES | check_2023 | -2.10 [-4.01, 0.26] | 4,218 | 101 | 94 |
| S3 | ALL_PHASES | develop_2020_22 | -4.58 [-5.47, -3.73] | 333,797 | 293 | 254 |
| S3 | ALL_PHASES | check_2023 | -4.72 [-6.22, -3.16] | 105,204 | 118 | 110 |

The S2 headline of the report (+0.95 pp, 2020-22) standardises over phase and all distances >= 0 (n 291,654); the pre-registered statistic restricts to within 0.5 sigma-minutes, which leaves 648 approaching and 4,875 flat large rows in 2020-22 (170 / 212 tickers). Same direction as the report's cell table (5.5% vs 4.3%), standardised pooled +0.59 pp.

## 4. Definitions used (labels as built, rulings applied)

Labels from stage 1 (`LABELS.md`, label version 1) joined on `(ticker, date, snap)` to per-order rows and to snapshots. Rulings of `STAGE2_BRIEF.md` applied: R9 is the causal `r9_halt` with "inside a halt" folded into the second level; `r9_halt_dayflag` is a sensitivity only (not counted); R8b is the study's own 300 s sigma; R10b from the catalog copy; thin levels (< 20 develop tickers) sign-check only. Operationalisation added in the plan before any outcome: a level is also sign-check only for a statistic if its statistic cell has < 20 develop tickers in the smaller arm (a level can have 150 tickers and 8 with large approaching orders). Ticker-cluster bootstrap B = 2000 (seed 20261217 develop, 20261218 check), tickers resampled from the whole slice so cross-level dependence is kept; p = min(1, (2c + 1) / (B + 1)), c = min(#boot <= 0, #boot >= 0), **floor 1/2001 = 0.0005**. Ordinal trend with exactly two eligible levels is flagged degenerate; < 2 eligible levels is not testable (the coordinator should treat p = 1). Winsorization cut points are each slice's pooled regular-session values, fixed for all levels and axes.

## 5. The 36 tests

(Estimates in rho for ordinal axes, pp or bp for nominal axes. Develop interval of a nominal test is optimistic: the extreme pair was chosen on the same data. n columns are the rows / event-days / tickers entering the eligible levels. Charts: `charts_A/a04_tests_ordinal_rho.html`, `charts_A/a05_tests_nominal_extreme_difference.html`.)

| stat | axis | kind | eligible develop levels | develop trend (rho) / extreme difference (pp or bp) [95% CI] | p_boot (B=2000, floor 0.0005) | p_perm (K=100) | dev rows | dev event-days | dev tickers | 2023 value [95% CI] | 2023 rows | 2023 tickers | first-seen dev sign | first-seen 2023 sign | (b) 2023 same sign and CI excludes 0 | (c) first-seen dev sign holds |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S1 | R1_session_phase | ordinal | pre / open / mid / late | 0.40 [0.20, 1.00] | 0.0005 | 0.802 | 154565 | 297 | 257 | 0.20 [0.20, 0.80] | 55377 | 111 | + | + | yes | yes |
| S2 | R1_session_phase | ordinal | pre / open / mid / late | -0.40 [-1.00, -0.20] | 0.0255 | 0.792 | 6927 | 265 | 234 | -0.80 [-1.00, -0.20] | 4218 | 94 | - | - | yes | yes |
| S3 | R1_session_phase | ordinal | pre / open / mid / late | 0.80 [-0.20, 1.00] | 0.0935 | 0.297 | 333797 | 293 | 254 | 0.60 [-0.80, 1.00] | 105204 | 110 | + | + | no | yes |
| S1 | R2_time_since_tau | ordinal | <5m / 5-30m / 30-120m / >=120m | -0.40 [-1.00, 0.00] | 0.2154 | 1.000 | 114712 | 289 | 251 | -1.00 [-1.00, 0.40] | 37997 | 106 | - | - | no | yes |
| S2 | R2_time_since_tau | ordinal | 5-30m / 30-120m / >=120m | -0.50 [-1.00, 0.50] | 0.2074 | 1.000 | 4005 | 220 | 198 | -1.00 [-1.00, 1.00] | 3231 | 83 | - | - | no | yes |
| S3 | R2_time_since_tau | ordinal | <5m / 5-30m / 30-120m / >=120m | -0.80 [-1.00, 0.40] | 0.1974 | 0.297 | 233834 | 286 | 248 | -0.40 [-1.00, 0.80] | 69784 | 106 | - | + | no | yes |
| S1 | R3_price_bucket | ordinal | <2 / 2-5 / 5-10 / 10-20 / >=20 | 1.00 [0.70, 1.00] | 0.0005 | 0.030 | 136597 | 296 | 257 | 0.70 [-0.50, 1.00] | 42073 | 111 | + | + | no | yes |
| S2 | R3_price_bucket | ordinal | <2 / 2-5 / 5-10 / 10-20 / >=20 | 0.20 [-0.80, 0.70] | 0.4473 | 0.851 | 5523 | 251 | 224 | 0.80 [-0.40, 1.00] | 2662 | 86 | - | - | no | no |
| S3 | R3_price_bucket | ordinal | <2 / 2-5 / 5-10 / 10-20 / >=20 | 0.90 [0.40, 1.00] | 0.0035 | 0.139 | 282253 | 293 | 254 | 0.20 [-0.50, 0.90] | 76733 | 110 | + | n/a | no | yes |
| S1 | R4_momentum_bucket | ordinal | 30-50 / 50-100 / 100+ | -1.00 [-1.00, -0.50] | 0.0195 | 0.426 | 136597 | 296 | 257 | -1.00 [-1.00, 1.00] | 42073 | 111 | - | - | no | yes |
| S2 | R4_momentum_bucket | ordinal | 30-50 / 50-100 / 100+ | 0.50 [-1.00, 1.00] | 0.4203 | 1.000 | 5523 | 251 | 224 | 0.50 [-1.00, 1.00] | 3901 | 90 | - | - | no | no |
| S3 | R4_momentum_bucket | ordinal | 30-50 / 50-100 / 100+ | -1.00 [-1.00, 0.50] | 0.1124 | 0.356 | 282253 | 293 | 254 | 0.50 [-1.00, 0.50] | 76733 | 110 | - | n/a | no | yes |
| S1 | R5_year | nominal | 2020 / 2021 / 2022 | 4.63 [-1.33, 11.71] | 0.1374 | 0.287 | 105907 | 221 | 202 | n/a |  |  | + | n/a | n/a | yes |
| S2 | R5_year | nominal | 2020 / 2021 / 2022 | 3.96 [-3.15, 10.89] | 0.3253 | 0.574 | 3630 | 147 | 132 | n/a |  |  | + | n/a | n/a | yes |
| S3 | R5_year | nominal | 2020 / 2021 / 2022 | 1.54 [-1.00, 3.85] | 0.2354 | 0.356 | 162551 | 170 | 151 | n/a |  |  | - | n/a | n/a | no |
| S1 | R6_market_attention | ordinal | low / mid / high | 0.50 [-0.50, 1.00] | 0.1494 | 1.000 | 136597 | 296 | 257 | 0.50 [0.50, 1.00] | 42073 | 111 | - | + | yes | no |
| S2 | R6_market_attention | ordinal | low / mid / high | -1.00 [-1.00, -0.50] | 0.0155 | 0.337 | 5523 | 251 | 224 | 1.00 [-1.00, 1.00] | 3901 | 90 | - | n/a | no | yes |
| S3 | R6_market_attention | ordinal | low / mid / high | 0.50 [-1.00, 1.00] | 0.9660 | 1.000 | 282253 | 293 | 254 | -1.00 [-1.00, 1.00] | 76733 | 110 | - | n/a | no | no |
| S1 | R7_venue | nominal | XNAS primary / other primary | 5.15 [-3.21, 11.22] | 0.1744 | 0.079 | 136597 | 296 | 257 | 7.21 [0.86, 12.86] | 42073 | 111 | + | + | yes | yes |
| S2 | R7_venue | nominal | XNAS primary / other primary | 3.87 [-4.99, 11.62] | 0.4313 | 0.376 | 5523 | 251 | 224 | 0.18 [-2.39, 4.44] | 3901 | 90 | - | n/a | no | no |
| S3 | R7_venue | nominal | XNAS primary / other primary | 1.18 [-0.70, 3.08] | 0.2164 | 0.287 | 282253 | 293 | 254 | -0.61 [-3.06, 2.11] | 76733 | 110 | + | n/a | no | yes |
| S1 | R8a_spread_regime | ordinal | low / mid / high | -0.50 [-1.00, 1.00] | 0.8881 | 1.000 | 136597 | 296 | 257 | -1.00 [-1.00, -0.50] | 42073 | 111 | - | + | yes | yes |
| S2 | R8a_spread_regime | ordinal | low / mid | 1.00 [-1.00, 1.00] | 0.5282 | 0.931 | 4703 | 250 | 223 | -1.00 [-1.00, 1.00] | 3863 | 90 | + | - | no | yes |
| S3 | R8a_spread_regime | ordinal | low / mid / high | -0.50 [-0.50, 1.00] | 0.9990 | 1.000 | 282253 | 293 | 254 | 0.50 [-1.00, 1.00] | 76733 | 110 | + | + | no | no |
| S1 | R8b_volatility_regime | ordinal | low / mid / high | 0.50 [-1.00, 1.00] | 0.8331 | 1.000 | 136597 | 296 | 257 | 1.00 [0.50, 1.00] | 42073 | 111 | + | - | yes | yes |
| S2 | R8b_volatility_regime | ordinal | low / mid / high | 1.00 [-0.50, 1.00] | 0.1324 | 0.485 | 5523 | 251 | 224 | 1.00 [-0.50, 1.00] | 3901 | 90 | + | - | no | yes |
| S3 | R8b_volatility_regime | ordinal | low / mid / high | -1.00 [-1.00, -0.50] | 0.0005 | 0.584 | 282253 | 293 | 254 | 0.50 [-1.00, 1.00] | 76733 | 110 | - | + | no | yes |
| S1 | R9_halt_context | nominal | no halt known today / earlier halt, not within 5 min of a reopen | 0.67 [-4.78, 5.41] | 0.8831 | 0.861 | 129225 | 296 | 257 | -1.49 [-7.74, 3.85] | 39347 | 111 | - | - | no | no |
| S2 | R9_halt_context | nominal | no halt known today / earlier halt, not within 5 min of a reopen | 0.97 [-4.19, 6.12] | 0.7671 | 0.782 | 5377 | 249 | 222 | -2.73 [-7.10, 0.99] | 3893 | 90 | + | - | no | yes |
| S3 | R9_halt_context | nominal | no halt known today / earlier halt, not within 5 min of a reopen / within 5 min after a reopen | 7.02 [-6.34, 23.86] | 0.2474 | 0.050 | 48977 | 73 | 69 | 0.69 [-37.69, 40.77] | 9688 | 22 | - | n/a | no | no |
| S1 | R10a_first_seen | nominal | first-seen ticker / repeat ticker | 4.96 [0.77, 9.01] | 0.0175 | 0.059 | 136597 | 296 | 257 | 5.11 [-2.81, 11.63] | 42073 | 111 | n/a | n/a | no | n/a |
| S2 | R10a_first_seen | nominal | first-seen ticker / repeat ticker | 6.46 [-0.20, 13.98] | 0.0585 | 0.079 | 5523 | 251 | 224 | n/a |  |  | n/a | n/a | n/a | n/a |
| S3 | R10a_first_seen | nominal | first-seen ticker / repeat ticker | 1.25 [-0.54, 3.05] | 0.1804 | 0.238 | 282253 | 293 | 254 | 3.40 [-0.00, 6.65] | 76733 | 110 | n/a | n/a | no | n/a |
| S1 | R10b_eth_dominant | nominal | not ETH-dominant | n/a |  |  |  |  |  | n/a |  |  | n/a | n/a | n/a | n/a |
| S2 | R10b_eth_dominant | nominal | not ETH-dominant | n/a |  |  |  |  |  | n/a |  |  | n/a | n/a | n/a | n/a |
| S3 | R10b_eth_dominant | nominal | not ETH-dominant | n/a |  |  |  |  |  | n/a |  |  | n/a | n/a | n/a | n/a |

Notes on individual tests (`note` column of `tests_A.csv`):

| stat | axis | note |
|---|---|---|
| S2 | R3_price_bucket | check trend over 4 of 5 levels |
| S1 | R5_year | R5: develop extremes are 2020-22 levels that do not exist in the check slice; check n/a (2023 level reported in levels_A) |
| S2 | R5_year | R5: develop extremes are 2020-22 levels that do not exist in the check slice; check n/a (2023 level reported in levels_A) |
| S3 | R5_year | R5: develop extremes are 2020-22 levels that do not exist in the check slice; check n/a (2023 level reported in levels_A) |
| S2 | R8a_spread_regime | degenerate_2_levels (rank trend is +-1; p is a sign-flip test of the difference) |
| S2 | R10a_first_seen | check n/a: a chosen extreme is not estimable in 2023 |
| S1 | R10b_eth_dominant | not testable: fewer than 2 eligible develop levels (treat p = 1) |
| S2 | R10b_eth_dominant | not testable: fewer than 2 eligible develop levels (treat p = 1) |
| S3 | R10b_eth_dominant | not testable: fewer than 2 eligible develop levels (treat p = 1) |

**33 of the 36 tests are testable; 10 have p_boot < 0.10 on 2020-22** (three have p_boot at the 0.0005 floor: S1 R1, S1 R3, S3 R8b):

| stat | axis | develop rho / difference | p_boot | p_perm | (b) | (c) |
|---|---|---|---|---|---|---|
| S1 | R1_session_phase | 0.40 | 0.0005 | 0.802 | yes | yes |
| S2 | R1_session_phase | -0.40 | 0.0255 | 0.792 | yes | yes |
| S3 | R1_session_phase | 0.80 | 0.0935 | 0.297 | no | yes |
| S1 | R3_price_bucket | 1.00 | 0.0005 | 0.030 | no | yes |
| S3 | R3_price_bucket | 0.90 | 0.0035 | 0.139 | no | yes |
| S1 | R4_momentum_bucket | -1.00 | 0.0195 | 0.426 | no | yes |
| S2 | R6_market_attention | -1.00 | 0.0155 | 0.337 | no | yes |
| S3 | R8b_volatility_regime | -1.00 | 0.0005 | 0.584 | no | yes |
| S1 | R10a_first_seen | 4.96 | 0.0175 | 0.059 | no | nan |
| S2 | R10a_first_seen | 6.46 | 0.0585 | 0.079 | nan | nan |

**By the letter of the replication rule, steps (b) and (c)** (BH, step (a), is the coordinator's) pass for:

| stat | axis | develop rho / difference | p_boot | p_perm | 2023 value |
|---|---|---|---|---|---|
| S1 | R1_session_phase | 0.40 | 0.0005 | 0.802 | 0.20 |
| S2 | R1_session_phase | -0.40 | 0.0255 | 0.792 | -0.80 |
| S1 | R7_venue | 5.15 | 0.1744 | 0.079 | 7.21 |
| S1 | R8a_spread_regime | -0.50 | 0.8881 | 1.000 | -1.00 |
| S1 | R8b_volatility_regime | 0.50 | 0.8331 | 1.000 | 1.00 |

Every other test fails (b) or (c) or both (columns above). Reading note on the rank statistic: with three to five levels the trend is a function of the ordering of the level estimates only, so when the levels are well resolved the ordering is stable across resamples and p_boot reaches the floor whatever the size of the differences. S1 on R1 is rho +0.4 on levels 29.0 / 39.3 / 37.4 / 39.1 pp (pre / open / mid / late): it is a "pre is lower than the rest" picture, not a monotone trend. The level tables (section 8) and forest charts (`a01`-`a03`) carry the magnitudes. The permutation p (section 7) reads the same ordering against shuffled labels and is much larger for these (R1 S1 p_perm 0.802).

Sensitivity, literal day-level halt wording (`r9_halt_dayflag`; not counted among the 72):

| stat | axis (literal day-level wording; sensitivity, not counted) | develop extreme difference [CI] | p_boot | 2023 [CI] | first-seen dev sign |
|---|---|---|---|---|---|
| S1 | R9_halt_context_DAYFLAG | 1.43 [-4.52, 6.58] | 0.6782 | -0.71 [-7.09, 4.06] | + |
| S2 | R9_halt_context_DAYFLAG | 0.01 [-5.33, 5.63] | 0.9720 | 2.82 [-1.13, 7.40] | + |
| S3 | R9_halt_context_DAYFLAG | 7.62 [-5.62, 24.30] | 0.2204 | 0.44 [-37.54, 40.40] | - |

## 6. Premarket and the 'pulled on approach' question (S2 by R1 level, beside the pooled value)

| R1 level | slice | S2 approaching minus flat (pp per 10 s) [95% CI] | rows (approaching + flat) | tickers | tickers approaching / flat |
|---|---|---|---|---|---|
| pre | develop_2020_22 | 0.8 [-3.0, 4.5] | 1,404 | 115 | 88 / 110 |
| open | develop_2020_22 | 5.2 [-3.2, 14.5] | 656 | 74 | 27 / 64 |
| mid | develop_2020_22 | 1.7 [-2.2, 5.3] | 4,045 | 200 | 142 / 190 |
| late | develop_2020_22 | -5.0 [-8.6, -1.7] | 822 | 126 | 64 / 113 |
| pre | check_2023 | -1.4 [-5.8, 5.6] | 317 | 46 | 30 / 44 |
| open | check_2023 | 1.0 [-6.3, 10.4] | 375 | 27 | 15 / 24 |
| mid | check_2023 | -1.9 [-3.6, -0.0] | 3,351 | 77 | 53 / 72 |
| late | check_2023 | -12.0 [-19.6, -5.4] | 175 | 46 | 16 / 42 |

Pooled regular-session S2: 0.59 [-2.66, 3.60] (develop), -2.28 [-3.91, -0.34] (2023). Pooled all-phase S2: 0.69 [-1.81, 2.95]. In 2020-22 the premarket level is 0.8 pp with an interval that contains zero and the pooled regular-session value; its 2023 counterpart is also an interval around zero. The late-session level is negative in both slices (develop and 2023 intervals exclude zero). `charts_A/a02_forest_S2.html`.

## 7. Controls

**Negative: cross-day derangement placebo** (`charts_A/a08_negative_control_derangement.html`). As pre-registered (state paired with a different day of the SAME ticker) the placebo keeps only the tickers that have at least two event-days in the slice: 328 of 418 event-days have no partner (most tickers appear once), so only 9 of the 33 testable tests can be run and their intervals rest on 90 event-days:

| seed | n_testable | share_p_lt_010 | events_dropped |
|---|---|---|---|
| 1 | 9.0 | 0.444 | 328.0 |
| 2 | 9.0 | 0.222 | 328.0 |
| 3 | 9.0 | 0.111 | 328.0 |
| 4 | 9.0 | 0.222 | 328.0 |
| 5 | 9.0 | 0.333 | 328.0 |

Because that control is nearly empty, a second variant (a declared deviation, the construction the committed study used for its own cross-day placebo) deranges over every event-day of the slice (any ticker):

| seed | n_testable | share_p_lt_010 | events_dropped |
|---|---|---|---|
| 1 | 33.0 | 0.212 | 0.0 |
| 2 | 33.0 | 0.212 | 0.0 |
| 3 | 33.0 | 0.242 | 0.0 |
| 4 | 33.0 | 0.273 | 0.0 |
| 5 | 33.0 | 0.182 | 0.0 |

R1 labels are the clock, so every derangement leaves R1 identical; the R1 placebo points equal the real ones by construction. The share of tests with p_boot < 0.10 under the any-day derangement is 0.18-0.27 per seed (mean 0.224), above the nominal 0.10; three of the 33 tests are R1 (S1 and S2 always below 0.10, S3 at 0.093). The real-label tests with p < 0.10 and the placebo ones do not separate cleanly on this p; the per-test picture is in the chart.

**Positive** (`charts_A/a09_positive_control_age.html`). The aged-order pull hazard falls with age in every session phase in both slices (monotone non-increasing across the six age bins in all 8 slice x phase cells: True); the first fill happens at the order's own touch for 99.63% (2020-22) and 99.71% (2023) of orders with a fill (reconciliation table). Pull hazard % by age bin (rows per cell 2,761 to 1,278,609):

| slice | phase | [0,10) | [10,30) | [30,120) | [120,600) | [600,3600) | [3600,inf) |
|---|---|---|---|---|---|---|---|
| check_2023 | late | 28.39 | 15.71 | 7.24 | 3.09 | 0.99 | 0.38 |
| check_2023 | mid | 29.16 | 15.2 | 7.31 | 2.89 | 0.81 | 0.29 |
| check_2023 | open | 33.1 | 16.97 | 8.87 | 3.21 | 1.14 | 0.78 |
| check_2023 | pre | 24.01 | 13.09 | 5.99 | 2.08 | 0.66 | 0.28 |
| develop_2020_22 | late | 33.64 | 15.8 | 7.6 | 2.68 | 0.85 | 0.28 |
| develop_2020_22 | mid | 34.26 | 15.64 | 7.4 | 2.61 | 0.7 | 0.22 |
| develop_2020_22 | open | 34.43 | 16.52 | 7.82 | 3.02 | 1.04 | 0.8 |
| develop_2020_22 | pre | 25.12 | 12.43 | 5.73 | 1.91 | 0.48 | 0.15 |

**Null-parameter sweep on 'large'** (`charts_A/a10_null_sweep_large_usd.html`, `artifacts/a_sweep.csv`). No range is declared in `config/resting_orders.json`; declared in the plan: remaining-USD threshold in {1,000, 2,500, 5,000, 10,000, 25,000} at relative flow 0.25, and relative-flow threshold in {0.10, 0.25, 0.50, 1.00} at 5,000 USD. For ordinal axes the S2 rank trend is recomputed over the baseline-eligible levels at each threshold; for nominal axes the baseline extreme pair's difference (pp). The level estimates move by several pp across the sweep (their develop intervals are 5-20 pp wide, see section 8), mostly non-monotonically; the table lists how the axis-level finding behaves:

| axis | sweep | baseline_trend_rho | trend_rho_by_threshold | share_thresholds_same_sign_as_baseline | median_level_spearman_estimate_vs_threshold |
|---|---|---|---|---|---|
| R1_session_phase | usd | -0.4 | 0.20; -0.40; -0.40; -0.80; -0.40 | 0.8 | 0.3 |
| R1_session_phase | rel | -0.4 | -0.40; -0.40; -0.80; -0.80 | 1.0 | 0.8 |
| R2_time_since_tau | usd | -0.5 | -0.50; -1.00; -0.50; -0.50; -0.50 | 1.0 | 0.3 |
| R2_time_since_tau | rel | -0.5 | -1.00; -0.50; -0.50; -1.00 | 1.0 | 0.0 |
| R3_price_bucket | usd | 0.2 | 0.30; 0.10; 0.20; 0.10; 0.30 | 1.0 | 0.3 |
| R3_price_bucket | rel | 0.2 | 0.50; 0.20; 0.50; 0.40 | 1.0 | 0.0 |
| R4_momentum_bucket | usd | 0.5 | 0.50; 0.50; 0.50; -0.50; -1.00 | 0.6 | 0.5 |
| R4_momentum_bucket | rel | 0.5 | 1.00; 0.50; 0.50; -0.50 | 0.75 | -0.2 |
| R6_market_attention | usd | -1.0 | -1.00; -1.00; -1.00; -1.00; -1.00 | 1.0 | 0.4 |
| R6_market_attention | rel | -1.0 | -1.00; -1.00; -0.50; -0.50 | 1.0 | 0.8 |
| R8a_spread_regime | usd | 1.0 | 1.00; 1.00; 1.00; -1.00; -1.00 | 0.6 | -0.3 |
| R8a_spread_regime | rel | 1.0 | 1.00; 1.00; 1.00; -1.00 | 0.75 | 0.3 |
| R8b_volatility_regime | usd | 1.0 | 1.00; 1.00; 1.00; 1.00; 1.00 | 1.0 | 0.4 |
| R8b_volatility_regime | rel | 1.0 | 1.00; 1.00; -0.50; 1.00 | 0.75 | 0.8 |
| R5_year | usd | 3.96 | -1.04; 0.82; 3.96; 2.70; 3.15  (extreme-pair difference in pp, not rho) | 0.8 | nan |
| R5_year | rel | 3.96 | 2.18; 3.96; 4.74; 9.95  (extreme-pair difference in pp, not rho) | 1.0 | nan |
| R7_venue | usd | 3.87 | 6.28; 4.43; 3.87; 5.40; 2.34  (extreme-pair difference in pp, not rho) | 1.0 | nan |
| R7_venue | rel | 3.87 | 5.09; 3.87; 9.96; 6.73  (extreme-pair difference in pp, not rho) | 1.0 | nan |
| R9_halt_context | usd | 0.97 | 1.28; 2.33; 0.97; 1.36; 6.32  (extreme-pair difference in pp, not rho) | 1.0 | nan |
| R9_halt_context | rel | 0.97 | -3.05; 0.97; 1.22; 1.89  (extreme-pair difference in pp, not rho) | 0.75 | nan |
| R10a_first_seen | usd | 6.46 | 1.13; 5.57; 6.46; 4.47; 0.65  (extreme-pair difference in pp, not rho) | 1.0 | nan |
| R10a_first_seen | rel | 6.46 | 7.11; 6.46; 7.22; 4.83  (extreme-pair difference in pp, not rho) | 1.0 | nan |

**Blindness: ticker-block label permutation** (K = 100; `charts_A/a06_calibration_shuffled_labels.html`, `a07_calibration_by_test.html`). Each permutation reassigns whole tickers' label arrays to other tickers within the slice (R1, which is the clock and cannot be permuted across event-days, uses a random circular time shift per ticker block) and re-runs eligibility, estimates and a B = 500 bootstrap for all 36 tests (about 33 testable). **Share of testable tests with p_boot < 0.10 under shuffled labels: mean 0.152** (SD 0.064, range 0.030 to 0.364; ordinal tests 0.150, nominal 0.157), against the nominal 0.10; share with p_boot < 0.05: 0.097 against 0.05. The bootstrap p is therefore anti-conservative by a factor of about 1.5 on these tests (the nominal-axis p also carries the optimism of choosing the extreme pair on the same data). On the real labels 10 of 33 tests (0.303) have p_boot < 0.10; 4% of the permutations reach that share. By axis, share of the 100 permutations with p_boot < 0.10:

| axis (share of the 100 permutations with p_boot < 0.10) | S1 | S2 | S3 |
|---|---|---|---|
| R10a_first_seen | 0.07 | 0.11 | 0.08 |
| R1_session_phase | 0.06 | 0.06 | 0.04 |
| R2_time_since_tau | 0.05 | 0.17 | 0.16 |
| R3_price_bucket | 0.10 | 0.15 | 0.14 |
| R4_momentum_bucket | 0.18 | 0.19 | 0.19 |
| R5_year | 0.22 | 0.25 | 0.20 |
| R6_market_attention | 0.11 | 0.08 | 0.09 |
| R7_venue | 0.13 | 0.20 | 0.13 |
| R8a_spread_regime | 0.09 | 0.29 | 0.22 |
| R8b_volatility_regime | 0.10 | 0.31 | 0.37 |
| R9_halt_context | 0.19 | 0.13 | 0.17 |

A number of time-varying axes (R8a, R8b in particular) show p < 0.10 more often than 10% under shuffled labels for S2 and S3: their labels carry a time-of-day structure that survives swapping the label arrays between tickers, so a trend across them can arise from the clock alone. The permutation p (`p_perm_dev`) reads the observed develop statistic against these shuffled statistics (floor 1/101); for the statistics above, the tests with p_perm < 0.10 are: S1 R3 (0.030), S1 R7 (0.079), S3 R9 (0.050), S1 R10a (0.059), S2 R10a (0.079).

## 8. Per-level descriptive tables (not tested individually)

Forest plots: `charts_A/a01_forest_S1.html`, `a02_forest_S2.html`, `a03_forest_S3.html` (develop, 2023, first-seen develop; n in the axis labels and hover). Estimates in pp (S1, S2) and bp per SD (S3, winsorized; the raw-outcome coefficient is in `levels_A.csv`, columns `estimate_raw_outcome`). 95% intervals resample whole tickers of the slice (whole-slice ticker universe, so a level with few tickers gets a wide interval). "in test?" = eligible by the plan; a level with fewer than 5 tickers in the check slice has no interval.

### S1 young minus aged pull hazard (pp per 10 s), dist in [0, 0.5) sigma-minutes
| axis | level | develop 2020-22 [95% CI] | dev rows / event-days / tickers | in test? | 2023 [95% CI] | 2023 rows / tickers | first-seen develop (tickers) |
|---|---|---|---|---|---|---|---|
| R1 | pre | 29.0 [25.2, 31.8] | 17,968 / 182 / 164 | yes | 23.5 [18.5, 27.5] | 13,304 / 69 | 29.9 (t 41) |
| R1 | open | 39.3 [36.3, 42.3] | 15,656 / 254 / 224 | yes | 36.7 [32.1, 41.5] | 7,119 / 92 | 39.3 (t 65) |
| R1 | mid | 37.4 [34.6, 40.1] | 95,194 / 293 / 254 | yes | 33.1 [30.3, 35.6] | 29,573 / 109 | 42.4 (t 75) |
| R1 | late | 39.1 [36.9, 41.3] | 25,747 / 279 / 249 | yes | 32.4 [26.7, 36.2] | 5,381 / 101 | 39.7 (t 69) |
| R2 | <5m | 43.6 [39.6, 47.5] | 4,859 / 190 / 170 | yes | 35.9 [23.7, 43.5] | 1,675 / 61 | 50.8 (t 51) |
| R2 | 5-30m | 22.7 [3.3, 42.7] | 12,663 / 201 / 178 | yes | 35.8 [32.3, 40.4] | 5,346 / 68 | 46.5 (t 55) |
| R2 | 30-120m | 41.4 [38.4, 44.2] | 28,515 / 219 / 196 | yes | 34.3 [29.2, 37.8] | 10,710 / 73 | 41.4 (t 60) |
| R2 | >=120m | 36.2 [33.4, 38.8] | 68,675 / 229 / 203 | yes | 31.5 [28.5, 34.1] | 20,266 / 92 | 40.3 (t 59) |
| R3 | <2 | 25.8 [22.0, 29.3] | 26,907 / 93 / 84 | yes | 28.3 [25.4, 31.1] | 15,542 / 56 | 32.9 (t 13) |
| R3 | 2-5 | 34.7 [32.0, 36.9] | 40,125 / 132 / 118 | yes | 32.9 [29.7, 35.8] | 13,803 / 40 | 36.2 (t 29) |
| R3 | 5-10 | 42.0 [36.3, 45.9] | 37,579 / 77 / 75 | yes | 39.7 [33.6, 43.2] | 6,595 / 25 | 42.2 (t 23) |
| R3 | 10-20 | 43.5 [36.5, 49.2] | 17,251 / 55 / 54 | yes | 32.6 [2.2, 40.3] | 2,711 / 16 | 41.4 (t 21) |
| R3 | >=20 | 47.7 [42.6, 52.0] | 14,735 / 40 / 39 | yes | 41.4 [26.1, 46.7] | 3,422 / 7 | 48.6 (t 18) |
| R4 | 30-50 | 40.7 [36.6, 43.9] | 60,101 / 162 / 152 | yes | 35.2 [29.7, 39.0] | 13,143 / 61 | 43.9 (t 49) |
| R4 | 50-100 | 36.7 [32.8, 40.1] | 38,754 / 89 / 87 | yes | 33.8 [28.5, 37.6] | 13,001 / 34 | 36.2 (t 17) |
| R4 | 100+ | 33.7 [28.0, 37.8] | 37,742 / 45 / 45 | yes | 31.8 [28.6, 35.0] | 15,929 / 22 | 40.1 (t 11) |
| R5 | 2020 | 40.3 [36.2, 43.9] | 58,314 / 123 / 116 | yes | n/a | 0 / 0 | 44.1 (t 40) |
| R5 | 2021 | 36.7 [33.7, 39.3] | 30,690 / 75 / 70 | yes | n/a | 0 / 0 | 37.7 (t 13) |
| R5 | 2022 | 35.7 [29.9, 40.0] | 47,593 / 98 / 90 | yes | n/a | 0 / 0 | 41.1 (t 24) |
| R5 | 2023 | n/a | 0 / 0 / 0 | sign-check only | 33.7 [31.1, 36.1] | 42,073 / 111 |  |
| R6 | low | 38.0 [35.2, 40.6] | 41,533 / 107 / 102 | yes | 25.4 [21.8, 30.7] | 4,797 / 20 | 42.8 (t 25) |
| R6 | mid | 35.1 [31.5, 38.1] | 47,345 / 139 / 125 | yes | 34.4 [30.6, 37.5] | 23,473 / 67 | 40.4 (t 27) |
| R6 | high | 42.4 [36.9, 46.3] | 47,719 / 110 / 107 | yes | 34.0 [30.0, 37.5] | 13,803 / 48 | 40.2 (t 40) |
| R7 | XNAS primary | 35.9 [33.4, 38.4] | 93,410 / 215 / 186 | yes | 31.7 [28.8, 34.2] | 34,209 / 91 | 39.4 (t 53) |
| R7 | other primary | 41.1 [33.4, 46.3] | 43,187 / 81 / 71 | yes | 39.0 [33.0, 43.8] | 7,864 / 20 | 40.5 (t 24) |
| R8a | low | 38.0 [35.1, 40.7] | 110,085 / 296 / 257 | yes | 34.4 [31.6, 37.1] | 32,618 / 111 | 42.2 (t 77) |
| R8a | mid | 36.3 [34.1, 38.5] | 22,659 / 279 / 245 | yes | 33.0 [28.0, 36.9] | 7,369 / 100 | 37.6 (t 68) |
| R8a | high | 37.6 [33.7, 41.7] | 3,853 / 123 / 113 | yes | 25.9 [18.3, 32.8] | 2,086 / 39 | 36.4 (t 25) |
| R8b | low | 37.2 [29.8, 42.4] | 8,362 / 128 / 121 | yes | 29.3 [25.1, 32.9] | 1,636 / 35 | 42.9 (t 32) |
| R8b | mid | 39.0 [35.5, 41.9] | 36,902 / 251 / 223 | yes | 31.1 [25.5, 35.3] | 8,105 / 81 | 39.5 (t 65) |
| R8b | high | 37.5 [34.9, 40.0] | 91,333 / 296 / 257 | yes | 34.9 [32.0, 37.3] | 32,332 / 111 | 43.2 (t 77) |
| R9 | no halt known today | 37.6 [34.9, 40.2] | 97,059 / 291 / 255 | yes | 33.4 [30.6, 36.1] | 30,397 / 110 | 41.7 (t 73) |
| R9 | earlier halt, not within 5 min of a reopen | 38.3 [33.1, 42.5] | 32,166 / 73 / 69 | yes | 31.9 [26.2, 36.3] | 8,950 / 22 | 41.6 (t 28) |
| R9 | within 5 min after a reopen | 41.3 [25.6, 48.3] | 7,372 / 70 / 67 | sign-check only | 44.3 [no CI: <5 tickers] | 2,726 / 21 | 49.3 (t 26) |
| R10a | first-seen ticker | 41.7 [38.6, 44.3] | 39,602 / 77 / 77 | yes | 37.6 [30.0, 43.4] | 5,147 / 12 | 41.7 (t 77) |
| R10a | repeat ticker | 36.7 [33.9, 39.4] | 96,995 / 219 / 190 | yes | 32.5 [30.0, 34.8] | 36,926 / 100 |  |
| R10b | not ETH-dominant | 37.9 [35.5, 40.3] | 135,109 / 291 / 254 | yes | 34.0 [31.4, 36.5] | 40,035 / 101 | 41.7 (t 76) |
| R10b | ETH-dominant t0 | 33.4 [no CI: <5 tickers] | 1,488 / 5 / 5 | sign-check only | 22.8 [15.5, 28.5] | 2,038 / 11 | 40.3 (t 1) |

### S2 large orders, approaching minus flat (pp per 10 s), dist in [0, 0.5)
| axis | level | develop 2020-22 [95% CI] | dev rows / event-days / tickers | in test? | 2023 [95% CI] | 2023 rows / tickers | first-seen develop (tickers) |
|---|---|---|---|---|---|---|---|
| R1 | pre | 0.8 [-3.0, 4.5] | 1,404 / 123 / 115 | yes | -1.4 [-5.8, 5.6] | 317 / 46 | 7.6 (t 25) |
| R1 | open | 5.2 [-3.2, 14.5] | 656 / 77 / 74 | yes | 1.0 [-6.3, 10.4] | 375 / 27 | -2.9 (t 19) |
| R1 | mid | 1.7 [-2.2, 5.3] | 4,045 / 221 / 200 | yes | -1.9 [-3.6, -0.0] | 3,351 / 77 | -2.8 (t 53) |
| R1 | late | -5.0 [-8.6, -1.7] | 822 / 135 / 126 | yes | -12.0 [-19.6, -5.4] | 175 / 46 | -14.7 (t 30) |
| R2 | <5m | 7.3 [-9.8, 20.6] | 312 / 32 / 31 | sign-check only | -0.7 [-9.0, 16.6] | 171 / 17 | -0.5 (t 6) |
| R2 | 5-30m | 1.7 [-2.8, 7.9] | 637 / 65 / 63 | yes | -1.4 [-4.2, 4.9] | 873 / 26 | 11.1 (t 16) |
| R2 | 30-120m | 2.4 [-4.4, 9.8] | 1,212 / 117 / 107 | yes | -1.9 [-4.8, 1.9] | 1,560 / 33 | 1.4 (t 35) |
| R2 | >=120m | -2.1 [-5.8, 0.7] | 2,156 / 155 / 145 | yes | -4.0 [-8.4, 0.1] | 798 / 64 | -10.5 (t 32) |
| R3 | <2 | -0.1 [-4.4, 3.2] | 1,129 / 73 / 68 | yes | -2.4 [-6.3, 2.7] | 751 / 41 | 2.2 (t 8) |
| R3 | 2-5 | 0.9 [-4.5, 7.0] | 1,473 / 91 / 83 | yes | -5.3 [-9.5, -2.8] | 373 / 33 | -6.5 (t 19) |
| R3 | 5-10 | -3.7 [-8.5, 0.3] | 1,151 / 56 / 56 | yes | -1.3 [-4.7, 0.5] | 887 / 15 | -9.9 (t 16) |
| R3 | 10-20 | -2.5 [-7.8, 2.4] | 903 / 39 / 38 | yes | 3.6 [-3.5, 23.2] | 651 / 11 | 0.9 (t 14) |
| R3 | >=20 | 12.0 [-7.2, 25.8] | 867 / 29 / 28 | yes | -4.1 [no CI: <5 tickers] | 1,239 / 5 | -17.5 (t 12) |
| R4 | 30-50 | -0.3 [-5.2, 4.4] | 2,075 / 136 / 129 | yes | -2.2 [-7.6, 0.2] | 694 / 49 | -5.8 (t 38) |
| R4 | 50-100 | -1.2 [-6.4, 2.7] | 1,555 / 81 / 80 | yes | -3.8 [-7.8, 1.4] | 575 / 25 | -14.0 (t 16) |
| R4 | 100+ | 2.4 [-3.1, 8.0] | 1,893 / 34 / 34 | yes | -1.1 [-4.2, 5.8] | 2,632 / 21 | -10.1 (t 6) |
| R5 | 2020 | -1.1 [-6.6, 3.6] | 1,893 / 104 / 101 | yes | n/a | 0 / 0 | -1.7 (t 32) |
| R5 | 2021 | 2.7 [-2.9, 8.3] | 1,824 / 67 / 62 | yes | n/a | 0 / 0 | -6.7 (t 9) |
| R5 | 2022 | -1.2 [-6.4, 3.1] | 1,806 / 80 / 74 | yes | n/a | 0 / 0 | -10.5 (t 19) |
| R5 | 2023 | n/a | 0 / 0 / 0 | sign-check only | -2.3 [-3.9, -0.3] | 3,901 / 90 |  |
| R6 | low | 5.2 [-1.2, 11.5] | 1,792 / 81 / 77 | yes | -4.8 [-8.9, 23.6] | 579 / 17 | -4.1 (t 20) |
| R6 | mid | 0.4 [-4.2, 4.8] | 1,822 / 107 / 97 | yes | -2.4 [-4.6, 0.1] | 1,626 / 50 | 3.0 (t 18) |
| R6 | high | -3.5 [-9.0, -0.4] | 1,909 / 86 / 85 | yes | -1.1 [-5.2, 5.2] | 1,696 / 35 | -9.6 (t 27) |
| R7 | XNAS primary | 0.7 [-2.8, 3.9] | 4,901 / 200 / 177 | yes | -2.2 [-4.0, -0.1] | 3,501 / 79 | -7.2 (t 47) |
| R7 | other primary | -3.2 [-10.1, 4.9] | 622 / 51 / 47 | yes | -2.4 [-6.7, 0.0] | 400 / 11 | 10.3 (t 13) |
| R8a | low | -0.5 [-4.6, 3.2] | 3,699 / 236 / 213 | yes | -1.7 [-3.2, 0.4] | 3,685 / 84 | -4.6 (t 59) |
| R8a | mid | 1.6 [-3.9, 6.4] | 1,004 / 137 / 125 | yes | -9.2 [-16.3, -0.0] | 178 / 41 | -2.8 (t 17) |
| R8a | high | 3.7 [-1.9, 17.3] | 820 / 38 / 35 | sign-check only | -10.3 [-13.9, 0.0] | 38 / 16 | -0.8 (t 10) |
| R8b | low | -5.4 [-13.6, 2.9] | 303 / 69 / 68 | yes | -6.0 [-17.2, 0.0] | 71 / 18 | -9.6 (t 16) |
| R8b | mid | -0.9 [-5.3, 2.9] | 963 / 148 / 139 | yes | -3.6 [-8.6, 2.6] | 379 / 50 | -7.4 (t 39) |
| R8b | high | 2.3 [-2.6, 7.4] | 4,257 / 209 / 189 | yes | -2.1 [-4.0, -0.2] | 3,451 / 75 | -4.7 (t 50) |
| R9 | no halt known today | -1.3 [-5.2, 2.6] | 2,324 / 210 / 191 | yes | -4.3 [-7.6, -1.0] | 864 / 75 | -6.1 (t 48) |
| R9 | earlier halt, not within 5 min of a reopen | -2.2 [-6.3, 1.1] | 3,053 / 60 / 57 | yes | -1.6 [-3.5, 1.6] | 3,029 / 19 | -7.7 (t 18) |
| R9 | within 5 min after a reopen | 22.3 [-11.5, 45.1] | 146 / 16 / 16 | sign-check only | -22.1 [no CI: <5 tickers] | 8 / 4 | 0.0 (t 7) |
| R10a | first-seen ticker | -4.5 [-11.4, 1.2] | 1,393 / 60 / 60 | yes | -2.6 [no CI: <5 tickers] | 807 / 8 | -4.5 (t 60) |
| R10a | repeat ticker | 2.0 [-1.5, 5.2] | 4,130 / 191 / 169 | yes | -1.7 [-4.0, 0.9] | 3,094 / 83 |  |
| R10b | not ETH-dominant | 0.7 [-2.6, 3.8] | 5,410 / 247 / 222 | yes | -2.2 [-3.8, -0.3] | 3,840 / 82 | -4.5 (t 59) |
| R10b | ETH-dominant t0 | -2.4 [no CI: <5 tickers] | 113 / 4 / 4 | sign-check only | -6.8 [no CI: <5 tickers] | 61 / 9 | -7.7 (t 1) |

### S3 bid-side aged near-band share, 60 s forward return, winsorized (bp per SD)
| axis | level | develop 2020-22 [95% CI] | dev rows / event-days / tickers | in test? | 2023 [95% CI] | 2023 rows / tickers | first-seen develop (tickers) |
|---|---|---|---|---|---|---|---|
| R1 | pre | -5.1 [-6.9, -3.2] | 51,544 / 160 / 147 | yes | -6.2 [-9.8, -2.1] | 28,471 / 64 | -1.9 (t 30) |
| R1 | open | -6.1 [-9.1, -2.9] | 22,930 / 240 / 215 | yes | -7.5 [-13.4, -1.5] | 8,051 / 90 | -6.2 (t 58) |
| R1 | mid | -4.0 [-5.1, -2.9] | 213,294 / 287 / 248 | yes | -3.8 [-5.5, -2.2] | 56,953 / 108 | -3.2 (t 73) |
| R1 | late | -2.9 [-4.6, -1.3] | 46,029 / 279 / 247 | yes | -3.8 [-7.2, -0.7] | 11,729 / 100 | 0.4 (t 68) |
| R2 | <5m | 2.9 [-7.3, 11.9] | 3,287 / 179 / 163 | yes | 4.0 [-17.1, 23.7] | 833 / 57 | 8.6 (t 46) |
| R2 | 5-30m | -2.9 [-7.0, 1.7] | 14,442 / 195 / 173 | yes | -4.6 [-12.2, 3.3] | 3,861 / 67 | -3.2 (t 51) |
| R2 | 30-120m | -4.8 [-7.1, -2.5] | 45,353 / 219 / 196 | yes | -3.3 [-6.2, -0.2] | 12,241 / 73 | -4.8 (t 60) |
| R2 | >=120m | -4.0 [-5.0, -3.0] | 170,752 / 229 / 202 | yes | -4.1 [-5.7, -2.6] | 52,849 / 93 | -2.1 (t 57) |
| R3 | <2 | -6.1 [-8.6, -3.6] | 49,348 / 90 / 82 | yes | -2.2 [-4.8, 0.1] | 28,190 / 55 | -7.0 (t 11) |
| R3 | 2-5 | -3.9 [-5.3, -2.7] | 93,646 / 133 / 119 | yes | -7.0 [-8.7, -5.2] | 29,269 / 40 | -4.0 (t 29) |
| R3 | 5-10 | -4.5 [-6.4, -2.5] | 68,699 / 76 / 74 | yes | -3.7 [-7.7, 0.6] | 10,414 / 25 | -3.1 (t 22) |
| R3 | 10-20 | -3.0 [-4.9, -1.1] | 37,540 / 55 / 54 | yes | -0.8 [-5.0, 2.3] | 5,216 / 13 | -2.8 (t 21) |
| R3 | >=20 | -1.5 [-3.2, -0.1] | 33,020 / 39 / 38 | yes | -3.4 [-11.8, 6.6] | 3,644 / 7 | -0.9 (t 18) |
| R4 | 30-50 | -3.0 [-4.0, -2.1] | 140,682 / 159 / 149 | yes | -3.6 [-5.8, -1.5] | 34,110 / 60 | -2.2 (t 48) |
| R4 | 50-100 | -5.3 [-6.6, -4.0] | 89,921 / 89 / 87 | yes | -6.6 [-8.7, -4.8] | 23,114 / 34 | -6.5 (t 17) |
| R4 | 100+ | -5.9 [-9.0, -2.5] | 51,650 / 45 / 45 | yes | -3.3 [-6.6, -0.9] | 19,509 / 22 | -3.4 (t 11) |
| R5 | 2020 | -3.8 [-4.9, -2.7] | 119,702 / 123 / 116 | yes | n/a | 0 / 0 | -3.6 (t 40) |
| R5 | 2021 | -3.6 [-5.2, -2.1] | 72,130 / 75 / 70 | yes | n/a | 0 / 0 | -2.3 (t 13) |
| R5 | 2022 | -5.1 [-7.0, -3.1] | 90,421 / 95 / 87 | yes | n/a | 0 / 0 | -2.1 (t 23) |
| R5 | 2023 | n/a | 0 / 0 / 0 | sign-check only | -4.1 [-5.6, -2.8] | 76,733 / 110 |  |
| R6 | low | -4.2 [-5.9, -2.6] | 87,397 / 105 / 100 | yes | -2.3 [-7.1, 3.3] | 7,054 / 21 | -0.9 (t 25) |
| R6 | mid | -4.1 [-5.6, -2.5] | 108,952 / 137 / 123 | yes | -4.2 [-6.3, -2.3] | 43,979 / 65 | -2.3 (t 26) |
| R6 | high | -4.1 [-5.3, -3.0] | 85,904 / 109 / 106 | yes | -4.9 [-6.9, -3.0] | 25,700 / 48 | -4.8 (t 39) |
| R7 | XNAS primary | -4.5 [-5.6, -3.5] | 209,103 / 214 / 185 | yes | -3.8 [-5.5, -2.3] | 58,608 / 90 | -3.8 (t 53) |
| R7 | other primary | -3.4 [-4.9, -1.8] | 73,150 / 79 / 69 | yes | -4.4 [-6.3, -2.2] | 18,125 / 20 | -2.1 (t 23) |
| R8a | low | -4.3 [-5.3, -3.5] | 218,814 / 292 / 253 | yes | -4.3 [-6.2, -2.7] | 54,795 / 110 | -3.4 (t 75) |
| R8a | mid | -3.0 [-4.5, -1.7] | 56,408 / 270 / 237 | yes | -2.8 [-5.2, -0.6] | 16,013 / 96 | -0.0 (t 65) |
| R8a | high | -4.7 [-9.0, 0.8] | 7,031 / 127 / 117 | yes | -3.9 [-9.9, 1.6] | 5,925 / 37 | -1.7 (t 23) |
| R8b | low | -1.5 [-2.9, -0.1] | 36,328 / 134 / 126 | yes | -3.6 [-6.3, -0.6] | 8,570 / 44 | -1.5 (t 34) |
| R8b | mid | -3.0 [-3.9, -2.0] | 109,496 / 258 / 230 | yes | -4.2 [-6.4, -2.3] | 29,686 / 83 | -1.4 (t 66) |
| R8b | high | -5.4 [-6.8, -3.9] | 136,429 / 293 / 254 | yes | -3.5 [-5.8, -1.4] | 38,477 / 110 | -4.9 (t 76) |
| R9 | no halt known today | -3.9 [-4.7, -3.1] | 233,276 / 281 / 247 | yes | -4.9 [-6.2, -3.6] | 67,045 / 107 | -2.3 (t 68) |
| R9 | earlier halt, not within 5 min of a reopen | -5.2 [-7.4, -2.9] | 46,431 / 73 / 69 | yes | -2.4 [-8.6, 2.1] | 8,889 / 22 | -3.7 (t 28) |
| R9 | within 5 min after a reopen | 1.8 [-11.0, 18.5] | 2,546 / 64 / 62 | yes | -1.7 [-38.3, 37.4] | 799 / 20 | -20.1 (t 20) |
| R10a | first-seen ticker | -3.3 [-4.7, -1.9] | 69,426 / 76 / 76 | yes | -1.1 [-4.4, 1.8] | 8,340 / 12 | -3.3 (t 76) |
| R10a | repeat ticker | -4.5 [-5.7, -3.4] | 212,827 / 217 / 188 | yes | -4.5 [-6.1, -3.1] | 68,393 / 99 |  |
| R10b | not ETH-dominant | -4.2 [-5.2, -3.3] | 280,289 / 288 / 251 | yes | -4.3 [-5.8, -3.0] | 70,149 / 100 | -3.3 (t 75) |
| R10b | ETH-dominant t0 | -13.9 [-44.3, -3.5] | 1,964 / 5 / 5 | sign-check only | -4.0 [-9.2, -0.1] | 6,584 / 11 |  |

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
