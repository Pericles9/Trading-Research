"""One-off docs update for Stage 3 (kept as history)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def edit(path, pairs, append=None):
    p = ROOT / path
    s = p.read_text(encoding="utf-8")
    for old, new in pairs:
        assert s.count(old) == 1, (path, old[:60])
        s = s.replace(old, new)
    if append:
        s += append
    p.write_text(s, encoding="utf-8")


edit("Terminal/replay_terminal/README.md", [
    ("**Stages 1 (chart) and 2 (replay engine) are built**;\nthe timeline / layouts (Stage 3), cross-market view (Stage 4) and plug-ins (Stage 5) are not.",
     "**Stages 1 (chart), 2 (replay engine) and 3 (timeline, event list, fundamentals, dockable layouts) are built**;\nthe cross-market view (Stage 4) and plug-ins (Stage 5) are not."),
    ("## Using the chart", """## The workspace (Stage 3)
Everything is a dockable panel: drag a tab to split, tab or resize; the ⧉ button floats a panel or docks it back. Panel types
(Panels ▾): **Chart**, **Clock** (transport and scrub bar), **Events**, **Timeline**, **Quote**, **Tape**, **Fundamentals**. You can
have several of each.
- **Link groups.** The coloured dot in a panel's title bar is its link group (A-D, or unlinked). Panels in the same group
  share one ticker and date: click an event row, a timeline bar or type a ticker, and every panel in the group follows.
  Unlinked panels keep their own. The **clock is always shared** by every panel.
- **Timeline:** events per day as a histogram, coloured by the session of the +30% crossing (or by year, or in/out of
  scope; ⚙). Wheel zooms years → months → days, drag pans, click a bar to load that day, double-click shows everything.
- **Events:** every event on the day; click a header to sort, type to filter; columns include the crossing time (ET),
  session, detection price, **% at the clock** (minute resolution, from the minute bars), shares outstanding and the last
  filing form. In Replay, events that have not crossed yet at the clock show "not yet".
- **Fundamentals:** shares outstanding with the reverse-split caveat, short interest with its settlement date, last filing
  and acceptance time, financials. Caveats are printed on the card.
- **⚙ settings** on a panel (chart: dot size, line width, colours, dots per pixel column, spread unit; events: scope and
  session; timeline: colouring; tape: rows) save with the layout.
- **Layouts ▾:** two built-ins (*Single event*, *Market day*), save by name, load, ★ default (loaded at startup), delete,
  export to a JSON file, import one. Saved layouts live in `user/layouts/`.
- `?` opens the shortcut sheet; `[` and `]` step the focused group to the previous / next event day.

## Using the chart"""),
    ("- `cache/` is deletable and git-ignored: the events catalog (and later the per-ticker-day cache).",
     "- `cache/` is deletable and git-ignored: the events catalog and the processed-day cache (`cache/days/`, about 70 MB for a\n  3.6M-print day; it makes re-opening a huge day take 0.2 s instead of 4 s)."),
    ("- `user/` is git-ignored: `settings.json` (later: layouts, annotations, bookmarks).",
     "- `user/` is git-ignored: `settings.json`, `layouts/` (later: annotations, bookmarks)."),
    ("# 38 tests: loader vs DuckDB, LOD vs brute force, quote age (incl. empty bins), clipped state", "# 55 tests: loader vs DuckDB, day cache, LOD vs brute force, quote age, calendar, minute-bar moves, layouts"),
], append="""    python -m Terminal.replay_terminal.scripts.stage3_check                              # link groups, layouts, settings round trip, timeline, replay masking
""")

edit("Terminal/replay_terminal/PLAN_chart_engine.md", [
    ("- [ ] processed-day disk cache (first open of AMC takes about 3 s; not yet cached)", "- [x] processed-day disk cache (AMC first open 4.2 s -> 0.17 s; 70 MB for that day)"),
], append="""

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
""")

edit("docs/Research-Library-Map.md", [
    ("**Stage 0, Stage 1 and\nStage 2 (replay engine, plus the quote age indicator) are built; Stages 3-5 are not.**",
     "**Stages 0-3 are built (data notes, chart, replay\nengine and quote age, timeline / event list / fundamentals / dockable layouts); Stages 4-5 are not.**"),
    ("`replay.py` (state at the clock,", "`dayinfo.py` (minute-bar moves at the clock, readable fundamentals, layout storage), `replay.py` (state at the clock,"),
    ("- Front end: `static/index.html`, `app.css`, `app.js`,", "- Front end: `static/index.html`, `app.css`, `static/app/{main,store,panel,layouts,chartpanel,transportpanel,eventspanel,timelinepanel,infopanels}.js`\n  (the dockable workspace),"),
    ("`tests/` (36 pytest)", "`tests/` (55 pytest, incl. `test_day_cache.py`, `test_stage3_server.py`)"),
    ("`scripts/replay_perf.py`\n  (playback fps),", "`scripts/replay_perf.py`\n  (playback fps), `scripts/stage3_check.py` (workspace checks),"),
])
print("stage 3 docs updated")
