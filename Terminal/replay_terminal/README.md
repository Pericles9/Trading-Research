# Replay Terminal

A local charting and replay tool for the Mom-DB dataset. **All five stages are built**: chart, replay engine, timeline / event list / fundamentals / dockable
layouts, the cross-market view, and customization (indicator plug-ins, print filters, annotations, bookmarks, a theme editor, a layout PNG), plus the scanner
replay, a multi-day chart and the start-at-end-of-yesterday setting.
See `PLAN_chart_engine.md` (design, tests, measurements), `DATA_NOTES.md` (what is in the data), `KNOWN_LIMITS.md`.

## Run

    python -m Terminal.replay_terminal            # or run_terminal.bat on Windows; opens http://127.0.0.1:8765/
    python -m Terminal.replay_terminal --no-browser --port 8765

Read-only on the dataset (`src/data/paths.py` env precedence applies; nothing touches D:). First start loads the event
catalog from `cache/events_catalog.parquet`. If that file is missing, build it once (about 7 minutes, it scans the whole
DuckDB): `python -m Terminal.replay_terminal.scripts.build_events_catalog`.

Every indicator and strategy is self-tested before it is offered. A pass is remembered (`passcache.py`) until that file, the shared indicator
code or the Python / numpy / numba version changes, so a normal start takes seconds. After a change to the shared code the next start tests
everything again in the background (minutes; the fitted-model indicators are the slow ones). The pages work meanwhile and the indicator menu fills
in. To do it ahead of time: `python -m Terminal.replay_terminal.passcache`.

## The workspace (Stage 3)
Everything is a dockable panel: drag a tab to split, tab or resize; the ⧉ button floats a panel or docks it back. Panel types
(Panels ▾): **Chart**, **Clock** (transport and scrub bar), **Events**, **Scanner**, **Timeline**, **Quote**, **Tape**, **Fundamentals**, **MBO events** and **L2 book** (for the purchased Nasdaq MBO days). You can
have several of each.
- **Link groups.** The coloured dot in a panel's title bar is its link group (A-D, or unlinked). Panels in the same group
  share one ticker and date: click an event row, a timeline bar or type a ticker, and every panel in the group follows.
  Unlinked panels keep their own. The **clock is always shared** by every panel.
- **Timeline:** events per day as a histogram, coloured by the session of the +30% crossing (or by year, or in/out of
  scope; ⚙). Wheel zooms years → months → days, drag pans, click a bar to load that day, double-click shows everything.
- **Day bar** (the strip above the header, always there in every layout): the same histogram, smaller, between **‹ ›** (previous / next
  day with events) and **« »** (a week back / forward: 7 calendar days, then the nearest day with events that way), plus a **date field**
  (type a date and press Enter, or use the picker; a day with no events opens the nearest event day and a toast says so; a 2025 date
  opens the last open day while 2025 is sealed). Click a bar to open that day; wheel zooms, drag pans, double-click shows everything;
  the strip re-centres when the day leaves it, and its zoom is remembered in this browser. It moves **one link group**, A by default:
  click the coloured chip at its left to cycle A → B → C → D. Every panel linked to that group follows (as on a Timeline click);
  unlinked panels do not. Keyboard: `[` `]` a day, `{` `}` a week, in the focused panel's group.
- **Replay is terminal-wide.** The clock belongs to the day, not to one ticker. In Replay its range is the whole 04:00-20:00
  session; clicking another ticker (events list, scanner, ticker box) keeps the clock where it is, keeps playback running, and
  the new chart replays from that clock with nothing after it drawn. In Hindsight a new ticker still opens at its first print.
  Choosing another *day* starts that day fresh.
- **Start at end of yesterday** (top bar, next to "show sealed 2025"; saved in `user/settings.json`; **on by default**). It is system-wide: with it on, **every
  day starts at the prior regular session's close, 16:00 ET** (13:00 after an early close; taken from the XNYS calendar), not at 04:00 of the calendar day.
  That start is a property of the day, so it applies to everything at once: the shared clock's range and its Replay start (and the clock Start button), the
  scanner, every chart's time axis and default view (Fit and Session also begin there), the Clock panel's scrub bar (with or without a chart open), the
  cross-market panels (Grid and Overlay windows, the Activity strip, Leaderboard numbers) and the event list's live price columns, in Hindsight as well as Replay. Yesterday's after-hours
  (16:00-20:00) then plays before 04:00 (the overnight gap is not on the axis). A chart shows yesterday's prints up to the clock and nothing after it; the Quote and
  Tape panels read yesterday's session while the clock is in it. The per-second tracks behind the list and cross-market panels carry yesterday from its
  close, so a watchlist name shows its after-hours there too, and volume / print / dollar totals count from 16:00 yesterday while the setting is on. A name with no data for yesterday shows an empty, shaded stretch labelled "prior session: no data
  for this name" (the start is the same for every name). Off: everything starts at 04:00 / the first print again. A clock parked at the start follows the start when you toggle it; one
  mid-day stays put. Replay still keeps the clock when you open another ticker of the same day.
- **Scanner (replay):** the day's +30% alerts replayed on the shared clock like a live scanner. In Replay a name appears the
  moment the clock reaches its stored crossing time (plus an optional **alert delay**, for pipeline latency), newest on top,
  and the number of names still to come is never shown. Columns: alert time, age, alert price, price now, % vs prior close,
  % since the alert, session, shares out, last filing, flags. A fresh alert flashes; ⚙ can also beep, pause the clock, or
  open each new alert in the linked chart. ⏮ / ⏭ (or `A` / `Shift+A`) jump the clock to the previous / next alert. With a
  scanner open the clock covers the whole 04:00-20:00 session, and clicking an alert opens that name **without moving the
  clock**. In Hindsight it lists every alert, those after the clock dimmed. Built-in layout: **Scanner replay**.
- **Events:** every event on the day; click a header to sort, type to filter; columns include the crossing time (ET), live **price, % @ clock and volume** (from per-second tick tracks, so they move with the clock while it plays; in Replay the list is sorted by the live %),
  session, detection price, **% at the clock** (minute resolution, from the minute bars), shares outstanding and the last
  filing form. In Replay the list plays back with the clock: an event is not listed until the clock reaches its crossing, and the total is not shown.
- **Fundamentals:** shares outstanding with the reverse-split caveat, short interest with its settlement date, last filing
  and acceptance time, financials. Caveats are printed on the card.
- **L2 book:** the Nasdaq order-by-order (L3) book summed per price level at the clock: asks above the spread (best ask next to it), bids below, each level's
  shares, order count and running total from the touch, a depth bar behind every row, the spread in bp, the last Nasdaq print, and a bid / ask balance meter.
  The server applies every message with ts <= the clock and none after (`/api/mbo/ladder`). Levels under 100 shares (odd lots) are dimmed: they cannot set the NBBO.
  Changed levels flash briefly when the clock moves in small steps (blue = size added, amber = removed; a seek flashes nothing). ⚙: levels per side (fit the panel, or
  5-50), priced levels only or every tick, bars by size (log / linear) or running total, the orders and total columns, flashing. It is Nasdaq's displayed book only, not the
  consolidated market; a day with no bought MBO file shows an empty state. The built-in *MBO* layout carries it as a tab beside the Tape.
- **Order map** (built-in layout **Order flow**, bought MBO days only): every displayed Nasdaq order as a line at its price, from when it was placed to when it left. Green = bid, red = ask,
  thicker = more shares, bright = still resting or traded, faint = pulled, faintest = moved (cancelled and replaced at the same nanosecond). Yellow dot = its last fill, hollow diamond = a
  print that met no displayed order. The strip on top names the leg up / pause / pullback (`legs.py`). The panes below show dollars placed, filled, moved and pulled within 1% of the touch,
  per side, and what rests there (dashed = over a minute old). Wheel = zoom time, shift+wheel = zoom price, drag = move, double-click = back to the clock; hover an order for its size, age and place in the queue. In
  Replay the server clips at the clock, so an order pulled in five seconds is still drawn as resting (`/api/mbo/orders`, `/api/mbo/flow`, `/api/mbo/legs`).
