"""Dollar volume per minute over the trailing window, drawn as a histogram.

Shows: `rate` of a column (here the derived `dollar` = price x size) and the histogram style."""
from .base import S, Int, Output, indicator


@indicator(id="dollar_volume", name="$ volume per minute", pane="sub", unit="$/min", color="#2fbf8f", category="Activity",
           zero_based=True, outputs=(Output("value", "$ volume per minute", style="histogram"),),
           params=(Int("window_s", "Window (seconds)", 60, min=5, max=3600),))
def compute(feed, grid, p):
    """Dollar volume (price x size of every print) in the trailing window, per minute."""
    return feed.trades.rate(grid, window_ms=p["window_s"] * S, values="dollar")
