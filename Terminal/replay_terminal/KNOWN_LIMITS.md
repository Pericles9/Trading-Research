# Known limits (plain words)

Updated 2026-11-15, after the backtesting engine (single event, batch, results page, controls, sweeps, docs), and before that after the hawkes-ofi-impact indicators, and before that after Stage 5 (indicators, print filter, annotations, bookmarks, theme, layout PNG), on top of Stage 4 (cross-market grid, overlay, leaderboard, activity strip) and Stage 3 (timeline, event
list, fundamentals card, dockable layouts, link groups), the scanner, terminal-wide Replay and the multi-day chart.
Anything not listed here either works or has not been built yet.

## Not built
- **The noise-study-13 fake-print filter.** The brief said to add it only if the code exists in the repo. A search of docs/, research/, src/, prompts/, config/,
  results/phase_13/ and this app found no "noise study 13", no fake-print code list and no filter, so it was not built and nothing was guessed. (A search of the
  whole repository tree did not finish because of the size of data/; if the study lives somewhere outside those folders, point me at it.)
- Everything else in the brief's Stage 5 is built; the items below are its limits.

## Data limits
- **The 2020-2022 tick folders are missing from `data/filtered`** (seen 2026-12-25; 2023 and 2024 are complete). Those days open only if they were
  opened before and a processed copy is in `cache/days/`; the event list marks the others "no ticks". Some of those copies had their header
  blanked by an earlier bug. They are read back from the data files, without condition codes of 64 and up and without the count of prints
  outside the session.
- **Row-capped days.** Some of the busiest sessions are missing their start (AMC 2021-06-02 has no trades before
  12:16 ET). The chart flags it with a banner but cannot recover the prints. A stored "+30% crossing" on such a day can
  equal the first available print; the marker says so.
- **No market index or ETF exists for 2020-2024** (`data/daily/` has SPY/QQQ only for late 2025, and that folder is quarantined), so there is no index panel. The market panel for agents and indicators (`feed.market`) is built from the OTHER archived momentum names of each date; it is selection-conditioned (see the last section).
- **Exchange ids are numbers.** The repo has no id-to-venue table.
- **Condition names** come from `docs/massive_trade_conditions.json`, which is partial (15 codes). Other codes show as a
  bare number; their meaning is not inferred.
- **Side colouring** uses the last quote at or before the print's timestamp; ties at the same nanosecond are not
  resolvable, so a few prints may be coloured by the wrong quote.
- **Prior close** is stored for 2020-2024 in-scope events; elsewhere it is computed from the prior session's ticks and
  labelled "live:". If the prior session is not on disk the % mode is unavailable.

## Fundamentals card
- **No recent-filings list.** Only the most recent filing before t0 (form, acceptance time), the counts in the prior 24 h
  and 72 h, and the dilution-form flag are on disk. The per-event filings tables from the F1 build are git-ignored and are
  not in this checkout, so the card cannot list the last several filings. It says so on the card.
- **Short interest is dated by settlement** and was published about 10 sessions later, so for most events it was not
  public at the event (the card carries that caveat). Shares outstanding is as filed with no split adjustment (D31); a
  reverse split in the last 365 days is flagged in amber because counts and prices are then on different bases.
- The card shows the F1 row for the **event date**; on a flanking day (not an event day) it shows "no fundamentals row".

## Event list
- **Price, % @ clock and volume are live, from per-second tick tracks** (last print and cumulative volume at the end of each
  second, tick-derived). In Replay they read the last COMPLETED second, so they lag the clock by up to 1 s and cannot include a
  print after it; Hindsight reads the second containing the clock. The tracks load in the background after a day opens (about
  9 s for the 277 names of the busiest day, cold; cached afterwards in `cache/tracks/`); until a name has loaded, the minute bars
  are the fallback (up to a minute coarse, blank for events outside the 15,763 in-scope 2020-2024 set).