- **Order queue:** the book at the clock with one box per order, first in line at the left, lighter = newer, and the shares added, filled, moved and pulled at each price in the last seconds.
- **Call the pause:** opens random pauses in Replay one minute after the high; you say up or down, then it tells you and keeps score against always saying the same thing. The first call stands, and a call made
  after the break is not scored. Calls are saved in `user/pause_calls.json`; the answers are never sent before the call. Browser check: `scripts/order_flow_check.py`.
- **⚙ settings** on a panel (chart: dot size, line width, colours, dots per pixel column, spread unit; events: scope and
  session; timeline: colouring; tape: rows) save with the layout.
- **Layouts ▾:** two built-ins (*Single event*, *Market day*), save by name, load, ★ default (loaded at startup), delete,
  export to a JSON file, import one. Saved layouts live in `user/layouts/`.
- `?` opens the shortcut sheet; `[` and `]` step the focused group to the previous / next event day.

## Cross-market view (many names at once)
Four more panels (Panels ▾; built-in layout **Cross-market**), all on the one replay clock and all reading the per-second tick
tracks, so they cost no requests while playing:
- **Grid:** rows x columns of small price charts (1x1 up to 6x8, paged), each with its alert marker, prior-close line and volume
  bars; the window is the last N minutes (follows the clock) or the whole session; order by alert time, % from prior close,
  volume or trades per minute. Click a cell to open that name in the linked chart.
- **Overlay:** every name on ONE chart as % from the prior close (or from the alert price), by time of day or aligned on each
  name's own alert ("minutes since alert"), optional log scale; the legend ranks them live. Click a line or a legend row to open it.
  **Measure** (toolbar, or the panel's gear): *% change* (default) or *$ volume*: dollar volume = price x size summed over the prints, from the tick tracks,
  drawn as dollars per minute (averaged over each pixel column). In either measure **Cumulative** adds ONE dashed white line: every name's line added
  together at each moment (all names in the list, not only the drawn ones). Log axis is optional.
- **Leaderboard:** ranked live by % from prior close, % since alert, volume or trades per minute over the last 1-60 minutes, volume today
  or newest alert.
- **Activity:** a strip of prints per minute for every name across 04:00-20:00 (rows = names, colour = prints that minute, log
  scale) with the total on top. Click it to put the clock there; click a name to open it.
Which names: **Alerts so far** (every event whose crossing the clock has reached; in Replay the set grows as alerts fire) or your
**Watchlist**, filled by the ＋ on event-list and scanner rows, ＋ all, typing a ticker, or **All events**; it is saved with the layout.

## Customizing (Stage 5)
Chart toolbar: **Indicators ▾ · Filter ▾ · Annotate ▾ · ★**. Top bar: **Theme ▾**, **Layout PNG**. Panels ▾ has **Bookmarks**.

### Indicators (plug-ins that cannot see past the clock)
Pick them in **Indicators ▾** on a chart. The menu is a set of dropdowns under a pinned **search box** (it has the focus when the menu opens): *On the chart* (each indicator
collapses to a line; open it for its settings), *Chart layers*, *Composite indicators* (new / edit / delete), then one dropdown per category with a count; which are open is remembered
(*expand all / collapse all*), and a **?** on a row opens the documentation at that indicator. Search: every word must match, best matches first (a name or id word start beats a
substring, then the category, parameter and output names, the description, the long documentation); abbreviations work (`hwk exc` finds `hawkes_excitation`), the underscore does not
matter, `"exact phrase"`, `-word` leaves matches out, and `cat:book`, `id:`, `unit:bp`, `pane:price`, `is:composite` filter; ↑↓ choose, Enter adds the chosen indicator (the query stays, so several
can be added), Esc clears. The search is `static/app/indsearch.js` (pure functions, tested through node). Each indicator has its own settings, a **Lag (ms)** (pipeline latency: every value is computed only from data
stamped at least that long before its time, per the standing lag rule) and a colour. A *price* indicator is drawn over the price pane; a *sub* indicator gets its own
pane under the chart (the panes share at most 60% of the height, so the price pane keeps 40% however many are on: each pane shrinks, then to a 16 px legend strip, and any that still do not fit are left out, the last one saying how many). An indicator can draw several lines (line, step,
histogram or dots, dashed or not), shade a band between two of them, and fix its pane's scale and reference levels. Indicators cover **every session on the chart's
axis**: yesterday's after-hours from 16:00 with the start setting, all sessions in *All days*. A plug-in that raises shows its error in its legend; the chart keeps
working. The choice is saved with the layout. Seventy-five ship (Indicators ▾ lists them by category):

| Category | Indicators |
|---|---|
| Price | **Session VWAP**, **EMA of prints (time)**, **Price bands (mean ± k·sd)** |
| Price path | **Running high and stop line**, **Drawdown**, **Minutes since the high**, **Price change over W**, **Prior close, +30%, Rule 201 line**, **Move from the prior close**, **Retracement (H − p)/(H − prior close)**, **Leg giveback**, **Leg size**, **Path efficiency (er, er/er0)**, **Path noise**, **Jump share**, **Volume profile (POC, next HVN above)**, **Room to the next HVN** |
| Activity | **Trades per minute** (raw or collapsed), **$ volume per minute**, **Flow z-score**, **Volume acceleration V''**, **Acceleration ladder**, **Excitation ratio (fast/slow)**, **Burstiness (CV of gaps)**, **Intensity regime (Quiet/Normal/High)** |
| Participation | **Relative volume vs same clock, 3 sessions**, **Participation: $ volume vs average RTH block**, **EPG participation gate**, **EPG gate: flips and share of time open**, **Tradeable-setup filter Q** |
| Book | **Rolling spread**, **Time-weighted spread**, **Book imbalance**, **Persistent quote imbalance**, **Microprice minus mid**, **Quote age (price unchanged)**, **Depth at the touch ($)**, **Burst magnitude (change in mid over spread)**, **Spread widening**, **Effective spread (unsigned)**, **Cost / noise** |
| Halts | **LULD bands (reconstructed)**, **LULD proximity (% to the bands)**, **Time since the last print (halts taken out)** |
| Hawkes | **Print intensity (Kalman filter)**, **T_event: rate against k x baseline**, **Burst age**, **Hawkes E(t)**, **Hawkes dE/dt**, **Hawkes E margin and E / E-peak**, **Hawkes branching ratio n (fitted)**, **Hawkes baseline mu (fitted)**, **Hawkes windowed log-likelihood**, **Hawkes regime** |
| Inflection | **Arrival-rate change**, **Realised-variance ratio** |
| Oscillators | **RSI (bars)**, **ATR (bars, Wilder)**, **Amihud illiquidity (bars)** |
| Filters | **Kalman level / drift / innovation**, **CUSUM of bar returns**, **Fractional difference z-score** |
| Context | **Turnover (% of shares outstanding)** |
| Scale-space | **Scale space (time × width map)**, **Log-rate at three scales**, **Kernel resolution n_eff**, **Finest resolvable scale**, **Adaptive-window print rate**, **Rate concentration dL/dln s**, **Rate vs its trailing quantile**, **Mean log inter-print gap**, **Poisson departure D** |

Where each came from (the research it was lifted from, its definition, what it is not) is in the plug-in's file docstring and in the Indicators menu tooltip. **None of them uses
trade classification (buy / sell signing):** Cooper found it inaccurate on this tape, so every order-flow measure that depends on it (CVD, trade OFI, buy/sell intensity,
signed effective spread) was left out; the unsigned stand-ins are quote-based (imbalance, microprice) or use |price − mid|. **Several are display versions of a research construct,
and say so:** the excitation ratio is not the fitted Hawkes intensity, the EPG gate anchors on the stored +30% crossing rather than a Hawkes crossing, the LULD bands are reconstructed from the
Plan's published rules (not the SIP's own), the Kalman / CUSUM / fractional-difference filters run on bar closes with noise tied to the bars' own variance, and cost/noise uses 10 s bar variance.
Fundamentals appear only as turnover (SEC share count as of before t0; never the vendor float, D27); the Fundamentals panel carries the rest. Nothing here is tested against an outcome.

