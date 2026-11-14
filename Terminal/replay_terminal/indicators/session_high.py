"""Running high and a stop line a fixed percentage below it (the scanner work's watermark), plus the drawdown and the time since the high.

`session_high` (over the price): the highest price since 04:00 (or the highest in a trailing window) and `high x (1 - pct)`. The research's rolling high watermark
exited when price fell 2% from the intra-window high (its best setting; it was an exit rule, here it is only a line). `drawdown` is the % below the running high
(0 at the high). `since_high` is the minutes since the high was last set. With the spike guard the price is the median of the last three prints, so one bad print
neither sets a high nor triggers a drawdown."""
import numpy as np

from . import _path as ph
from .base import S, Choice, Number, Output, indicator, Overlay


def _col(p):
    return "px_med3" if p["guard"] else "price"


def _high(feed, grid, p):
    tr = feed.trades
    if p["window"] == "session":
        return tr.last("hi_m3" if p["guard"] else "hi_raw", grid)
    return tr.max(_col(p), grid, window_ms=float(p["window"]) * 60 * S)


WINDOW = Choice("window", "High over", "session", [("session", "the session so far"), ("15", "last 15 min"), ("60", "last 60 min")])


@indicator(id="session_high", name="Running high and stop line", pane="price", unit="$", color="#ffb454", category="Price path",
           outputs=(Output("high", "high"), Output("stop", "stop", dash=True)),
           params=(WINDOW, Number("pct", "Stop below the high (%)", 2.0, min=0.1, max=50, step=0.1), ph.guard_param()))
def compute(feed, grid, p):
    """Highest price in the window, and high x (1 - pct / 100)."""
    h = _high(feed, grid, p)
    return {"high": h, "stop": h * (1.0 - p["pct"] / 100.0)}


@indicator(id="drawdown", overlays=(Overlay("value", "down", -2.0, "2% below the running high", "#ef5b57"),), name="Drawdown from the running high", pane="sub", unit="%", color="#e0605c", category="Price path", levels=(0,),
           outputs=(Output("value", "drawdown"),), params=(WINDOW, ph.guard_param()))
def compute_drawdown(feed, grid, p):
    """(last price / running high - 1) x 100, never above 0."""
    h = _high(feed, grid, p)
    last = feed.trades.last(_col(p), grid)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.minimum((last / h - 1.0) * 100.0, 0.0)


@indicator(id="since_high", name="Minutes since the high", pane="sub", unit="min", color="#b0a0e0", category="Price path", zero_based=True,
           outputs=(Output("value", "minutes"),), params=(ph.guard_param(),))
def compute_since(feed, grid, p):
    """Time from the session high's first print to the clock, in minutes."""
    t_hi = feed.trades.last("hi_m3_t" if p["guard"] else "hi_raw_t", grid)
    return (feed.active(feed.u(grid)) - feed.active(t_hi)) / (60 * S)
