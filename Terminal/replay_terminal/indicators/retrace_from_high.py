"""Retracement of the move from the prior close: (H - p) / (H - A), A the prior regular close, H the highest price so far today, p the last price.

Phase 9's `retrace_excursion`: 0 at the high, 1 back at the prior close, above 1 below it. Here H is the RUNNING high (the research used the day's final extended-hours
high, which is only known afterwards); blank before the price has risen above A. A12: this ratio spans the T-1 / T0 boundary through A, so a corporate action between
them changes the basis; Phase 9 reports it with and without a magnitude-flagged set, and nothing here flags it. Event day only."""
import numpy as np

from . import _path as ph
from .base import Output, indicator, slot_start, Overlay


@indicator(id="retrace_from_high", overlays=(Overlay("value", "up", 0.5, "half retraced", "#e0a526"), Overlay("value", "up", 1.0, "back to the prior close", "#ef5b57"),), name="Retracement (H - p) / (H - prior close)", pane="sub", unit="", color="#d08a70", category="Price path", levels=(0, 1),
           outputs=(Output("value", "retrace"),), params=(ph.guard_param(),))
def compute(feed, grid, p):
    """(running high - last price) / (running high - prior close)."""
    pc = feed.prior_close
    if not pc:
        return np.full(len(grid), np.nan)
    tr = feed.trades
    h = tr.last("hi_m3" if p["guard"] else "hi_raw", grid)
    last = tr.last("px_med3" if p["guard"] else "price", grid)
    on = np.isin(slot_start(feed.u(grid)), [0.0])
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(on & (h > pc), (h - last) / (h - pc), np.nan)
