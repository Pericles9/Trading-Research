"""Quote age: time since the best bid or ask PRICE last changed (a size-only update does not reset it).

A stale touch on a name that is still printing means the displayed quote is not the market. Computed from the valid quotes (crossed or one-sided
quotes are skipped), and it keeps growing between quote updates because it is measured to the clock. The chart's own Q age line measures the age of the
latest quote update, a different thing. Plotted as log10 seconds by default."""
import numpy as np

from .base import S, Output, Toggle, indicator


@indicator(id="quote_age", name="Quote age (price unchanged)", pane="sub", unit="s", color="#c0a060", category="Book",
           outputs=(Output("value", "age"),), params=(Toggle("log", "Plot log10 seconds", True),))
def compute(feed, grid, p):
    """Seconds from the last change of the best bid or ask price to the clock."""
    u = feed.u(grid)
    age = (feed.active(u) - feed.active(feed.quotes.last("chg_t", grid))) / S
    if p["log"]:
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.log10(np.maximum(age, 1e-3))
    return age
