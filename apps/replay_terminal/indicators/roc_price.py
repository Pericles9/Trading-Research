"""Rate of change: the price now against the price W minutes ago, in percent.

The scanner work's RocBuffer took the change of the SCANNER's percent-gain over 5 minutes; that figure comes from the vendor's adjusted-basis bar (D4: not used
in any computation), so this is the tick price's own change. Both prices are the last print at that time, the earlier one inside the same session."""
import numpy as np

from .base import S, Choice, Number, Output, indicator, slot_start


@indicator(id="roc_price", name="Price change over W", pane="sub", unit="%", color="#58b0e0", category="Price path", levels=(0,),
           outputs=(Output("value", "change"),),
           params=(Number("w_min", "Window (minutes)", 5.0, min=0.25, max=240, step=0.25), Choice("kind", "As", "pct", [("pct", "percent change"), ("log", "log return x 100")])))
def compute(feed, grid, p):
    """(price now / price W ago - 1) x 100, from the last print at each time."""
    w = p["w_min"] * 60 * S
    g, u = np.asarray(grid), feed.u(grid)
    now, then = feed.trades.last("price", g), feed.trades.last("price", g - w)
    with np.errstate(invalid="ignore", divide="ignore"):
        v = (now / then - 1.0) * 100.0 if p["kind"] == "pct" else np.log(now / then) * 100.0
    return np.where(u - slot_start(u) >= w, v, np.nan)
