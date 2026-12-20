"""Hawkes excitation indicators from hawkes-ofi-impact: E(t), its slope, and the two gate quantities built on it.

The model is the research's univariate Hawkes process with a fixed decay (beta = 0.1 per second, a 7 s half-life) on the TOTAL print stream (no buy / sell split):
lambda(t) = mu + alpha x sum over earlier prints of exp(-beta x age); the branching ratio is n = alpha / beta. E(t) = lambda(t) / mu: 1 when nothing is exciting the
process, higher when recent prints are feeding it. mu is the baseline lambda_ref (earlier sessions' average rate) and n is a fixed 0.154 (the research's median
n_base) unless you ask for the parameters to be FITTED on the last prints (the research refit them continuously). With the fixed parameters E(t) is a shape of the print
clustering over the baseline, not a measurement of the process; with fitted ones it is closer to the research's. Described in indicators/_hawkes.py."""
import numpy as np

from . import _hawkes as hk
from .base import Choice, Int, Number, Output, Overlay, indicator
from .hawkes_intensity import C_R, DEAD, FILTER, K_MULT, LAM_REF, Q_SCALE

MEMORY = Choice("memory", "Hawkes memory", "fixed", [("fixed", "fixed 7 s half-life (beta = 0.1)"), ("adaptive", "scaled by the rate ratio (the production engine)")],
                doc="The research's production engine shortens the memory when the rate is high, which pulls E toward 1 in a burst; its Phase C trajectories used the fixed one.")
PARAMS = Choice("params", "Parameters", "fixed", [("fixed", "fixed: mu = lambda_ref, n = n0"), ("fitted", "fitted on the last prints")],
                doc="Fitted: maximum likelihood with exponential forgetting (weights 0.99 per print) on the last prints, refit as often as 'Refit every' says.")
N0 = Number("n0", "Branching ratio n (fixed, and before the first fit)", 0.154, min=0.0, max=0.9, step=0.01)
WIN = Int("win", "Fit on the last (prints)", 500, min=50, max=3000)
REFIT = Int("refit_n", "Refit every (prints)", 50, min=5, max=2000, doc="Counted in prints that survive the merge. The research refit every 50.")
FIT_P = (PARAMS, N0, WIN, REFIT)
ENGINE_P = (DEAD, MEMORY, FILTER, Q_SCALE, C_R, LAM_REF) + FIT_P


@indicator(id="hawkes_excitation", selftest="light", name="Hawkes E(t) = intensity / baseline", pane="sub", unit="x mu", color="#c07af0", category="Hawkes",
           outputs=(Output("e", "E(t)"),), levels=(1.0, 1.2, 1.5), sessions_back=3, zero_based=True,
           overlays=(Overlay("e", "above", 1.5, "E above 1.5 (excited)", "#c07af0"),), params=ENGINE_P)
def compute_e(feed, grid, p):
    """The Hawkes intensity over its baseline: 1 = no excitation, 1.2 = the research's EXIT 2 line, 1.5 = its regime threshold E_min.

    Total prints, fixed decay beta = 0.1 per second. Between prints it decays with the process; the research evaluated it only at prints, just before each one."""
    return {"e": hk.live(feed, grid, p)["e"]}


@indicator(id="hawkes_edot", selftest="light", name="Hawkes dE/dt (EMA of the slope of E)", pane="sub", unit="E per s", color="#a56fe0", category="Hawkes",
           outputs=(Output("edot", "dE/dt"),), levels=(0.0, 5.0), sessions_back=3,
           overlays=(Overlay("edot", "above", 5.0, "E rising fast (>5/s)", "#a56fe0"),), params=ENGINE_P)
def compute_edot(feed, grid, p):
    """How fast E is rising: an exponential average (0.99 per print) of the change in E over the time since the last print, the gap capped at 1 s.

    The research's Edot (also its lambda_hat_accel feature); its regime machine leaves BASELINE when this passes 5 with E above 1.5. Held at the last print's value."""
    return {"edot": hk.live(feed, grid, p)["edot"]}


@indicator(id="hawkes_gates", selftest="light", name="Hawkes E margin and E / E-peak", pane="sub", unit="fraction", color="#8a7fe8", category="Hawkes",
           outputs=(Output("margin", "E margin = (E - 1.2) / E"), Output("peak", "E / E-peak since T_event", dash=True)), levels=(0.0, 1.0), sessions_back=3,
           params=(K_MULT,) + ENGINE_P)
def compute_gates(feed, grid, p):
    """Two features of the research's entry-gate stack (Phase L3): the margin of E above the 1.2 line, and E against its highest value since T_event.

    E margin = (E - 1.2) / E: 0 at the EXIT 2 line, toward 1 when E is large, negative below the line. E / E-peak is 1 at a new high of E since T_event and falls as the
    burst loses excitation; blank before T_event."""
    S = hk.run(feed, p)
    L = hk.live(feed, grid, p, S)
    te = hk.t_events(S, p["k"])
    S2 = dict(S)
    S2["epk"] = hk.e_peak(S, te)
    pk, _, _ = hk.at(feed, grid, S2, "epk")
    e = L["e"]
    with np.errstate(invalid="ignore", divide="ignore"):
        ratio = np.where(np.isfinite(pk), e / np.maximum(pk, e), np.nan)
        return {"margin": (e - 1.2) / e, "peak": ratio}
