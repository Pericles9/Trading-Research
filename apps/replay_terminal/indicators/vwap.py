"""Session VWAP: volume-weighted average price of every print since the chosen start, as of each time.

Built from prefix sums over the prints the Feed holds, indexed by `feed.n_trades(t)`, so the value at t uses only prints
stamped at or before t - lag."""
import numpy as np

from .base import Indicator, Param

H = 3_600_000.0                                  # ms per hour; times are ms since 04:00 ET


class SessionVWAP(Indicator):
    def compute(self, feed, grid_ms, p):
        start_ms = 0.0 if p["start"] == "premarket" else 5.5 * H          # 04:00 -> 0, 09:30 -> 5.5 h after 04:00
        n_t = feed.n_trades(grid_ms)
        out = np.full(len(grid_ms), np.nan)
        if feed.t.size == 0:
            return out
        k = int(n_t.max())                                               # no further than the latest row any grid time may use
        px, sz = feed.price[:k].astype(np.float64), feed.size[:k].astype(np.float64)
        cpv = np.concatenate(([0.0], np.cumsum(px * sz)))               # cpv[i] = sum over the first i prints
        cs = np.concatenate(([0.0], np.cumsum(sz)))
        i0 = int(np.searchsorted(feed.t[:k], start_ms, side="left"))      # prints before the start are excluded
        num, den = cpv[n_t] - cpv[min(i0, k)], cs[n_t] - cs[min(i0, k)]
        ok = (n_t > i0) & (den > 0) & (np.asarray(grid_ms) >= start_ms)
        out[ok] = num[ok] / den[ok]
        return out


INDICATOR = SessionVWAP(
    id="vwap", name="Session VWAP", pane="price", unit="$", color="#e0a526",
    params=(Param("start", "Starts at", "premarket", "select", options=(("premarket", "04:00 (whole session)"), ("rth", "09:30 (regular open)"))),),
    doc="Volume-weighted average price of every print since the start, as of each time.")
