"""moon_fade: day-scale state of a +30% runner for the short-side fade search (moonshot, 2026-12-21). Seconds since the event's +30% crossing (blank before it),
the last price against the prior close, the day's high so far (from 04:00, all sessions) against the prior close, the last price's drawdown from that high,
the last price against the price at the crossing (blank before it), and the last price against the all-session VWAP. All as of the grid time minus the lag."""
import numpy as np

from .base import Output, indicator


@indicator(id="moon_fade_state", name="moon_fade day state (tau, gain, day high, VWAP)", pane="sub", unit="% / s", color="#e07a5f", category="Agent",
           selftest="light",
           outputs=(Output("since_tau_s", "seconds since the +30% crossing (blank before it)"),
                    Output("pc_gain", "last vs prior close, %"),
                    Output("hi_gain", "day high so far (04:00 on) vs prior close, %"),
                    Output("dd_day", "last vs day high so far, % (<= 0)"),
                    Output("tau_ret", "last vs last price at the crossing, % (blank before it)"),
                    Output("vwap_all", "last vs all-session VWAP, %")))
def compute(feed, grid, p):
    n = len(grid)
    out = {k: np.full(n, np.nan) for k in ("since_tau_s", "pc_gain", "hi_gain", "dd_day", "tau_ret", "vwap_all")}
    if n == 0:
        return out
    ctx = feed.context if hasattr(feed, "context") and feed.context else {}
    pc = ctx.get("prior_close")
    last = feed.trades.last("price", grid)
    hi = feed.trades.max("price", grid)
    vw = feed.trades.mean("price", grid, weights="size")
    with np.errstate(invalid="ignore", divide="ignore"):
        if pc is not None and np.isfinite(pc) and pc > 0:
            out["pc_gain"] = 100.0 * (last / pc - 1.0)
            out["hi_gain"] = 100.0 * (hi / pc - 1.0)
        out["dd_day"] = np.minimum(100.0 * (last / hi - 1.0), 0.0)
        out["vwap_all"] = 100.0 * (last / vw - 1.0)
        tau = ctx.get("tau_ms")
        if tau is not None and np.isfinite(tau):
            u = feed.u(grid)
            after = u >= tau
            if after.any():
                lag = grid - u
                p_tau = feed.trades.last("price", tau + lag)          # the last print stamped at or before the crossing
                out["since_tau_s"] = np.where(after, (u - tau) / 1000.0, np.nan)
                out["tau_ret"] = np.where(after, 100.0 * (last / p_tau - 1.0), np.nan)
    return {k: np.where(np.isfinite(v), v, np.nan) for k, v in out.items()}
