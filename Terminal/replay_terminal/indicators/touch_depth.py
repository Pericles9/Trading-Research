"""Displayed depth at the touch in dollars: bid size x bid and ask size x ask of the latest valid quote.

Sizes are as the feed stores them (the research multiplied by a per-name round-lot census; that multiplier is not applied here, so on a name quoted in
round lots the dollars read low). Displayed size only: odd lots and hidden orders are not in it. Plotted as log10 dollars by default."""
import numpy as np

from .base import Output, Toggle, indicator


@indicator(id="touch_depth", name="Depth at the touch ($)", pane="sub", unit="$", color="#7aa8e0", category="Book",
           outputs=(Output("bid", "bid depth"), Output("ask", "ask depth", dash=True)), params=(Toggle("log", "Plot log10 dollars", True),))
def compute(feed, grid, p):
    """Latest valid quote's size x price on each side."""
    q = feed.quotes
    bid = q.last("bid", grid, where="valid") * q.last("bsz", grid, where="valid")
    ask = q.last("ask", grid, where="valid") * q.last("asz", grid, where="valid")
    if p["log"]:
        with np.errstate(divide="ignore", invalid="ignore"):
            return {"bid": np.log10(bid), "ask": np.log10(ask)}
    return {"bid": bid, "ask": ask}
