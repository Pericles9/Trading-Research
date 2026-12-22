"""moon_rx context: the regular-session opening gap (first regular-hours print against the tick-derived prior close, %), and the minutes since 09:30.
The open gap is fixed from the first RTH print on: an opening-gap filter for short / long entries after the open. Event day only; NaN before the first RTH print.
Note: the archive keeps days whose RTH high reached +30%; with the open gap >= 30% that condition is already met at the open."""
import numpy as np

from .base import RTH_OPEN, Output, indicator, slot_start


@indicator(id="moon_rx_ctx", name="moon_rx: open gap and minutes since open", pane="sub", unit="% / min", color="#d19a6a", category="Agent",
           outputs=(Output("open_gap", "first RTH print vs prior close, %"), Output("mins_open", "minutes since 09:30")))
def compute(feed, grid, p):
    n = len(grid)
    out = {"open_gap": np.full(n, np.nan), "mins_open": np.full(n, np.nan)}
    u = feed.u(grid)
    ss = slot_start(u)
    on = np.isin(ss, [0.0])
    tod = u - ss
    out["mins_open"] = np.where(on & (tod >= RTH_OPEN), (tod - RTH_OPEN) / 60000.0, np.nan)
    pc = feed.prior_close
    if not pc or not np.isfinite(pc) or pc <= 0:
        return out
    op = feed.trades.first("price", grid, since=RTH_OPEN)
    with np.errstate(invalid="ignore", divide="ignore"):
        out["open_gap"] = np.where(on & (tod >= RTH_OPEN), 100.0 * (op / pc - 1.0), np.nan)
    return out
