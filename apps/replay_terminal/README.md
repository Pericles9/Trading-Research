# Replay Terminal

A local charting and replay tool for the Mom-DB dataset. **Stage 1 (one ticker, one day, one chart) is built**;
replay (Stage 2), the timeline / layouts (Stage 3), cross-market view (Stage 4) and plug-ins (Stage 5) are not.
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
- Buttons: Prints / 1s / 10s / 1m / 5m candles, Price / % prior close, Log, Bid/ask, Volume, Spread, Auto-Y, PNG.
- **Sealed 2025 (decision D40):** 2025 dates are hidden and refused by the server (HTTP 403) until you tick
  "show sealed 2025"; a red banner shows while a 2025 day is open. The setting persists in `user/settings.json`.

## Where things live
- `cache/` is deletable and git-ignored: the events catalog (and later the per-ticker-day cache).
- `user/` is git-ignored: `settings.json` (later: layouts, annotations, bookmarks).
- `vendor/dockview/` is dockview-core 8.8.3 (MIT), fetched once with Cooper's authorization; used from Stage 3.

## Tests

    python -m pytest apps/replay_terminal/tests -q                           # 31 tests: loader vs DuckDB, LOD vs brute force, no-peek
    python -m apps.replay_terminal.scripts.bench_lod                          # server latency
    python -m apps.replay_terminal.scripts.frame_budget AMC 2021-06-02        # headless-Chrome frame budget (server must be running)
