"""Hawkes parameters fitted on the last prints, and what the research built on them: the branching ratio, the baseline, the windowed log-likelihood, the regime.

hawkes-ofi-impact refit its Hawkes parameters continuously (exponential-forgetting maximum likelihood, weights 0.99 per print, fixed decay beta = 0.1 per second) and used
the result in four ways, each an indicator here:
  branching ratio n = alpha / beta        how much of the print stream is self-excited (the research's n_base; its median was 0.154)
  baseline mu                             the background rate the fit settled on, against the earlier sessions' lambda_ref
  windowed log-likelihood                 how well the last N prints (25 / 50 / 100 / 200) fit the current parameters, per print (its hawkes_ll_* features)
  regime                                  Baseline / Building / Supercritical / Collapse from E, its slope and n
Here the model is the TOTAL print stream (no buy / sell split), the fit runs every `Refit every` prints on the last `Fit on` prints, and mu is floored at 5% of lambda_ref.
Details and the other departures from the research code are in indicators/_hawkes.py. These are descriptions of the print stream, not signals."""
import numpy as np

from . import _hawkes as hk
from .base import Choice, Int, Number, Output, Overlay, indicator
from .hawkes_excitation import N0, REFIT, WIN
from .hawkes_intensity import DEAD, LAM_REF

FIT_PARAMS = (DEAD, WIN, REFIT, LAM_REF)


def _fitted(feed, p):
    return hk.run(feed, {**p, "params": "fitted"})


@indicator(id="hawkes_branching", selftest="light", name="Hawkes branching ratio n (fitted)", pane="sub", unit="n", color="#d070d0", category="Hawkes",
           outputs=(Output("n", "n = alpha / beta"),), levels=(0.154, 0.5, 0.9), y_range=(-0.02, 1.0), sessions_back=3, params=FIT_PARAMS)
def compute_n(feed, grid, p):
    """The fitted branching ratio: the share of prints the fit attributes to earlier prints rather than to the background (0 = none, 0.9 = the fit's cap).

    The research's n_base (its median over events was 0.154; it penalised anything above 0.85). Blank until the first fit has 100 prints to work with, then refit every
    50 prints on the last 500."""
    S = _fitted(feed, p)
    return {"n": hk.at(feed, grid, S, "n_fit")[0]}


@indicator(id="hawkes_baseline", selftest="light", name="Hawkes baseline mu (fitted) vs lambda_ref", pane="sub", unit="prints/s", color="#b86ab8", category="Hawkes",
           outputs=(Output("mu", "fitted mu"), Output("ref", "lambda_ref", dash=True)), zero_based=True, sessions_back=3, params=FIT_PARAMS)
def compute_mu(feed, grid, p):
    """The background arrival rate the fit settled on (prints per second), against the earlier sessions' average rate.

    The fit explains part of a burst as excitation, so its mu sits below the observed rate while the print stream is clustered; far above lambda_ref means the baseline
    itself has risen."""
    S = _fitted(feed, p)
    return {"mu": hk.at(feed, grid, S, "mu_fit")[0], "ref": hk.at(feed, grid, S, "lam_ref")[0]}


@indicator(id="hawkes_loglik", selftest="light", name="Hawkes windowed log-likelihood (per print)", pane="sub", unit="LL / print", color="#c8609c", category="Hawkes",
           outputs=(Output("ll", "log-likelihood per print"),), sessions_back=3,
           params=(Choice("window", "Window (prints)", "50", [("25", "25"), ("50", "50"), ("100", "100"), ("200", "200")]),) + FIT_PARAMS)
def compute_ll(feed, grid, p):
    """How well the last N prints fit the current Hawkes parameters, as a weighted log-likelihood per print (higher = a better fit).

    The research's hawkes_ll_N (N = 25 / 50 / 100 / 200; ll50 ranked first among its Phase L3 entry features). The memory restarts at the window's first print. Updated
    at each refit, not at each print. Blank until the first fit."""
    S = _fitted(feed, p)
    return {"ll": hk.at(feed, grid, S, f"ll{p['window']}")[0]}


@indicator(id="hawkes_regime", selftest="light", name="Hawkes regime (Baseline / Building / Supercritical / Collapse)", pane="sub", unit="state", color="#c97ab0",
           category="Hawkes", outputs=(Output("state", "regime", style="step"),), levels=(0, 1, 2, 3), y_range=(-0.3, 3.3), sessions_back=3,
           overlays=(Overlay("state", "up", 0.5, "regime: building", "#c97ab0"), Overlay("state", "up", 1.5, "regime: supercritical", "#ef5b57")),
           params=(Number("e_min", "Leave BASELINE: E above", 1.5, min=1.0, max=5.0, step=0.1), Number("theta_slope", "... and dE/dt above", 5.0, min=0.5, max=50.0, step=0.5),
                   Number("n_thresh", "SUPERCRITICAL at n >=", 0.9, min=0.3, max=0.9, step=0.05), Number("e_collapse", "COLLAPSE ends when E <=", 1.2, min=1.0, max=3.0, step=0.05),
                   Choice("memory", "Hawkes memory", "fixed", [("fixed", "fixed 7 s half-life"), ("adaptive", "scaled by the rate ratio")]), N0) + FIT_PARAMS)
def compute_regime(feed, grid, p):
    """The research's four-state machine, one step per print: 0 BASELINE, 1 BUILDING, 2 SUPERCRITICAL, 3 COLLAPSE.

    BASELINE becomes BUILDING when E is above E_min with its slope above the threshold; BUILDING becomes SUPERCRITICAL when the fitted n reaches n_thresh (0.9 by default,
    which this print stream seldom reaches); SUPERCRITICAL becomes COLLAPSE when n falls back, and COLLAPSE holds for 50 prints and then returns to BASELINE once E is at
    or below E_collapse. The research's exits (which also need a position) are not drawn."""
    S = _fitted(feed, p)
    return {"state": hk.at(feed, grid, S, "regime")[0]}
