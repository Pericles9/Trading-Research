"""Burstiness: the coefficient of variation (sd / mean) of the gaps between prints over the trailing window.

1 for a Poisson process; above 1 the gaps are clumpier than random (bursts and lulls), below 1 more regular than random. From Phase L's burstiness_cv.
Gaps are between kept prints, so the collapse choice matters (one order that prints as several fills makes many tiny gaps). Blank under `min_gaps` gaps."""
import numpy as np

from . import _scale as sc
from .base import S, Int, Output, indicator


@indicator(id="burstiness_cv", name="Burstiness (CV of print gaps)", pane="sub", unit="", color="#b58cf0", category="Activity", levels=(1,), zero_based=True,
           outputs=(Output("value", "CV"),),
           params=(Int("window_s", "Window (seconds)", 300, min=30, max=7200), Int("min_gaps", "Min gaps", 30, min=5, max=1000), sc.collapse()))
def compute(feed, grid, p):
    """Standard deviation over mean of the inter-print gaps in the trailing window."""
    where, _ = sc.cols(p)
    tr, w = feed.trades, p["window_s"] * S
    gcol = where.replace("distinct", "gap_s")                      # the gap column of the same collapse
    m, sd = tr.mean(gcol, grid, window_ms=w), tr.std(gcol, grid, window_ms=w)
    n = tr.count(grid, window_ms=w, where=where)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where((n >= p["min_gaps"] + 1) & (m > 0), sd / m, np.nan)
