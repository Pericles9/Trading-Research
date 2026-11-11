"""Effective number of prints in the kernel: how much data a reading at this scale rests on.

About sqrt(pi) x width x rate. The faint line marks 8, the research floor: below it a rate or concentration at this width is noise, which
is the resolution floor s >= 4.51 / rate. Plotted as log10 so quiet and frantic tape share one axis."""
import math

import numpy as np

from . import _scale as sc
from .base import Output, indicator


@indicator(id="scale_neff", name="Kernel resolution n_eff (causal)", pane="sub", unit="log10 n", color="#38c6c6", category="Scale-space",
           outputs=(Output("value", "log10 n_eff"),), levels=(round(math.log10(8.0), 3),),
           params=(sc.scale(), sc.collapse()))
def compute(feed, grid, p):
    """log10 of (sum w)^2 / sum w^2 for the prints under the half-Gaussian kernel; the level is log10(8)."""
    where, _ = sc.cols(p)
    n = feed.trades.kernel_neff(grid, p["scale_s"] * 1000.0, where=where)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.log10(n)
