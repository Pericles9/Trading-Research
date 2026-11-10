"""Time since the last print, in seconds: a halt proxy.

The chop work flagged a halt when a regular-hours session went 300 s or more without a print (the faint line); the scanner work's halt labelling used 30 s VWAP
bands plus a 5-minute gap. Outside regular hours long gaps are normal, so by default only 09:30-16:00 is drawn. A gap is not proof of a halt (a name can simply stop
trading); the Phase 12 route comparison showed how little the tape alone identifies."""
import numpy as np

from .base import RTH_CLOSE, RTH_OPEN, S, Output, Toggle, indicator, slot_start


@indicator(id="print_gap", name="Time since the last print", pane="sub", unit="s", color="#b0b060", category="Halts", levels=(300,), zero_based=True,
           outputs=(Output("value", "gap"),), params=(Toggle("rth_only", "Regular hours only", True),))
def compute(feed, grid, p):
    """Seconds from the latest print to the clock."""
    u = feed.u(grid)
    gap = (u - feed.trades.last("t", grid)) / S
    tod = u - slot_start(u)
    return np.where((tod >= RTH_OPEN) & (tod < RTH_CLOSE), gap, np.nan) if p["rth_only"] else gap
