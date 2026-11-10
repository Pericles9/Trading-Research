"""Effective spread of the prints: 2 x |print price - prevailing midpoint| / midpoint, averaged over the trailing window.

UNSIGNED: no buy / sell classification is involved (the price distance from the mid is the same whichever side initiated). It is the cost of the average PRINT,
not of a specific order (Phase 11's own caveat), and a print inside the spread reads below the quoted spread. The midpoint is the last valid quote at or before the
print. Prints with no valid quote in the session so far are skipped."""
from .base import S, Choice, Int, Output, indicator


@indicator(id="effective_spread", name="Effective spread (unsigned)", pane="sub", unit="bp", color="#c89040", category="Book", zero_based=True,
           outputs=(Output("value", "effective spread"),),
           params=(Int("window_s", "Window (seconds)", 60, min=5, max=3600), Choice("weight", "Each print counts", "size", [("print", "once"), ("size", "by its size")])))
def compute(feed, grid, p):
    """Mean of 2|p - mid| / mid x 1e4 over the prints in the trailing window."""
    return feed.trades.mean("eff_spread_bps", grid, window_ms=p["window_s"] * S, weights="size" if p["weight"] == "size" else None)
