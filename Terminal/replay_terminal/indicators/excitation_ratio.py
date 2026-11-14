"""Excitation ratio: a fast decayed rate over a slow one (the burst-ratio gate; a stand-in for the Hawkes E(t) = lambda / baseline).

Each rate is a time-decayed sum of prints (or of dollars) divided by its time constant, so the ratio is 1 when the recent rate equals the rate
of the last few minutes and well above 1 in a burst. It is NOT the fitted Hawkes intensity (that needs a parameter fit per event and, in the
research, a buy/sell split); it is the unfitted total-stream version. Blank until the session is as old as the slow half-life."""
import numpy as np

from .base import S, Choice, Number, Output, indicator, Overlay


@indicator(id="excitation_ratio", overlays=(Overlay("value", "up", 3.0, "burst: fast rate > 3x slow", "#f06a4d"),), name="Excitation ratio (fast / slow rate)", pane="sub", unit="x", color="#f06a4d", category="Activity",
           outputs=(Output("value", "fast / slow"),), levels=(1,), zero_based=True,
           params=(Number("fast_s", "Fast half-life (seconds)", 10.0, min=0.5, max=300, step=0.5), Number("slow_s", "Slow half-life (seconds)", 300.0, min=5, max=3600, step=5),
                   Choice("what", "Rate of", "dollar", [("dollar", "dollars traded"), ("prints", "prints")])))
def compute(feed, grid, p):
    """(decayed sum, fast half-life) / its time constant over (decayed sum, slow half-life) / its time constant."""
    if p["slow_s"] <= p["fast_s"]:
        return np.full(len(grid), np.nan)
    vals = "dollar" if p["what"] == "dollar" else None
    tr = feed.trades
    f = tr.decayed_sum(vals, grid, p["fast_s"] * S) / p["fast_s"]
    s = tr.decayed_sum(vals, grid, p["slow_s"] * S) / p["slow_s"]
    with np.errstate(invalid="ignore", divide="ignore"):
        r = np.where(s > 0, f / s, np.nan)
    return np.where(feed.since_start(grid) >= p["slow_s"] * S, r, np.nan)
