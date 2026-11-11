"""One-off docs update for Stage 2 + quote age (kept as history)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def edit(path, fn):
    p = ROOT / path
    s = p.read_text(encoding="utf-8")
    s2 = fn(s)
    assert s2 != s, path
    p.write_text(s2, encoding="utf-8")


# ---------------------------------------------------------------- PLAN
def plan(s):
    s = s.replace("- [ ] Stage 2 (replay clock): the engine already has clockMs, replay and server-side clock clipping; the UI is not built",
                  "- [x] Stage 2 (replay engine) built: ClockStore, transport, scrub bar, tape, quote panel, replay/hindsight modes, no-peek checks, playback fps (below)\n"
                  "- [x] Quote age indicator (Cooper's request, 2026-11-07): per print, at the cursor, at the clock, in the tape, and a meter in the quote panel")
    s += """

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
"""
    return s


edit("Terminal/replay_terminal/PLAN_chart_engine.md", plan)


# ---------------------------------------------------------------- README
def readme(s):
    s = s.replace("**Stage 1 (one ticker, one day, one chart) is built**;\nreplay (Stage 2), the timeline / layouts (Stage 3), cross-market view (Stage 4) and plug-ins (Stage 5) are not.",
                  "**Stages 1 (chart) and 2 (replay engine) are built**;\nthe timeline / layouts (Stage 3), cross-market view (Stage 4) and plug-ins (Stage 5) are not.")
    s = s.replace("## Where things live", """## Replay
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

## Where things live""")
    s = s.replace("# 31 tests: loader vs DuckDB, LOD vs brute force, no-peek", "# 36 tests: loader vs DuckDB, LOD vs brute force, quote age, clipped state")
    s += """    python -m Terminal.replay_terminal.scripts.replay_check ABOS 2023-05-05 11:00:00   # replay no-peek + step-back + playback checks
    python -m Terminal.replay_terminal.scripts.replay_perf AMC 2021-06-02 8 30            # playback fps at 1x / 60x / 1000x
"""
    return s


edit("Terminal/replay_terminal/README.md", readme)


# ---------------------------------------------------------------- KNOWN_LIMITS
def limits(s):
    s = s.replace("Updated 2026-11-07, after Stage 1.", "Updated 2026-11-07, after Stage 2 and the quote age indicator.")
    s = s.replace("- **Not built yet:** replay clock and tape (Stage 2); timeline histogram,", "- **Not built yet:** timeline histogram,")
    s += """- **Quote age is freshness, not accuracy.** It is the time since the prevailing quote record was stamped. Thin names show
  long ages all day (tens of seconds is normal on small caps); that says the quote feed was sparse, not that the book was
  stale. Prints with no quote before them have no age. In a zoomed-out (aggregated) view the cursor's quote comes from the
  server and lags the mouse by about 100 ms.
- **Replay fetches continuously while playing** (about 8-15 requests per second per series, spaced adaptively) because the
  data is clipped at the exact clock on the server and not prefetched past it. Fine on localhost; it would not suit a
  remote server.
- **Switching Replay / Hindsight clears the chart's buffers and refetches** (about a quarter of a second of re-loading on
  the largest days), because data fetched in one mode must never be drawn in the other.
- **Replay and the +30% crossing marker:** the stored crossing time is a hindsight fact; in replay the marker appears only
  once the clock passes it.
- **Playback speed is wall-clock times the multiplier**, capped at 250 ms per frame so a hidden tab does not leap ahead.
  Print-by-print stepping jumps the clock to the next print time; it does not pace prints.
"""
    return s


edit("Terminal/replay_terminal/KNOWN_LIMITS.md", limits)


# ---------------------------------------------------------------- Library Map
def libmap(s):
    s = s.replace("**Stage 0 and\nStage 1 are built; Stages 2-5 are not.**", "**Stage 0, Stage 1 and\nStage 2 (replay engine, plus the quote age indicator) are built; Stages 3-5 are not.**")
    s = s.replace("`meta.py` (event catalog,", "`replay.py` (state at the clock, quote at a time with its age, print stepping), `meta.py` (event catalog,")
    s = s.replace("`static/engine/{chart,data,format}.js` (the custom canvas\n  chart),", "`static/engine/{chart,data,format,clock,panels}.js` (the custom canvas\n  chart, the shared ClockStore, quote/tape/scrub panels),")
    s = s.replace("`tests/` (31 pytest)", "`tests/` (36 pytest)")
    s = s.replace("`scripts/frame_budget.py`, and the three `stage0_*` probes.", "`scripts/frame_budget.py`, `scripts/replay_check.py` (no-peek / step-back / playback checks), `scripts/replay_perf.py`\n  (playback fps), the one-off `patch_*` / `update_docs_*` scripts kept as history, and the three `stage0_*` probes.")
    return s


edit("docs/Research-Library-Map.md", libmap)
print("docs updated")
