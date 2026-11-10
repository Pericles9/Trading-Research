"""Cost over noise: the quoted spread divided by the price noise expected over a holding horizon, in basis points.

A display version of the chop work's cost_noise (the research measured each name's own noise from the equal-volume bucket returns of its finest valid
rung; this uses the realised variance of 10 s bar returns over a trailing window, scaled to the horizon by square root of time). Above 1 the spread alone
is bigger than a typical move over the horizon. Spread: the latest valid quote's, in basis points of the mid."""
import numpy as np

from .base import S, Choice, Int, Output, indicator


@indicator(id="cost_noise", name="Cost / noise (spread over horizon sigma)", pane="sub", unit="x", color="#d0705c", category="Book", levels=(1,), zero_based=True,
           outputs=(Output("value", "spread / sigma_h"),),
           params=(Choice("horizon", "Horizon", "300", [("60", "1 min"), ("300", "5 min"), ("900", "15 min"), ("3600", "60 min")]),
                   Int("window_min", "Noise window (minutes)", 30, min=5, max=240)))
def compute(feed, grid, p):
    """spread (bp) / (sqrt(realised variance per 10 s bar x horizon / 10 s) in bp)."""
    bars = feed.trades.bars(10 * S)
    spr = feed.quotes.last("spread_bps", grid, where="valid")
    if len(bars) < 3:
        return np.full(len(grid), np.nan)
    r = bars.diff(np.log(bars.close))
    n = max(2, int(p["window_min"] * 6))
    with np.errstate(invalid="ignore", divide="ignore"):
        var = bars.rolling(r * r, n, "mean")
        sig = np.sqrt(var * (float(p["horizon"]) / 10.0)) * 1e4
        return np.where(bars.at(sig, grid) > 0, spr / bars.at(sig, grid), np.nan)
