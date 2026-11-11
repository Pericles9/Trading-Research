"""Turnover: shares traded since 04:00 as a percentage of the shares outstanding.

The denominator is the SEC cover-page share count as of the last filing before the event's t0 (Build F1, D28/D31): a count of shares outstanding, not the vendor float
(D27 bans that from any computed quantity) and not a float at all, so turnover here can exceed what a true float turnover would show. Fundamentals are shown, not
tested against an outcome (D32). Event day onward only (the count is as of the event); blank when the event has no share count."""
import numpy as np

from .base import Output, indicator, slot_start


@indicator(id="turnover", name="Turnover (% of shares outstanding)", pane="sub", unit="%", color="#70c0a0", category="Context", zero_based=True,
           outputs=(Output("value", "turnover"),))
def compute(feed, grid, p):
    """100 x shares traded since the session's 04:00 / shares outstanding."""
    shs = feed.context.get("shares_outstanding")
    if not shs or shs <= 0:
        return np.full(len(grid), np.nan)
    v = feed.trades.sum("size", grid, since=0.0) / shs * 100.0
    return np.where(slot_start(feed.u(grid)) >= 0.0, v, np.nan)
