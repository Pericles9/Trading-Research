"""Arrival-intensity indicators from hawkes-ofi-impact: the Kalman intensity filter, the T_event anchor, and the age of the burst.

All three read one per-print filter (indicators/_hawkes.py): a log-state extended Kalman filter on the inter-arrival times (or the Snyder filter, the research's
benchmark), started at lambda_ref and updated at every print on the ACTIVE clock. lambda_ref is the research's own: prints per second over the 16-hour day, averaged
over up to three earlier sessions on the chart (type a rate to override it). A session with no earlier session on the chart has no baseline and stays blank.
Total prints only, no buy / sell split. These describe how fast prints arrive; they are not signals."""
import numpy as np

from . import _hawkes as hk
from .base import Choice, Number, Output, Overlay, Toggle, indicator

FILTER = Choice("filter", "Filter", "ekf", [("ekf", "Kalman (log-state EKF)"), ("snyder", "Snyder")], doc="The research benchmarked both and kept the EKF.")
Q_SCALE = Number("q_scale", "Process noise Q (x lambda_ref)", 0.01, min=0.001, max=0.2, step=0.005, doc="How fast the filter lets the rate move: sqrt(Q) = Q x lambda_ref per step.")
C_R = Number("c_r", "Observation-noise floor (x lambda_ref)", 0.1, min=0.01, max=1.0, step=0.01)
LAM_REF = Number("lam_ref", "Baseline lambda_ref, prints/s (0 = earlier sessions)", 0.0, min=0.0, max=200.0, step=0.05,
                 doc="0 = prints per second over the 16 h day, averaged over up to three earlier sessions on the chart (the research's definition).")
DEAD = Choice("dead_ms", "Merge prints closer than", "10", [("0", "no merging (every print, as the research)"), ("1", "1 ms"), ("10", "10 ms"), ("100", "100 ms")],
              doc="Half the gaps between prints are under 1 ms (one order filled in pieces); fed raw, a rate filter reads millions of prints per second. Prints within this "
                  "time of the last one counted are treated as part of it, in the baseline too.")
OVERSHOOT = Toggle("overshoot", "Draw the filter's overshoot", False,
                   doc="The research's filter updates a LOG state with a LINEAR innovation, so one print after a quiet spell can throw it to its clamp (5e8 per second) and it "
                       "stays there for a long time. With merging on, no gap can show more than 1000 / merge-ms prints per second, so by default the line is drawn no higher "
                       "than that; T_event and everything else still use the unclipped filter.")
K_MULT = Number("k", "T_event at k x lambda_ref", 5.0, min=1.5, max=50.0, step=0.5, doc="The research's EPG anchor: k = 5 (Phase R: fires at a median 30 s, always).")


@indicator(id="kalman_intensity", selftest="light", name="Print intensity (Kalman filter)", pane="sub", unit="prints/s", color="#38c9b0", category="Hawkes",
           outputs=(Output("lam", "filtered rate"), Output("ref", "baseline lambda_ref", dash=True)), zero_based=True, sessions_back=3,
           params=(DEAD, FILTER, Q_SCALE, C_R, LAM_REF, OVERSHOOT))
def compute_lam(feed, grid, p):
    """Filtered arrival rate of prints (per second) against its baseline.

    A log-state Kalman filter (or the Snyder filter) on the gaps between prints, from the research's Hawkes engine. Between prints it shows what the filter would read
    if the next print arrived now, so it decays through silence. The dashed line is lambda_ref, the earlier sessions' average rate."""
    L = hk.live(feed, grid, p)
    return {"lam": _shown(L["lam"], p), "ref": L["lam_ref"]}


def _shown(lam, p):
    """The rate as drawn: no higher than the fastest rate the merged prints can show, unless the overshoot is asked for."""
    d = float(p["dead_ms"])
    return lam if (p["overshoot"] or d <= 0) else np.minimum(lam, 1000.0 / d)


@indicator(id="event_anchor", selftest="light", name="T_event: rate against k x baseline", pane="sub", unit="x lambda_ref", color="#e8b04a", category="Hawkes",
           outputs=(Output("ratio", "filtered rate / lambda_ref"), Output("anchored", "T_event reached", style="step", dash=True)), zero_based=True, sessions_back=3,
           overlays=(Overlay("anchored", "up", 0.5, "T_event", "#e8b04a"),), levels=(1.0,),
           params=(K_MULT, DEAD, FILTER, Q_SCALE, C_R, LAM_REF, OVERSHOOT))
def compute_anchor(feed, grid, p):
    """The filtered rate over its baseline, and the moment it first reaches k times the baseline (T_event).

    The research's EventAnchor: T_event is the first print at which the Kalman rate exceeds k x lambda_ref (k = 5), and it does not move again that session. The step
    line is 0 before T_event and 1 from it on; the triangle on the price chart marks the moment. It is the burst's start as this filter sees it."""
    S = hk.run(feed, p)
    L = hk.live(feed, grid, p, S)
    done, _ = hk.anchor_state(feed, grid, S, hk.t_events(S, p["k"]))
    with np.errstate(invalid="ignore", divide="ignore"):
        return {"ratio": _shown(L["lam"], p) / L["lam_ref"], "anchored": done}


@indicator(id="burst_age", selftest="light", name="Burst age (seconds since T_event)", pane="sub", unit="s", color="#d99a3c", category="Hawkes",
           outputs=(Output("age", "seconds since T_event"),), zero_based=True, sessions_back=3,
           params=(K_MULT, DEAD, FILTER, Q_SCALE, C_R, LAM_REF))
def compute_age(feed, grid, p):
    """Active seconds since T_event (the first time the filtered rate reached k x baseline); blank before it.

    The research's burst_age_sec, one of the Phase L3 entry-stack features. Halted time is not counted."""
    S = hk.run(feed, p)
    _, age = hk.anchor_state(feed, grid, S, hk.t_events(S, p["k"]))
    return {"age": age}
