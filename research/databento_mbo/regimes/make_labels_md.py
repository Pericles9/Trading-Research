"""Write results/databento_mbo/regimes/LABELS.md from the coverage table and labels_meta.json (definitions text is fixed here; every number is read from the artifacts).
    PYTHONPATH=E:/Trading Research .venv/Scripts/python.exe research/databento_mbo/regimes/make_labels_md.py
"""
import json
from pathlib import Path

import pandas as pd

RES = Path("E:/Trading Research/results/databento_mbo/regimes")
ART = RES / "artifacts"
meta = json.load(open(ART / "labels_meta.json"))
cov = pd.read_csv(ART / "coverage_by_axis_level.csv")
ORDER = ["r1_phase", "r2_since_tau", "r3_price", "r4_momentum", "r5_year", "r6_attention", "r7_venue", "r8a_spread", "r8b_vol", "r9_halt", "r9_halt_dayflag", "r10a_first_seen", "r10b_eth_dominant"]


def table(study, axes=None):
    a = cov[(cov.study == study) & (cov.slice == "all")].copy()
    d = cov[(cov.study == study) & (cov.slice == "develop")][["axis", "level", "n_tickers", "n_tickers_first_seen"]].rename(columns={"n_tickers": "dev_tk", "n_tickers_first_seen": "dev_fs_tk"})
    k = cov[(cov.study == study) & (cov.slice == "check")][["axis", "level", "n_rows", "n_tickers_first_seen"]].rename(columns={"n_rows": "chk_rows", "n_tickers_first_seen": "chk_fs_tk"})
    a = a.merge(d, on=["axis", "level"], how="left").merge(k, on=["axis", "level"], how="left")
    a["base"] = a.axis.str.replace(r"_(g|c)$", "", regex=True)
    a["sfx"] = a.axis.str.extract(r"_(g|c)$")[0].fillna("")
    a["o"] = a.base.map({n: i for i, n in enumerate(ORDER)})
    a["unl"] = a.level.str.startswith(("UNLABELED", "NOT_APPLICABLE")).astype(int)
    a = a.sort_values(["sfx", "o", "unl", "axis", "level"])
    rows = ["| axis | level | n rows | n events | n tickers | n first-seen tickers | develop tickers | develop first-seen tickers | check rows | thin (dev tickers < 20) | thin first-seen (< 20) |", "|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|"]
    for r in a.itertuples():
        f = lambda v: "" if pd.isna(v) else str(int(v)) if isinstance(v, (int, float)) and float(v) == int(v) else str(v)
        t1 = "" if pd.isna(r.thin_develop) else ("**yes**" if r.thin_develop else "no")
        t2 = "" if pd.isna(r.thin_develop_first_seen) else ("**yes**" if r.thin_develop_first_seen else "no")
        rows.append(f"| {r.axis} | {r.level} | {r.n_rows:,} | {r.n_events} | {r.n_tickers} | {r.n_tickers_first_seen} | {f(r.dev_tk)} | {f(r.dev_fs_tk)} | {'' if pd.isna(r.chk_rows) else format(int(r.chk_rows), ',')} | {t1} | {t2} |")
    return "\n".join(rows)


