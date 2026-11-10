"""Interval channel: the kernel-weighted mean of log10 inter-print gaps (seconds), under the causal half-Gaussian.

Short gaps pull it down, lulls push it up. For a Poisson process at rate r its expectation is -log10(r) - 0.2507, which is the identity
the Poisson-departure indicator uses. Gaps are measured between kept prints, so the collapse choice changes it. Display only."""
from . import _scale as sc
from .base import Output, indicator


@indicator(id="scale_interval", name="Mean log inter-print gap (causal)", pane="sub", unit="log10 s", color="#f08ac0", category="Scale-space",
           outputs=(Output("value", "mean log10 gap"),),
           params=(sc.scale(), sc.collapse(), sc.blank()))
def compute(feed, grid, p):
    """Kernel-weighted mean of log10(seconds since the previous kept print)."""
    where, gap = sc.cols(p)
    return feed.trades.kernel_mean(grid, p["scale_s"] * 1000.0, gap, min_neff=sc.neff_min(p))
