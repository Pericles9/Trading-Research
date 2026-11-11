"""Rate concentration d ln(rate) / d ln(scale) under the causal kernel: E[z^2] - 1, where z is the print's lag in kernel widths.

Near -1: the weight sits on very recent prints (a cluster ending now). Near 0: a steady rate. Positive: the nearest prints are far
behind (a lull). It cannot go below -1, so it saturates (D22), and its lead over a plain level test was never separated from a
faster-kernel effect (D23). Display only."""
from . import _scale as sc
from .base import Output, indicator


@indicator(id="scale_concentration", name="Rate concentration dL/dln s (causal)", pane="sub", unit="", color="#e5604d", category="Scale-space",
           outputs=(Output("value", "dL/dln s"),), levels=(-1, 0),
           params=(sc.scale(), sc.collapse(), sc.blank()))
def compute(feed, grid, p):
    """(sum w z^2 / sum w) - 1 for the prints under the half-Gaussian kernel."""
    where, _ = sc.cols(p)
    return feed.trades.kernel_concentration(grid, p["scale_s"] * 1000.0, where=where, min_neff=sc.neff_min(p))
