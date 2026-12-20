# Replay Terminal — plan: the dynamic-LOD chart engine

Status: **in progress** (started 2026-11-07, after Checkpoint 0). This file is the hand-off: a fresh session can
resume from it plus `DATA_NOTES.md`. Update the checklist at the bottom as work lands.

## Authorizations on record (Cooper, 2026-11-07)
- "i authorize a fetch" — one-time network fetch of front-end libraries, which D14 otherwise forbids.
  **Scope used: `dockview-core` only** (the layout manager; vanilla JS, no React), installed with
  `--ignore-scripts` into an empty scratch directory and copied into `Terminal/replay_terminal/vendor/dockview/`
  with its version and licence. Nothing else was fetched. Not a decision-register entry yet (next free number
  is D42); registering it is Cooper's call.
- "build a custom charting software that dynamically renders" — replaces the Plotly / Lightweight Charts
  options from Checkpoint 0. No chart library; Canvas2D first, WebGL only if the frame budget is missed.

## The requirement, in Cooper's words
Zoom all the way in and see **individual trades**; zoom out and **don't lag** — so data is loaded dynamically
for what is on screen, at the detail the screen can show.

## Numbers that shape the design (from DATA_NOTES.md)
- Biggest session: AMC 2021-06-02, 3.6M trades + 1.74M quotes (and it is row-capped). GME 2021-01-28: 2.1M.
- A 1,600 px chart can show ≤ ~1,600 distinct x positions. Drawing more than a few hundred thousand dots is
  pointless and slow; below that, every print is shown.
- Server pulls (parquet, warm): 0.3–0.4 s for the whole huge day. So the day is loaded **once into memory**
  (numpy columns) and every viewport query is an in-memory slice — no DuckDB call per zoom.

## Architecture

### 1. Day store (server, `day_store.py`)
`load(ticker, date)` → columns, sorted by `(sip_timestamp, sequence_number)`, deduped:
- Source folder: the event's own folder if `date` is its event date; otherwise the folder with the most rows for
  that ticker-day. Union `trades.parquet` + `trades_repair_1c.parquet` (and quotes likewise). Tolerate missing
  columns (degenerate files such as `CAPS_2022-04-08_46.00`).
- Trades columns: `ts` int64 ns, `price` f64, `size` i32, `exch` i16, `tape` i8, `cond` (sorted list → interned
  code-tuple id + small lookup table), `seq` int64. Quotes: `ts`, `bid`, `ask`, `bsz`, `asz`, `bex`, `aex`, `ind`.
- Window: 04:00–20:00 ET of the session date (ET from `zoneinfo`; XNYS calendar for early closes).
- Coverage test: row count a multiple of 50,000 *and/or* first print > 04:30 ET with a late-start pattern →
  `coverage` = `{possible_row_cap, first_ts, last_ts, n}`; the UI shows a banner (never silently).
- Disk cache of the processed day: `cache/days/<date>/<ticker>_trades.parquet`, `_quotes.parquet` (deleteable).
  Memory: LRU of ~6 ticker-days (a huge day ≈ 100–150 MB).
- Prior close / crossing τ / halts-by-gap: attached as day metadata (table lookups, else computed live and
  labelled — DATA_NOTES §5–6).

### 2. LOD query (server, `lod.py`) — the core of "don't lag"
Request: `(ticker, date, t0, t1, width_px, mode, interval, clock_ns?)`. The server answers one of three shapes,
chosen by how many prints fall in `[t0, t1]` (found by `searchsorted`, O(log n)):

| Prints in view | Response | Drawn as |
|---|---|---|
| ≤ `RAW_BUDGET` (default 250,000) | **raw prints** (ts, price, size, flags) | one dot per print |
| more | **per-pixel-column aggregate** over `2×width_px` bins: first, last, min, max price, n, volume, bid/ask-side volume | high-low whisker per column + first/last ticks + volume bars; density shading by n |
| candle mode | OHLCV bars at 1 s / 10 s / 1 m / 5 m aligned to ET | candles + volume |