- **In Replay the list is sorted by the live % @ clock** by default (the stored +% label embeds the day's high). It reshuffles
  about four times a second; the list pauses while you hold the mouse button so a click lands on the row you aimed at.
- **% vs prior close is a cross-session ratio** (D4 A12): a corporate action between the sessions can distort it; not flagged here.
- **In Replay the list plays back with the clock:** an event is not listed until the clock reaches its stored crossing time,
  and the count shown is "N crossed so far" (never the day's total). Events with no stored crossing time are never listed in Replay.
- The first query of a session is slow (about 30 s, DuckDB warm-up); the server pays it in the background at startup, so
  "% @ clock" may be blank for the first half-minute after the server starts.

## Indicators, print filter, annotations, bookmarks, theme, layout PNG
- **Indicators cover the sessions the chart's view touches** (plus `sessions_back` declared by the plug-in), computed on the server from the ticks (up to 4 requests
  per second per indicator while Replay plays; fine on localhost). The rows are held in a cached Source (2 kept; each stream's caches capped at 320 MB, least recently
  used dropped first). Measured headless on the busiest day (AMC 2021-06-02, 3.6M prints, all 59 indicators on one chart, Replay at 60x for 8 s,
  `scripts/indicator_perf.py`): **first** request per indicator on a new Source 0.1-1.0 s (it builds that indicator's running totals: the time-EMA and the scale-space Poisson departure, 0.9-1.0 s, are the dearest),
  then **0.3-1.6 ms** of compute per request; frame interval median 10 ms, p95 12.4 ms, p99 15 ms, max 18.5 ms, with the start setting on (the setting off was measured with 8). Not
  measured on a real display or with several heavy charts open at once.
- **Look-ahead is enforced by the interface and self-tested, not impossible.** A plug-in gets read-only arrays cut at the clock and is self-tested on load (look-ahead,
  zoom, lag, view, empty day, determinism), but it is ordinary Python: a file that reaches around the Feed (for example by importing the day store itself) is not
  stopped, and the self-test runs on synthetic sessions and the parameter values it tries (defaults, every option, number limits), not every value in between.
  The checks compare a cut against an uncut feed, so they cannot catch an indicator that peeks identically in both. Review a new plug-in before trusting it in research.
- **Helpers restart at each session's 04:00** (windows, anchors, EMAs, bars). A window at 04:00:30 therefore does not include yesterday's 19:59:30 even though the
  broken axis draws them side by side. A plug-in that wants memory across sessions says so (`session_local=False`, `sessions_back=N`); the self-test's view check
  fails it otherwise.
- **`std` is accurate to about 1e-8 of the price level**, not to full float precision: it is a difference of running totals (a window of one print, or of equal
  prints, is exactly 0). Means, sums, counts, max / min, first / last and the EMA match a brute-force read to 1e-9 relative or better (`tests/test_indicator_toolkit.py`).
- **The scale-space indicators are displays, not signals.** D22: the concentration statistic saturates (>= -1). D23: its lead over a level test under the causal kernel
  (19/19 events, 58 matched onsets) was never separated from a faster-kernel effect, because the fixed-kernel control was not run. D26 closed the within-session timing
  line and bars further work on burst objects and rate-shape state descriptors on this cohort; the terminal shows them and tests nothing against an outcome. Cooper approved displaying them
  (2026-11-09); no decision number is registered for that.
- **Scale-space values are the field at the last bin edge before the clock**, not at the clock: bins are width/16 wide, so a value can be up to width/16 old, and it is within
  about 1% of the unbinned kernel at that edge (measured). Widths run 0.5 s - 10 min. Until a session holds 4 kernel widths nothing is drawn. The trailing-quantile "level"
  is a display version of the research LEVEL: a fixed width (not the scale chosen from the floor) and a quantile sampled on a lattice of about 60 points. The poisson departure D
  collapses prints within 10 ms by default (D26); with a same-stamp collapse it reads below zero almost everywhere (D23's kill condition), a property of how the tape reports.
  The collapse is applied to prints on the SIP stamp; one order that prints as several fills more than 10 ms apart still counts as several.
- **The library's constructs that are not what the research ran.** *Excitation ratio*: an unfitted fast/slow decayed rate, not the Hawkes E(t). *EPG gate*: anchored on the stored
  tick-derived +30% crossing (`tau`), not the Hawkes crossing the research fired on (65% of its events fired before +30%); sampled every 5 s; never validated against outcomes here.
  *Intensity regime*: percentiles of the session's own samples so far (the research used the whole series). *LULD bands*: reconstructed from the Plan's published rules (D34 and
  `docs/data/luld_plan_reference.md`), on a 30 s lattice, all prints, no penny rounding, before the first 5-minute mean the reference is the prior close; the opening-window rule changes on
  2020-02-24. *Kalman / CUSUM / fractional difference*: run on bar closes with noise tied to the bars' own variance, not the research's constants; no SWT. *Cost/noise*: 10 s bar variance
  scaled by square-root time, not the chop work's bucket noise. *Volume profile*: log-price bins updated every minute from 04:00. *Depth at the touch*: sizes as stored, without the research's
  round-lot multiplier. *Turnover*: SEC share count as of before t0, event day onward. Prior close, +30% and Rule 201 lines are event-day only. Relative volume and the participation block read
  up to three EARLIER sessions of the chart (none: blank). Nothing in the library uses buy/sell classification (Cooper: inaccurate on this tape), so no order-flow measure that depends on it exists here.
- **State-machine indicators sample on a lattice** (every 5 s for the regime and the EPG gate, 30 s for the LULD reference, 1 min for the volume profile): the value at a time is the
  state at the last lattice point before it, so a peak or a transition inside a lattice step is seen at the next point. The profile and regime loops cost about 0.1-0.35 s per request on the
  busiest day (they are not cached across requests); the rest are 5-20 ms.
- **Many indicators on the busiest day** (AMC 2021-06-02, all 59, one request each in turn): median first request 0.11 s, the scale-space map 2.7 s, the Poisson departure 1.0 s; warm
  median 6 ms. Each stream's cache budget is 640 MB (least recently used dropped first): turning on many heavy indicators on a 3.6M-print day makes the server process reach about 5 GB
  and re-builds some caches, which shows as a slow request, not a wrong one.
- **The volume profile is as of the right edge of the view** (the clock in Replay), so in Hindsight it changes as you pan or zoom; it is a profile of the session (or regular hours, or the last 30 / 60
  minutes) up to that time, in log-price bins of `bin_pct` percent, not of the whole day. A node is a run of high-volume bins (top `hvn_top`% of the non-empty ones), so a thin day has few and a busy one
  many; the line through a node is its volume-weighted centre. Prices are as printed (no corporate-action adjustment), and halted rows (the reopen cross included) are not in it.
- **Overlay marks are at the grid's resolution.** A crossing is marked at the first grid time at which the output is past the level (about 1.2 points per pixel), so a triangle moves a little with the zoom, and
  it sits at the last print's price at that time, not at the exact crossing print. A shaded stretch runs from its first grid time to the next one after it ends. The levels are display choices (editable per
  indicator), not tuned thresholds; a mark is not a signal, and nothing here was tested against an outcome.
- **Halts are an inference, not a record.** The tape has no halt messages. `halts.py` reads silence, the reopen cross (condition 18), the quote tape's state and the duration
  (`Terminal/replay_terminal/docs/halt_tape_signatures.md`: numbers on 361 tuned-on and 543 held-out sessions). Condition 18 and the quote conditions / indicators it leans on (19, 20, 7, 8) are **not in the repo's
  vendor dictionary** (D35: unresolved); they are used as co-occurrence evidence, measured, never as meanings, and a detector that did not use them would still find about three pauses in four
  (codeless recall 77% held out, 0.3% of other silences wrongly flagged). That is the 2025 estimate: the 2025 tape has **no condition codes, indicators, exchange ids or participant
  timestamps**, so only silence, empty / locked quotes, quote collapse, the reopen burst and the duration work there.
- **A halt that leaves no quote-tape trace is a `possible` silence** (not excluded) unless a reopen cross ends it: a news halt on a thin name looks exactly like a thin name. The start of a halt
  with no pause-state quote is the last timely print (it can be early by any quiet stretch before it), and the true trigger can be up to ~15 s later than the detected start (the limit state).
  LULD vs news vs market-wide is a duration reading. A reopen print after a silence shorter than a pause is reported as certain (WAL 2023-03-13: 72 s).
- **Replay and Hindsight agree outside halts, not inside one the clock cannot yet know.** A halt with no pause-state quote is learned at the reopen; before it Replay shows ordinary values
  for the times inside it, Hindsight shows blanks. `peek_free` (verify=1) compares only the times outside halts. A halt known from its start is blank in both.
- **Late reports and the reopen cross are not in an indicator's feed when the halt is excluded**, and with *skip halts* off they are (the raw tape). The chart's tape, quote and price drawing
  always show the raw rows. Volume-type indicators lose the cross's size (a 250,000-share auction print) along with the halt; price-path ones see the jump across the halt as one move.
- **Clock-of-day logic stays on the real clock** (the LULD bands, the +30% lines, RTH anchors, relative volume's clock matching, the leg / bar plug-ins' buckets): a halt shifts no 09:30 or
  15:35, only durations are on the active clock.
- **Loading the plug-in folder self-tests every file: about 30 s the first time** (the halt checks added a few seconds) (the loop-based and kernel plug-ins are the dearest; the 'light' ones are tested on their defaults only).
  Earlier: about 7 s with the first sixteen.
- **Many sub-pane indicators shrink the panes** (to a 16 px legend strip with no plot) and past that leave the rest out, saying how many; the price pane keeps 40%.
- **A grid time exactly at 20:00 of the last loaded session is NaN** (it belongs to the next slot, which is not loaded unless the view reaches it).
- **The lag setting is per indicator and starts at 0.** A feature used in research should carry a realistic pipeline latency; the box is there, it is not pre-filled.
- **The rolling spread is the QUOTED spread** (a description of the book); the research cost standard is the effective spread.
- **The print filter hides prints on the chart, its candles and its indicators only.** The Tape and quote panels, the per-second tracks (events list, scanner, cross-market
  panels) and the minute bars still count every print. It keeps one filtered copy of each of two days in memory (estimated at about 170 MB for a 3.6M-print day: 48 bytes a row; not measured).
- **Print-filter code names are partial** (15 codes in `docs/massive_trade_conditions.json`); other codes filter by number, with no meaning attached.
- **Annotations and bookmarks are stored by ticker, date and chart-axis time** (milliseconds since 04:00 of the event day). A price line is anchored at the time you
  placed it (hidden in Replay before that time) and is not adjusted for corporate actions. A bookmark is navigation only: its label and note are yours, and opening one
  in Replay does not reveal anything after its time, but the list itself shows every bookmark you made in hindsight.
- **Theme:** the grid, overlay, leaderboard and activity canvases and some small inline-coloured labels keep a fixed dark palette, so the presets are all dark; a light
  theme would be only half-applied. Colours picked in a chart's own gear menu override the theme's up / down colours.
- **Layout PNG** is a picture of what is on screen: pseudo-element icons (some dockview glyphs) and table rows scrolled out of view are not in it; it was checked in Chrome
  only (the foreignObject method is browser-specific).
- **My checks** drove these through the page's own functions in headless Chrome (clicking at pixel positions on the canvas, typing into the note box, reading the saved
  files); a real mouse session on a real display was not tried.

## Cross-market panels
- **One day at a time, event tickers only.** The names are the day's events (or tickers you type for that date); there is no
  market-wide index, ETF or "all stocks" feed in the dataset, so there is no market-wide panel and no breadth statistic.
- **Resolution is one second.** Price, volume and print counts come from per-second tracks (the last COMPLETED second in Replay), so
  a cell, line or ranking can lag the clock by up to 1 s, and a spike inside a second is not resolved. The Activity strip is per
  minute (the minute holding the clock is partial in Replay).
- **% vs prior close is a cross-session ratio** (D4 A12): a corporate action between the sessions can distort it; not flagged.
  Names with no stored prior close (typed tickers, some out-of-scope events) show "–" in % columns and cannot be drawn in the % views.
- **A watchlist pick is shown even if its alert has not fired** (it is your choice, and its data is still clipped at the clock);
  only "Alerts so far" hides names that have not crossed. "All events" in Replay adds only the names that have crossed.
- **The leaderboard reshuffles about four times a second** while playing (it pauses while a mouse button is held); the grid and
  overlay cap at 6x8 cells / 60 lines; the Activity strip shows as many rows as fit and says how many more there are.
- **Dollar volume (Overlay, $ mode) is price x size over every print as ingested**, with no condition-code filtering (the same prints as the share volume), at one-second resolution. The per-minute rate is the average over each pixel column, so a narrow window is spikier than a wide one. The Cumulative line (every name's line added together, in % mode too) sums all names in the list, so it can exceed the sum of the drawn lines when more than "Max lines" are listed, and in % mode it is a sum of percentages (not a portfolio return). It shares the lines' axis, so it can flatten them. Dollar figures are tick-derived (not D4-quarantined spine columns).
- The track cache signature moved to v3 (adds cumulative dollars): the first open of each day after this change rebuilds its tracks (a few seconds to about a minute for the busiest days), then it is cached again.
- **Alerts so far uses the stored crossing time with no alert delay.**
- Measured only in headless Chrome without a GPU: on the busiest day (205 names late in the session) a redraw took about 1 ms
  (grid), 2 ms (overlay), 6 ms (leaderboard) and 11 ms (activity) at 60x playback.

## Multi-day chart
- **The axis is not real time.** Only sessions that have trades for the name get a slot (so a weekend, or a day the collection
  missed, is not a blank gap) and each slot is the fixed 04:00-20:00. Distances between sessions mean nothing; the axis is labelled
  with each session's date. A name with no neighbouring sessions on disk shows the single event day as before.
- **Prices are as collected, so a split or other corporate action between sessions shows as a jump** (D4 A12): nothing here
  adjusts or flags it. The **% mode and the prior-close line use the EVENT day's prior close for every session**, so a % read on
  another session is a cross-session ratio.
- **Markers (the +30% crossing, gaps, closing prints) exist for the event day only.** The Clock panel, scrub bar, step and jump
  controls and the quote / tape panels also work on the event day: Replay cannot run into the next session.
- **The bid / ask lines continue across a session boundary** (the last quote stands until the next one), so a flat line spans
  the overnight slot edge.
- **Aggregated bins are at most 200 s wide** when several sessions are in view (the widths that divide a 16 h slot), which is
  finer than the one-day chart would have used at the same zoom; the whole 7-session view is still well under a pixel per bin.
- **Cost:** the default view loads only the event session. Zooming out loads the other sessions (about 2 s warm and 9 s cold for the
  15M prints of GME's seven sessions); up to 12 ticker-days are kept in memory, so several heavy names open side by side may reload.
- **Cache:** the server now sends `Cache-Control: no-cache` for the page's files, so a reload always runs the current code (a
  browser could previously reuse an old module for hours).

## Terminal-wide Replay
- **In Replay the clock spans 04:00-20:00,** so the scrub bar is coarser than the old per-ticker range, and a name whose prints
  start later than the clock (or end before it) shows an empty chart until the clock reaches its data.
- **Switching a ticker in Replay never rewinds;** use the Clock panel's start button, a jump, or pick another day to restart.
  The first Replay open of a day still starts at the opened ticker's first print (04:00 with a scanner open).

## Start at end of yesterday
- **The start is the prior regular close for every name, whether or not it traded yesterday** (16:00 ET, 13:00 after an early close, from the XNYS calendar). A name with no
  data for yesterday shows an empty stretch from 16:00 to 04:00 (the axis has no overnight gap, so yesterday's 20:00 sits right before today's 04:00). Playing it at 1x takes
  4 hours of clock time to reach 04:00: use a faster speed, the jump keys, or the scanner's next-alert jump.
- **"Yesterday" is the previous XNYS session**, which on a Monday is Friday; the multi-day axis lays sessions end to end, so no weekend is drawn.
- **What sees yesterday:** the charts, the clock and scrub bar, the Quote/Tape state, and every panel fed by the per-second tracks (event-list price
  columns, Grid, Overlay, Leaderboard, Activity strip) - the tracks now carry the prior session from its close. **Not** yesterday: the scanner and the
  "Alerts so far" lists (every alert happens from 04:00, so they are empty before then; use a watchlist to watch names overnight) and the minute-bar fallback of
  the event list. Indicators do see yesterday (since 2026-11-09).
- **With the setting on, "volume today", prints and dollar totals count from 16:00 yesterday** (the day's start), so they include yesterday's after-hours. Off,
  they are event-day only and nothing before a name's first event-day print is shown, exactly as before.
- **The track cache was rebuilt (signature v4):** the first open of each day after this change rebuilds its per-second tracks, now reading the prior day too. On the
  busiest day (277 names) the first build took longer than 20 s; afterwards it is cached.
- **Stored per-install:** the setting lives in `user/settings.json`, not in layouts. (An earlier version had a "minutes before the close" box; it is gone, the start is exactly the close.)
- Checked in headless Chrome on 2022-12-30 (a name with yesterday's session, a name without, Replay, Hindsight, the scanner layout, switching off and on) and the early-close day 2023-07-05
  from the calendar; `scripts/start_all_check.py` runs every built-in layout (Single event, Scanner replay, Cross-market, Market day) and checks the cross-market numbers at 18:00 yesterday against the ticks (leaderboard price and volume since 16:00 for 3 names, activity prints per minute for 32 minutes, 0 mismatches).

## The hawkes-ofi-impact indicators
- **Total prints, not buy and sell.** The research's Hawkes model was bivariate by side (Lee-Ready); this terminal does not use trade signing, so every Hawkes number here is the research's
  `symmetric` univariate case on all prints. Its absolute values (E, n, the log-likelihood) are therefore not the research's, only the same construction.
- **The baseline needs an earlier session on the chart.** lambda_ref is the average rate of up to three earlier loaded sessions (the research's definition), so a chart whose event day has no
  earlier session shows these blank unless a baseline is typed in. The number changes with how many earlier sessions are loaded (Single event: as many as exist up to three).
- **Prints closer than 10 ms are merged by default.** On this tape half the gaps are under 1 ms (order fragments), and the research's filter read 1/gap as an observation: fed raw it
  reaches millions of prints per second. The merge also applies to the baseline. 'No merging' gives the research's input and its instability. Even merged, the log-state EKF can throw
  itself to its clamp (5e8 per second) and stay there; the line is drawn no higher than the fastest rate a merged tape can show unless 'Draw the filter's overshoot' is on, but T_event
  and everything else still use the unclipped filter, so a spurious T_event is possible (the research's filter has the same property).
- **Fixed-parameter E(t) is a shape, not a measurement.** With mu = lambda_ref and n = 0.154 it reads how clustered the prints are over the baseline. Fitted parameters are closer to the
  research's but are refit every 50 prints on the last 500 (not on its 10,000-event buffer), and a fit costs well under a second a day (compiled with numba when it is installed, about twenty times slower in plain Python); a bar over the chart says while it computes.
- **The regime machine without a position is nearly absorbing.** BASELINE becomes BUILDING on E and its slope, BUILDING leaves only for SUPERCRITICAL (n >= 0.9, seldom reached by a fit
  capped at 0.9) because the research's other exits need an open position; so the line mostly steps up once and stays.
- **Between prints the value is hypothetical** (the research evaluated only at prints, just before each); dE/dt is held at the last print's. **Edge of the 'after' window:** the inflection
  metrics end at the time shown, where the research's started at its entry.
- **LULD proximity uses this terminal's band reconstruction**, not the research's per-tick five-minute mean, so it differs from the research's proximity by the difference between the references.
- **Setup filter:** the four scores are exactly the research's, on one-minute bars of each session; 'qualified' is the causal reading of its retrospective test (the last 15 bars all above
  the threshold of their time).

## Scanner replay
- **The alert time is the stored crossing (tau), not a re-run of the live scanner.** It is the tick-derived detection time the
  research uses; the real scanner's own latency is not known, so there is an **alert delay** setting (default 0). Some events
  have a crossing at the very first print of the day (for example 04:00:00.004); the alert then fires at the start of the clock.
- **Only one day at a time:** the scanner replays the day of its link group. A multi-day replay is not built.
- **"Now" and "since alert" come from the minute bars** (last completed minute in Replay), so they lag by up to a minute and
  are blank for an alert whose minute has not completed yet. "% vs prior close" is a cross-session ratio (D4 A12): a corporate
  action between the sessions can distort it, and this panel does not flag that.
- **Clicking an alert keeps the clock; a name's chart may be empty if that name has no prints before the clock** (it cannot
  happen for a fired alert, but it can for a name opened from Hindsight rows). A scanner open on a day makes the clock span
  04:00-20:00, so the scrub bar is coarser than for a single chart.
- My checks ran on one 2023 day and one 2022 day headless; busy days with dozens of simultaneous alerts at 1000× were not stress-tested.

## Quote age, replay and performance
- **Quote age is freshness, not accuracy.** It is the time since the prevailing quote record was stamped. Thin names show
  long ages all day (tens of seconds is normal on small caps). Prints with no quote before them have no age. In a
  zoomed-out view the cursor's quote comes from the server and lags the mouse by about 100 ms.
- **Replay fetches continuously while playing** (about 8-15 requests per second per series) because data is clipped at the
  exact clock on the server and not prefetched past it. Fine on localhost; it would not suit a remote server.
- **Switching Replay / Hindsight clears the charts' buffers and refetches** (about a quarter of a second on the largest
  days), because data fetched in one mode must never be drawn in the other.
- **Replay and the +30% crossing marker:** the stored crossing time is a hindsight fact; in replay the marker appears only
  once the clock passes it.
- **Measured only in headless Chrome without a GPU.** The software-rendered numbers are a floor, but a real display has not
  been measured, and neither have several busy charts open at once.
- **The processed-day cache grows**: about 70 MB for a 3.6M-print day, a few MB for a typical one. It lives in
  `cache/days/` and can be deleted at any time; it is rebuilt on demand.

## Layouts and the sealed year
- **Layouts store the link-group tickers and dates** with the panel positions, so loading a layout re-opens those days. A
  layout saved while a 2025 day was open will show the sealed-year refusal when loaded with "show sealed 2025" off.
- **Panels dragged out into the browser as pop-out windows are not supported** (floating inside the page is).
- **The server has no login** and binds to 127.0.0.1 only.
- My own automated checks never opened a 2025 chart; they verified that 2025 is hidden, refused with HTTP 403 when off,
  and revealed in the calendar when the switch is on. The red sealed-year banner is covered by code review and one logic
  test, not by opening a 2025 day.

## Backtests
- **Resting orders (Plan.limit, Exits.take_*; 2026-12-09) are inferred from a tape that does not contain them.** Our bid absorbing selling, our place in the queue and our own effect on the
  quotes are not modelled. `limit_fill` brackets the truth: `through` (default) counts only exchange prints through our price and only their volume, so it is pessimistic about which fills we get;
  `queue` adds at-price volume on any venue beyond the displayed queue ahead of us, never cancelled, so it is optimistic; `touch` is the naive reading and flatters a resting order badly (a control,
  not a result). The queue ahead of an order BELOW the bid is not in the data (only the best bid's size is), so `queue` starts counting only once the bid reaches the order. A position
  bought by a resting order is held from its first fill even though later shares fill later. Tapes without exchange ids (2025) cannot tell exchange from off-exchange prints: `through`
  then counts every venue and the trade says `fill_evidence: all_venues`. Fees (`fees`) are a retail approximation with no maker rebate; they are not a broker's schedule.
- **Marketable fills are at the touch, with no depth, queue or partial fills.** A buy fills at the ask of the last valid quote when the order arrives (after the order latency), a sell at the bid, whatever the displayed size; `size_vs_ask` on each trade says
  how much of it the order used. Realised costs are therefore a LOWER bound (D11). The stack of record (70.98 bp / 2.512 cents) is shown beside the realised numbers and never mixed with them; on wide-spread names the realised cost is above it.
- **Placeholder quotes are skipped (engine version 2, 2026-12-25).** For an instant around a halt, a reopen or a burst of trading the book can hold only token quotes far from the market (BBBY 2023-02-06 15:37:32: 3.15 / 6.68 between a 5.74 bid
  and a reopening cross at 5.75). A quote whose spread is at least 5% of the midpoint and ten times the median of the 100 quotes before it triggers no exit and fills no order; an order that meets one waits for the next real quote, at most 1 second,
  then pays whatever is there. The three numbers are judgement calls set from how long such quotes last (45 days of tape), not from trade results. The rule needs 20 quotes of history, and a placeholder whose spread stays under 5% is still traded on.
  Runs saved with engine version 1 traded on these quotes: stops and trails could fire, and orders fill, at prices nobody traded at. A run's configuration says which engine made it.
- **A stop or trail tighter than the spread fires on the first quote after the fill.** On a $1 stock whose spread is 100+ bp that is the market's tick size, not a bug; the exit then pays the bid it meets (a gap is realised, not capped).
- **Latency is a parameter, not a network model.** Signal lag and order latency are fixed numbers (default 500 ms each); the decision grid has a one-second floor (stops, targets and trails are still checked on every quote).
- **One position at a time, fixed size per trade.** No capital or concurrency model: the equity curve is a sequence of independent bets in time order, not a portfolio. Trades are scored only when closed; in Replay an unfilled
  exit is an open trade marked at the bid.
- **Causality is enforced by a test, not impossible.** A strategy is run on a synthetic tape cut at several clocks and on the full tape (two lags, with and without halts) and must give the same closed trades. It is still ordinary Python: a
  file that reaches around `ctx` (for example by importing the day store) is not stopped, and the tape is synthetic, so a look-ahead that only shows on real data shapes could pass. Review a new strategy before trusting a result.
- **Batch runs do not apply the chart's print filter** (condition codes); strategies see every print. **Halts are known to the engine only when the terminal's `skip halts in indicators` setting is on** (the default; they are detected from the tape): with it off a run plays one
  continuous market (no halt blocks an entry, no exit is held through a reopen). The setting is part of a run's configuration (hash, results header and every figure caption say which it was).
- **The first Backtest panel load after a server start is slow** (about 30 s on an idle machine, longer while the server is also loading a chart: the load-time self-test runs every indicator and strategy once). The panel says so. A strategy edited
  while a batch runs fails the rest of that batch loudly (the worker checks the source hash the run was named with). The job list lives in the server's memory (a restart loses it; saved runs stay on disk).
- **Tiers are labels, not gates.** 'config is frozen' records a confirmation run; the server cannot verify that the configuration is COMMITTED, that is on the researcher.
  An explicit list of up to 50 events that are not the dev sample is allowed as 'ad hoc' exploration (labelled everywhere); it is a loophole a careful researcher does not use for headline numbers.
- **The random-entry control is the negative control only** (no positive control, null-parameter sweep or blindness test, so 'beats random entry' is not yet a complete 'real exceeds null' claim). Its entries are uniform over the session's decision points
  (not matched on time of day) and replicates that cannot place all k trades (overlap, no fill) place fewer; the card states the average. **Sweeps** draw every value and choose none; there is no multiple-comparison correction, and a sweep point
  is a separate saved run with its own caption.
- **`first-seen` ticker** means the ticker's first in-scope event in the whole catalog (computed from the catalog, so it does not depend on what else was selected); it is a repeat-ticker check, not a claim about what any trader had seen.
- **Measured** (this machine, 12 logical cores, 4 workers): the 50-event dev sample v3 with the intensity-burst example and 30 random-entry replicates, 1,753 trades on 44 trading events, **22 s** end to end (the target was 2 min); two events (MLGO,
  ABOS) 6 s. Worker memory was not measured on the busiest days (AMC 2021-06-02, 3.6M prints): use fewer workers (the panel's 'Worker processes') if a run reports a dead worker.
- **Robustness tools are post-processing on saved runs, with limits.** Monte Carlo treats the trades as fixed-size independent bets (no capital model); its IID bootstrap and the fan understate uncertainty when trades on one name are alike (the ticker-cluster
  bootstrap is the honest one); a bootstrap centres on the sample's own mean, so it measures sampling luck, not whether an edge exists. A grid is capped at 2 axes, 8 values per axis, 64 cells (each cell is a full run: about 20 s on the dev sample), and
  its cells are all looked at, so the best one is optimistic. Walk-forward uses only the saved cells: its choice set is the grid, its folds are by calendar month over the event set's dates, and on the 50-event dev sample (about 10 events a year, each a
  different ticker) folds hold a handful of events and few trades: the intervals are wide and the random-choice comparison is one comparison on a few folds. Ticker blocking drops test events (it never drops train events); the number dropped is shown per fold.
 
- **The ported strategies are the rules the terminal can express, not the original systems.** Anything that needs buy / sell trade signing (OFI, CVD, EXIT_D, the sell-ratio gate), a fitted model (XGBoost scores, BOCPD, the archetype classifier) or state across events
  (cross-sectional ranks, pooled percentiles) is not in them, and each file says what it left out; the engine's fills, latency and costs replace the originals', so a port's numbers do not reproduce the original's reported ones and are not evidence about them.
  `epg_rapid` counts its entry lag from crossing + gate warm-up (the research's gate warmed from an earlier anchor); `bivariate_momentum`'s catalyst timeout (60 s) is an assumption; the v5 and bivariate sources are not in this checkout, so those two follow
  the research notes' defaults. See `PORTED_STRATEGIES.md`.
- **Saved results and the library.** `user/` is git-ignored (runs, notes, layouts): it is not backed up by the repository. Notes are last-write-wins: two browser tabs editing the same strategy's notes overwrite each other, the later save keeps its text. A saved run is never
  recomputed, so a run made by an earlier version of a strategy file stays as it was (the library marks it "stale source"; it does not delete it). A Replay run up to a clock is transient and not saved. Checkpoints (`.partial/`) are kept after a cancel or crash and are only
  used by a run of the identical configuration; they are removed when the run is saved. The cached Monte Carlo / walk-forward / figure files can be deleted at any time (`user/backtests/.cache/`): they are recomputed on request.
- **Fonts are the machine's.** The app is offline and ships no font files: it asks for Source Sans 3 and Cascadia Mono and falls back to Segoe UI and Consolas, so on a machine without them the proportions differ slightly (the tables are sized with room to spare for either).

## Agent-built indicators, models and the market panel (2026-11-27)
- **The market panel is selection-conditioned.**
  - Only names that became momentum events, and cleared the spine's full-day volume floor, have tapes.
  - A name joins at the moment its selection was knowable: post-event days from 04:00, its event day from its +30% crossing. That stops the future from leaking in through membership, but names that crossed and were then dropped by the volume floor are simply absent.
  - The size of that bias is not measurable from disk (A13).
  - Event-day names with no stored crossing never join.
- **Panel values are 1-second bars of all prints**, readable from each bar's end, so they lag the tape by up to a second. There is no print filter and no halt detection for the other names.
- **Panel cost.** Building a date's panel costs 3-5 s the first time (about 80 names); it is then cached.
- **No quarantined data.** Indicators cannot read `daily/`, `minute/`, `second10/`, `quote_data/` (Inferred provenance; the bar folders hold short, mostly-2025 windows) or fundamentals beyond the SEC share count (D32). This is not an oversight: those need the human's decision.
- **Model folds are ticker-blocked by test period.** A fold trains only on tickers with no in-scope event in its test period.
  - On the full universe that keeps about 34-52% of the earlier events (2021-2024).
  - On the dev sample (about 10 events a year) folds are small and the first period is always untrained. Dev-sample models are exploration.
- **Strategy dependencies are found by id.** A strategy's run hash includes the indicators it names literally; an id assembled at run time is not seen.
- **Hashes changed once.** Every strategy's configuration hash now includes the version of the indicators it names, so runs saved before 2026-11-27 are not reused for the same configuration. The old runs stay listed.
- **Agent work stays local until committed.** Agent-written files land in the tracked `indicators/`, `models/` and `strategies/` folders and show as untracked files until committed or deleted.
