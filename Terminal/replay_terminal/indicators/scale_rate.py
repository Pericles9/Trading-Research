"""Causal log-rate at three scales: ln of the print rate smoothed with a one-sided half-Gaussian kernel.

Read the lines against each other: a short scale above a long one means the tape is busier now than its recent past. A line is blank
where its kernel holds fewer than 8 effective prints."""
import numpy as np

from . import _scale as sc
from .base import Output, indicator


@indicator(id="scale_rate", name="Log-rate at three scales (causal)", pane="sub", unit="ln /s", color="#4aa3ff", category="Scale-space",
           outputs=(Output("short", "short"), Output("mid", "middle"), Output("long", "long")),
           params=(sc.scale("s1", "Short kernel (seconds)", 2.0), sc.scale("s2", "Middle kernel (seconds)", 8.0),
                   sc.scale("s3", "Long kernel (seconds)", 32.0), sc.collapse(), sc.blank()))
def compute(feed, grid, p):
    """ln(prints per second) under the causal half-Gaussian kernel, at three widths."""
    where, _ = sc.cols(p)
    out = {}
    for key, s in (("short", p["s1"]), ("mid", p["s2"]), ("long", p["s3"])):
        rate = feed.trades.kernel_rate(grid, s * 1000.0, where=where, min_neff=sc.neff_min(p))
        with np.errstate(divide="ignore", invalid="ignore"):
            out[key] = np.log(rate)
    return out