Aggregation is `np.minimum/maximum.reduceat` on bin edges from `searchsorted` — O(n_in_view), ~10–20 ms for 3.6M.
Quotes: raw changes when few, else per-bin last bid/ask plus min bid / max ask. `clock_ns` (replay mode) clips
`t1` server-side, so nothing after the clock is ever in the response *or* in the axis range.
Wire format: `[uint32 header_len][JSON header][raw little-endian column buffers]`, read with typed-array views —
no JSON for bulk data, no JS Arrow dependency.

### 3. Client engine (`static/engine/`)
- **View state**: `[t0, t1]` ns (BigInt-safe: store as offset from session start in f64 ms-with-fraction; display
  the integer ns from the raw buffer), price range, scale mode (price / % from prior close, linear / log).
- **Never wait on the network to paint.** On wheel/drag the view changes immediately and the *current* buffer is
  re-projected (stretched/panned) so the picture moves at once; a debounced fetch (cancel stale with
  `AbortController` + sequence ids) swaps in the refined buffer. The full-day coarse level (2,048 bins) is
  fetched at open and kept, so zooming out is instant and never blank.
- **Prefetch margin**: request `[t0 − w, t1 + w]` (one viewport each side) so panning rarely reveals a gap.
- **Renderer**: Canvas2D, `devicePixelRatio`-aware, three layers (static grid/shading → data → crosshair/overlays)
  so hover never redraws the data. Dots as `fillRect` batches on a precomputed path; if 250k dots miss 16 ms,
  switch the dot layer to a WebGL2 `POINTS` pass (decision gated on the measurement below).