**The hawkes-ofi-impact indicators (Hawkes, setup filter, LULD proximity, inflection, EPG flips, distance from the POC).** Everything in that repository that is a series and does not
need trade signing is here; the numerics are in `indicators/_hawkes.py`, ported line for line and checked against the research functions (the Kalman and Snyder filters, the Hawkes replay, the
weighted log-likelihood and the regime machine agree to rounding; `tests/test_hawkes_family.py`). *Print intensity* is the research's log-state Kalman (or Snyder) filter on the gaps
between prints, against a baseline lambda_ref = prints per second over the 16 h day averaged over up to three **earlier sessions on the chart** (blank without one; type a rate to
override). *T_event* is the first print at which the rate reaches k times the baseline (k = 5, the EPG anchor); *burst age* counts from it. *Hawkes E(t)* is the Hawkes intensity over its
baseline (beta fixed at 0.1 per second, a 7 s half-life), *dE/dt* its slope, *E margin* and *E / E-peak* the two gate features of the research's Phase L3 stack. The parameters are
either **fixed** (mu = lambda_ref, branching ratio n = 0.154, the research's median) or **fitted** on the last 500 prints, refit every 50 prints (settable) (exponential-forgetting maximum likelihood, the
research's penalty and bounds); the fitted ones feed *branching ratio*, *baseline mu*, the *windowed log-likelihood* (25 / 50 / 100 / 200 prints) and the *regime* machine. **Differences from
the research, all deliberate:** the model is the TOTAL print stream (the research split buy / sell by Lee-Ready, which this terminal does not use); the fit runs on a clock, not every 50
events on a 10,000-event buffer; and prints closer than **10 ms are merged by default** (the research fed every print, and here half the gaps are under 1 ms, which makes a rate estimator
read millions per second; 'no merging' restores the research's input). Between prints the value shown is what the research code would compute if the next print arrived then.
*Setup filter Q* is the research's four-score tradeable-setup test on one-minute bars; *LULD proximity* reads this terminal's band reconstruction; *arrival-rate change* and *realised-variance ratio*
are Phase K2's inflection metrics with the 'after' window ending at the time shown (the order-flow one needs signing and is not built). **Not brought in:** trade OFI, sell ratio, CVD and
every other signed feature; the buy / sell Hawkes split; EXIT_D (it is a signed intensity share); the position sizer, the exits and the backtests (they are decisions, not series); the
price-impact bridge's calibration (its gate and spread test are already *Burst magnitude* and *Spread widening*); and the Phase N burst labeller, which its own repository flags as
hindsight and not approved. Nothing here is tested against an outcome.

**Scale-space indicators (display only).** They read the print rate and inter-print gaps through a one-sided half-Gaussian kernel of a chosen width, so each value uses
only prints before it: *log-rate* (ln prints/s at three widths), *n_eff* (how many prints the kernel really holds; the faint line is 8, the floor below which a reading
is noise: s >= 4.51 / rate), *finest resolvable scale* (s_min and the ladder scale s* >= 2 s_min), *adaptive-window rate* (rate over the k most recent prints),
*concentration* (E[z^2] - 1, bounded below by -1), *level* (rate over its own trailing 90th percentile), *interval* (mean log10 gap) and *Poisson departure D*
(0 for a Poisson process; defaults to a 10 ms collapse, where D26 found it crosses zero). "Blank where under-resolved" hides values with n_eff < 8. **The scale-space map** draws the
whole field: time across, kernel width up (log axis, 1 s - 10 min by default), colour = the chosen measure (concentration, ln rate, n_eff, interval or D), blank where under-resolved, with
the resolution floor s_min as a white curve; it is a heat-map pane (see `HeatMap` in `base.py`). **They are not signals:**
D22 found the concentration statistic saturates, D23 found its lead over a level test was never separated from a faster-kernel effect, and D26 closed the within-session
timing line; nothing here is tested against an outcome. Widths run 0.5 s - 10 min; the value at a time is the field at the last bin edge before it (bins of width/16, so
up to width/16 earlier), within about 1% of the unbinned kernel at that edge.

**Why they cannot peek.** A plug-in never receives the day. It receives a `Feed`: in Replay its arrays are cut at the clock minus the lag and are read-only, and
every helper answers from rows stamped at or before `u = g - lag`. On top of that, **every plug-in is self-tested whenever its file loads or changes**
(`indicators/_selftest.py`, on synthetic sessions with invalid quotes, duplicate stamps and gaps; seeded): *look-ahead* (cut vs uncut at four clocks and two lags),
*zoom* (fine vs coarse grid), *lag* (the value at g with lag L equals the value at g - L without), *view* (a session's values do not depend on which earlier sessions are
loaded), *empty* and one-row days, *determinism* and output shape, for the defaults and every select / toggle option and number limit. An indicator that fails is not
offered; **Indicators ▾ → Not offered** says which check failed, where, and how to fix it. A file that stops importing (a typo mid-edit) keeps serving its last version
that loaded. The API's `verify=1` repeats the cut-vs-uncut comparison on real data.

**Adding an indicator.**

    python -m Terminal.replay_terminal.indicators new my_id [--from trades|quotes|bars] [--pane price|sub]

writes `indicators/my_id.py`, a working plug-in to edit. A whole plug-in can be this short:

    from .base import RTH_OPEN, S, Int, indicator

    @indicator(id="vwap_rth", name="VWAP since 09:30", pane="price", unit="$", params=(Int("window_s", "Window (s)", 60, min=5),))
    def compute(feed, grid, p):
        """Shown as the tooltip."""
        return feed.trades.mean("price", grid, since=RTH_OPEN, weights="size")

- **Data:** `feed.trades` (columns `t price size dollar`) and `feed.quotes` (`t bid ask bsz asz valid mid spread spread_bps imbalance`; NaN unless 0 < bid <= ask).
  Times are ms on the chart axis (0 = 04:00 of the event day; a session is a 16 h slot, the prior one starts at -16 h); `S`, `MIN`, `H`, `RTH_OPEN` (09:30) help.
- **Helpers** (each takes the grid; `values` / `weights` / `where` are column names or per-row arrays; NaN rows are skipped): `count sum mean std max min first last`
  over a range (`window_ms=` trailing window, `since=` a session-relative anchor such as `RTH_OPEN`, or the whole session so far), `rate` (per minute, not diluted early
  in a session), `ema` (time half-life, irregular rows, optional weights), `decayed_sum` (a smooth intensity), and `bars(bar_ms)` (open high low close volume count vwap
  of bars aligned to 04:00, only bars already closed; compute anything over them with numpy, recursions included, then `bars.at(series, grid)`; `bars.ema`,
  `bars.diff`, `bars.rolling` help). Helpers restart at each session's 04:00; pass `session_local=False` and declare `sessions_back=N` to reach back.
  More helpers: `tw_mean` (time-weighted mean of a step function such as the spread, each quote lasting until the next, with window coverage), `volume_path` (the range's prints
  cut into equal-share-volume buckets, for legs, giveback and efficiency), `times(where)`, `feed.lattice(step_ms)` (a fixed time lattice for state machines: compute a series
  on `lat.grid`, run any loop over it, read it back with `lat.at(series, grid)`; the value never depends on the grid or the zoom), `feed.context` (per-event facts: `prior_close`,
  `tau_ms` the +30% crossing, `shares_outstanding`), and derived columns `px_med3` (median of the last three prints), `hi_raw` / `hi_m3` and their `_t` times (running session
  high), `microprice`, `micro_tilt_bps`, `chg_t` (when the touch last moved), `imb_run` / `imb_p2..10` (imbalance counted once it persists), `gap_s*`, and on trades
  `mid_at` / `eff_spread_bps` (the prevailing quote's mid, and 2|p - mid|/mid), `bid_at` / `ask_at` (the prevailing valid quote's best bid / ask), `at_touch` / `at_or_through` (1 when the print is at
  the bid or ask, within $0.00001 / also when it is outside them, 0 otherwise, NaN with no prevailing quote; unsigned, bid and ask are not told apart; the `touch_share` plug-in is their EMA). A heat-map plug-in returns a 2-D array under an output named in `heatmap=HeatMap(...)`;
  `selftest="light"` (with optional `selftest_params`) tests a costly plug-in on its defaults only. `feed.trades.scan(key, fn)` builds a forward-only per-print recursion (a filter, a
  state machine) once for the whole loaded day and hands each cut feed its own prefix; the self-test checks it like any look-ahead (see `_hawkes.py`).
  Scale-space helpers (trades or quotes; session-local; rows with `where=`): `kernel_rate`, `kernel_concentration`, `kernel_neff`, `kernel_mean(values=...)`,
  `kernel_rate_quantile` (a causal half-Gaussian of width `scale_ms`, exactly causal at bin edges) and `adaptive_rate(k)`. Trade columns `distinct` / `log_gap`
  (first print of each run of identical stamps; log10 seconds since the previous one) and the same with a 1 / 10 / 100 ms dead-time collapse (`distinct_10ms`, `log_gap_10ms`).
- **Declaring:** `params=` with `Number`, `Int`, `Choice`, `Toggle`; `outputs=(Output("fast"), Output("slow", dash=True), ...)` and return `{key: array}`;
  `fills=(("upper", "lower"),)`, `levels=(30, 70)`, `y_range=(0, 100)`, `zero_based=True`, `category="..."`. A class with `compute(self, feed, grid, p)` works too.
- **Check:** save, reopen **Indicators ▾** (files are re-read; no restart), or run `python -m Terminal.replay_terminal.indicators check my_id` for the self-test report plus a
  run on a real day (look-ahead at four clocks, timing, NaN share, value range). `... indicators list` shows every file found and why any is not offered.
  `tests/test_indicators.py` repeats the no-look-ahead check on a real day for every plug-in in the folder.
The interface is documented in `indicators/base.py` (declaring) and `indicators/_feed.py` (the Feed and its helpers); the examples are the eight files next to them.

**Regimes on the chart:** the **Regimes ▾** button (next to Indicators) shades the stretches of the day where conditions on indicators hold: **＋ New regime**, pick an indicator or an expression (`rz(kalman_intensity, 1800)`,
a composite, any id from the Indicators list), and say when it counts as in: *is one of these states* (Hawkes regime: Baseline / Building / Supercritical / Collapse; intensity regime; gates), *value is in these bands*
(`>1.5`, `-1..1`, `0..20; 90..`), or a *rolling z-score / percentile* of it over minutes or prints. Add more conditions and combine them (all / any), with the causal *confirm* (in only after it has held N s) and *hold*
(stay in N s after it last held) rules, a *lag* and a *step* (1 to 60 s, the grid it is evaluated on). Each regime has a colour: a strip along the top of the chart (one row per regime) and a light fill behind every pane,
with a legend (share of the day, episode count). It uses the chart's own indicator engine (`indicators/_chart_regime.py`, `POST /api/regime_chart`), so in Replay it sees only data up to the clock minus the lag and nothing is
shaded past the clock; it is refused (with the reason) if it uses `fwd`, `z` or `rank`. The conditions form is the Relate page's (`static/app/regimeui.js` is shared), and a regime is saved with the chart's layout.

**Composite indicators (no code):** **Indicators ▾ → ＋ New composite…** writes a new indicator as an expression over other indicators, in the plot page's language (`plotting/expr.py`):
`id`, `id.output`, `id{param=value}`, `price` / `mid` / `spread_bps` / `tod`, `+ - * /`, and the causal functions `log sqrt abs lag diff ret roll rollstd rz rpct ema min max gt lt`
(`gt` / `lt` give 0 / 1 gates: `gt(rz(kalman_intensity, 1800), 1.5) * touch_share`; `rz` / `rpct` are the rolling z-score / percentile). Pickers insert indicators, builtins and functions;
**Check** validates and runs the load-time self-test (look-ahead, zoom, lag, view, halts) without saving; **Save** stores it in `user/composites.json` (git-ignored) and it is offered like any plug-in
(chart menu, the Relate page, regimes, other composites; a loop is refused). `fwd`, `z`, `rank` (they read the future or the whole day) and `{lag=...}` on a component are refused, with the reason.
**Windows are seconds or ticks:** `roll(x, 60)` is a minute, `roll(x, 500t)` the last 500 prints (also `rollstd rz rpct ema lag diff ret`; `ema(x, 100t)` has a half-life of 100 prints). A tick window is resolved on the grid
(the grid points since the N-th last print, so short in time on a busy tape and long on a quiet one), blank until the session has N prints and, for std / z / percentile, where it holds fewer than two grid points;
it works in the plot page's expressions and, as a unit next to the window, in regime z-score / percentile conditions. **Docs ?** (in the menu's composite section, the editor, and the Relate page's help)
opens a popup with the guide, every function (causal / hindsight, seconds or ticks), runnable examples (Use-in-editor / Copy) and a searchable list of every indicator with its parameters and ranges; its content is
served by `/api/composites/docs` from `indicators/_composite.py`, and a test builds each example.
Without a window function the expression is evaluated point by point at the requested times; with one it runs on a fixed lattice every *Step* seconds (default 5) and a value is that of the last
lattice point, so it never depends on the zoom (at the price of being up to a step stale). Components are blank inside halts. Code: `indicators/_composite.py`, `/api/composites`.

### Relationship plots (regressions, distributions, lead / lag: off the price chart)
**Press "Relate ↗" on a chart** (toolbar, after Annotate): a new browser tab opens at `/plots`, laid out in two rows. **Row 1:** the terminal's own chart with this chart's indicators (left) and the plot
(right; plots are tabs, `+ plot` adds one). **Row 2:** every option, in three panels: the data (events, the time crop, session, grid step, lag, range filters, and the chart's indicators with all their
parameters and a lag, add / remove), the active plot's options (all of them, nothing hidden), and the reading of the plot (its caption, the numbers behind it, and expression chips: the chart's indicator
outputs, builtins, transforms, every indicator). **The time crop** says which part of the day the plots read: Shift+drag on the chart, drag an edge, Alt+drag to move it, "Crop to view", the pre / regular /
after-hours / first-30-minutes buttons, or typed `HH:MM:SS` Eastern; everything outside it is dimmed on the chart and the caption states it. Indicators are computed on the whole day first (they only look
back), so a value at the crop's start already carries what came before; a forward return may read a little past the crop's end unless "read nothing after the crop's end" is ticked (the replay-clock rule).
**A regime sets the time from an indicator** (data panel, under the crop; `plotting/regime.py`): conditions on any indicator or expression, joined by "all must hold" / "any one holds". A condition is
a **state** indicator's states ticked by name (Hawkes regime: Baseline / Building / Supercritical / Collapse; intensity regime: Quiet / Normal / High; gates 0 / 1), or **bands of values** (`>1.5`, `-1..1`, `0..20; 90..`, several
= in any of them), or the **rolling z-score** or **rolling percentile** (0-100) of the value over a trailing window you set (default 30 min), in bands; "not" flips a condition (a blank is neither in nor not in). Two causal timing
rules: *confirm* (in only after the conditions held that many seconds) and *hold* (stay in that long after they last held). Only the moments the regime calls "in" are read, inside the crop and the session; the episodes
are shaded on the chart, listed (click one to crop to it) with the share of the window and the count of moments it could not judge (an indicator still warming up, a halt), and the caption states the regime, its coverage and
its row count. Everything is causal: a moment is in or out from what came before it, so a regime built from causal indicators is something you could have known live (a hindsight transform in it, `z`, `rank`, `fwd`, is
flagged in the caption). The same thing in code: `from plotting import regime as R; plot("regplot", ..., regime=R.regime(R.states("hawkes_regime", 1, 2), R.zscore("kalman_intensity", lo=1.5, window_s=1800), confirm_s=60))`,
and `Dataset.regime(spec)` returns the episodes. `rz(x, s)` and `rpct(x, s)` are also expression transforms.
If the chart was in Replay, "as of the replay clock" starts ticked, so nothing after the clock is read (a forward return is blank where its window would pass it). The page keeps its whole state in the URL
(**Copy link** gives exactly this page back). **It redraws as you change anything** (an orange bar and "computing 0.8 s" while the server works; changing a view or a fit does not recompute the indicators), PNG,
duplicate, remove. The server (`/api/plot`, `plotting/`) runs the SAME indicator engine as the chart (causal, halts blanked, the pipeline lag applied), so a value here is the value on the chart; Plotly.js is served from the
installed plotly package (offline). The sealed-2025 rule applies. `scripts/plots_check.py` drives the whole flow in headless Chrome.

