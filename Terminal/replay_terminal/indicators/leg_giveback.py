"""Leg and giveback: the largest rise on the path so far, and how much of it the price has given back.

giveback = ln(high / price now) / ln(high / low) of the leg (the largest rise from a bucket VWAP to a later one on the equal-volume path): 0 at the high,
1 back to the leg's low, above 1 below it. The chop-regime work's `giveback`. `since high` is the share of the path's volume traded after the high's bucket."""
import numpy as np

from . import _path as ph
from .base import Output, indicator, Overlay


@indicator(id="leg_giveback", overlays=(Overlay("giveback", "up", 0.5, "gave back half the leg", "#e0a526"),), selftest="light", name="Leg giveback", pane="sub", unit="", color="#e08a60", category="Price path", levels=(0, 1),
           outputs=(Output("giveback", "giveback"), Output("since_high", "volume share since high", dash=True)),
           params=(ph.span_param(), ph.buckets_param(), ph.prints_param(), ))
def compute(feed, grid, p):
    """ln(leg high / now) / ln(leg high / leg low), and the volume share after the high."""
    vp = ph.path(feed, grid, p)
    lg = ph.leg(vp)
    nb = p["buckets"]
    share = np.where(lg["ok"], (nb - 1 - lg["i_hi"]) / nb, np.nan)
    return {"giveback": lg["giveback"], "since_high": share}
