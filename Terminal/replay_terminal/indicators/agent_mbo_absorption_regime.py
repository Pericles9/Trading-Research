"""Regime states for the bid-absorption regime read (config/mbo_absorption_regimes.json): the trend, the distance from the day's high so far, trailing activity,
the trailing Nasdaq share and the number of other momentum names, each as of decision time. Consolidated tape and quotes except nq_share300 (Nasdaq's own fills over
consolidated dollars). No outcome is read here."""
import numpy as np

from .base import S, Output, indicator


@indicator(id="agent_mbo_absorption_regime", name="Agent absorption regime states", pane="sub", unit="", category="Agent",
           outputs=(Output("ret300", "consolidated mid log return over the last 300 s, bp"),
                    Output("dd_high", "consolidated mid vs the day's highest mid so far (since 04:00), %"),
                    Output("usd300", "consolidated traded $ over the last 300 s"),
                    Output("nq_share300", "Nasdaq displayed fills, both sides, over consolidated traded $, last 300 s"),
                    Output("n_names", "other momentum names in the market panel by now")))
def compute(feed, grid, p):
    """Every value as of u = g - lag."""
    with np.errstate(invalid="ignore", divide="ignore"):
        mid = feed.quotes.last("mid", grid, where="valid")
        mid0 = feed.quotes.last("mid", grid - 300 * S, where="valid")
        hi = feed.quotes.max("mid", grid, since=0, where="valid")
        usd = feed.trades.sum("dollar", grid, window_ms=300 * S)
        m = feed.mbo
        has = m.count(grid) > 0
        nq = m.sum("fill_b", grid, window_ms=300 * S) + m.sum("fill_a", grid, window_ms=300 * S)
        out = {"ret300": np.log(mid / mid0) * 1e4,
               "dd_high": (mid / hi - 1.0) * 100.0,
               "usd300": usd,
               "nq_share300": np.where(has & (usd > 0), nq / usd, np.nan)}
        avail = feed.market.available(grid)
        out["n_names"] = np.where(avail, feed.market.n_names(grid, include_self=False).astype(float), np.nan)
    return {k: np.where(np.isfinite(v), v, np.nan) for k, v in out.items()}
