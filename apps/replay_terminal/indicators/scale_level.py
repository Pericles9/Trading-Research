"""Level test: the kernel rate divided by its own trailing quantile (default 90th percentile of the last 5 minutes).

Above 1 the tape is busier than it has been 90% of the time recently. This is the plain baseline the scale-field work compared against
(LEVEL), in display form: a fixed width instead of the scale chosen from the floor, and a trailing quantile sampled on a lattice of
about 60 points. The lookback should be at least two kernel widths and holds 30 samples before it speaks."""
from . import _scale as sc
from .base import Int, Number, Output, indicator


@indicator(id="scale_level", name="Rate vs its trailing quantile (causal)", pane="sub", unit="x", color="#c987e8", category="Scale-space",
           outputs=(Output("value", "rate / quantile"),), levels=(1,), zero_based=True,
           params=(sc.scale(), Int("lookback_s", "Lookback (seconds)", 300, min=30, max=3600), Number("q", "Quantile", 0.9, min=0.5, max=0.99, step=0.05),
                   sc.collapse(), sc.blank()))
def compute(feed, grid, p):
    """kernel rate / the q-quantile of the kernel rate over the lookback before it."""
    where, _ = sc.cols(p)
    s, mn = p["scale_s"] * 1000.0, sc.neff_min(p)
    rate = feed.trades.kernel_rate(grid, s, where=where, min_neff=mn)
    thr = feed.trades.kernel_rate_quantile(grid, s, q=p["q"], lookback_ms=p["lookback_s"] * 1000.0, where=where, min_neff=mn)
    return rate / thr
