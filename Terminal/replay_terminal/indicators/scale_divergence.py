"""Poisson departure D = m + ln(rate)/ln 10 + gamma/ln 10, from the interval channel m and the rate channel (same causal kernel).

It is zero at every scale if the kept prints arrive as a Poisson process at a drifting rate; below zero means more clustered than that.
Under a same-stamp collapse D23 found it negative for nearly the whole window (a property of how the tape reports, not a regime), and D26
found it crosses zero at a 10 ms collapse, so this indicator defaults to 10 ms. A gauge of the reporting process, not a state signal."""
import numpy as np

from . import _scale as sc
from .base import EULER_GAMMA, LN10, S, Output, indicator


@indicator(id="scale_divergence", name="Poisson departure D (causal)", pane="sub", unit="decades", color="#f0b050", category="Scale-space",
           outputs=(Output("value", "D"),), levels=(0,),
           params=(sc.scale(), sc.collapse("10"), sc.blank()))
def compute(feed, grid, p):
    """m + ln(rate)/ln10 + gamma/ln10; 0 under a locally Poisson process."""
    where, gap = sc.cols(p)
    s, mn = p["scale_s"] * 1000.0, sc.neff_min(p)
    m = feed.trades.kernel_mean(grid, s, gap, min_neff=mn)
    rate = feed.trades.kernel_rate(grid, s, where=where, min_neff=mn, per_ms=S)
    with np.errstate(divide="ignore", invalid="ignore"):
        return m + np.log(rate) / LN10 + EULER_GAMMA / LN10
