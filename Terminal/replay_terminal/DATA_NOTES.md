# Replay Terminal — Stage 0 data notes

Written 2026-11-07, branch `tool/replay-terminal`. Every number below comes from a script in
`Terminal/replay_terminal/scripts/` (named per section). Nothing here touched `D:`; every DuckDB connection was
`read_only=True` through `src/data/db.py`. T0 check: `tools/verify_claude_md_indices.py` → ALL INDICES CLEAN
(next free decision D42).

One honesty note on 2025 (decision D40): Stage 0 read **no 2025 tick rows and no 2025 prices**. It did read 2025
*metadata* — event counts in the catalog, folder file sizes, fundamentals row counts. The four timing events are
2021–2024.

## 0. Five things that change the design (read these first)

1. **`conditions` and `indicators` are not in DuckDB.** `filtered_trades` has no `conditions`; `filtered_quotes` has
   no `conditions` or `indicators`. They exist only in the per-event parquet files
   (`data/filtered/<TICKER>_<DATE>_<MOM>/trades.parquet`, `quotes.parquet`). The brief's hover codes, the
   condition-code closing-print markers and the print-filter toggles therefore need the parquet files, not the table.
2. **`momentum_events_canonical` cannot be queried live.** The view contains `SELECT DISTINCT … FROM filtered_trades`
   and the same on `filtered_quotes` (~8.7B rows scanned) and re-evaluates it on every reference. My first census
   query ran for minutes and was killed. The app builds its own catalog once
   (`scripts/build_events_catalog.py`, **436 s**, 23,268 rows → `cache/events_catalog.parquet`) and never touches the
   view again.
3. **The same ticker-day is stored several times.** Each event folder holds T-3…T+3, so a ticker with events on
   consecutive days carries the same session in up to 5 folders. GME 2021-01-28: DuckDB returns 8,791,027 rows from
   5 folders; the distinct rows are 2,097,757 (four folders hold identical copies, a fifth holds 399,999). Any
   ticker-day read must pick one copy or dedupe. A naive `WHERE ticker=? AND sip_timestamp BETWEEN …` over-counts.
4. **The busiest days are truncated (vendor row caps).** AMC 2021-06-02 trades: exactly 3,600,000 rows, first print
   **12:16 ET** (quotes for the same day start 04:00). The AMC flanking copies hold 2,400,000 and 750,000 rows —
   round numbers again. So the morning of the biggest event is missing from the data. The Phase 8 flag
   `flag_possible_row_cap` (`results/phase_8/artifacts/a101_labels.parquet`) marks only 8 of 15,763 events, so the
   app needs its own coverage test (round row count + first print far after 04:00) and a visible banner.
5. **The environment is offline and the layout/chart libraries the brief names are not here.** See §8.

## 1. Schemas  (`scripts/stage0_minute_bars_fundamentals.py`, plus `DESCRIBE` calls)

Clock: **`sip_timestamp`, BIGINT nanoseconds since the UTC epoch**, on both trades and quotes (values ≈ 1.6e18).
`participant_timestamp` is the exchange's own clock; `sequence_number` breaks ties within a nanosecond.

