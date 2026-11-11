"""Rolling spread: mean quoted spread, in basis points of the mid, over the trailing window.

This is the QUOTED spread, a description of the book. The research standard for costs is the effective spread (cross the spread);
this pane is for seeing when the book is wide or tight, not for pricing a trade. `spread_bps` is NaN for a quote without
0 < bid <= ask, and every helper skips NaN, so only valid quotes count."""
from .base import S, Int, indicator


@indicator(id="spread_roll", name="Rolling spread (bps)", pane="sub", unit="bps", color="#d97bf2", category="Book",
           zero_based=True, params=(Int("window_s", "Window (seconds)", 60, min=5, max=3600),))
def compute(feed, grid, p):
    """Mean quoted spread in bps of the mid over the trailing window (quotes with 0 < bid <= ask only)."""
    return feed.quotes.mean("spread_bps", grid, window_ms=p["window_s"] * S)
