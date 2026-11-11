"""Leg size: the largest rise from a bucket to a later one on the equal-volume path so far.

In basis points, or in noise units: the rise over the square root of the summed squared bucket returns it spans (the chop work's leg_s; a rise of 3 noise
units is three times what the path's own jitter would produce). Blank while the path has no rise."""
import numpy as np

from . import _path as ph
from .base import Choice, Output, indicator


@indicator(id="leg_size", selftest="light", name="Leg size", pane="sub", unit="", color="#d0a050", category="Price path", zero_based=True,
           outputs=(Output("value", "leg"),),
           params=(ph.span_param(), ph.buckets_param(), ph.prints_param(), Choice("unit", "Unit", "bp", [("bp", "basis points"), ("noise", "noise units")])))
def compute(feed, grid, p):
    """exp(rise) - 1 in bp, or the rise divided by the path noise over the leg."""
    lg = ph.leg(ph.path(feed, grid, p))
    if p["unit"] == "bp":
        return np.where(lg["ok"], (np.exp(lg["rise"]) - 1.0) * 1e4, np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(lg["ok"] & (lg["noise"] > 0), lg["rise"] / lg["noise"], np.nan)