| Table | Columns |
|---|---|
| `filtered_trades` (4.90B rows) | `exchange` BIGINT, `id` VARCHAR, `participant_timestamp`, `price` DOUBLE, `sequence_number`, `sip_timestamp`, `size`, `tape`, `trf_id` DOUBLE, `trf_timestamp` DOUBLE, `correction` DOUBLE, `ticker`, `event_date` DATE (the *folder's* event date), `momentum_pct` (the folder's) |
| `filtered_quotes` (3.78B rows) | `ask_exchange`, `ask_price`, `ask_size`, `bid_exchange`, `bid_price`, `bid_size`, `participant_timestamp`, `sequence_number`, `sip_timestamp`, `tape`, `ticker`, `event_date`, `momentum_pct` |
| **parquet only** | trades: `conditions list<int64>`; quotes: `conditions list<int64>`, `indicators list<int64>` |
| `momentum_events` (spine) | `ticker`, `date`/`event_date` (VARCHAR; one is NULL per row), `prev_close`, `open`, `high`, `low`, `close`, `event_*`, `event_volume`, `momentum_pct`, … — **D4: display-only, never drawn as price or volume** |
| `momentum_events_canonical` (view) | `ticker`, `event_date_canonical` VARCHAR, `momentum_pct`, `source_file` (`file1` = 2020–24, `file2` = 2025), `instrument_class`, `in_scope`, `trades_ingested`, `quotes_ingested`, `coverage_class` (`full_window` / `event_day_only`), `quotes_full_window`, `clean_window`, `flag_*`, `flag_eth_dominant_t0` … |
| `event_minute_bars_v2` (45.9M rows) | `ticker`, `event_date_canonical` DATE, `momentum_pct`, `session_offset` (−3…+3), `segment` (`premarket`/`rth`/`post`), `minute_index` (minutes since **04:00 ET**, 0–959), `n_trades`, `volume` HUGEINT, `vwap`, `high`, `low`, `first_price`, `last_price`, `first_trade_ts`, `last_trade_ts` — **15,763 events** (all in-scope 2020–2024), tick-derived |
| `event_fundamentals.parquet` (20,951 rows) | `event_id` (= folder name, e.g. `ACRV_2024-04-09_101.35`), `ticker`, `cik`, `t0_ns`, `t0_source`, `flg_*` (last filing form/accepted ns/dilution flag), `shs_shares_outstanding` + `shs_*`, `fin_*`, `si_shares_short` + `si_settlement_date`, `spl_*` (reverse split, last ratio) |

Fundamentals coverage: shares outstanding on 16,099 of 20,951 events; short interest 20,377; last-filing form 20,683;
reverse split in 365 d on 4,122; financials (revenue) 7,916. `t0_source` tiers: 15,259 `minute_a102`, 5,582
`first_trade_fallback`, 110 `nanosecond_poll1` (matches D33). Two standing caveats for the card: short interest is
**settlement-dated, so it leaks** (median 7 days early); shares outstanding is as-filed with no split adjustment (D31).

Trade condition dictionary: `docs/massive_trade_conditions.json` is **partial** — 9 codes with full attributes
(2, 7, 8, 9, 12, 14, 15, 37, 41) and 6 named (13, 16, 21, 38, 52, 53). Codes outside it show as the bare number;
the file says not to infer a meaning. Closing prints = **8** (Closing Prints) and **15** (Official Close, not an
execution; `updates_last=false`); 16 = official open; 38 = corrected consolidated close.

Exchange ids: **the repo has no id → venue table** (`config/attention_excursion_b1.json` says so). Census-inferred
only: 12 = Nasdaq-listed cross venue, 10 = NYSE-listed cross venue, 1 = NYSE American (**unverified**). The app shows
the numeric id and takes an optional user-editable label map.

## 2. How trades and quotes are stored  (`stage0_overlap_and_siblings.py`)

- **Two copies of the same data.** (a) DuckDB tables, no `conditions`; (b) `data/filtered/<folder>/` parquet,
  one file per side, **one row group**, ~24,609 folders with trades and 23,003 with quotes (the other ~1,600 are
  trades-only events). Order is the vendor's; always `ORDER BY sip_timestamp, sequence_number`.
- **Repair siblings.** 3,885 `trades_repair_1c.parquet` / `quotes_repair_1c.parquet` files sit beside the main
  files (Phase 1c heals). DuckDB includes them: DRUG_2021-11-15 has 59,683 main + 346 repair = 60,029 rows, and
  DuckDB holds 60,029. A parquet read must therefore **union main + repair**. The repair schema adds a null-typed
  `correction` column.
- **Folder layout caveat.** The `filtered/` root also contains a stray file, `filtered_events_power_law_q05.parquet`,
  so directory walks must skip non-directories.
- **Provenance.** `filtered/` is Confirmed (primary research surface). `daily/`, `minute/`, `second10/`,
  `quote_data/` are Inferred — if shown at all they are labelled baseline-only. `trade_data/` is not touched.

