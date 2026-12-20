"""Microprice tilt: the size-weighted midpoint minus the midpoint, in basis points of the mid, averaged with a half-life.

microprice = (ask x bid size + bid x ask size) / (bid size + ask size) leans toward the side with LESS size, so a positive tilt means the displayed
book is heavier on the bid. Quote-based (no trade classification). A description of the displayed book, not a signal."""
from .base import S, Number, Output, indicator


@indicator(id="microprice_tilt", name="Microprice minus mid (bp)", pane="sub", unit="bp", color="#e0a0c0", category="Book", levels=(0,),
           outputs=(Output("value", "tilt"),), params=(Number("half_life_s", "Half-life (s)", 10, min=0.5, max=600),))
def compute(feed, grid, p):
    """Time-decayed mean of (microprice - mid) / mid x 1e4 over the valid quotes."""
    return feed.quotes.ema("micro_tilt_bps", grid, half_life_ms=p["half_life_s"] * S)