The same engine can be used from code (files in `user/charts/`, git-ignored):

    from Terminal.replay_terminal.plotting import plot, plot_many, Dataset
    plot("regplot", events=[("MLGO", "2024-02-08")], x="hawkes_excitation", y="fwd(price, 60)", session="rth", fits=("ols", "theilsen"), fan=True, color="time")
    python -m Terminal.replay_terminal.plotting MLGO:2024-02-08 regplot x=hawkes_excitation "y=fwd(price,60)" session=rth fits=ols,theilsen      # and: ... plotting views

**What you plot is an expression:** an indicator output (`hawkes_excitation`, `kalman_intensity.ref`, `rsi_bars{period=7}`; `{lag=500}` sets the pipeline latency), a builtin (`price`, `mid`,
`spread_bps`, `tod`), transforms (`log sqrt abs`, `lag diff ret roll rollstd` with windows in seconds, all causal) and arithmetic. **`fwd(price, 60)` (the return over the next 60 s) and
`z()` / `rank()` use data from after the time they are stamped; every chart that has one says so in its caption**: it describes the day, it is not a signal. A forward or backward return whose
window touches a known halt is blank. Anything can be a colour or a facet (`color="time"`, `facet="phase"`, `facet="terc:spread_bps"`).

| View | Question | What is drawn |
|---|---|---|
| `regplot` | How does y move with x, and how tight? | density + raw points (tails always kept), OLS / Theil-Sen / Huber / polynomial lines, HAC 95% band, conditional-quantile fan, marginals, facets, stats box |
| `binned` | What does y look like in each slice of x? | equal-count bins of x, a violin + box + strip of y per bin, n per bin, OLS evaluated at each bin's median x |
| `resid`, `qq`, `acf` | Is a line the right shape; are the tails normal; how correlated are the residuals in time? | residual vs fitted with slice medians; normal Q-Q; residual autocorrelation with the iid and n_eff bands |
| `leadlag` | Does x move before y, by how long? | Spearman / Pearson at lags -max..+max seconds, band for serial dependence, n per lag |
| `matrix` | Which of these move together? | lower: scatter + OLS; upper: Spearman rho and n; diagonal: histograms |
| `rolling` | Is the relationship stable through the day? | slope with band, rho, n per window: three panels sharing the time axis |
| `forest` | Of many candidates, which relate to the target? | standardised slopes with HAC and bootstrap intervals, n per row |
| `dist` | What does this series look like by session phase? | histogram and ECDF per pre / regular / after-hours |

