"""Top-of-book size imbalance, (bid size - ask size) / (bid size + ask size), time-averaged with a half-life. +1: all the size is on
the bid; -1: all on the ask. A description of the displayed book (odd lots and hidden size are not in it), not a signal.

Shows: a derived QUOTE column (`imbalance`), a decayed mean of it, a symmetric fixed scale with a zero line."""
from .base import S, Number, indicator


@indicator(id="book_imbalance", name="Book imbalance", pane="sub", unit="", color="#e0c84c", category="Book",
           levels=(0,), y_range=(-1, 1), params=(Number("half_life_s", "Half-life (s)", 10, min=0.5, max=600),))
def compute(feed, grid, p):
    """(bid size - ask size) / (bid size + ask size) of the quotes, averaged with a time half-life."""
    return feed.quotes.ema("imbalance", grid, half_life_ms=p["half_life_s"] * S)
