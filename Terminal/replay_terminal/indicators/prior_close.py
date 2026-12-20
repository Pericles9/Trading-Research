"""Prior close and its reference lines (price pane), and the move from it (sub pane).

`prior_close_lines`: the tick-derived prior regular-session close, the scanner's trigger above it (+30%) and the Rule 201 line below it (-10%). The Rule 201 line is
a MARKER only: a 10% decline from the prior close restricts short sales for the rest of the day and the next (D36 measured how often that happens in the dev
sample; D5 keeps the strategy long-only, and nothing here is a short-side measure). `gap_from_close`: the percent move of the last print from that close, event day only,
with the same two lines. The close is a stored tick-derived figure for the event (never the spine's `prev_close`, D4)."""
import numpy as np

from .base import RTH_CLOSE, Number, Output, indicator, slot_start


def _on_event_day(feed, grid):
    return np.isin(slot_start(feed.u(grid)), [0.0])


@indicator(id="prior_close_lines", name="Prior close, +30%, Rule 201 line", pane="price", unit="$", color="#8aa0c0", category="Price path",
           outputs=(Output("close", "prior close"), Output("up", "+ trigger", dash=True), Output("down", "Rule 201", dash=True)),
           params=(Number("up_pct", "Trigger above the close (%)", 30.0, min=1, max=500, step=1), Number("down_pct", "Rule 201 line below the close (%)", 10.0, min=1, max=90, step=1)))
def compute(feed, grid, p):
    """Prior close, close x (1 + up%), close x (1 - down%), on the event day."""
    pc = feed.prior_close
    on = _on_event_day(feed, grid)
    if not pc:
        z = np.full(len(grid), np.nan)
        return {"close": z, "up": z, "down": z}
    f = lambda x: np.where(on, x, np.nan)
    return {"close": f(pc), "up": f(pc * (1 + p["up_pct"] / 100.0)), "down": f(pc * (1 - p["down_pct"] / 100.0))}


@indicator(id="gap_from_close", name="Move from the prior close", pane="sub", unit="%", color="#7ab0e0", category="Price path", levels=(0, 30, -10),
           outputs=(Output("value", "from close"),))
def compute_gap(feed, grid, p):
    """(last price / prior close - 1) x 100 on the event day (and the prior session after its 16:00, when that close is known)."""
    pc = feed.prior_close
    n = len(grid)
    if not pc:
        return np.full(n, np.nan)
    u = feed.u(grid)
    ss = slot_start(u)
    known = np.isin(ss, [0.0]) | (np.isin(ss, [-57_600_000.0]) & (u - ss >= RTH_CLOSE))        # the close is known from 16:00 of its own session
    return np.where(known, (feed.trades.last("price", grid) / pc - 1.0) * 100.0, np.nan)
