"""Spread widening: the spread now minus the spread W seconds ago (default 10 s).

The Hawkes/OFI work's permanence confirmation: a spread that widens after a burst says liquidity is stepping back. Positive: wider. Quote-based. The
research put a 50 ms persistence filter on the quotes first; this reads the latest valid quote as is."""
import numpy as np

from .base import S, Choice, Number, Output, indicator, slot_start


@indicator(id="spread_widening", name="Spread widening (now - W ago)", pane="sub", unit="bp", color="#e08a4c", category="Book", levels=(0,),
           outputs=(Output("value", "Δ spread"),),
           params=(Number("w_s", "Window (seconds)", 10.0, min=1, max=600, step=1), Choice("unit", "Unit", "bp", [("bp", "basis points of the mid"), ("cents", "cents")])))
def compute(feed, grid, p):
    """Latest valid spread minus the latest valid spread W seconds earlier."""
    q, g = feed.quotes, np.asarray(grid)
    col = "spread_bps" if p["unit"] == "bp" else "spread"
    w = p["w_s"] * S
    u = feed.u(g)
    d = q.last(col, g, where="valid") - q.last(col, g - w, where="valid")
    d = np.where(u - slot_start(u) >= w, d, np.nan)                  # the earlier time must be in the same session
    return d if p["unit"] == "bp" else d * 100.0
