"""Rolling trades per minute: prints in the trailing window, scaled to a minute.

Two counts from `feed.n_trades`: prints stamped by (t - lag) minus prints stamped by (t - lag - window). Before the window
has filled (the first minutes after 04:00) the denominator is the time since 04:00, so the early values are not diluted."""
import numpy as np

from .base import Indicator, Param


class TradesPerMinute(Indicator):
    def compute(self, feed, grid_ms, p):
        g = np.asarray(grid_ms, dtype=np.float64)
        w = float(p["window_s"]) * 1000.0
        n_now, n_then = feed.n_trades(g), feed.n_trades(g - w)
        span_s = np.minimum(w, np.maximum(g - feed.lag_ms, 0.0)) / 1000.0           # seconds of window actually inside the session
        out = np.full(len(g), np.nan)
        ok = span_s > 0
        out[ok] = (n_now[ok] - n_then[ok]) / (span_s[ok] / 60.0)
        return out


INDICATOR = TradesPerMinute(
    id="trades_per_min", name="Trades per minute", pane="sub", unit="trades/min", color="#4c8dff",
    params=(Param("window_s", "Window (seconds)", 60, min=5, max=3600),),
    doc="Prints in the trailing window, scaled to one minute.")