**Uncertainty is not the textbook kind.** Points on a 10 s grid are serially dependent, so a plain OLS standard error is far too small. Slopes carry Newey-West (HAC) errors, every chart
shows `n` next to the autocorrelation-adjusted `n_eff`, and a block bootstrap (moving blocks inside an event; whole events when there are five or more, as the ticker-clustered rule asks) gives a
second interval. Theil-Sen, Huber and quantile fits are there because this universe has heavy tails; when OLS and Theil-Sen disagree, that is the picture. **Every chart** carries the Evidence-Standard
caption (sample, rows dropped and why, filters, config hash, its question, what it would look like if the hypothesis were wrong), n per bucket, a distribution under every aggregate, no dual y axes
(two scales on one time axis are stacked panels), no smoothing, outliers kept (axes open on the 0.5-99.5% window and the caption counts what is outside it), and an Okabe-Ito palette. The same request
gives the same file name and the same numbers (seeded). `png=True` also writes a PNG (kaleido; checked).

**Adding a view** is one decorated function, `fn(table, **options) -> Result(fig, stats, n, notes, encoding, n_shown)`:

    from Terminal.replay_terminal.plotting import view, Result
    @view("mine", question="...", failure="what it looks like if wrong", defaults=dict(x=None), keys=("x",))
    def mine(tbl, **o): ...

Layers, each usable alone: `expr.py` (the language) -> `data.py` (`Dataset` -> `Table` on a common grid) -> `fits.py` (estimators) -> `views.py` (the registry) -> `render.py` (`plot`, `plot_many`).
`tests/test_plotting.py` and `tests/test_plot_server.py` (the page, the endpoints, the replay-clock cut, the errors) check the estimators against known answers (HAC vs iid, n_eff vs the AR(1) formula, robust fits against leverage outliers, quantile fits, bootstrap coverage, a known lead),
the transforms against brute force, and every view end to end on the synthetic tape.

### Print filter (condition codes)
**Filter ▾** hides prints carrying any ticked condition code (names from `docs/massive_trade_conditions.json`, partial; type other codes by number). It applies to
that chart's prints, candles and indicators, with no change to the side colouring of the prints that remain. The Tape, quote and cross-market panels still count
every print. *The noise-study-13 fake-print filter is not here: no such filter, code list or study document exists in this repository (searched docs/, research/,
src/, prompts/, config/, results/phase_13/ and this app), so none was invented. When that study's code list lands in the repo it is one tick-list away.*

### Marks on the price chart (overlays)
An indicator can mark what it found on the price pane, not only in its own sub-pane: a **shaded stretch** while an output is above / below a level (intensity regime High / Quiet, EPG gate PASS,
RSI > 70 / < 30, five minutes without prints) and a **triangle at the price** of each crossing (CUSUM alarms, Kalman / fractional-difference surprises beyond 2 sigma, flow z > 3, an excitation burst,
a book move over a quarter spread, participation reaching 3 x B_e, drawdown 2% off the high, retracement half / all the way back, half the leg given back, volume 3 x the same clock). In
the Indicators menu each such indicator has **Mark on chart** (on by default) and the level of each mark, editable per instance (a display threshold, not a fitted one). Hover a triangle or a band
for what it is and when; zoomed under ten minutes the triangles carry their label. The marks are computed in the page from the values the server already returned, so in Replay nothing is drawn
after the clock. An indicator declares them with `overlays=(Overlay("value", "up", 3.0, "flow z > 3"),)` (ops `above`, `below`, `up`, `down`; see `Overlay` in `base.py`); the response then carries `px`,
the last print's price at each time, to place the triangles. The scale-space indicators declare none on purpose (D22 / D23 / D26: displays, not signals).

**Volume profile.** `Volume profile: distribution, HVN nodes, POC` draws the distribution of volume over price on the chart: bars along the right edge (the top-`hvn_top`% bins brighter, 20% by
default), a dashed line and a band through every high-volume node across the chart (heavier nodes stronger, the six heaviest named), and a line at the POC. It is the profile as of the right edge of
the view (the clock in Replay) of the session so far, the regular session so far, or the last 30 / 60 minutes; halts are left out; hover a bar for its price range, volume and share. Nodes are the research's
definition (bins in the top 20% of the non-empty ones, Phase M) with adjacent bins, or bins one empty bin apart, merged into one. A plug-in draws such a distribution by passing `profile=fn(feed, grid_time, params)`
to `Indicator` (the self-test checks it never uses a row after the clock).

### Halts (detected from the tape; left out of indicator calculations)
The tape carries no halt messages, so `halts.py` reconstructs halts from what they leave behind, found by reading ~900 sessions (`Terminal/replay_terminal/docs/halt_tape_signatures.md` has the evidence and
the numbers): a silence of *timely* prints (late TRF reports and prints stamped at the instant of the auction cannot end it), the reopen cross (one large listing-exchange print with
condition 18), the quote tape changing state (limit-state indicators 7 / 8 before, an all-zero quote, non-firm quotes and locked indicative quotes during, a burst of quotes at the reopen),
and a duration that is a multiple of five minutes. Independent channels are scored; the tier says how sure it is:

| tier | meaning | drawn | indicators |
|---|---|---|---|
| **certain** | a reopen cross ends a silence | red band, "LULD pause 5:00" / "halt 12:40" | leave it out |
| **probable** | no cross recorded (halted into the close; or the 2025 tape, which has no condition codes at all) but the quote tape and the duration say halt | lighter red band, "halt? 5:00" | leave it out |
| **possible** | five minutes of silence in regular hours and nothing else: thin trading looks the same | grey band, "gap 6.3 min" | **kept** (it may be real silence) |

**Replay shows a halt only once it is knowable**: from its first pause-state quote (the start), or at the reopen when the quote tape left no trace; one still running is drawn up to the
clock. A halt that is not yet knowable is not excluded from a Replay value either, so Replay never uses it before the trader could have.

