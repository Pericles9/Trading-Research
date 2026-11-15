"""Regimes on the chart: conditions on any indicator or expression (states, value bands, rolling z-score / percentile, in seconds or ticks), joined by all / any, with the
causal confirm / hold rules, evaluated on the chart's own Feed and returned as the episodes to shade. It is the Relate page's regime machinery (plotting/regime.py) on the
indicator engine's side: components run on the same Feed, so in Replay they see only rows up to the clock minus the lag, and the answer at a time never depends on the
zoom (the conditions are evaluated on a fixed lattice every `step_s` seconds, as a composite with a window is).

An episode runs from the lattice point where the regime is "in" to the end of its last lattice step, and is clipped at the last time asked for (the clock in Replay), so it
can never claim a moment that has not been seen. A regime that uses fwd / z / rank (they read the future or the whole day) is refused: on a chart that is Replay-visible it
would not be known at the time."""
from __future__ import annotations

import time

import numpy as np

from . import _composite as CP

MIN_STEP_S, MAX_STEP_S = 1.0, 60.0
_PROBE_MS = 4 * 3_600_000.0                    # probe times every 4 h so every session between the range's ends gets a lattice (a session slot is 16 h)


def sessions_back(spec: dict) -> int:
    """Earlier sessions the regime's indicators need loaded."""
    from ..plotting import regime as RG
    from . import _registry, refresh
    refresh()
    back = 0
    for n in RG.nodes(spec):
        for r in n.refs():
            ind = _registry.get(r.name)
            if ind is not None:
                back = max(back, ind.sessions_back)
    return back


def run(feed, spec: dict, step_s: float, lo_ms: float, hi_ms: float) -> dict:
    """Episodes of a normalized regime spec on `feed`, for chart times lo_ms..hi_ms (hi_ms = the clock in Replay). Raises CP.CompositeError for a regime that cannot run."""
    from ..plotting import expr as X, regime as RG
    t_start = time.perf_counter()
    step_s = min(max(float(step_s), MIN_STEP_S), MAX_STEP_S)
    nodes = RG.nodes(spec)
    bad = sorted({c for n in nodes for c in CP._calls(n) if c in X.HINDSIGHT})
    if bad:
        raise CP.CompositeError(f"{', '.join(bad)}() reads the future or the whole day, so it cannot be part of a regime on the chart (use rz / rpct for a causal normalisation)")
    refs = [r for n in nodes for r in n.refs() if r.name not in X.BUILTINS]
    from . import _registry, refresh
    refresh()
    for r in refs:
        if r.name not in _registry:
            raise CP.CompositeError(f"unknown indicator '{r.name}'")
    lo, hi = float(lo_ms), float(hi_ms)
    first = lo + feed.lag_ms                                                    # a value at g is as of g - lag: the first session is the one holding `lo`, not the one before it
    times = np.unique(np.concatenate([np.arange(first, hi, _PROBE_MS), [hi]])) if hi > first else np.array([hi])
    out = {"episodes": [], "coverage": 0.0, "n_on": 0, "n_window": 0, "n_blank": 0, "text": RG.describe(spec), "step_s": step_s, "hi_ms": hi}
    lg = CP._lattice(feed, step_s, times)
    if lg is not None:
        lat, grd = lg
        mask, blank = RG.evaluate(spec, CP._resolver(feed, lat.grid, "regime"), grd)
        eps = RG.episodes(mask, lat.grid, step_s * 1000.0)
        out["episodes"] = [[a, min(b, hi)] for a, b in eps if a < hi]
        out.update(n_on=int(mask.sum()), n_window=int(mask.size), n_blank=int(blank.sum()), coverage=float(mask.sum() / max(mask.size, 1)))
    out["compute_ms"] = round((time.perf_counter() - t_start) * 1000.0, 1)
    return out