## 3. Query timings  (`scripts/stage0_timing.py`; one ticker, one 04:00–20:00 ET session)

Each case run twice in one process: "cold" = first run, "warm" = immediate repeat. The OS file cache was not
flushed, so "cold" is the *best case for a first open*, not a power-on figure. Seconds. Times include the
`sip_timestamp` range filter and the list columns (`conditions`/`indicators`) for the parquet path; they do **not**
include sorting, dedupe, or encoding for the browser.

| Event (rows trades / quotes, deduped) | DuckDB trades cold / warm | DuckDB quotes cold / warm | Parquet trades cold / warm | Parquet quotes cold / warm |
|---|---|---|---|---|
| **Small** CYCN 2024-07-17 (358 / 1,068) | 0.77 / 0.06 | 0.79 / 0.05 | 0.47 / 0.00 | 0.05 / 0.00 |
| **Typical** ABOS 2023-05-05 (6,730 / 4,916) | 0.07 / 0.05 | 0.10 / 0.04 | 0.04 / 0.00 | 0.02 / 0.00 |
| **Large** GME 2021-01-28 (2,097,757 / 273,081) | 3.56 / 1.02 *(8.79M rows: dup)* | 1.73 / 0.37 *(1.37M: dup)* | 1.32 / 0.31 | 0.22 / 0.04 |
| **Huge** AMC 2021-06-02 (3,600,000 / 1,741,577, capped) | 2.55 / 0.78 *(6.75M: dup)* | 2.14 / 0.65 *(4.78M: dup)* | 1.55 / 0.38 | 0.58 / 0.13 |

Reading it:
- The ~2 s cache threshold is crossed only on the biggest sessions, and only through DuckDB, where much of the time
  is moving duplicate rows. The parquet path is faster *and* carries the condition codes.
- The first DuckDB query of a process can cost **7–9 s** with nothing else wrong (CAPS, first run: 8.65 s, while
  other scans were running; 0.74 s on a rerun). Plan for one slow first request, not for every request.
- A cache is still worth building, for a different reason than speed: first open does the union (main + repair),
  the dedupe, the sort, the condition-code decode, the coverage test, and the 7-day-file → 1-day slice once. A
  527 MB folder file is re-read in full (1.5 s) every time a different day of it is opened.
- Browser load is the real cost on huge days: 3.6M trades × ~30 bytes decoded ≈ 100 MB typed arrays. The wire format
  should be raw column buffers (not JSON) and the first view should be server-decimated.

## 4. Other tickers on a given day  (estimate from the cached catalog + the XNYS session calendar)

- **No index and no market-wide name exists.** SPY, QQQ, IWM, DIA, sector ETFs and VIX are absent from
  `filtered/`, `daily/`, `minute/`, `second10/`, `quote_data/` and the `nautilus_catalog` listing.
  Only TQQQ and SQQQ appear, each with **one minute-bar file dated 2025-04-09** (sealed year). So the Stage 4
  "market-wide panel" has nothing to show; cross-market viewing means the event names themselves.
- **Flanking sessions add tickers.** An event's T-3…T+3 window carries tick data for that ticker on the days around
  it, so a date has more names with ticks than events. Median per day, 2020–24 (full-window events only count their
  flanks; `event_day_only` events count one day):

| Year | event names / day (median, max) | names with ticks / day (median, max) | flanking-only (median, max) |
|---|---|---|---|
| 2020 | 9, 243 | 62, 523 | 51, 475 |
| 2021 | 6, 39 | 35.5, 148 | 30, 129 |
| 2022 | 8, 58 | 48, 125 | 40, 114 |
| 2023 | 11, 37 | 63.5, 134 | 53, 117 |
| 2024 | 18, 67 | 104, 239 | 86, 212 |

  Only 4 calendar days carry tick data without an event that day. "Market day" can therefore show the event names
  *and* the same-window names that are flanking them; the app marks which is which.

## 5. Prior close

