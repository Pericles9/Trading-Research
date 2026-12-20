"""Quote refresh rate: how often the displayed quote is refreshed, in refreshes per minute, over the past X minutes or over the span of the past X prints.

What counts as a refresh (`count`):
  update   every valid quote row, whatever changed (price or size); the busiest definition, it moves with the feed's own update rate
  price    a row at which the best bid or ask PRICE differs from the previous valid quote (the touch moved); size-only updates do not count
  stamp    one per distinct timestamp: rows stamped on the same millisecond are one refresh (a burst from one event is not many)

The window (`unit`):
  min      the trailing `window_min` minutes of ACTIVE time (halts do not count); early in a session the divisor is the time since 04:00, so the
           first minutes are not diluted (same convention as trades_per_min)
  trades   the span from the (X+1)-th most recent print to now, so it holds exactly X prints; the window shrinks when the tape is busy and stretches when it
           is quiet. NaN until the session holds X+1 prints. The value is the refreshes in that span divided by its length in minutes

Crossed, locked-at-zero or one-sided quotes are not counted (valid quotes only). Unsigned and causal: only rows stamped at or before the clock (less the lag)."""
import numpy as np

from .base import MIN, Choice, Int, Number, indicator, slot_start


def _refreshes(q, how):
    """Per-row boolean over the quote rows up to the cut: which rows count as a refresh."""
    valid = np.asarray(q.valid, dtype=bool)
    if how == "price":
        return np.isfinite(np.asarray(q.chg_t, dtype=np.float64))
    if how == "stamp":
        out = np.zeros(valid.size, dtype=bool)
        idx = np.flatnonzero(valid)
        if idx.size:
            t = np.asarray(q.t)[idx]
            first = np.ones(idx.size, dtype=bool)
            first[1:] = t[1:] != t[:-1]
            out[idx[first]] = True
        return out
    return valid


@indicator(id="quote_refresh", name="Quote refresh rate (per min)", pane="sub", unit="/min", color="#d98cb3", category="Book", zero_based=True,
           params=(Choice("unit", "Window is counted in", "min", [("min", "minutes"), ("trades", "trades (prints)")]),
                   Number("window_min", "Window (minutes)", 1.0, min=0.05, max=120, doc="Used when the window is counted in minutes."),
                   Int("window_trades", "Window (trades)", 100, min=2, max=50000, doc="Used when the window is counted in trades."),
                   Choice("count", "A refresh is", "update", [("update", "any quote update (price or size)"), ("price", "a change of the bid or ask price"),
                                                              ("stamp", "one per distinct timestamp")])))
def compute(feed, grid, p):
    """Quote refreshes per minute over the trailing window (minutes of active time, or the span of the last X prints)."""
    q = feed.quotes
    mask = _refreshes(q, p["count"])
    if p["unit"] == "min":
        return q.rate(grid, p["window_min"] * MIN, per_ms=MIN, where=mask)
    out = np.full(np.shape(grid), np.nan)
    tt = np.asarray(feed.trades.t)
    if not tt.size:
        return out
    u = feed.u(grid)
    j = np.searchsorted(tt, u, "right")                               # prints at or before u
    lo = j - int(p["window_trades"]) - 1                              # the (X+1)-th most recent print opens the window: (t_lo, u] holds X prints
    t_lo = tt[np.clip(lo, 0, tt.size - 1)]
    ok = (lo >= 0) & (t_lo >= slot_start(u))                          # never reaches back past 04:00 of u's session
    rt = np.asarray(q.t)[mask]                                        # the refreshes' stamps, in time order
    n = np.searchsorted(rt, u, "right") - np.searchsorted(rt, t_lo, "right")
    span = feed.active(u) - feed.active(t_lo)                         # active time: a halt inside the window is not time that passed
    ok &= span > 0
    out[ok] = n[ok] / (span[ok] / MIN)
    return out