**What the indicators do with a certain / probable halt** (checkbox *skip halts in indicators* in the header, on by default; off = the raw tape): the rows stamped inside it (late reports,
pause-state quotes, the reopen cross) are not in the feed; every duration a helper measures (a 60 s window, a half-life, a kernel width, a time-weighted spread, the time since a print) runs on
an **active clock** that does not tick during a halt, so a five-minute pause is not five minutes of silence; and the value is blank while the halt lasts. A plug-in reads that clock with
`feed.active(t)` (active time at a real time), `feed.back(grid, w)` (the grid time W of active time earlier, for "the value W ago"), `feed.since_start(grid)` (active age of the session),
`stream.times(active=True)` and `lat.active` (False at lattice points inside a halt; a state machine should hold its state there). `Indicator(halts="show")` opts out of the blanking (the
LULD bands draw through a pause). The load-time self-test runs every plug-in on a tape with three halts (one knowable from its first quote, one only at the reopen) and fails one that
crashes, looks ahead, differs between a fine and a coarse grid, or has a value inside a halt. `GET /api/halts?ticker=&date=` lists every halt with its evidence.

### Annotations
**Annotate ▾**: *Note at a point*, *Price line*, *Time line*, *Erase*. Pick a tool, click the chart, type the text, Enter (Esc cancels). Saved per ticker-day in
`user/annotations.json`. In Replay an annotation is hidden until the clock reaches its time, and nothing can be placed right of the clock.

### Bookmarks
`B` (or ★ on a chart) bookmarks the focused chart at the clock; the **Bookmarks** panel lists them (double-click a label to rename, ✕ deletes, click a row to open that
name and day with the clock put at that time). Saved in `user/bookmarks.json`, shared by every layout.

### Theme and layout PNG
**Theme ▾** edits the app colours (background, panels, borders, text, accent, up / down) and the chart background and grid, with presets (Default dark, Darker, Slate,
High contrast, Amber); it applies live and is saved in `user/settings.json`. A chart's own colours (its gear menu) override up / down. The grid, overlay and activity
canvases keep their fixed palette. **Layout PNG** downloads the whole workspace as one PNG (no library, no network: the page is drawn through an SVG
`foreignObject`); what is on screen is what you get.

## Seeing every day we have (multi-day chart)
Each event folder holds the session of the event plus up to three trading days either side (T-3 .. T+3). The chart lays every
session we have for the name **end to end on one axis** (nights and weekends skipped, like a daily chart): zoom out with the wheel
(or press **All days**) to see all seven; zoom in anywhere and individual prints are drawn exactly as for one day. Each session is
shaded (pre / regular / after hours), separated by a line and labelled with its date and T-offset; the event day is marked. The
default view is still the event day, **Session** fits the event's 04:00-20:00, **Fit** fits its prints, **All days** fits the whole
axis. In Replay the sessions before the clock are shown in full and everything after the clock (later sessions included) is hidden.

## Using the chart
- Pick a date (or step with the arrows), click an event; or type a ticker and press Enter.
- **Wheel** zooms time about the cursor; **Shift+wheel** zooms price; **drag** pans; **double-click** fits the data.
- Zoomed out you see per-time-bin high-low whiskers; zoomed in, every print is a dot (green at/above ask, red
  at/below bid, grey between). The switch is automatic and the picture never blanks while data loads.
- Hover a print: time (ET, to the microsecond), exact nanosecond epoch, price, % vs prior close, size, exchange id,
  side, condition codes. Marker lines (+30% crossing, official/closing prints) and gaps of 5 minutes or more have
  tooltips too.
- Buttons: Prints / 1s / 10s / 1m / 5m candles, Price / % prior close, Log, Bid/ask, Volume, Spread, Quote age, Auto-Y, PNG.
- **Quote age line** (button *Quote age*): a sub-pane under the chart, like Spread. It plots the age of the standing quote over
  time on a log scale (10 ms to 10 min), the maximum per 2-pixel column, so a quote that sits for minutes shows as a long
  climb that drops when a new quote arrives. Bands and colours match the readout: green under 1 s, amber under 10 s, red
  beyond. In replay the line stops at the clock.
- **Sealed 2025 (decision D40):** 2025 dates are hidden and refused by the server (HTTP 403) until you tick
  "show sealed 2025"; a red banner shows while a 2025 day is open. The setting persists in `user/settings.json`.

## Replay
- One shared clock drives the chart, the quote panel, the tape and the scrub bar. **Hindsight** draws the whole day and
  shows the clock as a dashed white line. **Replay** draws only what has happened: nothing after the clock is plotted,
  scaled, marked or listed (see `PLAN_chart_engine.md`, "How replay stays peek-free").
- Space play/pause, Left/Right step (1 print, 1 second or 1 minute: the selector next to the buttons), Up/Down speed
  (1x 2x 5x 10x 30x 60x 300x 1000x), N / Shift+N next / previous marker (crossing, gap start or end, 09:30 open, 16:00
  close, official prints), H toggles Replay / Hindsight. Type `HH:MM:SS.mmm` (ET) and press Enter to jump. Drag the scrub
  bar to move the clock. **Follow** keeps the clock in view while playing.
- **Quote age** (how long the standing bid/ask has been there): shown in the chart's top-right readout (at the cursor,
  or at the clock when the cursor is off the plot), in the print tooltip, as a `q age` column in the tape, and as a meter
  in the quote panel. Green under 1 s, amber under 10 s, red beyond.

## Backtesting (strategies that run on the indicator files)

A strategy is one Python file in `strategies/`, like an indicator in `indicators/`: it reads any indicator, composite, expression or regime through `ctx`, and returns a `Plan` (where to enter, the exit rules, the size).
The engine (`backtest/`) plays the Plan against the event's quotes and prints. Plans are long by default and can be short (`Plan(side='short')`). Open **Panels > Backtest**, or the **Backtest** built-in layout (events | chart | Backtest panel),
and press **Docs ?** for the full documentation: the contract, how a trade happens, what the numbers mean, tiers, controls, limits, and the example sources.

- **Everything is saved; nothing is re-run to be shown.** A finished batch is saved under `user/backtests/<hash>/` and the same configuration is never computed twice. A one-event run from the chart is filed as a saved run too (the second
  time it comes from the file; `refresh` recomputes; a Replay run up to a clock is not saved). Monte Carlo, leave-out, walk-forward, grid and figure cards are kept beside the run (`user/backtests/.cache/`, keyed by the run, the settings, the seed and a
  fingerprint of the code that drew them, so editing the plotting code recomputes them). A batch that is cancelled, crashes or loses the server keeps every finished event (`.partial/`): run the same thing again and it continues from them.
