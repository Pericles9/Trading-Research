# Databento Nasdaq MBO (XNAS.ITCH) — provenance, semantics, status

Written 2026-12-15. Source: Databento Historical API, dataset `XNAS.ITCH`, schema `mbo` (Nasdaq's own order-by-order feed).
Bought with free credits ($125 balance at signup). **Provenance: new vendor, Confirmed as delivered; not reconciled to the
Massive tape beyond the pilot checks below. The Terminal viewer is display only (sealed-2025 gate unchanged). Since 2026-12-15 a separate line of work feeds the same files to indicators and models as `feed.mbo` (`indicators/_mbo.py`, commits 4a3d8aa, dad9285, b7f687c); that use is governed by its own plans, not by this note.**

## What it is, and is not
- **Nasdaq's book only.** Not consolidated: the other venues' orders are not in it. Nasdaq-routed prints were 7-44% of SIP prints
  on the 17 pilot event-days 2020-24 (median about 26%, `pilot_validation.json`).
- Timestamps are the exchange clock, full nanoseconds (0% millisecond-aligned on all 20 pilot files; the 2025 SIP tape in `filtered/`
  is 100% millisecond-aligned on 20 of 20 sampled events, so MBO is the finer clock for the prints it carries).
- Raw files: `data/databento_mbo/raw_csv_zst/<TICKER>_<DATE>.mbo.csv.zst` (zstd CSV, raw int ns, fixed-point 1e-9 prices; the
  environment has no DBN decoder). `data/databento_mbo/manifest.jsonl`: request window, quoted cost, record count, sha256 per purchase.
  Window bought: 00:00-20:00 ET of the event day (the 00:00 start adds one record, the start-of-day reset the book rebuild needs).
- Never write to D:. `data/` is git-ignored; the manifest is the record.

## Book semantics (verified, not assumed)
Add / Cancel / Modify / Clear change the book. **Trade and Fill are informational: the size leaves through the Cancel.** Subtracting on
Fill as well double-counts (first replay gave 529 unknown order ids on CPSS 2020-04-16; after the fix 0 unknown ids and 0 negative sizes
on all 20 pilot files). `Terminal/replay_terminal/mbo_store.py::build_track` is the rebuild; `tests/test_mbo_store.py` checks it against
a brute-force loop.

## Pilot validation (20 event-days, $0.177; `results/databento_mbo/artifacts/pilot_validation.json`)
| Check | Result |
|---|---|
| Row count = quoted record count | 20 of 20 |
| Book consistency (unknown ids, negative sizes) | 0 and 0 on 20 of 20 |
| MBO trades with a SIP print of the same price and size within 2 s | 100% on 17 of 17 (2020-24) |
| Offset SIP minus MBO, median | 16-25 microseconds on 15 of 17 events (STG 2022-12-02: 0.35 ms; DNA 2024-04-29: 0.36 ms); the 95th percentile runs from 0.02 ms to over 1 s |
| Nasdaq best round-lot bid/ask inside the consolidated NBBO (1-minute checkpoints, 5 ms alignment) | median 95% (range 75-100%, n = 17). Counting odd lots too: median 71% |

Open: the round-lot book still sits outside the NBBO at 0-25% of checkpoints on some days (CPSS 2020-04-16 75%, WKHS 82%). Causes untested
(quote staleness at the 5 ms alignment, the NBBO rules of the period, hidden or peg orders). Do not read the layer as the NBBO.

## In the Terminal
Routes (all refuse sealed years with the same check as every data route; replay clips at `clock` on the server BEFORE any aggregation):
`GET /api/mbo` (best round-lot bid / ask rows), `/api/mbo/heat` (full-resolution resting-size raster, gzip), `/api/mbo/trades` (Nasdaq prints,
aggressor side from the exchange's own field), `/api/mbo/book` (the book at one instant: size and order count per level), `/api/mbo/events`,
plus `/api/day.mbo`, `/api/events[].has_mbo`, `/api/calendar[].n_mbo`. Nothing strategy- or indicator-facing reads MBO.

Chart toolbar switch "MBO" (top right). What it draws (gear menu, chart panel settings):
- **Heat** (`mboHeat`): resting size by (time, price) at one device pixel per column and one row per tick (or per pixel row when ticks are smaller).
  Columns sit on the fixed 1-2-5 ladder at most one pixel wide, so panning never re-bins. Cell = `peak` (largest size held for a positive time in the
  column: flashes show; default) or `mean` (time-weighted) (`mboAgg`); price rows take the largest level in them. Tinted by side (`mboSide`: bids teal-green,
  asks red; the empty gap is the spread) or one palette by size. Colour scale is auto (99.5th percentile of occupied cells maps to the top) or fixed in
  shares (`mboScale`); the legend at the bottom left is in real shares (log). Rows 5 px or taller get a faint line at their top edge.
- **Best round-lot bid / ask** (`mboLines`): dashed step lines.
- **Nasdaq prints** (`mboTrades`, on in the MBO layout): bubbles, area proportional to shares, colour by the exchange-reported aggressor side (green = buyer
  aggressed, red = seller, grey = none given). Raw up to 6,000 prints in the fetch window, otherwise summed per (time cell, price row, side) and drawn small.
- **Book profile + hover** (`mboProfile`): the book at the cursor time (right edge / the clock when the cursor is elsewhere) as bars on the right edge, and a
  tooltip line with the exact resting size and order count at the price under the cursor, the best bid / ask, and the print under the cursor.
Wire format of `/api/mbo/heat`: `[u32 header_len][JSON header][column c: uint8 [ny][nx]]`, byte = `2 * q + side`, `q = 1 + floor(126 ln(1 + size) / ln(1 + 1e6))`
(about 9% steps; 0 = nothing), gzip level 1 (0.5 kB to about 125 kB on the pilot days). A client extends a picture it holds by sending the grid it holds
(`bin_ns`, `h`, `p0`, `p1`, `ny`) and gets exactly that grid back; in Replay only the tail since the last paint is fetched.
Tests: `tests/test_mbo_store.py` (rebuild, raster, trades, book against brute-force loops, clock no-look-ahead), `tests/test_mbo_server.py` (HTTP, seal),
`tests/js/mbo_layer_test.mjs` (client layer against a live server).

## Purchases
**2026-12-15 pilot:** 20 event-days, $0.177 (above).

**2026-12-15 bulk run (Cooper: "keep pulling data"; run limits $60 total, $0.05 per event, event-day 00:00-20:00 ET, `mbo`, csv+zstd).**
Driver `research/databento_mbo/run_purchase.py` (wraps `buy.buy_one`; ranked order from `sample_ranked_351c968555.parquet`).
- **Whole ranked prefix processed (ranks 1-7062).** Bought 6,766 event-days this run for $54.03 (863.3M records, 24.6 GB); with the pilot
  6,786 manifest rows ($54.21, 866.2M records, 24.66 GB; 6,785 distinct files, see the LYRA note). Per run, by year (n / $): 2020 1,504 / 10.40,
  2021 644 / 6.35, 2022 741 / 5.96, 2023 908 / 6.27, 2024 1,294 / 10.40, 2025 1,675 / 14.66. By event-day trade-count tercile: low 2,190 ($1.99),
  mid 2,570 ($13.42), high 2,006 ($38.62).
- **Not bought in this run: 268 events over the $0.05 cap** (quotes $0.0501-$1.149, median $0.071, total $25.29; includes all 24
  heavy-tail events, $5.78; bought afterwards, next section), and **4 events whose symbol XNAS.ITCH could not resolve that day** (422 `symbology_invalid_request`, no data, $0).
  Each is a `skipped_*` row in `manifest.jsonl` (the Terminal inventory reads only `status == bought`). Nothing affordable under the cap is left.
- **Checks (all 6,786 bought rows, no failures):** file exists, non-empty, size equals the manifest; row count equals the quoted record count;
  the Terminal's own `build_track` gives 0 unknown order ids and 0 negative sizes; sha256 recomputed on a random 150, all match.
  Re-quote immediately before each purchase equalled the dry quote to the cent on every event; batch cost equalled the dry quote of the eligible events.
  The vendor's billed amount is not observable through the API used here, so billed-versus-quote is verified only as re-quote-versus-quote.
- Defects of the run, small: LYRA 2022-04-11 appears twice in the ranked file (ranks 48 and 49) and was bought twice in a race ($0.0021 wasted; two
  manifest rows, identical sha, one file); one in-flight download (VEON 2022-03-04) was interrupted when the first sequential driver was replaced by
  the parallel one, and was bought again afterwards (it may have been billed twice, at most its own quote).
- The Terminal viewer's sealed-2025 gate is unchanged.

**2026-12-16 over-cap run (Cooper: "buy the over cap events"; limits $30 for the run, $1.25 per event).** Same driver with `--retry-over-cap --per-event-cap 1.25
--budget 30 --batch 300` (state file `results/databento_mbo/artifacts/run_2026-12-16_state.json`); the free dry quote came first ($25.2891 for 268 events).
- **Bought all 268 for $25.2891** (404.1M records, 11.07 GB; largest $1.1491), equal to the dry quote and to the re-quote on every event. By year (n / $):
  2020 54 / 4.67, 2021 38 / 3.88, 2022 20 / 1.60, 2023 17 / 1.45, 2024 58 / 5.56, 2025 81 / 8.12. Includes all 24 heavy-tail events.
- **Checks, all 268, no failures:** exists / non-empty / size equals the manifest, row count equals the quote, sha256 recorded, and `build_track` gives
  0 unknown order ids and 0 negative sizes (verification took 31 minutes).
- **Cumulative after both runs and the pilot (from `manifest.jsonl`):** 7,054 `bought` rows, 7,053 distinct files (LYRA 2022-04-11 twice), **$79.50**,
  1,270.2M records, 35.73 GB. 4 symbol-unresolved events remain unbought ($0). The whole ranked prefix (ranks 1-7062) is now bought except those 4.
  The heavy tail is in, so the sample is no longer missing the most active event-days.

**2026-12-19 run: every 2023 and 2024 event (Cooper: "buy all of 2023 and 2024"; limits $43 for the run, $0.50 per event).** Same driver with the new
`--years 2023,2024` (every ranked-file event of those years, in or out of the prefix, so the 3-per-ticker cap no longer applies to them), `--data-root`
(a git worktree has no `data/` of its own) and `--workers 20` (state file `results/databento_mbo/artifacts/run_2026-12-19_state.json`).
- Free dry quote first: $41.4725 for 5,730 events, largest $0.4405. **Bought all 5,730 for $41.4725** (662.7M records).
- **Checks, no failures:** per batch, size, row count against the quote and `build_track`; afterwards all 8,014 files of 2023-24 matched the manifest's
  size and sha256.
- **2023-24 is complete: 8,014 of 8,017 eligible event-days, 28.94 GB.** Unbought because XNAS.ITCH cannot resolve the symbol that day: PROP 2023-12-22,
  SKYE 2024-04-10, PSIX 2024-12-20.
- **Cumulative:** 12,783 event-days, 54.35 GB, **$120.97 of the $125 credit** by the sum of quotes (the portal holds the billed balance).
- **Coverage is now uneven by year.** 2023-24 hold every eligible event; 2020-22 and 2025 still hold only the capped sample (a ticker's first 3 events),
  which under-represents repeat runners. A study that pools years, or compares them, must say which set it used. A study run before 2026-12-19 on
  "all events with MBO" is reproduced by keeping manifest rows with `bought_utc` before 2026-12-20T01:53Z.
- Parallel downloads took about 3 minutes per 250 events at 20 workers against about 7 at 5.
