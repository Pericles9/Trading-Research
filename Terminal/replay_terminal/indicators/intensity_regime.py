"""Intensity regime: Quiet / Normal / High from the print rate, with Schmitt-trigger hysteresis (the research's `IntensityGater`).

The rate is prints per second over a trailing window, sampled every few seconds. Its thresholds are percentiles of the session's own samples
SO FAR (a causal version; the research used the whole series): Quiet below the quiet percentile (75th), Normal between, High above the high percentile
(95th). Going back down needs the rate to fall `buffer` percentile points below the line it crossed, so the state does not flicker. Needs a few
minutes of samples before it speaks (a state machine over a lattice: the first use of `feed.lattice`)."""
import bisect

import numpy as np

from .base import S, Choice, Int, Number, Output, indicator, Overlay


@indicator(id="intensity_regime", overlays=(Overlay("state", "above", 1.5, "High intensity", "#ff9a5c"), Overlay("state", "below", 0.5, "Quiet", "#5c9aff"),), name="Intensity regime (Quiet / Normal / High)", pane="sub", unit="0 / 1 / 2", color="#ff9a5c", category="Activity", selftest="light",
           outputs=(Output("state", "state", style="step"),), levels=(0, 1, 2), y_range=(-0.3, 2.3),
           params=(Int("window_s", "Rate window (seconds)", 60, min=10, max=600), Choice("step_s", "Sampled every", "5", [("5", "5 s"), ("10", "10 s"), ("30", "30 s")]),
                   Number("quiet_pct", "Quiet below percentile", 0.75, min=0.3, max=0.9, step=0.05), Number("high_pct", "High above percentile", 0.95, min=0.8, max=0.99, step=0.01),
                   Number("buffer", "Hysteresis (percentile points)", 0.10, min=0.0, max=0.3, step=0.02), Int("min_samples", "Samples before it speaks", 60, min=20, max=2000)))
def compute(feed, grid, p):
    """0 Quiet, 1 Normal, 2 High: the session's own rate percentiles with a Schmitt trigger."""
    lat = feed.lattice(int(p["step_s"]) * S, for_grid=grid)
    rate = feed.trades.rate(lat.grid, p["window_s"] * S, per_ms=S)
    state = np.full(len(lat), np.nan)
    qlo, qhi, b = p["quiet_pct"], p["high_pct"], p["buffer"]
    hist: list[float] = []
    cur, prev_slot = 1, None

    def q(frac):
        return hist[min(len(hist) - 1, max(0, int(frac * (len(hist) - 1))))]
    for i in range(len(lat)):
        if lat.slot[i] != prev_slot:
            hist, cur, prev_slot = [], 1, lat.slot[i]
        r = rate[i]
        if r != r or not lat.active[i]:                                   # no sample inside a halt (it would repeat the pre-halt rate)
            continue
        bisect.insort(hist, float(r))
        if len(hist) < p["min_samples"]:
            continue
        lo_up, hi_up, lo_dn, hi_dn = q(qlo), q(qhi), q(max(qlo - b, 0.0)), q(max(qhi - b, 0.0))
        if cur == 2 and r < hi_dn:
            cur = 1
        if cur == 1 and r >= hi_up:
            cur = 2
        elif cur == 1 and r < lo_dn:
            cur = 0
        elif cur == 0 and r >= lo_up:
            cur = 1
        state[i] = cur
    return {"state": lat.at(state, grid)}