- **Axes**: adaptive ET time ticks down to milliseconds; price ticks linear/log/% from prior close.
- **Interaction**: wheel = zoom about cursor (x), shift+wheel = y, drag = pan, double-click = fit, box-zoom with
  right-drag. Crosshair + hover: nearest print by binary search on the raw buffer (when aggregated, hover shows
  the column's first/last/min/max/n and "zoom for individual prints").
- **Replay hooks** (Stage 2 reuses this untouched): `setClock(ns)`, `mode = replay|hindsight`; in replay the
  y auto-scale is computed only over prints ≤ clock.
- **Screenshots** come free: compose the layers onto one canvas → PNG.

### 4. Panels around it
Layout manager = vendored `dockview-core` (Stage 3). Price chart, volume, spread, tape, quote box are panels
sharing one `ClockStore`. The engine takes a `ChartConfig` (colors, line widths, dot size, scales) so per-panel
settings and theming are data, not code.

## Acceptance tests (written before the UI is trusted)
1. **LOD correctness (pytest)**: for random ranges on GME/AMC/small days, per-bin min/max/first/last/n/volume from
   `lod.py` equal a brute-force pandas computation; raw ↔ aggregate switch has no off-by-one at bin edges.
2. **No peek (pytest)**: with `clock_ns`, no returned timestamp and no min/max exceeds the clock.
3. **Dedupe (pytest)**: GME 2021-01-28 loads to exactly 2,097,757 trades; DRUG 2021-11-15 = main + repair rows.
4. **Latency** (recorded in the plan's results table): LOD response, warm, AMC full day / 1-minute window /
   1-second window. Budget: ≤ 100 ms server.
5. **Frame budget** (headless Chrome over the DevTools protocol, as `results/chop_regime/c1/w4_wall_timing.js`
   did): scripted zoom from full day to a single print and back on AMC; report median/p95 frame time and the
   count of blank frames (target 0). Budget: p95 ≤ 16.7 ms paint, no blank frame.

## Build order
1. `day_store.py` + tests 3 (loader, dedupe, repair union, coverage flag).
2. `lod.py` + tests 1, 2, then latency (test 4).
3. `server.py` (aiohttp, read-only; `/api/days`, `/api/events`, `/api/lod`, `/api/meta`), `__main__.py`,
   `run_terminal.bat`.
4. Engine MVP: single price chart, dots/aggregate switch, zoom/pan, axes, hover. Frame test (test 5).
5. Candles toggle + volume + bid/ask + session shading + markers (Stage 1 remainder).
6. Then Stage 2 (replay clock) on the same engine.

## Risks and how they are handled
- **Dot overdraw at 250k** → measured in test 5; WebGL fallback is pre-planned, not a surprise.
- **Float time precision**: ns epochs (1.6e18) exceed f64's 2^53. Client time = ns since the session's 04:00 ET
  as f64 ms (max 5.76e7 ms, sub-µs precision); exact ns kept as a separate int64 column for hover/tooltip.
- **Capped / partial days**: the chart draws what exists and the banner says what is missing.
- **Memory on a 243-event day**: only the focused ticker-days are held; grid/leaderboard panels read the
  minute-bar layer (`event_minute_bars_v2`) instead of ticks.

## Checklist
- [x] plan written + committed
- [x] dockview-core 8.8.3 vendored (MIT; see vendor/dockview/VERSION.txt)
- [x] day_store + tests (10 pass: counts == DuckDB oracle, GME dedupe, repair union, row-cap flag, degenerate file)
- [x] lod + tests (20 pass) + latency numbers (below)
- [x] server + launcher (python -m Terminal.replay_terminal, run_terminal.bat; sealed-2025 setting enforced server-side with a 403)
- [x] engine MVP + frame-budget numbers (below)
- [x] Stage 1 remainder (candles 1s/10s/1m/5m, volume, bid/ask, spread panel, session shading, markers, hover, % and log)
- [x] processed-day disk cache (AMC first open 4.2 s -> 0.17 s; 70 MB for that day)
- [x] Stage 2 (replay engine) built: ClockStore, transport, scrub bar, tape, quote panel, replay/hindsight modes, no-peek checks, playback fps (below)
- [x] Quote age indicator (Cooper's request, 2026-11-07): per print, at the cursor, at the clock, in the tape, and a meter in the quote panel

## Results log
**LOD latency, server side, warm, median of 15** (`scripts/bench_lod.py`, 2026-11-07; includes searchsorted +
reduceat + wire packing, excludes HTTP). Budget was <= 100 ms.

| Session | Full day | 1 hour | 1 minute | 1 second |
|---|---|---|---|---|
| AMC 2021-06-02 (3.6M trades) | 50 ms -> 537 bins (0.04 MB) | 17 ms -> 1,500 bins | 0.1 ms -> 22,092 raw | 0.0 ms -> 445 raw |
| GME 2021-01-28 (2.10M) | 28 ms -> 1,076 bins | 2.5 ms | 0.1 ms -> 8,221 raw | 0.0 ms -> 704 raw |
| ABOS 2023-05-05 (6.7k) | 0.1 ms, all raw | 0.0 ms | 0.0 ms | 0.0 ms |

Day load (parquet -> sorted numpy, no disk cache yet): AMC 3.3 s, GME 1.1 s, ABOS 0.1 s. Side classification
(once per day): 0.32 s on AMC. Bars/quotes queries are in the same or lower range. **Open item:** the processed-day
disk cache is not implemented yet (loads above are from the source parquet).


**Frame budget** (`scripts/frame_budget.py`; headless Chrome 1600x900, software-rasterised Canvas2D with no GPU, so a
conservative floor; 2026-11-07). Script: a 241-step log zoom from the full session to a 2 ms window around a real print
and back, then 300 pan steps at a 1-minute span. Each step is `setView()` plus one animation frame. Render cost per
frame in ms (median / p95 / max). **Blank** = nothing drawn although the server's true print count for that view is
above zero. **Stale** = part of the frame came from the whole-session overview because the finer buffer had not landed.

| Session | Zoom in | Zoom out | Pan 1 min | Blank (in / out / pan) | Stale (in / out / pan) |
|---|---|---|---|---|---|
| AMC 2021-06-02 (3.6M) | 0.8 / 3.0 / 8.0 | 0.9 / 9.4 / 11.2 | 1.0 / 1.8 / 2.6 | 0 / 0 / 0 | 11/241, 27/241, 66/300 |
| GME 2021-01-28 (2.1M) | 1.0 / 3.7 / 8.4 | 1.0 / 6.1 / 7.0 | 0.9 / 1.5 / 1.9 | 0 / 0 / 0 | 1/241, 23/241, 62/300 |
| ABOS 2023-05-05 (6.7k) | 0.6 / 1.7 / 6.1 | 0.5 / 1.4 / 2.1 | 0.7 / 1.0 / 1.8 | 0 / 0 / 0 | 0, 0, 0 |

Worst frame anywhere: 11.2 ms render (budget 16.7). Hover nearest-print lookup is about 0.005 ms. The zoom ends on
exactly the server's true count (1 print in the 2 ms window) on AMC. Two tuning facts worth keeping:
1. The fetch scheduler is a 60 ms throttle, not a debounce. With a debounce, 225 of 241 zoom-out frames were drawn
   from the coarse overview.
2. The raw-dot budget scales with chart width (50 per pixel column, about 64k at 1272 px). At a fixed 250k the worst
   zoom-out frames cost 20-32 ms.

Not measured: a real GPU browser, 4K or high-DPI, and ten charts at once (Stage 4). Bug found and fixed by this test,
kept as history: the coarse and detail fetches shared one cancellation counter, so a detail request silently killed
the overview on any capped or large day.


## Stage 2 and the quote age indicator (2026-11-07)

**Quote age** = time since the prevailing quote record was stamped, measured at a print, at the cursor, or at the
replay clock. It is freshness, not correctness: a thin name can sit on one quote for minutes (ABOS at 11:00 on
2023-05-05: 17.7 s; at 08:00 the standing quote was 26 min old). Colours: green under 1 s, amber under 10 s, red
beyond (`cfg.quoteAge`, one place for the chart HUD, the tape and the quote panel). Where it shows:
the chart HUD (`quote @cursor` / `quote @clock`: bid x ask, sizes, age), the print tooltip (age plus the quote in force),
the tape (`q age` column per print), and the quote panel (age meter, log scale, full = 60 s). Server side: `quote_context()`
in `lod.py` gives per-print side and age (float32 ms, cached per day, shipped as `qage` with raw prints);
`replay.quote_at()` answers `/api/quote` for aggregated views. Tested against brute force (`test_quote_age_matches_bruteforce`).

**How replay stays peek-free** (the design decision worth keeping): in replay mode every fetch carries `clock=` and the
server clips BEFORE aggregating, so a response cannot contain a print, a bin high or a bar high from after the clock.
The client re-clips when drawing (right edge of every segment is min(view, clock)), hides markers after the clock
(a gap still open at the clock is drawn as "no prints"), and clips the scrub profile, the tape and the quote. An
aggregate fetched at a LATER clock than now (the user stepped back) is flagged `tainted` and its straddling bin is not
drawn until it is refetched. Auto-Y reads only what is drawn, so the axis cannot hint at a future high. The clock is
exact: buffers are not prefetched past it (no look-ahead buffer), at the cost of a fetch roughly every 60-120 ms while
playing, spaced adaptively (never faster than 2x the last server time).

**Checks** (`scripts/replay_check.py`, headless Chrome, ABOS 2023-05-05 at 11:00 ET, day high 5.55 vs 4.47 so far):
all pass. Resident buffers hold nothing after the clock; y-range [4.04, 4.50] excludes the later high; 4 of 8
markers visible (future ones hidden); tape and quote at or before the clock; stepping back 5 minutes re-clips;
60x playback advanced the clock at 59.95x wall time with 84 fetches in 3 s; hindsight buffers carry no clock clip
and reach the end of the data.

**Playback frame rate on the busiest ticker-day by file size** (AMC 2021-06-02, 3.6M trades, capped; headless Chrome
1700x950, software-rasterised Canvas2D, no GPU; `scripts/replay_perf.py`; start at the first print, 30-minute view
following the clock, 8 s wall per speed):

| Speed | Page fps | Frame interval p99 / max | Engine render median / p95 / max | Fetches | Share of view width drawn from the coarse overview |
|---|---|---|---|---|---|
| 1x | 100 | 10.1 / 10.5 ms | 2.8 / 3.7 / 4.7 ms | 233 | 0.0% (raw dots) |
| 60x | 100 | 10.1 / 10.4 ms | 1.6 / 2.5 / 6.1 ms | 253 | 1.2% |
| 1000x | 100 | 10.1 / 10.2 ms | 2.5 / 6.2 / 8.4 ms | 250 | 4.5% |

100 fps is the headless browser's own cap (10 ms frames); no dropped frames at any speed. 1000x advanced 8,003 market
seconds in 8.1 s. An earlier run showed one 20 ms frame at 1000x; a repeat did not (max 10.2 ms), so treat 20 ms as the
rare worst case. Not measured: a real GPU browser, 4K, several charts at once (Stage 4), or other days with the heaviest
quote streams. "Busiest" here is by file size / row count; I did not rank every day by prints per second.


### Quote age indicator line (2026-11-07, Cooper's follow-up)
A third optional sub-pane under the chart, same family as the spread pane (button *Quote age*, `cfg.qageLine`). Age on a
log y-axis (1 ms to 10 min, grows past 10 min only if the data does), green / amber / red bands at the same thresholds
as the HUD (`cfg.quoteAge`), line coloured by band, MAX per 2 px column so a long quiet stretch is never averaged away.
Raw quotes (zoomed in): each column takes the largest of (a) the gap since the previous quote at the moment a new quote
arrives and (b) the age at the column's right edge, so a quote that keeps standing keeps climbing. Aggregated quotes
(zoomed out): the server sends a DENSE per-bin maximum (`age_max`, empty bins included, because the age is largest
exactly where there are no quotes); `lod.quote_age_bins()`. Replay: the last bin is capped at the clock and tainted bins
are skipped, so nothing after the clock enters. Tests: `test_quote_age_bins_match_bruteforce_including_empty_bins`
(independent loop over bins, asserts the window really contains empty bins) and
`test_quote_age_bins_never_use_quotes_after_the_clock`. Fixed on the way: the spread pane previously fetched nothing
if the bid/ask lines were switched off; both panes now trigger the quote fetch themselves.


## Stage 3 (2026-11-07): timeline, event list, fundamentals, dockable layouts

**Disk cache** (`day_store.py`): processed arrays per ticker-day under `cache/days/<date>/<ticker>_{trades,quotes}.parquet` plus a
meta JSON written last (a partial cache is never trusted) holding a source signature (folder, file names, sizes, mtimes), so a
changed source file rebuilds. Round trip is bit-identical (`tests/test_day_cache.py`). AMC 2021-06-02: 4.23 s from source,
0.17-0.22 s from cache; GME 1.79 s -> 0.10 s.

**Shell:** vendored dockview-core 8.8.3 (`vendor/dockview/`). Every panel is a class extending `Panel` (`static/app/panel.js`):
title bar with link-group picker, gear (settings schema), float button; state saved through dockview panel parameters so it
travels inside the layout JSON. Global state in `static/app/store.js`: one `ClockStore`, the global Replay/Hindsight mode,
link groups A-D (`{ticker, date}` each). Setting only a date picks the best event that day (keeping the ticker if it also has
one). A layout = dockview JSON + link-group contexts + mode + follow, stored by the server in `user/layouts/` (name
validated, one default). Built-ins are code (`layouts.js`).

**Data behind the panels:** `/api/calendar` (in-scope / out-of-scope / session split per day), `/api/events` (+ `tau_ms`, the
crossing in the clock's unit), `/api/moves` (price and % vs prior close at the clock per event, from `event_minute_bars_v2`;
Replay uses the last completed minute; checked equal to the last tick price of that minute), `/api/fundamentals` (readable
card with caveats attached), `/api/layouts*`. The first DuckDB query costs about 30 s, so the server warms the connection in
a thread at startup.

**Replay purity extended to the new panels:** events that have not crossed at the clock show "not yet" with no price, and the
day's "+%" label is hidden in Replay (the spine label embeds the day's high); the minute-bar value excludes the minute in
progress. Checked in `stage3_check.py`.

**Checks** (`scripts/stage3_check.py`, headless Chrome, all pass; 55 pytest pass): events-row click retargets every panel in
the group; an unlinked chart keeps its ticker and re-adopts the group's on relink; chart settings (dot size, colour, spread and
quote-age panes) and events settings survive a layout capture/apply round trip together with the link-group context; save,
list, default, load, delete through the API; floating a panel; replay masking (24 of 26 events "not yet" at the first print,
labels masked, no price before crossing); timeline hides 2025, click loads the day into the linked chart, wheel zooms; 2025
refused (403) when sealed and visible in the calendar only when the switch is on; shortcut keys. **Regression:** frame budget
(AMC worst render 8.8 ms, 0 blank) and playback (100 fps, p99 10.2 ms at 1x/60x/1000x) unchanged in the dockable layout.

**Not available:** a list of recent filings per event (the F1 per-event filings tables are git-ignored and absent from this
checkout; only the last filing, 24 h / 72 h counts and the dilution flag are on disk). Recorded on the card and in KNOWN_LIMITS.


## Scanner replay (2026-11-08, Cooper: "make the scanner replay also")

`static/app/scannerpanel.js`: a subclass of the event list (`EventsPanel`, which gained an `onRows` hook and a type/label
constructor). The alert time is the stored tick-derived crossing `tau_ms` plus a setting `delay` (pipeline latency, default 0).
Replay lists only alerts with time <= clock (binary search over the sorted alert times; the count of later names is not shown),
so a replay never reveals what comes next; Hindsight lists everything with later rows dimmed. New alerts flash (CSS animation
phase-shifted by `animation-delay` so a re-render does not restart it) and can beep, pause the clock or open in the linked chart.
`jump(+-1)` / keys `A`, `Shift+A` move the clock to the next/previous alert.

**Clock coupling** (`store.js setClockRange`): while a scanner covers a date it registers the whole session as the clock range
(`App.scanRanges`), so the clock starts at 04:00 and is not limited to one chart's data; a chart opening another ticker of the
same date **keeps the clock** (and keeps playback running) instead of rewinding to that ticker's first print. Without a scanner
the Stage 2 behaviour is unchanged. Price columns come from the minute bars (last completed minute in Replay).

**Checks** (`scripts/scanner_check.py`, headless, all pass; `stage3_check` and `replay_check` still pass): nothing listed before
the first alert; at the k-th alert exactly the first k tickers and no later ticker anywhere in the table; next/previous alert
buttons and flash; click opens the ticker in the chart with the clock unchanged; pause-on-alert stops at the alert; playback
count equals alerts <= clock; 60 s delay shifts appearance; Hindsight lists all with later ones dimmed.


## Terminal-wide Replay (2026-11-08, Cooper: replay "across the whole terminal, not just one ticker")

`store.js`: the clock belongs to the day (`App.clockDate`). `clockRangeFor` makes the range the whole 04:00-20:00 session whenever
Replay is on or a scanner is open, so a chart opening another ticker of the same date keeps the clock and playback (`keep` path of
`App.setClockRange`) and just resyncs to it; Hindsight keeps the Stage 2 behaviour (range = open charts' data, new ticker opens at
its first print). `App.refreshClockRange` re-derives the range on a mode change without moving the clock. `scripts/terminal_replay_check.py`
checks: Replay range, clock unchanged after clicking another ticker, no buffer fetched after the clock on the new chart, playback
survives a ticker change, Hindsight still opens at the first print. `stage3_check`, `scanner_check`, `replay_check` still pass.

**Fix (2026-11-08): the Events / Scanner panels froze while playing.** The minute-bar price refresh was a debounce (a timer
restarted on every clock tick), so during playback it never fired and only crossings that changed the row set re-rendered. It is now
a throttle: one request in flight, at most one queued, about every 600 ms while playing, immediate on a jump, a step or a pause.
Scroll position is kept across re-renders. `terminal_replay_check.py` plays 7.5 s at 300x and asserts repeated re-renders and
changing contents (14 renders in the run).


## Live list data from tick tracks (2026-11-08, Cooper: "when I press play the event panel data should be replaying too")

The minute-bar poll could not make the list move like a scanner (a minute per step, a request each time). Now `tracks.py` builds,
per ticker-day, the last print and cumulative volume at the end of every second of 04:00-20:00 (float32, <= 230 kB; cached in
`cache/tracks/<date>/<ticker>.npz` with a source signature, 0.8 s cold / 17 ms warm for GME), `/api/tracks` ships up to 40 names
per request packed, and `static/app/tracks.js` holds them per date in the browser (8 names per request, 2 in flight). The Events
and Scanner panels read `TrackSet.at(ticker, clock, replay)` on every render: Replay reads the last COMPLETED second (clock - 1 s),
Hindsight the second containing the clock. They re-render at most every 250 ms while playing and never ask the server again.
Columns added: Price, Vol. In Replay the default sort is the live % @ clock (the stored +% label embeds the day's high, so sorting by
it would order a replay by the future). Rows are not reshuffled while the pointer is down.
Checks: `tests/test_tracks.py` (400 random seconds x 3 days vs brute force on the tick arrays), `terminal_replay_check.py` (track
price and volume equal `/api/state` at the end of the completed second for 9 name x clock pairs; the table's Price column equals the
track; sorted by live %; 32 renders in 7.5 s). Busiest day (2020-03-19, 332 events): 277 tracks cold in 9.4 s, render median 12 ms /
max 20 ms for 146 rows while playing at 60x.


## Multi-day chart (2026-11-08, Cooper: "zoom back and forth through all the data we have ... all 7 days")

`multiday.py`: `layout(ticker, date)` lists the XNYS sessions T-3..T+3 that have trades (counted from ONE read of the timestamp
column per folder file) and assigns each a 16 h slot, `off_ms = k * 57_600_000`, event day k = 0, so the axis is still ms since 04:00
ET of the event day and every existing panel / clock / marker keeps its meaning (earlier sessions are negative). A request is split
over the sessions it overlaps (a window that only touches a neighbour does not load it), each answered by the existing single-day
LOD function (`trades_view` / `quotes_view` / `bars_view`, which gained `bin_ns` / `eff` overrides), then merged: raw prints
concatenate with t shifted; aggregates share one bin width chosen from the widths that divide 16 h, bin indices are shifted by
off/width and carried as int32 (negative for earlier sessions), the dense quote-age column is laid on one grid. The raw-vs-aggregate
decision uses the TOTAL visible count. Replay clips the window at the clock before anything else, so later sessions contribute
nothing and the earlier ones are whole. Point lookups (`/api/quote`, `/api/print`, `/api/step`) resolve the session from the axis
time. Days are loaded in parallel (`DayStore` keeps 12).
Client: `ChartEngine` has `axisLo/axisHi/sessions`; view clamp, zoom cap and detail requests use the axis; per-session pre/post
shading, separators, date labels, session-aware hover stamps and epoch ns; prior-close line on the event session only; **All days**
button. The whole-session `coarse` buffer stays the event session (a raw coarse buffer no longer hides detail outside it).
Checks: `tests/test_multiday.py` (10: layout, raw merge == concatenated days, event-day window == single-day view, aggregate
conserves prints and volume with every bin inside its own slot, Replay clip for trades / quotes / bars, ...), `scripts/multiday_check.py`
(browser: 7 sessions, all in the buffer, zoom to prints in a prior session, Replay shows sessions -3..0 only with nothing past the
clock and no y-range leak, candles). ABOS and GME (15.2M prints) pass; stage3 / scanner / terminal-replay / replay checks and playback
fps (93 fps headless, p99 11.1 ms) are unchanged. Found while testing: 71 leaked headless-Chrome processes from earlier runs served a
stale cached page (the harness now kills the whole tree); `replay_perf` assumed Replay started at the first print.


## Stage 5: customization (2026-11-08)

Design choices. **Indicators are server-side Python plug-ins** (`indicators/`), because the data they need (every print since 04:00) is not in the browser on a heavy
day, and because the no-look-ahead guarantee is easiest to enforce where the data is cut. `Feed` (base.py) holds read-only arrays cut at `clock - lag`; values are built
from `searchsorted` counts, so they are causal by construction; `run(..., verify=True)` recomputes from the uncut feed and compares. The client (`engine/extras.js`) asks for a
grid of times, draws only what returns and re-drops any point after the clock. Panes: price indicators are drawn in price space; each sub indicator gets a pane under the
chart (`_layout` generalised with `L.subs`). **Print filter:** `lod.filter_trades` returns a Day with the chosen condition codes' prints removed (side and quote age computed on
the full day first, then every column masked together); it is cached (2 kept) and threaded through the lod, print, step and indicator endpoints and the multi-day path via `cx=`.
**Annotations / bookmarks:** plain JSON under `user/` with validation (`userdata.py`), shown by the engine with Replay visibility rules. **Theme:** CSS variables plus the
engine theme, saved in settings. **Layout PNG:** clone the page, write every computed style inline (Chrome's computed `cssText` is empty, so each property is copied),
turn canvases into images, draw through an SVG foreignObject.
Checks: `tests/test_indicators.py` (25: brute force vs ticks for each example, no look-ahead at several clocks and lags, read-only arrays, a peeking indicator is caught),
`tests/test_stage5_server.py` (print filter vs brute force, storage validation, HTTP), `scripts/stage5_check.py` (browser: replay values equal full-day values with 0 difference,
lag, sub-pane layout, filter, annotation placement and Replay visibility, bookmarks across tickers, theme, layout PNG not blank).

## Stage 4: cross-market panels (2026-11-08)

Design choice: no per-cell chart engines (a grid of ChartEngines would each fetch continuously while the clock runs). Everything is
drawn from the per-second tick tracks already in the browser (`tracks.js`, now also carrying the cumulative PRINT COUNT per second,
`c<i>` uint32, cache signature v2): price, volume and trades/min need no request per frame, and Replay reads the last completed second.
`crossmarket.js`: the watchlist (`App.watch`, per date, saved in layouts), the universe rule (`alerts` = events whose crossing the
clock has reached; `watch` = user picks), `columns()` (a series reduced to pixel columns with min/max/last/volume, never reading past
the clip second) and `MarketPanel` (canvas base: throttled redraw on the clock, hit-testing, tooltips, loads the tracks of its
universe). Panels: `gridpanel.js`, `overlaypanel.js`, `leaderboardpanel.js` (a DOM table), `activitypanel.js` (per-minute heat strip,
per-minute counts cached per track). The Events and Scanner rows got a ＋ button and the events toolbar a ＋ all.
Checks: `scripts/crossmarket_check.py` (browser; 2023-05-05 and 2020-03-19): every panel empty before the first alert; universe ==
alerts so far and no later name anywhere; leaderboard price / day volume / 5-min volume / trades per min / % equal a brute-force read
of the tick data (`/api/state`) at the end of the completed second for 4 names; activity per-minute counts equal the server's 1-minute
bars for a name (0 mismatches over 960 minutes) and no count after the clock; series stop at the clock; grid click opens the name
without moving the clock, activity click sets the clock; watchlist add / clear / layout round trip; Hindsight lists every alert;
draw times in playback. `tests/test_tracks.py` extended for the print count.
