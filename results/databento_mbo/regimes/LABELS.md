# Regime labels for the Nasdaq-book re-read (stage 1)

Pre-registration: `config/regimes.json` (not edited). Scope: **labels and coverage only; no outcome (pull, return, stall, break, reach) was read or computed.**
Event-days dated 2020-01-01 .. 2023-12-31 only (latest label date 2023-12-28); no 2024 file was opened, 2025 is sealed. Nasdaq book only (7-44% of SIP prints), as in the pre-registration.
Code: `research/databento_mbo/regimes/` (`labels.py` axis functions, `build_labels.py` builder, `test_labels.py` 13 tests, `make_labels_md.py` this file). Label version 1.

## 1. Files

| file | unit | join keys |
|---|---|---|
| `results/databento_mbo/regimes/artifacts/labels_resting_orders_snapshot.parquet` | one row per 10 s snapshot of each event-day (1,793,638 rows, 418 event-days) | `ticker, date, snap` (`snap` = row index of that event-day's snapshot table S = column `snap` of the per-order rows R; `u` = seconds after 04:00, kept as a check) |
| `results/databento_mbo/regimes/artifacts/labels_level_crossings_row.parquet` | one row per designated level of each event-day (1,019,954 rows, 284 event-days, 444,508 with contact) | `ticker, date, g, side, P` (unique; also `row` = position in that event's `event_rows/<T>_<D>_v5.parquet`) |
| `.../artifacts/coverage_by_axis_level.csv` | per study x axis x slice (develop / check / all) x level, incl. UNLABELED / NOT_APPLICABLE rows with reasons | |
| `.../artifacts/labels_meta.json`, `event_day_context.csv`, `label_build_log.jsonl` | cut points, hashes, sigma-reuse check, halts / tau per event-day, per-event build log | |
| `.../artifacts/cache_v1/` | per-event-day caches (`ro_*`, `lc_*` parquet with the raw state variables and why-columns; `ctx_*` npz); the build is resumable from them | |

**Why a snapshot unit for resting orders.** Every axis is a function of the market state at the snapshot time, not of the individual order (R3 is the consolidated mid, not the order's price). So the labels are per snapshot; the per-order rows R carry `snap`, so join R to the labels on `(ticker, date, snap)` and every order row inherits its snapshot's labels. Q3 uses snapshots directly. `n_R_rows` (sampled order rows in R at that snapshot) is included so row counts per level reconcile.
**Why two label sets for level crossings.** Designation outcomes (S5 reach) are decided at the designation time `g`; contact outcomes (S4 stall, S6 retest) start at the contact time `t_c`. Columns ending `_g` are the state at `g - lat_s` (0.5 s, the study's own latency); columns ending `_c` are the state at `t_c - 0.5 s` and are blank / NOT_APPLICABLE where `contact` is False. Static axes (R4, R5, R7, R10a, R10b) have no suffix.
**Stale-join detection.** `src_sha1` = first 12 hex of the sha1 of the source artifact bytes (resting orders: `Terminal/replay_terminal/cache/mbo_orders/<T>_<D>.v2.npz`; level crossings: `event_rows/<T>_<D>_v5.parquet`); `labels_meta.json` carries the sha256 of `config/regimes.json` and of the resting-orders `event_list.json`. Recompute the hash of the file you join to and compare.
Join checks run on 25 events per study: 0 key mismatches both ways; R-row counts per snapshot equal `n_R_rows`.

```python
lab = pd.read_parquet("results/databento_mbo/regimes/artifacts/labels_resting_orders_snapshot.parquet")
R = R.merge(lab, on=["ticker", "date", "snap"], how="left", validate="m:1")            # D = data.load(...); R = D["R"] (has ticker, date, snap)
lc = pd.read_parquet("results/databento_mbo/regimes/artifacts/labels_level_crossings_row.parquet")
rows = rows.merge(lc, on=["ticker", "date", "g", "side", "P"], how="left", validate="1:1")
```

## 2. Definitions as built

State time `t`: resting orders = snapshot time `u` (the study's features are as of `u`; decision = `u` + 0.5 s). Level crossings = `g - 0.5 s` (designation) and `t_c - 0.5 s` (contact), the time at which the study evaluates its own state (`ts_ = g - lat`). Every time-varying label uses data stamped <= `t` only.

| axis | levels (column `rXX_*`) | as built |
|---|---|---|
| R1 `r1_phase` | pre [04:00, 09:30), open [09:30, 10:00), mid [10:00, 15:00), late [15:00, 16:00) | tape clock of the study's own time variable (resting orders: `u`, as its `phase` column; level crossings: `g` for `_g`, `t_c` for `_c`, as its `phase_g` / `phase_c`). 16:00 on is blank (`after_1600`: the last snapshot of each day). |
| R2 `r2_since_tau` | <5m, 5-30m, 30-120m, >=120m | minutes from tau (`results/attention_excursion/b1/artifacts/t2_tau.parquet`, `tau_ns` where `tau_available`) to the state time; blank when state time < tau (`before_tau`) or the event has no stored tau (`no_tau`: 10 event-days of 633). Both are one group `n/a` for the test; the reason split lives only in the coverage table (`no_tau` is event-level hindsight, do not use it as a filter). tau is never read before it exists. |
| R3 `r3_price` | <2, 2-5, 5-10, 10-20, >=20 ($, lower edge inclusive) | consolidated mid at the state time: resting orders `S.mid`, level crossings `m_g` / `m_c` (study columns). Blank before the first valid quote (`no_mid`). |
| R4 `r4_momentum` | 30-50, 50-100, 100+ | `mom_b` of the ranked sample (event-level selection variable). |
| R5 `r5_year` | 2020 .. 2023 | event date. |
| R6 `r6_attention` | low, mid, high | number of OTHER panel names joined by the state time, the Terminal's own membership rule (`indicators/_market.members`: names with an event 0-3 sessions earlier from 04:00, event-day names from their tau, own ticker excluded). Checked equal to `feed.market.n_names` on 3 event-days x 960 minutes (max abs diff 0). Terciles pooled over the 429 develop event-days (2020-22, union of both studies' lists) on a 1-minute grid 04:00-16:00 (308,880 points): low <= 25, mid <= 47, high > 47 (pooled shares 0.335 / 0.340 / 0.325); applied unchanged to 2023. Raw count in `attn_n`. Conditional on the archive's selection (A13). |
| R7 `r7_venue` | XNAS primary, other primary | `venue` of the ranked sample. |
| R8a `r8a_spread` | low, mid, high | time-weighted consolidated quoted spread (bp of the mid; prevailing valid quote, bid > 0, bid <= ask) over (t-60 s, t]; needs >= 50% of the window covered by a quote; expanding within-name-day tercile (below). Raw value in `tw_spread_bp`. |
| R8b `r8b_vol` | low, mid, high | the resting-orders study's own `sigma_bp` (`build.grid_arrays`, imported and called, not re-implemented): stdev of 1 s log changes of the consolidated mid over the 300 s ending at the second containing t, >= 60 changes. Same tercile rule. Raw value in `sigma_bp`. Reproduces the study's stored `S.sigma_bp` on 1,623,262 snapshots with max abs diff 0 bp and identical NaN patterns (study-only 0, mine-only 0). |
| R9 `r9_halt` | no halt known today; earlier halt, not within 5 min of a reopen; within 5 min after a reopen; inside a halt | `halts.detect` on the unfiltered day with the Terminal's `rth_bounds`, as `server.halts_for`; the Terminal's `excluded` tiers (certain, probable). A halt counts from its `known_ns` (first pause-state quote, else the reopen), inside = start < t <= end, after-reopen = (end, end + 300 s]. |
| R9 `r9_halt_dayflag` | no halt that day; halt day, not within 5 min of a reopen; within 5 min after a reopen | the pre-registration's wording as literally written (day-level: a halt later in the day makes earlier rows "halt day"). **Hindsight for the first two levels**; the third level is causal. Provided so stage 2 can run either; `r9_halt` is the causal primary. |
| R10a `r10a_first_seen` | first-seen ticker, repeat ticker | `first_seen` of the ranked sample. |
| R10b `r10b_eth_dominant` | not ETH-dominant, ETH-dominant t0 | `flag_eth_dominant_t0` (see deviations: read from the catalog copy). |

**Within-name-day tercile rule (R8a, R8b).** The statistic is sampled on a 10 s history grid of the name-day (04:00:10 .. 16:00:00). For a query at state time `t` the history is the finite grid values with grid time strictly before `t`. The label is blank (`short_history`) until the history holds 60 finite values (about 10 minutes of valid quotes); otherwise p = (#less + 0.5 #equal) / n and the label is low if p < 1/3, mid if p < 2/3, else high (exact integer comparison; p = 1/3 is mid, p = 2/3 is high). Consequence to know: the history includes the quiet pre-market, so the levels are NOT equal-sized (resting-orders snapshot rows with a spread label: low 61%, mid 20%, high 9%; volatility: low 16%, mid 41%, high 32%; the rest unlabeled). That is the faithful reading of "within name-day, causal"; no rebalancing was done.

## 3. Deviations from `config/regimes.json` (nothing dropped)

1. **R9 made causal, one level added.** "No halt that day" cannot be known at the decision time. `r9_halt` replaces it with "no halt known today" and splits the second level into "earlier halt, not within 5 min of a reopen" and "inside a halt" (rows during a halt; 8,937 resting-order snapshot rows, 5,508 level rows). Stage 2 may fold "inside a halt" into the second level. The as-written version is `r9_halt_dayflag`.
2. **R8b is a 300 s statistic.** The pre-registration says "trailing 1-minute realised mid volatility ... the study's own estimator and lag". The study's estimator is the stdev of 1 s log changes over the previous 300 s (its volatility unit is that sigma times sqrt(60), a one-minute scale). Used as is; the sqrt(60) scale does not change terciles.
3. **R6 pooling** is over a 1-minute grid of the develop event-days, not over study rows (the two studies' rows live on different grids and hours). The same two cut points apply to both studies and to 2023.
4. **R10b source.** The canonical view in `main.duckdb` was not used: a first read-only query of `momentum_events_canonical` ran for several minutes without returning (a `main.duckdb.tmp` sibling was present, so the file was busy with another process) and was cancelled. `flag_eth_dominant_t0` was read from the Terminal's local catalog copy `Terminal/replay_terminal/cache/events_catalog.parquet` (23,268 rows, 736 TRUE, matching the 736 the project notes give for the view). Not cross-checked row by row against duckdb.
5. **First-seen groups on static axes are structural.** `repeat ticker` has 0 first-seen tickers by definition (its first-seen row in the thin tables is not a data gap).
6. **Event-days not labelled.** The Terminal day store cannot load `SNDL 2021-11-12` (both studies), `AMC 2020-11-09` and `RWT 2020-04-07` (level crossings) (`ArrowTypeError: size double vs int64` between a main and a repair parquet); the studies have no artifact for them either, so there is nothing to join. The resting-orders list holds 420 rows = 418 event-days after the study's own LYRA 2022-04-11 duplicate and the missing SNDL; level crossings 287 -> 284.
7. **R1 / R2 / R3 time variable** follows each study's own phase convention (R1) and the state time (R2, R3), see section 2; for level crossings the boundary designation minutes (10:00:00) can therefore differ from a `g - 0.5 s` clock by one phase, by design (it equals the study's `phase_g`).

## 4. Event-level axes are conditioning labels, not causal states

R4 (`mom_b`, the vendor's regular-hours high, D4: selection variable only), R5, R7, R10a are properties of the event-day known only after selection; R10b is computed from the whole T=0 tick distribution, and `r9_halt_dayflag` uses the full day. They are what the pre-registration specifies ("source: ranked sample / canonical flag"); they carry the archive selection (A13) and must not be read as information available at the decision time. The time-varying axes are causal to the extent stated above. One accepted Terminal convention: a halt counts from `known_ns` (the first pause-state quote); the detector confirms the tier later from the length of the silence, so a halt known at `known_ns` is flagged only because it was later confirmed. This is the Terminal's own visibility rule (`Halt.visible_at`).

## 5. Coverage (all slices; develop = 2020-22, check = 2023)

Unlabeled counts and reasons are listed in each table (rows prefixed UNLABELED / NOT_APPLICABLE). "n tickers" counts distinct tickers with at least one row in the level; "first-seen tickers" counts those whose row is flagged `first_seen`. **Thin** = fewer than 20 tickers in the level in the develop slice (all tickers; and first-seen tickers separately). Levels were not merged or dropped. Check-slice first-seen counts are small everywhere (e.g. 2023: 2 tickers per R6 level in resting orders) so first-seen reads in 2023 are sign-check only.

### 5a. Resting orders, per snapshot (`n_R_rows` = sampled order rows, in `coverage_by_axis_level.csv`)
| axis | level | n rows | n events | n tickers | n first-seen tickers | develop tickers | develop first-seen tickers | check rows | thin (dev tickers < 20) | thin first-seen (< 20) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| r1_phase | late | 150,480 | 418 | 351 | 91 | 258 | 79 | 43,200 | no | no |
| r1_phase | mid | 752,400 | 418 | 351 | 91 | 258 | 79 | 216,000 | no | no |
| r1_phase | open | 75,240 | 418 | 351 | 91 | 258 | 79 | 21,600 | no | no |
| r1_phase | pre | 815,100 | 418 | 351 | 91 | 258 | 79 | 234,000 | no | no |
| r1_phase | UNLABELED:after_1600 | 418 | 418 | 351 | 91 | 258 | 79 | 120 |  |  |
| r2_since_tau | 30-120m | 195,531 | 384 | 325 | 81 | 238 | 69 | 57,670 | no | no |
| r2_since_tau | 5-30m | 58,869 | 403 | 340 | 85 | 249 | 73 | 16,979 | no | no |
| r2_since_tau | <5m | 11,227 | 409 | 345 | 88 | 253 | 76 | 3,161 | no | no |
| r2_since_tau | >=120m | 568,272 | 338 | 292 | 72 | 206 | 61 | 184,373 | no | no |
| r2_since_tau | UNLABELED:before_tau | 925,411 | 375 | 322 | 85 | 238 | 73 | 244,155 |  |  |
| r2_since_tau | UNLABELED:no_tau | 34,328 | 8 | 8 | 3 | 6 | 3 | 8,582 |  |  |
| r3_price | 10-20 | 163,600 | 77 | 76 | 27 | 60 | 22 | 29,176 | no | no |
| r3_price | 2-5 | 499,402 | 190 | 171 | 38 | 127 | 33 | 140,899 | no | no |
| r3_price | 5-10 | 271,444 | 118 | 115 | 36 | 87 | 30 | 69,655 | no | no |
| r3_price | <2 | 551,715 | 168 | 144 | 19 | 91 | 17 | 244,295 | no | **yes** |
| r3_price | >=20 | 141,488 | 53 | 52 | 21 | 45 | 19 | 21,414 | no | **yes** |
| r3_price | UNLABELED:no_mid | 165,989 | 191 | 180 | 63 | 163 | 62 | 9,481 |  |  |
| r4_momentum | 100+ | 287,497 | 67 | 66 | 15 | 45 | 11 | 94,402 | no | **yes** |
| r4_momentum | 30-50 | 974,057 | 227 | 207 | 57 | 154 | 51 | 270,333 | no | no |
| r4_momentum | 50-100 | 532,084 | 124 | 120 | 19 | 87 | 17 | 150,185 | no | **yes** |
| r5_year | 2020 | 532,084 | 124 | 116 | 41 | 116 | 41 |  | no | no |
| r5_year | 2021 | 321,825 | 75 | 70 | 13 | 70 | 13 |  | no | **yes** |
| r5_year | 2022 | 424,809 | 99 | 91 | 25 | 91 | 25 |  | no | no |
| r5_year | 2023 | 514,920 | 120 | 112 | 12 |  |  | 514,920 |  |  |
| r6_attention | high | 531,352 | 162 | 153 | 43 | 109 | 41 | 165,868 | no | no |
| r6_attention | low | 546,723 | 167 | 155 | 30 | 124 | 28 | 100,534 | no | no |
| r6_attention | mid | 715,563 | 229 | 207 | 42 | 137 | 32 | 248,518 | no | no |
| r7_venue | XNAS primary | 1,351,665 | 315 | 261 | 64 | 187 | 55 | 420,518 | no | no |
| r7_venue | other primary | 441,973 | 103 | 90 | 27 | 71 | 24 | 94,402 | no | no |
| r8a_spread | high | 160,703 | 413 | 346 | 90 | 253 | 78 | 63,860 | no | no |
| r8a_spread | low | 1,095,668 | 418 | 351 | 91 | 258 | 79 | 330,332 | no | no |
| r8a_spread | mid | 351,215 | 418 | 351 | 91 | 258 | 79 | 106,625 | no | no |
| r8a_spread | UNLABELED:no_value | 166,564 | 192 | 181 | 63 | 164 | 62 | 9,535 |  |  |
| r8a_spread | UNLABELED:short_history | 19,488 | 418 | 351 | 91 | 258 | 79 | 4,568 |  |  |
| r8b_vol | high | 577,973 | 418 | 351 | 91 | 258 | 79 | 177,758 | no | no |
| r8b_vol | low | 293,555 | 396 | 333 | 80 | 243 | 68 | 92,506 | no | no |
| r8b_vol | mid | 734,804 | 418 | 351 | 91 | 258 | 79 | 230,193 | no | no |
| r8b_vol | UNLABELED:no_value | 167,142 | 193 | 181 | 63 | 164 | 62 | 9,589 |  |  |
| r8b_vol | UNLABELED:short_history | 20,164 | 418 | 351 | 91 | 258 | 79 | 4,874 |  |  |
| r9_halt | earlier halt, not within 5 min of a reopen | 153,476 | 96 | 90 | 33 | 69 | 28 | 35,926 | no | no |
| r9_halt | inside a halt | 8,937 | 78 | 72 | 24 | 51 | 19 | 3,629 | no | **yes** |
| r9_halt | no halt known today | 1,624,453 | 418 | 351 | 91 | 258 | 79 | 473,654 | no | no |
| r9_halt | within 5 min after a reopen | 6,772 | 96 | 90 | 33 | 69 | 28 | 1,711 | no | no |
| r9_halt_dayflag | halt day, not within 5 min of a reopen | 409,455 | 97 | 91 | 33 | 70 | 28 | 96,982 | no | no |
| r9_halt_dayflag | no halt that day | 1,377,411 | 321 | 284 | 58 | 205 | 51 | 416,227 | no | no |
| r9_halt_dayflag | within 5 min after a reopen | 6,772 | 96 | 90 | 33 | 69 | 28 | 1,711 | no | no |
| r10a_first_seen | first-seen ticker | 390,481 | 91 | 91 | 91 | 79 | 79 | 51,492 | no | no |
| r10a_first_seen | repeat ticker | 1,403,157 | 327 | 279 | 0 | 190 | 0 | 463,428 | no | **yes** |
| r10b_eth_dominant | ETH-dominant t0 | 68,656 | 16 | 16 | 2 | 5 | 1 | 47,201 | **yes** | **yes** |
| r10b_eth_dominant | not ETH-dominant | 1,724,982 | 402 | 341 | 89 | 255 | 78 | 467,719 | no | no |

### 5b. Level crossings, per designated level (`_g` = designation state, `_c` = contact state)
| axis | level | n rows | n events | n tickers | n first-seen tickers | develop tickers | develop first-seen tickers | check rows | thin (dev tickers < 20) | thin first-seen (< 20) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| r4_momentum | 100+ | 95,488 | 22 | 20 | 4 | 6 | 1 | 62,135 | **yes** | **yes** |
| r4_momentum | 30-50 | 661,697 | 191 | 183 | 55 | 122 | 46 | 217,221 | no | no |
| r4_momentum | 50-100 | 262,769 | 71 | 70 | 14 | 39 | 8 | 111,236 | no | **yes** |
| r5_year | 2020 | 322,866 | 93 | 88 | 33 | 88 | 33 |  | no | no |
| r5_year | 2021 | 113,630 | 30 | 30 | 8 | 30 | 8 |  | no | **yes** |
| r5_year | 2022 | 192,866 | 49 | 48 | 14 | 48 | 14 |  | no | **yes** |
| r5_year | 2023 | 390,592 | 112 | 109 | 18 |  |  | 390,592 |  |  |
| r7_venue | XNAS primary | 811,810 | 227 | 213 | 55 | 118 | 38 | 349,750 | no | no |
| r7_venue | other primary | 208,144 | 57 | 54 | 18 | 45 | 17 | 40,842 | no | **yes** |
| r10a_first_seen | first-seen ticker | 234,764 | 73 | 73 | 73 | 55 | 55 | 54,383 | no | no |
| r10a_first_seen | repeat ticker | 785,190 | 211 | 205 | 0 | 114 | 0 | 336,209 | no | **yes** |
| r10b_eth_dominant | ETH-dominant t0 | 31,492 | 8 | 8 | 3 | 4 | 2 | 14,377 | **yes** | **yes** |
| r10b_eth_dominant | not ETH-dominant | 988,462 | 276 | 259 | 70 | 159 | 53 | 376,215 | no | no |
| r1_phase_c | late | 35,906 | 273 | 258 | 69 | 156 | 52 | 12,574 | no | no |
| r1_phase_c | mid | 318,410 | 283 | 266 | 73 | 163 | 55 | 116,735 | no | no |
| r1_phase_c | open | 28,242 | 273 | 257 | 66 | 155 | 50 | 10,457 | no | no |
| r1_phase_c | pre | 61,950 | 229 | 222 | 53 | 138 | 43 | 24,370 | no | no |
| r1_phase_c | NOT_APPLICABLE:no_contact | 575,446 | 284 | 267 | 73 | 163 | 55 | 226,456 |  |  |
| r2_since_tau_c | 30-120m | 77,314 | 219 | 208 | 54 | 127 | 40 | 29,894 | no | no |
| r2_since_tau_c | 5-30m | 25,345 | 227 | 217 | 61 | 136 | 46 | 10,055 | no | no |
| r2_since_tau_c | <5m | 4,491 | 217 | 209 | 58 | 130 | 43 | 1,847 | no | no |
| r2_since_tau_c | >=120m | 216,610 | 218 | 207 | 53 | 120 | 37 | 86,457 | no | no |
| r2_since_tau_c | NOT_APPLICABLE:no_contact | 575,446 | 284 | 267 | 73 | 163 | 55 | 226,456 |  |  |
| r2_since_tau_c | UNLABELED:before_tau | 119,476 | 235 | 225 | 62 | 144 | 48 | 35,040 |  |  |
| r2_since_tau_c | UNLABELED:no_tau | 1,272 | 3 | 3 | 0 | 1 | 0 | 843 |  |  |
| r3_price_c | 10-20 | 76,519 | 65 | 64 | 20 | 41 | 12 | 26,283 | no | **yes** |
| r3_price_c | 2-5 | 95,949 | 99 | 95 | 22 | 56 | 18 | 39,977 | no | **yes** |
| r3_price_c | 5-10 | 98,954 | 82 | 81 | 22 | 48 | 16 | 38,317 | no | **yes** |
| r3_price_c | <2 | 97,689 | 82 | 78 | 12 | 39 | 8 | 47,752 | no | **yes** |
| r3_price_c | >=20 | 75,397 | 39 | 38 | 19 | 32 | 15 | 11,807 | no | **yes** |
| r3_price_c | NOT_APPLICABLE:no_contact | 575,446 | 284 | 267 | 73 | 163 | 55 | 226,456 |  |  |
| r6_attention_c | high | 161,508 | 117 | 112 | 35 | 73 | 30 | 53,484 | no | no |
| r6_attention_c | low | 108,558 | 92 | 90 | 23 | 66 | 20 | 18,168 | no | no |
| r6_attention_c | mid | 174,442 | 147 | 146 | 29 | 72 | 16 | 92,484 | no | **yes** |
| r6_attention_c | NOT_APPLICABLE:no_contact | 575,446 | 284 | 267 | 73 | 163 | 55 | 226,456 |  |  |
| r8a_spread_c | high | 11,224 | 126 | 123 | 28 | 75 | 23 | 5,643 | no | no |
| r8a_spread_c | low | 371,015 | 284 | 267 | 73 | 163 | 55 | 135,345 | no | no |
| r8a_spread_c | mid | 62,112 | 263 | 249 | 68 | 153 | 51 | 23,148 | no | no |
| r8a_spread_c | NOT_APPLICABLE:no_contact | 575,446 | 284 | 267 | 73 | 163 | 55 | 226,456 |  |  |
| r8a_spread_c | UNLABELED:short_history | 157 | 13 | 13 | 7 | 13 | 7 |  |  |  |
| r8b_vol_c | high | 175,141 | 284 | 267 | 73 | 163 | 55 | 74,366 | no | no |
| r8b_vol_c | low | 83,933 | 237 | 225 | 63 | 146 | 52 | 26,496 | no | no |
| r8b_vol_c | mid | 185,257 | 280 | 265 | 72 | 162 | 55 | 63,274 | no | no |
| r8b_vol_c | NOT_APPLICABLE:no_contact | 575,446 | 284 | 267 | 73 | 163 | 55 | 226,456 |  |  |
| r8b_vol_c | UNLABELED:short_history | 177 | 15 | 15 | 7 | 15 | 7 |  |  |  |
| r9_halt_c | earlier halt, not within 5 min of a reopen | 36,327 | 37 | 37 | 15 | 21 | 10 | 13,417 | no | **yes** |
| r9_halt_c | inside a halt | 1,537 | 25 | 25 | 8 | 10 | 4 | 1,059 | **yes** | **yes** |
| r9_halt_c | no halt known today | 403,901 | 283 | 266 | 73 | 162 | 55 | 148,192 | no | no |
| r9_halt_c | within 5 min after a reopen | 2,743 | 39 | 39 | 16 | 22 | 11 | 1,468 | no | **yes** |
| r9_halt_c | NOT_APPLICABLE:no_contact | 575,446 | 284 | 267 | 73 | 163 | 55 | 226,456 |  |  |
| r9_halt_dayflag_c | halt day, not within 5 min of a reopen | 53,753 | 40 | 40 | 17 | 23 | 12 | 19,684 | no | **yes** |
| r9_halt_dayflag_c | no halt that day | 388,012 | 244 | 231 | 56 | 140 | 43 | 142,984 | no | no |
| r9_halt_dayflag_c | within 5 min after a reopen | 2,743 | 39 | 39 | 16 | 22 | 11 | 1,468 | no | **yes** |
| r9_halt_dayflag_c | NOT_APPLICABLE:no_contact | 575,446 | 284 | 267 | 73 | 163 | 55 | 226,456 |  |  |
| r1_phase_g | late | 71,954 | 280 | 264 | 72 | 160 | 54 | 27,535 | no | no |
| r1_phase_g | mid | 706,900 | 283 | 266 | 73 | 163 | 55 | 269,129 | no | no |
| r1_phase_g | open | 64,791 | 282 | 266 | 72 | 162 | 54 | 24,599 | no | no |
| r1_phase_g | pre | 176,309 | 261 | 248 | 63 | 148 | 48 | 69,329 | no | no |
| r2_since_tau_g | 30-120m | 162,722 | 219 | 208 | 55 | 127 | 41 | 64,800 | no | no |
| r2_since_tau_g | 5-30m | 51,259 | 221 | 210 | 59 | 131 | 44 | 21,085 | no | no |
| r2_since_tau_g | <5m | 11,224 | 224 | 213 | 59 | 134 | 45 | 4,430 | no | no |
| r2_since_tau_g | >=120m | 471,544 | 221 | 210 | 54 | 122 | 38 | 194,614 | no | no |
| r2_since_tau_g | UNLABELED:before_tau | 316,230 | 239 | 229 | 64 | 145 | 49 | 103,030 |  |  |
| r2_since_tau_g | UNLABELED:no_tau | 6,975 | 3 | 3 | 0 | 1 | 0 | 2,633 |  |  |
| r3_price_g | 10-20 | 143,707 | 63 | 62 | 20 | 40 | 12 | 49,058 | no | **yes** |
| r3_price_g | 2-5 | 255,180 | 99 | 95 | 22 | 56 | 18 | 104,700 | no | **yes** |
| r3_price_g | 5-10 | 195,404 | 83 | 82 | 23 | 49 | 17 | 75,666 | no | **yes** |
| r3_price_g | <2 | 293,658 | 82 | 78 | 12 | 39 | 8 | 140,492 | no | **yes** |
| r3_price_g | >=20 | 132,005 | 40 | 39 | 19 | 33 | 15 | 20,676 | no | **yes** |
| r6_attention_g | high | 359,452 | 117 | 112 | 35 | 73 | 30 | 128,850 | no | no |
| r6_attention_g | low | 248,823 | 94 | 91 | 24 | 66 | 20 | 43,590 | no | no |
| r6_attention_g | mid | 411,679 | 148 | 147 | 30 | 72 | 16 | 218,152 | no | **yes** |
| r8a_spread_g | high | 41,997 | 156 | 150 | 35 | 95 | 28 | 20,603 | no | no |
| r8a_spread_g | low | 789,051 | 284 | 267 | 73 | 163 | 55 | 299,347 | no | no |
| r8a_spread_g | mid | 187,795 | 275 | 259 | 72 | 160 | 54 | 70,596 | no | no |
| r8a_spread_g | UNLABELED:short_history | 1,111 | 32 | 31 | 18 | 29 | 18 | 46 |  |  |
| r8b_vol_g | high | 451,375 | 284 | 267 | 73 | 163 | 55 | 191,395 | no | no |
| r8b_vol_g | low | 174,174 | 226 | 214 | 58 | 142 | 47 | 54,954 | no | no |
| r8b_vol_g | mid | 393,160 | 278 | 262 | 72 | 162 | 55 | 144,190 | no | no |
| r8b_vol_g | UNLABELED:short_history | 1,245 | 33 | 32 | 18 | 30 | 18 | 53 |  |  |
| r9_halt_g | earlier halt, not within 5 min of a reopen | 73,841 | 37 | 37 | 15 | 21 | 10 | 28,751 | no | **yes** |
| r9_halt_g | inside a halt | 5,508 | 31 | 31 | 10 | 15 | 5 | 3,772 | **yes** | **yes** |
| r9_halt_g | no halt known today | 936,317 | 284 | 267 | 73 | 163 | 55 | 355,966 | no | no |
| r9_halt_g | within 5 min after a reopen | 4,288 | 38 | 38 | 16 | 22 | 11 | 2,103 | no | **yes** |
| r9_halt_dayflag_g | halt day, not within 5 min of a reopen | 116,487 | 40 | 40 | 17 | 23 | 12 | 44,946 | no | **yes** |
| r9_halt_dayflag_g | no halt that day | 899,179 | 244 | 231 | 56 | 140 | 43 | 343,543 | no | no |
| r9_halt_dayflag_g | within 5 min after a reopen | 4,288 | 38 | 38 | 16 | 22 | 11 | 2,103 | no | **yes** |

### 5c. Levels to pre-declare "sign-check only" (develop tickers < 20)
All tickers: resting_orders_snapshot / r10b_eth_dominant = ETH-dominant t0; level_crossings_row / r9_halt_g = inside a halt; level_crossings_row / r9_halt_c = inside a halt; level_crossings_row / r4_momentum = 100+; level_crossings_row / r10b_eth_dominant = ETH-dominant t0.
First-seen tickers: 37 levels (full list in `labels_meta.json`, key `thin_levels_develop_first_seen_lt20_tickers`); the first-seen read is thin for every R3 level of level crossings, every R9 level other than "no halt", R4 50-100 and 100+, R5 2021 (resting orders) / 2021 and 2022 (level crossings), R7 other (level crossings), R10b ETH, R6 mid (level crossings) and R3 <2 / >=20 (resting orders).

## 6. Reproduce and runtimes

```
PYTHONPATH=E:/Trading Research .venv/Scripts/python.exe research/databento_mbo/regimes/build_labels.py jobs 2       # resumable, <= 2 workers
PYTHONPATH=E:/Trading Research .venv/Scripts/python.exe research/databento_mbo/regimes/build_labels.py assemble
PYTHONPATH=E:/Trading Research .venv/Scripts/python.exe research/databento_mbo/regimes/make_labels_md.py
PYTHONPATH=E:/Trading Research .venv/Scripts/python.exe -m pytest research/databento_mbo/regimes/test_labels.py -q
```
Runtimes on the shared machine: per-event jobs about 0.6 s median per event-day after a ~50 s first-event warm-up (numba, catalog), total under 10 minutes of wall time for 633 event-days with 2 workers (one restart after a logging bug that stopped the pool, resumed from the caches); `assemble` about 5 minutes (coverage groupbys over 2.8 M rows); tests 1.5 s. The Terminal's day cache is read, never written (`DayStore.use_disk_cache=False`); `Terminal/replay_terminal/cache/market/` may have gained panel files from the `feed.market` equality check (the Terminal's own deletable cache). No file of the studies, `_mbo.py`, `config/regimes.json` or the Terminal was modified; no git command that writes was run.

## 7. Tests (`test_labels.py`, 13 passing)

Boundaries for every axis (R1 edges, R2 edges and "tau never used early", R3 edges, static maps, R6 cut edges, expanding tercile at p = 1/3 and 2/3 and the 60-value minimum with the strictly-earlier rule, halt-code edges and known-time rule, time-weighted spread value and coverage rule). Causality: expanding-tercile output is unchanged when history values at or after the query are altered; a halt known after `t` does not change the label at `t`; a synthetic 12-hour day's labels (R1, R2, R3, R6, R8a, R8b, R9, raw sigma and spread) at five times are identical when every quote, trade and panel join after `t` is removed; own ticker is excluded from the other-name count; the label sigma equals `build.grid_arrays` output.

## 8. Not labelled, and why

- 2024 (seen slice) and 2025 (sealed): not opened.
- The three event-days above (no source artifact, tape not loadable).
- Rows before the first valid quote of a day (R3 `no_mid`, R8 `no_value`), the first ~10 minutes of valid history (R8 `short_history`), 16:00 snapshots (R1 `after_1600`), rows before tau / without tau (R2).
- Order-level attributes (age, size, side) are not regime axes and are not touched; labels do not depend on the order.
- Nothing about outcomes: no per-level outcome rate, count of pulls, stalls, breaks or reaches was computed.
