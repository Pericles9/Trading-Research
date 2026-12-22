"""moon_md session state (moonshot multi-day family, 2026-12-21): where the last print sits against the PREVIOUS session (its regular close and its high) and against this session's
regular open. Built for trading the sessions after a +30% day (Settings.day_offset re-anchors the axis on T+1..T+3, so "previous session" is the event day there; on the event day it is T-1).
All values as of the grid time minus the lag; the previous session is entirely in the past. Prices are raw prints: a corporate action between the sessions changes the basis (flag |log ratio| >= ln 1.8)."""
import numpy as np

from .base import RTH_CLOSE, RTH_OPEN, Output, indicator, slot_start

DAY = 57_600_000.0


@indicator(id="moon_md_sess", name="moon_md: vs previous session close / high, vs today's open", pane="sub", unit="%", color="#c9a227", category="Agent",
           sessions_back=1,
           outputs=(Output("prev_close", "previous session's last print at or before 16:00 ($)"),
                    Output("prev_hi", "previous session's high, 04:00-20:00 ($)"),
                    Output("gap", "last vs previous close, %"),
                    Output("open_gap", "today's first regular-session print vs previous close, % (blank before 09:30)"),
                    Output("from_open", "last vs today's first regular-session print, % (blank before 09:30)"),
                    Output("hi_vs_prev", "today's high so far vs previous close, %"),
                    Output("last_vs_prev_hi", "last vs previous session's high, %")))
def compute(feed, grid, p):
    n = len(grid)
    out = {k: np.full(n, np.nan) for k in ("prev_close", "prev_hi", "gap", "open_gap", "from_open", "hi_vs_prev", "last_vs_prev_hi")}
    if n == 0:
        return out
    g = np.asarray(grid, dtype=np.float64)
    u = feed.u(g)
    lag = g - u
    ss = slot_start(u)
    tr = feed.trades
    pc = tr.last("price", ss - DAY + RTH_CLOSE + lag)                 # rows of the previous slot from its 04:00 to its 16:00
    ph = tr.max("price", ss - 1.0 + lag)                              # the whole previous slot (04:00 to just before this slot's 04:00)
    last = tr.last("price", g)
    op = tr.first("price", g, since=RTH_OPEN)
    hi = tr.max("price", g)
    with np.errstate(invalid="ignore", divide="ignore"):
        out["prev_close"], out["prev_hi"] = pc, ph
        out["gap"] = 100.0 * (last / pc - 1.0)
        out["open_gap"] = 100.0 * (op / pc - 1.0)
        out["from_open"] = 100.0 * (last / op - 1.0)
        out["hi_vs_prev"] = 100.0 * (hi / pc - 1.0)
        out["last_vs_prev_hi"] = 100.0 * (last / ph - 1.0)
    return out
