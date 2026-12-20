"""Time-weighted quoted spread: each quote's spread counts for as long as it stood, over the trailing window (Phase 11's rule).

The shipped `Rolling spread` averages quote UPDATES, which over-weights fleeting quotes in a busy tape. Here a quote lasts until the next one, and an invalid
quote (crossed or one-sided) drops its time from both the sum and the divisor. Blank where less than `min_cover` of the window is under a valid quote."""
import numpy as np

from .base import S, Choice, Int, Number, Output, indicator


@indicator(id="spread_tw", name="Time-weighted spread", pane="sub", unit="bp", color="#e0b84c", category="Book", zero_based=True,
           outputs=(Output("value", "spread"),),
           params=(Int("window_s", "Window (seconds)", 60, min=5, max=3600), Choice("unit", "Unit", "bp", [("bp", "basis points of the mid"), ("cents", "cents")]),
                   Number("min_cover", "Blank below this share of the window covered", 0.5, min=0.0, max=1.0, step=0.1)))
def compute(feed, grid, p):
    """Mean spread over the trailing window with each quote weighted by how long it stood."""
    col = "spread_bps" if p["unit"] == "bp" else "spread"
    m, cov = feed.quotes.tw_mean(col, grid, p["window_s"] * S, coverage=True)
    m = m if p["unit"] == "bp" else m * 100.0
    return np.where(cov >= p["min_cover"], m, np.nan)
