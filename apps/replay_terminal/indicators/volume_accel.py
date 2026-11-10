"""Volume acceleration: shares per second over the last W seconds minus shares per second over the 2W before that.

The Hawkes/OFI work's EXIT_3 input, V'' = VolRate(t, W) - VolRate(t - W, 2W). Positive: volume is picking up. NaN until three windows of session
have passed and while fewer than `min_trades` prints are in the current window (no signal, not a veto)."""
import numpy as np

from .base import S, Int, Number, indicator, slot_start


@indicator(id="volume_accel", name="Volume acceleration V''", pane="sub", unit="sh/s", color="#6fd0a0", category="Activity", levels=(0,),
           params=(Number("w_s", "Window W (seconds)", 5.0, min=1, max=300, step=1), Int("min_trades", "Min prints in the window", 10, min=1, max=1000)))
def compute(feed, grid, p):
    """(shares in (u-W, u]) / W - (shares in (u-3W, u-W]) / 2W, per second."""
    tr, w = feed.trades, p["w_s"] * S
    u = feed.u(grid)
    s1, s3, n1 = tr.sum("size", grid, window_ms=w), tr.sum("size", grid, window_ms=3 * w), tr.count(grid, window_ms=w)
    with np.errstate(invalid="ignore"):
        v = (s1 / w - (s3 - s1) / (2 * w)) * S
    return np.where((u - slot_start(u) >= 3 * w) & (n1 >= p["min_trades"]), v, np.nan)
