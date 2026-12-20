"""Rolling trades per minute: prints in the trailing window, scaled to one minute.

`rate` counts the rows in (u - window, u] and divides by the window; in the first minutes of a session it divides by the time since
04:00 instead, so the early values are not diluted."""
from .base import S, Choice, Int, indicator


@indicator(id="trades_per_min", name="Trades per minute", pane="sub", unit="trades/min", color="#4c8dff", category="Activity",
           zero_based=True, params=(Int("window_s", "Window (seconds)", 60, min=5, max=3600),
                   Choice("count", "Count", "raw", [("raw", "every print"), ("distinct", "one per stamp"), ("distinct_10ms", "one per order (within 10 ms)")])))
def compute(feed, grid, p):
    """Prints in the trailing window, scaled to one minute."""
    return feed.trades.rate(grid, window_ms=p["window_s"] * S, where=None if p["count"] == "raw" else p["count"])
