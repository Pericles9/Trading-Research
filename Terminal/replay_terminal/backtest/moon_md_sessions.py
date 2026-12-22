"""Trading the sessions AFTER the event day, and holding a position overnight (Settings.day_offset, Settings.hold_sessions, Settings.hold_exit).

Why: every earlier read of these events found the drift after the event negative out to T+3, but the engine only traded the event day. This module lets a batch trade T+1..T+3 and carry a position
across the night, with the SAME engine (fills, exits, costs, the random-entry control, Replay) and without changing anything when the options are unused.

How (the axis is re-anchored, nothing else moves):
  day_offset k    The batch row is still the EVENT (ticker, event date: the selection is the event). The session traded is the k-th XNYS session after the event date (multiday.window_dates). The
                  chart layout is built around THAT date, so it is slot 0 of the axis: the decision grid, the `session` window, flat_at, every indicator and `sessions_back` work exactly as on an event day.
                  The event day itself is an earlier slot (its axis offset is `context["event_off_ms"]`, and `context["tau_ms"]` is moved onto the new axis, so a strategy may read the event day's
                  prints with sessions_back >= k and session_local=False). `context["prior_close"]` stays the EVENT's prior close (the selection reference).
  hold_sessions h The market the simulator plays is slots 0..h (the decision feed stays slot 0 plus `sessions_back` earlier ones, so no decision can see a later session). A trade's `session_end` is
                  `hold_exit` (or the end of the `session` window) in slot h. Price exits (stop / target / trail / giveback) are watched only inside the `session` window of each session; an exit that
                  would fill on a quote older than max_stale_ms waits for the first fresh one. Short borrow is charged per calendar day between the entry and exit sessions (Market.slot_dates).
  Skips           A session that has no prints in the archive, a missing session between, or any session on or after the sealed date (2025, D40) makes the event a no-trade event with a diagnostic
                  (`no_event_data`, `no_session`, `sealed_session`): it is never silently replaced by another date.
"""
from __future__ import annotations

from ..indicators._feed import DAY_MS
from ..meta import SEALED_FROM


def uses(st) -> bool:
    return bool(getattr(st, "day_offset", 0) or getattr(st, "hold_sessions", 0))


def plan_sessions(A, ticker: str, date: str, st) -> dict:
    """{ok, reason, trade_date, dates (slot 0..h), lay} for one event under st. `A` is the App (or the Loader's App)."""
    from ..multiday import window_dates
    k, h = int(st.day_offset), int(st.hold_sessions)
    cal = window_dates(date, 3)
    if date not in cal:
        return {"ok": False, "reason": "no_session"}
    i = cal.index(date)
    want = cal[i + k: i + k + h + 1]
    if len(want) < h + 1:
        return {"ok": False, "reason": "no_session"}
    if any(d >= SEALED_FROM for d in want):
        return {"ok": False, "reason": "sealed_session"}
    lay0 = A.multi.layout(ticker, date)
    have = {s["date"]: s for s in lay0.sessions}
    if date not in have or have[date]["n_trades"] <= 0:
        return {"ok": False, "reason": "no_event_data"}                  # the archive has no prints for the event day itself (no folder on disk)
    if any(d not in have or have[d]["n_trades"] <= 0 for d in want):
        return {"ok": False, "reason": "no_session"}
    lay = A.multi.layout(ticker, want[0]) if k else lay0
    got = [s["date"] for s in lay.sessions if 0 <= s["k"] <= h]
    if got != want:
        return {"ok": False, "reason": "no_session"}
    return {"ok": True, "reason": None, "trade_date": want[0], "dates": want, "lay": lay}


def sources(A, ticker: str, date: str, sessions_back: int, st, cx=()):
    """(decision Source, market Source, context, info) for one event under st, or (None, None, context, info) with info['reason'] when the event cannot be traded."""
    ctx0 = A.event_context(ticker, date)
    pl = plan_sessions(A, ticker, date, st)
    if not pl["ok"]:
        return None, None, ctx0, pl
    lay = pl["lay"]
    src = A.indicator_source(lay, 0.0, DAY_MS, sessions_back, cx)
    h = int(st.hold_sessions)
    mkt = A.indicator_source(lay, 0.0, (h + 1) * DAY_MS, 0, cx) if h else src
    ctx = dict(ctx0)
    ev = next((s for s in lay.sessions if s["date"] == date), None)
    ctx["event_date"] = date
    ctx["trade_date"] = pl["trade_date"]
    ctx["day_offset"] = int(st.day_offset)
    ctx["event_off_ms"] = None if ev is None else float(ev["off_ms"])
    if ctx0.get("tau_ms") is not None:
        ctx["tau_ms"] = None if ev is None else float(ev["off_ms"]) + float(ctx0["tau_ms"])
    pl["slot_dates"] = {int(s["k"]): s["date"] for s in lay.sessions}
    return src, mkt, ctx, pl


def run(A, strat, ticker: str, date: str, params, st, meta: dict | None = None, control: dict | None = None, clock_ms=None, cx=()) -> dict:
    """run_event for an event under day_offset / hold_sessions (the same dict; a skipped event has no trades and diag {reason: 1})."""
    from .runner import run_event
    src, mkt, ctx, pl = sources(A, ticker, date, strat.sessions_back, st, cx)
    m = {**(meta or {"ticker": ticker, "date": date})}
    if src is None:
        return {"trades": [], "diag": {pl["reason"]: 1}, "n_grid": 0, "settings": {}, "params": strat.resolve(params), "clock_ms": clock_ms, "engine": None, "meta": m, "compute_ms": 0.0}
    m["trade_date"] = pl["trade_date"]
    return run_event(src, strat, params, st, context=ctx, clock_ms=clock_ms, meta=m, control=control, market_src=mkt, slot_dates=pl["slot_dates"])
