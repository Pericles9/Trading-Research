"""Finest resolvable scale: the smallest kernel width the tape supports right now.

s_min = 4.51 / rate (8 effective prints under the one-sided kernel), with the rate taken from the k most recent prints; s* is the
smallest ladder width (0.05 s x 2^(i/4)) at least `factor` x s_min, as the research read it one octave above the floor. Anything
shorter than s_min is below what these prints can resolve. Plotted as log10 seconds."""
import math

import numpy as np

from . import _scale as sc
from .base import HG_NEFF_COEF, Int, Number, Output, indicator

LADDER = 0.05 * 2.0 ** (np.arange(0, 57) / 4.0)          # seconds, 0.05 .. ~820


@indicator(id="scale_floor", name="Finest resolvable scale s_min, s* (causal)", pane="sub", unit="log10 s", color="#e0a030", category="Scale-space",
           outputs=(Output("s_min", "s_min"), Output("s_star", "s*", style="step")),
           params=(Int("k", "Prints in the rate window", 20, min=5, max=500), Number("factor", "s* sits this many x s_min", 2.0, min=1.0, max=8.0, step=0.5),
                   sc.collapse()))
def compute(feed, grid, p):
    """log10 of s_min = 8 / (sqrt(pi) x rate) and of the ladder scale s* >= factor x s_min (seconds)."""
    where, _ = sc.cols(p)
    rate = feed.trades.adaptive_rate(grid, p["k"], where=where)                         # prints per second
    with np.errstate(divide="ignore", invalid="ignore"):
        smin = 8.0 / (HG_NEFF_COEF * rate)
    target = p["factor"] * smin
    j = np.searchsorted(LADDER, np.where(np.isfinite(target), target, np.inf), "left")
    star = np.where(np.isfinite(target) & (j < LADDER.size), LADDER[np.minimum(j, LADDER.size - 1)], np.nan)
    with np.errstate(divide="ignore", invalid="ignore"):
        return {"s_min": np.log10(smin), "s_star": np.log10(star)}