- **Strategy library** (`/backtest#library`, the second tab of the results page; it is a page, not a dock panel, so it opens in its own browser tab). Open it from the **Strategy library** button in the terminal's
  top bar, from the bottom of the **Panels** menu ("Not a panel"), or from the **Library** button in the Backtest panel (which opens the page of the strategy selected there). Every strategy (the examples and the ported ones, and any whose file is gone but has runs or notes), what it is (its file's
  docstring and parameters), every saved run of it (n, mean net bp with its ticker-clustered 95 % interval, median, win rate, the parameters changed, a dot-and-interval chart; none is picked as "best"), and places for your own notes: a status
  (idea / testing / promising / parked / rejected), tags, a one-line verdict, free notes, a dated log, and a note and a star on every run (the note also shows on the run's page). All of it is saved on the server as you type and flushed when you leave
  (`user/strategy_library.json`, atomic, the previous version kept as `.bak`; git-ignored like the runs, so back `user/` up if it matters).
  Its landing view (**All strategies: latest results**) is one table of every strategy with its **newest** saved run (any tier, or pick dev sample / full tier / ad-hoc / single-event chart
  runs): status, last tried, the run, events, n trades, mean net bp and ¢/share, the by-ticker interval, median, win rate, net at the stack of record, P&L, the random-entry control when the run
  had one, the parameters changed, the verdict, and a "stale source" mark when the strategy file has changed since; never-run strategies say so. Sortable, filtered by the search / status boxes on
  the left, downloadable as CSV, with a dot-and-interval chart of the same rows. Newest, not best, and the rows differ in event set and parameters: it is a record of what was tried, not a ranking.
- **Ported strategies.** Nine strategies from the research tree are in `strategies/` (category **Ported: …**): `epg_momentum`, `epg_rapid`, `scanner_vwap` (scanner-epg-momentum), `hawkes_gate3` (hawkes-ofi-impact Phase E),
  `alpha_momentum_v5` and `bivariate_momentum` (the research notes), `phase4_baseline`, `participation_exit`, `absolute_floor_gate` (the research folders). Rules are ported as written, long only; what needs trade signing, a model the
  terminal does not have, or state across events is left out and said so in each file's docstring. **`PORTED_STRATEGIES.md` is the ledger** (what was ported, what was not and why, how each was checked, dev-sample results with n).
- **One event, on the chart.** Pick a strategy, set its parameters and the engine settings, press Run: the trades are drawn on the chart (blue ▲ the buy at the ask, ▼ the sell at the bid, green / red / amber-hollow for win / loss / open,
  a band over each holding period, a hover card with both fills, net bp and cents, the stack of record, MFE / MAE) and listed in the panel; click a row to centre the chart on it. **Follow the Replay clock** re-runs the strategy as of the
  clock: what it would have done by now and nothing after (an unfilled exit is an OPEN trade marked at the bid).
- **Many events (Batch).** The same strategy and settings on the dev sample v3 (50 events, seed 42), on a list, or on a filter (dates, momentum, +30% crossing session, a seeded random sample), in worker processes; progress
  is polled, Cancel stops it. Runs are saved under `user/backtests/<hash>/` (git-ignored) and open on the **results page** (`/backtest`, also linked from the panel).
  **Tiers (labels):** *dev* = every event is in the dev sample; *ad hoc* = an explicit list of up to 50 other events (labelled exploration); *full* = anything bigger or any filter; 'config is frozen' marks a confirmation run. 2025 is sealed (D40): a filter never reaches it and a list naming a 2025 day is refused.
- **The results page** has the saved runs on the left and, for the chosen run: its configuration (every hash), summary tiles (mean net bp with a ticker-clustered interval, median, stack of record, win rate with a Wilson interval,
  P&L, drawdown, halt and session-crossing flags), figure cards (equity and drawdown; net bp and cents distributions; by exit reason; holding time; MFE / MAE; time of day; year and first-seen tickers; realised cost against the stack of record;
  cost-multiple sensitivity; P&L concentration), the events and the trades. Each card states its question, what a failing hypothesis looks like, n per bucket, and a caption with the run and config hash. Outliers are never clipped.
- **Controls and sensitivities.** *Random-entry control* (a batch option): the same exits and costs, the same number of entries per event, entry times drawn at random, pooled into one mean per replicate and drawn against the strategy's mean.
  It is the negative control only. *Sweeps*: one run per value of one parameter or setting (order latency, signal lag, the strategy's own parameters); every point is drawn, none is chosen (sensitivity, not re-selection).
- **Robustness tools** (results page, per run or per grid): *Monte Carlo* resamples a run's trades (ticker-cluster and iid bootstrap, shuffled order, random skipped trades, random extra slippage) into distributions of the final P&L,
  the maximum drawdown and the mean, with an equity fan; *leave-out* drops the best events, tickers or trades and leaves one ticker out at a time. *Parameter grids* (Backtest panel: two axes of strategy parameters and / or engine settings,
  up to 64 cells, each its own saved run on the same events) are drawn as a heatmap with n per cell and a cell-against-neighbours check (plateau or spike). *Walk-forward* runs on a grid's saved cells with no re-run: the cell with the best train
  criterion is chosen in each fold and scored on the test window after it, **ticker-blocked** (a test event whose ticker is in the train window is dropped and counted), against a random choice of cell and every fixed cell.
- **Causality is tested, not assumed.** On load, each strategy is run on a synthetic tape cut at several clocks and on the full tape (two lags, with and without halts) and must give the same closed trades; a look-ahead anywhere makes it
  not offered. Strategies that fail are listed with the reason in the panel and in `python -m Terminal.replay_terminal.backtest list`.
- **From a terminal:** `python -m Terminal.replay_terminal.backtest new ID` (a starting point), `check [ID]`, `run ID TICKER DATE [--clock HH:MM:SS --set key=value ...]`.
- **Costs** are read three ways and never merged (D19): gross (mid to mid), net realised (the spread crossed both ways), and the stack of record (gross minus 70.98 bp / 2.512 cents, read from `config/phase_10e.json`). Realised costs are a lower
  bound (D11). A backtest here does not reopen D24 / D25. See `KNOWN_LIMITS.md` for what is not modelled.

## AI agents (build indicators, models and strategies from Claude Code or any other agent)

`agent/` gives AI agents one set of tools (46) for the whole research loop:
- **Build.** An agent can write indicators (any computation from data available at that moment), save composites, build datasets and fit models.
- **Look first.** An agent can probe expressions on a real event and draw research charts over the dev sample: the event study.
- **Strategies and backtests.** An agent can write strategies, run them on one event or as batches, and read the results.
- **Robustness.** An agent can run sweeps, grids, walk-forward and Monte Carlo.
- **Record.** An agent records what it tried in the strategy library.

**Everything an agent writes is checked for look-ahead before it is accepted.** **The guide is [`AGENTS.md`](AGENTS.md)**: how to connect, the data an indicator can read and when, the rules, the workflow, every tool and every error code. The `guide` tool returns the same file.

- **MCP (stdio):** `python -m Terminal.replay_terminal.agent mcp`. The repository's `.mcp.json` registers it for Claude Code as `replay-terminal`; approve it once when Claude Code asks.
- **CLI:** `python -m Terminal.replay_terminal.agent call TOOL '{"arg": ...}'` prints JSON. `tools` lists the tools and `guide` prints the guide.
- **HTTP**, on the running terminal: `GET /api/agent/tools`, `POST /api/agent/call/TOOL`. Batches started this way share the terminal's queue.

**What an indicator can read.**
- **This name's tape** (prints and quotes, plus up to 3 earlier sessions), through the causal helpers.
- **The market panel** (`feed.market`, `indicators/_market.py`): every other momentum name with a tape on the same date. Each name is in it only from the moment its selection was knowable: from 04:00 for names whose event was 1 to 3 sessions earlier, and from its +30% crossing for a name whose event is that day. Names whose event comes later are never in it. Values come from 1-second bars of the ticks and are cached per date in `cache/market/`. The panel is conditional on the archive's own selection (A13); `config.reads` and the results page caption say so.
- **Per-event facts** (`feed.context`). `tau_ms`, the +30% crossing, is usable only once it has happened.
- **Fitted models**, as the indicator `model_<id>`.

**Models** (`models/`).
- A dataset is built from causal features and forward labels (`models/_dataset.py`, `user/datasets/`).
- A model file holds a `fit(X, y, info)`.
- The harness fits it walk-forward (`models/_fit.py`, `user/models/`). Each test period is trained only on earlier dates, minus an embargo, and only on tickers with no event in that period.
- The current fit becomes the indicator `model_<id>`. Each session is predicted by the fold of its own date.

**Enforced for agents:**
- 2025 is refused whatever the terminal shows.
- Full-tier runs, sweeps, grids, datasets and charts need `RT_AGENT_FULL_TIER=1` for the process serving the agent. It is **on** in `.mcp.json` and `run_terminal.bat` (2026-12-07), so agents start them when they judge it necessary; remove the line to switch it off.
- An indicator file is installed only after the synthetic self-test and a look-ahead check on a real event.
  - The self-test also moves and removes the event's crossing time, and checks the market panel's membership.
  - The same crossing-time check now runs on every indicator and strategy.
- A strategy is installed only after its self-test. A model fold must predict row by row.
- Replaced files are backed up to `user/agent/*_backups/`. Agents replace only what an agent wrote (`user/agent/authored.json`); your own files are refused unless you set `RT_AGENT_EDIT_HUMAN=1`.
- Agents add `[agent]` log entries and run notes to the library. Status, verdict, tags and notes stay yours.

**Run hashes follow the indicators.** A strategy's configuration hash covers the version of every indicator, composite and model it names, and what they depend on. Editing an indicator therefore makes a new run rather than reusing an old one. Runs saved before this change have hashes without it, so the same configuration run again gets a new hash once.

Saved runs from agents are ordinary saved runs; they appear on the results page and in the library.

## The live squeeze scorer
`live/squeeze_score.py` computes the frozen squeeze watchlist score forward in time: raw trades and quotes in, one closed minute at a time, stocks joining the list out. Its docstring says how to feed it and what the
caller must supply (shares, short interest from its publication date, filings, prior sessions). It connects to no data vendor and sends no orders. `research/squeeze_live/` holds the replay against the frozen list.
`live/morning.py DATE --out day.json` prepares those slow inputs before the open, each dated by when it became public, and lists what is missing or stale. It downloads nothing.
The prior close is adjusted for a split that took effect overnight (`meta.split_adjusted`, engine 3). The draft rules for a demo are in `research/squeeze_live/DEMO_RULES.md`.

## Where things live
- `cache/` is git-ignored: the events catalog, the remembered self-test passes (`cache/selftest/`) and the processed-day cache (`cache/days/`,
  about 70 MB for a 3.6M-print day; it makes re-opening a huge day take 0.2 s instead of 4 s). **Do not delete `cache/days/`:** the 2020-2022 tick
  folders are no longer in `data/filtered`, so for those years it is the only copy the Terminal has. The rest can be rebuilt.
- `user/` is git-ignored: `settings.json` (sealed-2025 switch, start-at-end-of-yesterday, skip-halts, theme), `layouts/` (saved layouts), `annotations.json`, `bookmarks.json`, `composites.json`, `backtests/` (saved batch runs, one folder per run hash).
- `indicators/` is the plug-in folder (tracked): one `.py` per indicator, see "Adding an indicator" above.
- `strategies/` is the strategy plug-in folder (tracked), `backtest/` the engine (see "Backtesting" above); `static/backtest.html` + `static/app/backtest*.js` the results page and the panel.
- `agent/` is the AI-agent interface (tools, MCP server, CLI, HTTP routes; `build.py` indicators / composites / datasets / models, `analysis.py` sweeps / grids / robustness / charts; see "AI agents" above and `AGENTS.md`); `user/agent/` keeps what an agent wrote (`authored.json`), the files it replaced (`*_backups/`) and its charts (`charts/`).
- `models/` is the model plug-in folder (tracked; `base.py` the contract, `_dataset.py`, `_fit.py`); datasets and fits live in the git-ignored `user/datasets/` and `user/models/`. `indicators/_market.py` is the market panel (`cache/market/`).
- `vendor/dockview/` is dockview-core 8.8.3 (MIT), fetched once with Cooper's authorization; used from Stage 3.

## Tests

    python -m pytest Terminal/replay_terminal/tests -q                           # 460 tests: loader vs DuckDB, day cache, LOD vs brute force, quote age, calendar, minute-bar moves, layouts, tracks, multi-day, indicators (toolkit and library helpers vs brute force, scale-space kernel vs brute force, self-test catches each broken kind, loader, no look-ahead), print filter, halts (detector on synthetic and real tapes, active-clock invariance), annotations, bookmarks, HTTP
    python -m Terminal.replay_terminal.indicators check [ID ...]                 # indicator self-test report + a real-day run (look-ahead, timing); `list` shows what is offered and why not
    python -m Terminal.replay_terminal.scripts.load_profile [--port N] [--event DATE/TICKER] [--pages]   # opens every layout and page: time to appear, time to settle, errors
    python -m Terminal.replay_terminal.scripts.bench_lod                          # server latency
    python -m Terminal.replay_terminal.scripts.frame_budget AMC 2021-06-02        # headless-Chrome frame budget (server must be running)
    python -m Terminal.replay_terminal.scripts.replay_check ABOS 2023-05-05 11:00:00   # replay no-peek + step-back + playback checks
    python -m Terminal.replay_terminal.scripts.replay_perf AMC 2021-06-02 8 30            # playback fps at 1x / 60x / 1000x
    python -m Terminal.replay_terminal.scripts.stage3_check                              # link groups, layouts, settings round trip, timeline, replay masking
    python -m Terminal.replay_terminal.scripts.scanner_check                             # scanner replay: no-peek alert list, jumps, pause-on-alert, click keeps the clock
    python -m Terminal.replay_terminal.scripts.terminal_replay_check                     # Replay keeps the clock across a ticker change; Hindsight opens at the first print
    python -m pytest Terminal/replay_terminal/tests/test_tracks.py -q                    # per-second tracks vs brute force, cache round trip
    python -m Terminal.replay_terminal.scripts.multiday_check [TICKER DATE]              # all sessions on one axis: zoom, replay no-peek, candles
    python -m Terminal.replay_terminal.scripts.start_all_check [DATE]                    # start setting across every built-in layout and panel; cross-market numbers before 04:00 vs the ticks
    python -m Terminal.replay_terminal.scripts.leadin_check [DATE]                       # 'start at end of yesterday': range, start, playback through 04:00, off again, no-prior-session name
    python -m Terminal.replay_terminal.scripts.daybar_check [DATE]                       # day bar: day / week arrows vs the calendar, bar click, date field (no-event day, sealed 2025), group chip, [ ] { }, Timeline still works
    python -m Terminal.replay_terminal.scripts.stage5_check [DATE TICKER]               # indicators (replay == full-day values, lag), print filter, annotations, bookmarks, theme, layout PNG
    python -m pytest Terminal/replay_terminal/tests -q -k backtest                       # engine vs an independent step-by-step reference, replay equivalence, metrics, batch jobs, controls and sweeps, figures, docs
    python -m Terminal.replay_terminal.backtest check                                    # the strategy self-test, verbosely
    python -m Terminal.replay_terminal.scripts.backtest_check MLGO 2024-02-08            # Backtest panel: run, trades listed and drawn, hover card, focus, Replay follow (server must be running)
    python Terminal/replay_terminal/scripts/backtest_library_check.py http://127.0.0.1:PORT [png-prefix]  # WRITES notes and runs: use a server whose user/ is a temporary folder
    python -m Terminal.replay_terminal.scripts.backtest_robust_check [dev] [png-prefix]  # a grid from the panel, then Monte Carlo, leave-out and walk-forward on the results page (dev: a 3x3 grid on the dev sample)
    python -m Terminal.replay_terminal.scripts.backtest_batch_check [dev|list] [png-prefix|-] [control reps]   # batch from the panel, progress, the results page and every card
    python -m Terminal.replay_terminal.scripts.crossmarket_check [DATE]                  # grid / overlay / leaderboard / activity: no-peek universe, numbers vs tick data, clicks, watchlist

## Appearance

One look across the terminal, the results page, the strategy library and the relationship plots: a neutral graphite palette with muted buy / sell / accent colours, `Source Sans 3` for labels and tables (tabular figures, so numbers line up) and `Cascadia Mono` for prices, the
clock, code and identifiers, small uniform corner radii, and one set of line icons (the folder `static/icons/`, one `name.svg` per icon, drawn in the colour of the surrounding text; loaded by `static/app/icons.js` from `/api/icons`). The tokens (colours, radius, the two font stacks) are the `:root` block at the top of `static/app.css`, and the
"Design pass" block at its end holds the control, focus and scrollbar styling; the **Theme** menu still switches the chart colours. If a font is not installed the browser falls back to Segoe UI / Consolas. This is cosmetic only: no behaviour or wording depends on it.

### Icons instead of text

Many controls that used to carry words (the top bar, day-bar arrows, Hindsight / Replay, Go, Follow, Docs, Check / Save / Cancel, the info marks, float / dock, the chart's Fit / Session / All days / PNG, the plots page's Fit / Session / Crop, duplicate, redraw, copy link, trade prev / next, the library's Add entry; the layout menu items get a leading icon and keep their words) are icons whose words became the tooltip and the accessible name.
The icons are the files in `static/icons/`: **drop `name.svg` in the folder and reload to add or swap one, delete the file to get the text back** — a control whose icon file is missing shows its words, never a blank. `static/icons/README.md` has the rules (single `<svg>`,
`viewBox`, `currentColor`, no scripts) and how to put an icon on a new control (`iconBtn(button, 'name', 'Words')` in JavaScript, `data-icon="name"` in static HTML). The drawings are [Lucide](https://lucide.dev) (ISC licence, kept in the folder). The server reads the folder on every
request to `/api/icons`, so a restart is needed only to pick up the new route itself. `python Terminal/replay_terminal/scripts/layout_stable_check.py <url>` checks that nothing in the terminal keeps changing size (the page never scrolls; icons in buttons are sized in whole pixels so the bars are too). `python Terminal/replay_terminal/scripts/icons_check.py <url>` is the browser check (renames three icon files for a moment to prove the fallback; use a throwaway server).
