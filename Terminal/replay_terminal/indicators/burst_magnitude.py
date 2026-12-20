"""Burst magnitude: the midpoint's move over the last W seconds in units of the current spread.

The Hawkes/OFI work's Gate 3: |mid(t) - mid(t - 5 s)| > K x spread, with K = 0.25 in the calibrated version (the faint line). Above it the book has
moved by more than a quarter of its own spread in five seconds. Quote-based; blank without a valid quote at both times."""
import numpy as np

from .base import S, Number, Output, indicator, Overlay


@indicator(id="burst_magnitude", overlays=(Overlay("value", "up", 0.25, "book moved > a quarter spread", "#f07a5c"),), name="Burst magnitude |Δmid| / spread", pane="sub", unit="x spread", color="#f07a5c", category="Book", levels=(0.25,), zero_based=True,
           outputs=(Output("value", "|Δmid| / spread"),), params=(Number("w_s", "Window (seconds)", 5.0, min=0.5, max=300, step=0.5),))
def compute(feed, grid, p):
    """|mid now - mid W ago| / spread now, from the latest valid quote at each time."""
    q, g = feed.quotes, np.asarray(grid)
    w = p["w_s"] * S
    now, then, spr = q.last("mid", g), q.last("mid", feed.back(g, w)), q.last("spread", g, where="valid")
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where((spr > 0) & (feed.since_start(g) >= w), np.abs(now - then) / spr, np.nan)
