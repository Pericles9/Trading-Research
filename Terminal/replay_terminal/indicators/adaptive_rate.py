"""Adaptive-window print rate: the rate over the span of the k most recent prints.

The window is as wide as it takes to hold k prints, so it narrows in a burst and stretches in a lull, and its relative noise is
about 1/sqrt(k) everywhere. This is the estimate the research used to set the resolution floor. NaN until the session holds k+1 prints."""
import numpy as np

from . import _scale as sc
from .base import Int, Output, Toggle, indicator


@indicator(id="adaptive_rate", name="Adaptive-window print rate", pane="sub", unit="log10 /s", color="#9ad04a", category="Scale-space",
           outputs=(Output("value", "rate"),),
           params=(Int("k", "Prints in the window", 20, min=3, max=2000), sc.collapse(),
                   Toggle("log", "Plot log10 (off = prints per second)", True)))
def compute(feed, grid, p):
    """k / (time since the (k+1)-th most recent print), per second."""
    where, _ = sc.cols(p)
    rate = feed.trades.adaptive_rate(grid, p["k"], where=where)
    if p["log"]:
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.log10(rate)
    return rate
