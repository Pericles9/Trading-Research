"""Flow z-score: log of the volume per bar against its own exponentially weighted mean and standard deviation.

From the research's `Flow Z-Score Indicator` (20 s bars, span 360 bars, about two hours). Above +2 / +3 the bar is unusually heavy for this name
and hour; below -2 unusually light. Only bars that traded exist, so a quiet stretch is a gap, not a run of low values."""
import numpy as np

from .base import S, Choice, Int, Output, indicator, Overlay


@indicator(id="flow_zscore", overlays=(Overlay("value", "up", 3.0, "flow z > 3", "#e0a526"),), name="Flow z-score (log volume)", pane="sub", unit="σ", color="#e87d4c", category="Activity",
           outputs=(Output("value", "z", style="histogram"),), levels=(-2, 2, 3),
           params=(Choice("bar_s", "Bar", "20", [("10", "10 s"), ("20", "20 s"), ("60", "1 min")]), Int("span", "Span (bars)", 360, min=10, max=5000)))
def compute(feed, grid, p):
    """(log bar volume - its EW mean) / its EW standard deviation, on bars closed by the clock."""
    bars = feed.trades.bars(int(p["bar_s"]) * S)
    if len(bars) == 0:
        return np.full(len(grid), np.nan)
    x = np.where(bars.volume > 0, np.log(np.maximum(bars.volume, 1e-9)), np.nan)
    m, m2 = bars.ema(x, span=p["span"]), bars.ema(x * x, span=p["span"])
    var = np.maximum(m2 - m * m, 0.0)
    with np.errstate(invalid="ignore", divide="ignore"):
        z = np.where(var > 1e-12, (x - m) / np.sqrt(var), np.nan)
    return bars.at(z, grid)