A tick-derived prior close **exists** for the 15,763 in-scope 2020–2024 events:
`results/attention_excursion/b1/artifacts/t1_prior_close.parquet` (`event_id`, `prior_close_exact`,
`prior_close_source`, `prior_close_ts`). It is the listing venue's closing cross (codes 8/15):
`listing_cross` 14,002, `listing_official` 1,473, `last_rth_print` 247 (the brief's fallback, already applied
there), unavailable 41.

**Gap:** the 5,188 in-scope 2025 events and all 2,317 out-of-scope events have no row. For those the app computes,
on the fly from the prior session's ticks, the same rule (codes 8/15 on the listing venue) and falls back to the
last regular-hours print, and **labels the source** on the chart. Listing venue comes from
`results/phase_1b/artifacts/ticker_reference_snapshot.parquet`.

## 6. The +30% crossing

`results/attention_excursion/b1/artifacts/t2_tau.parquet`: `tau_ns`, `tau_price`, `tau_session_segment`,
`tau_available`, `tau_reason`. 15,519 events cross; 203 `never_crosses` (the tick rule; the spine said they did);
41 have no prior close. Rule: first print at or after 04:00 ET with price ≥ 1.30 × prior close.
**Caveat (known, in memory + D-record):** stored `tau_ns` is float64-rounded to a multiple of 256 ns, off by up to
128 ns from the true print. Harmless for a marker on a millisecond display; the marker will snap to the print at
`tau_price` within ±128 ns and say so in the tooltip. 2025 events have no stored tau; the app computes it live with
the same rule and labels it.

## 7. Events per day  (`stage0` catalog queries; `cache/events_catalog.parquet`)

23,268 events, 2020-01-03 → 2025-10-31; **20,951 in scope** over **1,465 trading days**.

| Year | in scope (events / days) | out of scope (events) | source |
|---|---|---|---|
| 2020 | 3,439 / 252 | 355 | file1 |
| 2021 | 1,932 / 252 | 292 | file1 |
| 2022 | 2,279 / 251 | 261 | file1 |
| 2023 | 3,021 / 250 | 237 | file1 |
| 2024 | 5,092 / 252 | 449 | file1 |
| **2025 (sealed, D40)** | **5,188 / 208** | 723 | file2 |

Events per in-scope day: min 1, median 11, max **243 (2020-03-19)**; next 141 (2020-03-24), 101 (2020-03-25),
90 (2020-11-09). Coverage of in-scope events: 15,378 full-window with quotes, 5,394 event-day-only, 179 without
quotes (98 full-window trades-only + 81 event-day-only). Months of 2025 present: Jan–Oct (463–705 events/month).

## 8. Environment: what is installed (D14: offline)

- **Python (.venv, 3.11):** duckdb 1.4.4, pyarrow 23.0, pandas 2.3, numpy 2.4, **aiohttp 3.13**, tornado 6.5,
  orjson, **plotly 6.5.2 (ships `plotly.min.js` offline)**, pillow, pytest. **No FastAPI/starlette/uvicorn/flask.**
  `exchange_calendars` (XNYS) is available.
- **Node 24.13 / npm 11.8**, no project `node_modules`. The npm cache holds only: `lightweight-charts` 5.2.1 (+
  `fancy-canvas`), `esbuild`, `vite`, `rollup`, `typescript`, `playwright`, `postcss` and a few type packages.
  **Not available offline:** uPlot, dockview, GoldenLayout, FlexLayout, apache-arrow (JS).
- Consequences, and the decisions I need from Cooper, are in the Checkpoint 0 message.

## 9. Not yet done in Stage 0 (flagged, not hidden)

- Per-session row counts for the whole dataset (to count how many ticker-sessions look row-capped) need one more
  full-table scan (~7 min, same cost as the catalog). Proposed as a one-time `session_index` build in Stage 1.
- Event-folder `trades.parquet` has the schema above for the dozen folders I opened, but I have not opened all
  24,609; `CAPS_2022-04-08_46.00` is a degenerate 1-trade, trades-only, 483-byte file with a reduced column set
  (no `exchange`). The reader must tolerate missing columns.
