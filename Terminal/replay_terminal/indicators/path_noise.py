"""Path noise and jump share, from the equal-volume bucket returns.

noise = sqrt(sum r^2) in basis points (the realised volatility of the path, the scale the chop and excursion work measure moves against);
jump share = 1 - BV / RV, with BV the bipower variation (pi/2)(N/(N-1)) sum |r_i||r_(i-1)|: the fraction of the path's variance carried by single big
steps rather than steady movement (0 steady, toward 1 jumpy)."""
import math

import numpy as np

from . import _path as ph
from .base import Output, indicator


@indicator(id="path_noise", selftest="light", name="Path noise (bp)", pane="sub", unit="bp", color="#c0905c", category="Price path", zero_based=True,
           outputs=(Output("value", "noise"),), params=(ph.span_param(), ph.buckets_param(), ph.prints_param()))
def compute(feed, grid, p):
    """sqrt of the sum of squared bucket log returns, in bp."""
    r = np.diff(np.log(ph.path(feed, grid, p)["vwap"]), axis=1)
    with np.errstate(invalid="ignore"):
        return np.sqrt((r * r).sum(axis=1)) * 1e4


@indicator(id="jump_share", selftest="light", name="Jump share (1 - BV / RV)", pane="sub", unit="", color="#e07a90", category="Price path", y_range=(0, 1),
           outputs=(Output("value", "jump share"),), params=(ph.span_param(), ph.buckets_param(), ph.prints_param()))
def compute_jump(feed, grid, p):
    """1 - bipower variation / realised variance of the bucket returns."""
    r = np.diff(np.log(ph.path(feed, grid, p)["vwap"]), axis=1)
    n = r.shape[1]
    with np.errstate(invalid="ignore", divide="ignore"):
        rv = (r * r).sum(axis=1)
        bv = (math.pi / 2.0) * (n / (n - 1.0)) * (np.abs(r[:, 1:]) * np.abs(r[:, :-1])).sum(axis=1)
        return np.where(rv > 0, 1.0 - bv / rv, np.nan)
