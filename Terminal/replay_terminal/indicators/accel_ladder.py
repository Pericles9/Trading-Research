"""Acceleration ladder: ln(prints in the recent half / prints in the older half) of a window that halves from the segment's start.

The attention-excursion work's A2. Rung k looks at W_k = (time since the clock segment began) / 2^k, split into an older and a recent half; the value
is ln(n_recent / n_older), so 0 is a steady rate and positive means speeding up. A rung speaks only when both halves hold at least n_min prints
(17) and the window clears the resolution floor (half-window >= 2.2568 / rate); otherwise it is blank. Segments restart at 04:00, 09:31 and 16:01 (the
open and close cross minutes have no value). Prints within 10 ms count once."""
import numpy as np

from .base import DAY_MS, RTH_CLOSE, RTH_OPEN, Int, Output, indicator, slot_start

_CROSS = 60_000.0
SEGMENTS = ((0.0, RTH_OPEN, 0.0), (RTH_OPEN + _CROSS, RTH_CLOSE, RTH_OPEN + _CROSS), (RTH_CLOSE + _CROSS, DAY_MS, RTH_CLOSE + _CROSS))   # (from, to, anchor)


@indicator(id="accel_ladder", name="Acceleration ladder (5 rungs)", pane="sub", unit="ln", color="#d97bd0", category="Activity", levels=(0,),
           outputs=tuple(Output(f"rung{k}", f"rung {k}") for k in range(5)),
           params=(Int("n_min", "Min prints per half", 17, min=5, max=200),))
def compute(feed, grid, p):
    """ln(n_recent / n_older) at windows H, H/2, H/4, H/8, H/16, H being the time since the segment began."""
    u = feed.u(grid)
    ss = slot_start(u)
    tod = u - ss                                                  # the clock of day (segments are real-time windows of the day)
    anchor = np.full(u.size, np.nan)
    for lo, hi, a in SEGMENTS:
        anchor = np.where((tod >= lo) & (tod < hi), a, anchor)
    T = np.asarray(feed.trades.times("distinct_10ms", active=True))                # the windows are ACTIVE time: halts do not count
    ua = feed.active(u)
    live = np.isin(ss, feed.sessions) & np.isfinite(anchor)
    span = ua - feed.active(ss + anchor)
    hi_i = np.searchsorted(T, ua, "right")
    out = {}
    for k in range(5):
        w = span / 2.0 ** k
        im = np.searchsorted(T, ua - w / 2.0, "left")
        ia = np.searchsorted(T, ua - w, "left")
        n_rec, n_old = hi_i - im, im - ia
        with np.errstate(invalid="ignore", divide="ignore"):
            lam = (n_rec + n_old) / (w / 1000.0)
            ok = live & (n_rec >= p["n_min"]) & (n_old >= p["n_min"]) & (w / 2.0 >= 10.0) & (lam > 0) & (w / 2000.0 >= 2.2568 / lam)
            out[f"rung{k}"] = np.where(ok, np.log(n_rec / np.maximum(n_old, 1)), np.nan)
    return out
