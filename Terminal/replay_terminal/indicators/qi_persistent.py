"""Persistent quote imbalance: the imbalance counts only once its sign has held for `n` consecutive quote updates; otherwise it reads 0.

From `quote_ofi.py`'s persistence filter. A flickering book (the bid-heavy side flips every update) contributes nothing; a side that stays heavy does.
Time-averaged with a half-life. Quote-based, so it needs no trade classification."""
from .base import S, Choice, Number, Output, indicator


@indicator(id="qi_persistent", name="Persistent quote imbalance", pane="sub", unit="", color="#d8c050", category="Book", levels=(0,), y_range=(-1, 1),
           outputs=(Output("value", "imbalance"),),
           params=(Choice("n", "Same sign for", "3", [("2", "2 updates"), ("3", "3 updates"), ("5", "5 updates"), ("10", "10 updates")]),
                   Number("half_life_s", "Half-life (s)", 10, min=0.5, max=600)))
def compute(feed, grid, p):
    """Decayed mean of the imbalance with non-persistent updates set to 0."""
    return feed.quotes.ema("imb_p" + p["n"], grid, half_life_ms=p["half_life_s"] * S)