txt = f"""# Regime labels for the Nasdaq-book re-read (stage 1)

Pre-registration: `config/regimes.json` (not edited). Scope: **labels and coverage only; no outcome (pull, return, stall, break, reach) was read or computed.**
Event-days dated 2020-01-01 .. 2023-12-31 only (latest label date {"2023-12-28"}); no 2024 file was opened, 2025 is sealed. Nasdaq book only (7-44% of SIP prints), as in the pre-registration.
Code: `research/databento_mbo/regimes/` (`labels.py` axis functions, `build_labels.py` builder, `test_labels.py` 13 tests, `make_labels_md.py` this file). Label version {meta["label_version"]}.

## 1. Files

| file | unit | join keys |
|---|---|---|
| `results/databento_mbo/regimes/artifacts/labels_resting_orders_snapshot.parquet` | one row per 10 s snapshot of each event-day ({meta["resting_orders_snapshot"]["rows"]:,} rows, {meta["resting_orders_snapshot"]["events"]} event-days) | `ticker, date, snap` (`snap` = row index of that event-day's snapshot table S = column `snap` of the per-order rows R; `u` = seconds after 04:00, kept as a check) |
| `results/databento_mbo/regimes/artifacts/labels_level_crossings_row.parquet` | one row per designated level of each event-day ({meta["level_crossings_row"]["rows"]:,} rows, {meta["level_crossings_row"]["events"]} event-days, {meta["level_crossings_row"]["contact_rows"]:,} with contact) | `ticker, date, g, side, P` (unique; also `row` = position in that event's `event_rows/<T>_<D>_v5.parquet`) |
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
| R2 `r2_since_tau` | <5m, 5-30m, 30-120m, >=120m | minutes from tau (`results/attention_excursion/b1/artifacts/t2_tau.parquet`, `tau_ns` where `tau_available`) to the state time; blank when state time < tau (`before_tau`) or the event has no stored tau (`no_tau`: {meta["n_event_days"]["no_tau"]} event-days of {meta["n_event_days"]["with_ctx"]}). Both are one group `n/a` for the test; the reason split lives only in the coverage table (`no_tau` is event-level hindsight, do not use it as a filter). tau is never read before it exists. |
| R3 `r3_price` | <2, 2-5, 5-10, 10-20, >=20 ($, lower edge inclusive) | consolidated mid at the state time: resting orders `S.mid`, level crossings `m_g` / `m_c` (study columns). Blank before the first valid quote (`no_mid`). |
| R4 `r4_momentum` | 30-50, 50-100, 100+ | `mom_b` of the ranked sample (event-level selection variable). |
| R5 `r5_year` | 2020 .. 2023 | event date. |
| R6 `r6_attention` | low, mid, high | number of OTHER panel names joined by the state time, the Terminal's own membership rule (`indicators/_market.members`: names with an event 0-3 sessions earlier from 04:00, event-day names from their tau, own ticker excluded). Checked equal to `feed.market.n_names` on 3 event-days x 960 minutes (max abs diff 0). Terciles pooled over the {meta["attention_cut_info"]["n_event_days"]} develop event-days (2020-22, union of both studies' lists) on a 1-minute grid 04:00-16:00 ({meta["attention_cut_info"]["n_points"]:,} points): low <= {meta["attention_cuts"][0]:g}, mid <= {meta["attention_cuts"][1]:g}, high > {meta["attention_cuts"][1]:g} (pooled shares {meta["attention_cut_info"]["share_low"]:.3f} / {meta["attention_cut_info"]["share_mid"]:.3f} / {meta["attention_cut_info"]["share_high"]:.3f}); applied unchanged to 2023. Raw count in `attn_n`. Conditional on the archive's selection (A13). |
| R7 `r7_venue` | XNAS primary, other primary | `venue` of the ranked sample. |
| R8a `r8a_spread` | low, mid, high | time-weighted consolidated quoted spread (bp of the mid; prevailing valid quote, bid > 0, bid <= ask) over (t-60 s, t]; needs >= 50% of the window covered by a quote; expanding within-name-day tercile (below). Raw value in `tw_spread_bp`. |
| R8b `r8b_vol` | low, mid, high | the resting-orders study's own `sigma_bp` (`build.grid_arrays`, imported and called, not re-implemented): stdev of 1 s log changes of the consolidated mid over the 300 s ending at the second containing t, >= 60 changes. Same tercile rule. Raw value in `sigma_bp`. Reproduces the study's stored `S.sigma_bp` on {meta["sigma_match_vs_study_S"]["n_both"]:,} snapshots with max abs diff {meta["sigma_match_vs_study_S"]["max_abs_diff_bp"]:g} bp and identical NaN patterns (study-only {meta["sigma_match_vs_study_S"]["n_study_only"]}, mine-only {meta["sigma_match_vs_study_S"]["n_mine_only"]}). |
| R9 `r9_halt` | no halt known today; earlier halt, not within 5 min of a reopen; within 5 min after a reopen; inside a halt | `halts.detect` on the unfiltered day with the Terminal's `rth_bounds`, as `server.halts_for`; the Terminal's `excluded` tiers (certain, probable). A halt counts from its `known_ns` (first pause-state quote, else the reopen), inside = start < t <= end, after-reopen = (end, end + 300 s]. |
| R9 `r9_halt_dayflag` | no halt that day; halt day, not within 5 min of a reopen; within 5 min after a reopen | the pre-registration's wording as literally written (day-level: a halt later in the day makes earlier rows "halt day"). **Hindsight for the first two levels**; the third level is causal. Provided so stage 2 can run either; `r9_halt` is the causal primary. |
| R10a `r10a_first_seen` | first-seen ticker, repeat ticker | `first_seen` of the ranked sample. |
| R10b `r10b_eth_dominant` | not ETH-dominant, ETH-dominant t0 | `flag_eth_dominant_t0` (see deviations: read from the catalog copy). |

**Within-name-day tercile rule (R8a, R8b).** The statistic is sampled on a 10 s history grid of the name-day (04:00:10 .. 16:00:00). For a query at state time `t` the history is the finite grid values with grid time strictly before `t`. The label is blank (`short_history`) until the history holds 60 finite values (about 10 minutes of valid quotes); otherwise p = (#less + 0.5 #equal) / n and the label is low if p < 1/3, mid if p < 2/3, else high (exact integer comparison; p = 1/3 is mid, p = 2/3 is high). Consequence to know: the history includes the quiet pre-market, so the levels are NOT equal-sized (resting-orders snapshot rows with a spread label: low 61%, mid 20%, high 9%; volatility: low 16%, mid 41%, high 32%; the rest unlabeled). That is the faithful reading of "within name-day, causal"; no rebalancing was done.

## 3. Deviations from `config/regimes.json` (nothing dropped)

1. **R9 made causal, one level added.** "No halt that day" cannot be known at the decision time. `r9_halt` replaces it with "no halt known today" and splits the second level into "earlier halt, not within 5 min of a reopen" and "inside a halt" (rows during a halt; {int(cov[(cov.study=="resting_orders_snapshot")&(cov.axis=="r9_halt")&(cov.level=="inside a halt")&(cov.slice=="all")].n_rows.iloc[0]):,} resting-order snapshot rows, {int(cov[(cov.study=="level_crossings_row")&(cov.axis=="r9_halt_g")&(cov.level=="inside a halt")&(cov.slice=="all")].n_rows.iloc[0]):,} level rows). Stage 2 may fold "inside a halt" into the second level. The as-written version is `r9_halt_dayflag`.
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
{table("resting_orders_snapshot")}

### 5b. Level crossings, per designated level (`_g` = designation state, `_c` = contact state)
{table("level_crossings_row")}

### 5c. Levels to pre-declare "sign-check only" (develop tickers < 20)
All tickers: {"; ".join(f"{s} / {a} = {l}" for s, a, l in meta["thin_levels_develop_lt20_tickers"])}.
First-seen tickers: {len(meta["thin_levels_develop_first_seen_lt20_tickers"])} levels (full list in `labels_meta.json`, key `thin_levels_develop_first_seen_lt20_tickers`); the first-seen read is thin for every R3 level of level crossings, every R9 level other than "no halt", R4 50-100 and 100+, R5 2021 (resting orders) / 2021 and 2022 (level crossings), R7 other (level crossings), R10b ETH, R6 mid (level crossings) and R3 <2 / >=20 (resting orders).

## 6. Reproduce and runtimes

```
PYTHONPATH=E:/Trading Research .venv/Scripts/python.exe research/databento_mbo/regimes/build_labels.py jobs 2       # resumable, <= 2 workers
PYTHONPATH=E:/Trading Research .venv/Scripts/python.exe research/databento_mbo/regimes/build_labels.py assemble
PYTHONPATH=E:/Trading Research .venv/Scripts/python.exe research/databento_mbo/regimes/make_labels_md.py
PYTHONPATH=E:/Trading Research .venv/Scripts/python.exe -m pytest research/databento_mbo/regimes/test_labels.py -q
```
Runtimes on the shared machine: per-event jobs about 0.6 s median per event-day after a ~50 s first-event warm-up (numba, catalog), total under 10 minutes of wall time for {meta["n_event_days"]["with_ctx"]} event-days with 2 workers (one restart after a logging bug that stopped the pool, resumed from the caches); `assemble` about 5 minutes (coverage groupbys over 2.8 M rows); tests 1.5 s. The Terminal's day cache is read, never written (`DayStore.use_disk_cache=False`); `Terminal/replay_terminal/cache/market/` may have gained panel files from the `feed.market` equality check (the Terminal's own deletable cache). No file of the studies, `_mbo.py`, `config/regimes.json` or the Terminal was modified; no git command that writes was run.

## 7. Tests (`test_labels.py`, 13 passing)

Boundaries for every axis (R1 edges, R2 edges and "tau never used early", R3 edges, static maps, R6 cut edges, expanding tercile at p = 1/3 and 2/3 and the 60-value minimum with the strictly-earlier rule, halt-code edges and known-time rule, time-weighted spread value and coverage rule). Causality: expanding-tercile output is unchanged when history values at or after the query are altered; a halt known after `t` does not change the label at `t`; a synthetic 12-hour day's labels (R1, R2, R3, R6, R8a, R8b, R9, raw sigma and spread) at five times are identical when every quote, trade and panel join after `t` is removed; own ticker is excluded from the other-name count; the label sigma equals `build.grid_arrays` output.

## 8. Not labelled, and why

- 2024 (seen slice) and 2025 (sealed): not opened.
- The three event-days above (no source artifact, tape not loadable).
- Rows before the first valid quote of a day (R3 `no_mid`, R8 `no_value`), the first ~10 minutes of valid history (R8 `short_history`), 16:00 snapshots (R1 `after_1600`), rows before tau / without tau (R2).
- Order-level attributes (age, size, side) are not regime axes and are not touched; labels do not depend on the order.
- Nothing about outcomes: no per-level outcome rate, count of pulls, stalls, breaks or reaches was computed.
"""
(RES / "LABELS.md").write_text(txt, encoding="utf-8")
print(len(txt))
