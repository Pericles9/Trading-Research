"""Relative volume against a clock-matched baseline: log10 of the volume traded since 04:00 over the median of the same quantity at the
same time of day on up to three earlier sessions (Phase 8's participation measure, `logrv_clock`).

0 means as busy as the median of the last three sessions at this clock time; +1 ten times as busy. The baseline is whatever earlier sessions the chart
has for this name (blank with none). Cumulative volume rises through the day, so early readings are noisy."""
import warnings

import numpy as np

from .base import DAY_MS, Output, indicator, Overlay


@indicator(id="relative_volume", overlays=(Overlay("value", "up", 0.477, "3x the volume of the same clock", "#6fd0a0"),), name="Relative volume vs same clock, 3 sessions", pane="sub", unit="log10", color="#36c2a0", category="Participation",
           outputs=(Output("value", "log10 rv"),), levels=(0,), sessions_back=3)
def compute(feed, grid, p):
    """log10(volume since 04:00 / median over the previous three sessions of the volume since 04:00 at the same time of day)."""
    tr = feed.trades
    cur = tr.sum("size", grid, since=0.0)
    base = np.vstack([tr.sum("size", np.asarray(grid) - j * DAY_MS, since=0.0) for j in (1, 2, 3)])
    with warnings.catch_warnings(), np.errstate(invalid="ignore", divide="ignore"):
        warnings.simplefilter("ignore", RuntimeWarning)
        med = np.nanmedian(base, axis=0)
        return np.where((med > 0) & (cur > 0), np.log10(cur / med), np.nan)
