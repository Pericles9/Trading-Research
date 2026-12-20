"""Inflection metrics from hawkes-ofi-impact Phase K2: did the market's tempo change at this moment?

K2 asked whether the entries sat on structural breaks, comparing the 30 s after a timestamp with the 30 s before it, for three metrics: the change in the print rate, the
change in order-flow imbalance, and the ratio of the quote midpoint's realised variance. The middle one needs trade signing and is not built. The other two are here, with
the only change that the "after" window ends AT the time shown (a chart can only look back): so the value at t compares the 30 s up to t with the 30 s before that.
They describe a change that has already happened. The research found real entries had a larger rate jump than random times (mean +0.25 vs -0.08 prints/s); that was a
description of its entries, not a test of an edge."""
import numpy as np

from .base import S, Int, Output, indicator

MIN_ROWS = 5                                       # the research's minimum prints / quote updates per half-window


@indicator(id="arrival_delta", name="Arrival-rate change (last window vs the one before)", pane="sub", unit="prints/s", color="#4cc0e0", category="Inflection",
           outputs=(Output("delta", "prints/s now minus prints/s before"),), levels=(0.0,),
           params=(Int("window_s", "Window (seconds)", 30, min=5, max=300),))
def compute_arrival(feed, grid, p):
    """Prints per second over the last W seconds minus prints per second over the W before that.

    The research's K2 arrival_delta: above 0 the tape is speeding up. Blank unless both windows hold at least 5 prints. Halts are not counted as elapsed time."""
    w = p["window_s"] * S
    tr = feed.trades
    now, before = tr.count(grid, window_ms=w), tr.count(feed.back(grid, w), window_ms=w)
    with np.errstate(invalid="ignore"):
        return {"delta": np.where((now >= MIN_ROWS) & (before >= MIN_ROWS), (now - before) / p["window_s"], np.nan)}


@indicator(id="rv_ratio", name="Realised-variance ratio (mid, last window vs the one before)", pane="sub", unit="x", color="#e08a4c", category="Inflection",
           outputs=(Output("ratio", "variance now / variance before"),), levels=(1.0,), zero_based=True,
           params=(Int("window_s", "Window (seconds)", 30, min=5, max=300),))
def compute_rv(feed, grid, p):
    """Variance of the quote midpoint's log changes over the last W seconds divided by the same over the W before that.

    The research's K2 rv_ratio: above 1 the midpoint is moving more than it was. Per quote update, valid quotes only. Blank unless both windows hold at least 5 updates and
    the earlier variance is positive."""
    w = p["window_s"] * S
    q = feed.quotes
    mid = np.asarray(q.col("mid"), float)
    ret = np.full(mid.size, np.nan)
    if mid.size > 1:
        with np.errstate(invalid="ignore", divide="ignore"):
            r = np.diff(np.log(mid))
        same = (np.floor(q.t[1:] / 57_600_000.0) == np.floor(q.t[:-1] / 57_600_000.0))          # not across sessions
        ret[1:] = np.where(same, r, np.nan)
    ok = np.isfinite(ret)
    now = q.std(np.where(ok, ret, 0.0), grid, window_ms=w, where=ok.astype(float)) ** 2
    g2 = feed.back(grid, w)
    before = q.std(np.where(ok, ret, 0.0), g2, window_ms=w, where=ok.astype(float)) ** 2
    n1, n0 = q.count(grid, window_ms=w, where=ok.astype(float)), q.count(g2, window_ms=w, where=ok.astype(float))
    with np.errstate(invalid="ignore", divide="ignore"):
        return {"ratio": np.where((n1 >= MIN_ROWS) & (n0 >= MIN_ROWS) & (before > 0), now / before, np.nan)}
