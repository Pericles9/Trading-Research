"""Path efficiency: |net move| / total path length over the equal-volume buckets, and the same relative to a random walk's expectation.

er = |sum r| / sum |r| of the bucket log returns: 1 is a straight line, near 0 a round trip. er_rel = er / er0 where er0 = sqrt(2 / pi n) x sd / mean|r - mean| is the
value a driftless Gaussian path of the same n would give on average; above 1 the path is more directional than noise. The chop-regime work's measure of trend
versus chop (its variance-ratio companion was dropped). Both lines; the faint line is 1."""
import math

import numpy as np

from . import _path as ph
from .base import Output, indicator


@indicator(id="efficiency_ratio", selftest="light", name="Path efficiency (er, er / er0)", pane="sub", unit="", color="#5cd0b0", category="Price path", levels=(1,), zero_based=True,
           outputs=(Output("er", "er"), Output("er_rel", "er / er0", dash=True)),
           params=(ph.span_param(), ph.buckets_param(), ph.prints_param()))
def compute(feed, grid, p):
    """Efficiency ratio of the equal-volume path, absolute and relative to a random walk."""
    vp = ph.path(feed, grid, p)
    with np.errstate(invalid="ignore", divide="ignore"):
        r = np.diff(np.log(vp["vwap"]), axis=1)
        n = r.shape[1]
        er = np.abs(r.sum(axis=1)) / np.abs(r).sum(axis=1)
        d = r - r.mean(axis=1, keepdims=True)
        er0 = math.sqrt(2.0 / math.pi) / math.sqrt(n) * np.sqrt((d * d).mean(axis=1)) / np.abs(d).mean(axis=1)
        return {"er": er, "er_rel": er / er0}
