# Replay Terminal

A local charting and replay tool for the Mom-DB dataset. **Stages 1 (chart) and 2 (replay engine) are built**;
the timeline / layouts (Stage 3), cross-market view (Stage 4) and plug-ins (Stage 5) are not.
See `PLAN_chart_engine.md` (design, tests, measurements), `DATA_NOTES.md` (what is in the data), `KNOWN_LIMITS.md`.

## Run

    python -m apps.replay_terminal            # or run_terminal.bat on Windows; opens http://127.0.0.1:8765/
    python -m apps.replay_terminal --no-browser --port 8765

Read-only on the dataset (`src/data/paths.py` env precedence applies; nothing touches D:). First start loads the event
catalog from `cache/events_catalog.parquet`. If that file is missing, build it once (about 7 minutes, it scans the whole
DuckDB): `python -m apps.replay_terminal.scripts.build_events_catalog`.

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

## Where things live
- `cache/` is deletable and git-ignored: the events catalog (and later the per-ticker-day cache).
- `user/` is git-ignored: `settings.json` (later: layouts, annotations, bookmarks).
- `vendor/dockview/` is dockview-core 8.8.3 (MIT), fetched once with Cooper's authorization; used from Stage 3.

## Tests

    python -m pytest apps/replay_terminal/tests -q                           # 38 tests: loader vs DuckDB, LOD vs brute force, quote age (incl. empty bins), clipped state
    python -m apps.replay_terminal.scripts.bench_lod                          # server latency
    python -m apps.replay_terminal.scripts.frame_budget AMC 2021-06-02        # headless-Chrome frame budget (server must be running)
    python -m apps.replay_terminal.scripts.replay_check ABOS 2023-05-05 11:00:00   # replay no-peek + step-back + playback checks
    python -m apps.replay_terminal.scripts.replay_perf AMC 2021-06-02 8 30            # playback fps at 1x / 60x / 1000x
