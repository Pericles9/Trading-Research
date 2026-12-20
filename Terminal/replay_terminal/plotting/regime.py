"""A regime: the moments of the day an analysis is allowed to read, defined by indicators.

    from Terminal.replay_terminal.plotting import regime as R
    spec = R.regime(R.states("hawkes_regime", 1, 2))                              # the regime machine is Building or Supercritical
    spec = R.regime(R.between("rsi_bars", 70, None), R.zscore("kalman_intensity", lo=1.0, window_s=1800), combine="all", confirm_s=60)
    plot("regplot", events=[...], x="spread_bps", y="fwd(price, 60)", regime=spec)    # only the rows inside it are read
    Dataset.from_events(...).regime(spec)                                            # the episodes themselves: [(from_ms, to_ms), ...] per event

A regime is a list of CONDITIONS joined by `combine` ("all" = every one holds, "any" = at least one). A condition is an expression (anything the plot expressions take)
plus the values that count as "in":

    states       the value equals one of these (for a state indicator: hawkes_regime 0 Baseline / 1 Building / 2 Supercritical / 3 Collapse)
    range        the value lies in one of the bands [lo, hi] (either end open)
    z            the trailing z-score of the value over `window_s` seconds lies in one of the bands (in standard deviations)
    pctile       the trailing percentile rank of the value over `window_s` seconds lies in one of the bands (0-100)

`invert` flips a condition (only where the value is known: a blank is never "in" and never "not in"). Two timing rules shape the result, both causal: `confirm_s` keeps a moment out
until the combined condition has held that long without a break, and `hold_s` keeps it in for that long after the condition last held (so one flicker does not cut an episode in two).
Nothing here looks ahead: the indicators and the rolling z-score / percentile use only what came before each point, so a moment is in or out as it would have been live (the
hindsight transforms z, rank and fwd are allowed in an expression but the caption then says so). A moment where a condition is blank (an indicator still warming up, a halt) is out."""
from __future__ import annotations

import math

import numpy as np

from . import expr as X

KINDS = ("states", "range", "z", "pctile")
STATE_NAMES = {                                   # indicator id -> {value: name}: what the terminal's state indicators call their values
    "hawkes_regime": {0: "Baseline", 1: "Building", 2: "Supercritical", 3: "Collapse"},
    "intensity_regime": {0: "Quiet", 1: "Normal", 2: "High"},
}


# ---------------------------------------------------------------------------------------------------------- building a spec
def states(expr: str, *values, invert: bool = False) -> dict:
    """The expression's value equals one of `values`."""
    return {"expr": expr, "kind": "states", "states": [float(v) for v in values], "invert": invert}


def between(expr: str, lo=None, hi=None, *bands, invert: bool = False) -> dict:
    """The expression's value is in [lo, hi] (None = open). More bands as extra (lo, hi) tuples: in any of them."""
    return {"expr": expr, "kind": "range", "bands": [[lo, hi], *[list(b) for b in bands]], "invert": invert}


def zscore(expr: str, lo=None, hi=None, *bands, window_s: float = 1800.0, window_ticks: int | None = None, invert: bool = False) -> dict:
    """The expression's trailing z-score over `window_s` seconds (or the last `window_ticks` prints) is in [lo, hi] standard deviations."""
    return {"expr": expr, "kind": "z", "bands": [[lo, hi], *[list(b) for b in bands]], "window_s": float(window_s), "window_ticks": window_ticks, "invert": invert}


def percentile(expr: str, lo=None, hi=None, *bands, window_s: float = 1800.0, window_ticks: int | None = None, invert: bool = False) -> dict:
    """The expression's trailing percentile rank (0-100) over `window_s` seconds (or the last `window_ticks` prints) is in [lo, hi]."""
    return {"expr": expr, "kind": "pctile", "bands": [[lo, hi], *[list(b) for b in bands]], "window_s": float(window_s), "window_ticks": window_ticks, "invert": invert}


def regime(*conditions, combine: str = "all", confirm_s: float = 0.0, hold_s: float = 0.0) -> dict:
    """Join conditions into one regime (see the module doc)."""
    return {"conditions": [dict(c) for c in conditions], "combine": combine, "confirm_s": float(confirm_s), "hold_s": float(hold_s)}


# ---------------------------------------------------------------------------------------------------------- validating
def _num(v, what):
    if v in (None, ""):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise ValueError(f"{what}: '{v}' is not a number") from None
    if not math.isfinite(f):
        raise ValueError(f"{what}: must be finite")
    return f


def normalize(spec) -> dict | None:
    """The spec as a canonical plain dict (so it hashes the same however it was written), or None for no regime. Raises ValueError with a message that says what is wrong."""
    if not spec:
        return None
    if isinstance(spec, dict) and "expr" in spec:                                 # a single bare condition
        spec = {"conditions": [spec]}
    if not isinstance(spec, dict) or not spec.get("conditions"):
        return None
    comb = str(spec.get("combine") or "all")
    if comb not in ("all", "any"):
        raise ValueError("regime: combine must be 'all' or 'any'")
    conds = []
    for i, c in enumerate(spec["conditions"], 1):
        who = f"regime condition {i}"
        ex = str(c.get("expr") or "").strip()
        if not ex:
            raise ValueError(f"{who}: needs an expression")
        kind = str(c.get("kind") or ("states" if c.get("states") else "range"))
        if kind not in KINDS:
            raise ValueError(f"{who}: kind must be one of {KINDS}")
        out = {"expr": ex, "kind": kind, "invert": bool(c.get("invert"))}
        if kind == "states":
            vals = sorted({_num(v, who) for v in (c.get("states") or []) if v not in (None, "")})
            if not vals:
                raise ValueError(f"{who}: choose at least one state")
            out["states"] = vals
        else:
            bands = []
            for b in c.get("bands") or []:
                lo, hi = _num(b[0], who), _num(b[1] if len(b) > 1 else None, who)
                if lo is not None and hi is not None and hi < lo:
                    raise ValueError(f"{who}: a band must have min <= max (got {lo:g} to {hi:g})")
                bands.append([lo, hi])
            if not bands:
                raise ValueError(f"{who}: give at least one band of values")
            out["bands"] = bands
            if kind in ("z", "pctile"):
                if c.get("window_ticks") not in (None, "", 0):
                    nt = _num(c.get("window_ticks"), who)
                    if nt is None or nt < 2:
                        raise ValueError(f"{who}: the window must be at least 2 prints")
                    out["window_ticks"] = int(round(nt))
                else:
                    w = _num(c.get("window_s", 1800.0), who)
                    if w is None or w < 10:
                        raise ValueError(f"{who}: the window must be at least 10 seconds")
                    out["window_s"] = w
        conds.append(out)
    confirm, hold = _num(spec.get("confirm_s") or 0.0, "confirm_s"), _num(spec.get("hold_s") or 0.0, "hold_s")
    if confirm < 0 or hold < 0:
        raise ValueError("regime: confirm_s and hold_s cannot be negative")
    return {"conditions": conds, "combine": comb, "confirm_s": confirm, "hold_s": hold}


def _expr_and_bands(c: dict):
    """(expression text to evaluate, the bands of its value that count as in). Rolling z and percentile are the expression transforms rz / rpct (percentile bands in 0-100 -> 0-1)."""
    k = c["kind"]
    if k == "states":
        return c["expr"], [[v - 0.5, v + 0.5] for v in c["states"]]
    if k == "range":
        return c["expr"], c["bands"]
    fn = "rz" if k == "z" else "rpct"
    div = 1.0 if k == "z" else 100.0
    win = f"{c['window_ticks']}t" if c.get("window_ticks") else f"{c['window_s']:g}"
    return f"{fn}({c['expr']}, {win})", [[None if lo is None else lo / div, None if hi is None else hi / div] for lo, hi in c["bands"]]


def nodes(spec: dict) -> list:
    """The parsed expressions of a normalized spec (for the dataset: which indicators it needs, which are hindsight)."""
    return [X.parse(_expr_and_bands(c)[0]) for c in spec["conditions"]]


def _fmt(v):
    return "" if v is None else f"{v:g}"


def describe(spec: dict) -> str:
    """The regime in words, for the caption."""
    parts = []
    for c in spec["conditions"]:
        k = c["kind"]
        nm = STATE_NAMES.get(X.parse(c["expr"]).name, {}) if X.parse(c["expr"]).kind == "ref" else {}
        if k == "states":
            body = f"{c['expr']} is " + ("not " if c["invert"] else "") + "one of " + ", ".join(f"{nm[int(v)]} ({v:g})" if v == int(v) and int(v) in nm else f"{v:g}" for v in c["states"])
        else:
            if k == "range":
                what = c["expr"]
            else:
                span = f"the last {c['window_ticks']} prints" if c.get("window_ticks") else f"{c['window_s'] / 60:g} min"
                what = f"{'z-score' if k == 'z' else 'percentile'} of {c['expr']} over {span}"
            body = f"{what} " + ("outside " if c["invert"] else "in ") + " or ".join(f"[{_fmt(lo) or '-inf'}, {_fmt(hi) or '+inf'}]" for lo, hi in c["bands"])
        parts.append(body)
    s = f"{'all' if spec['combine'] == 'all' else 'any'} of: " + "; ".join(parts) if len(parts) > 1 else parts[0]
    if spec["confirm_s"]:
        s += f"; held {spec['confirm_s']:g} s before it counts"
    if spec["hold_s"]:
        s += f"; kept {spec['hold_s']:g} s after it last held"
    return s


# ---------------------------------------------------------------------------------------------------------- evaluating
def _in_bands(v: np.ndarray, bands) -> np.ndarray:
    ok = np.zeros(v.size, bool)
    with np.errstate(invalid="ignore"):
        for lo, hi in bands:
            ok |= (v >= lo if lo is not None else True) & (v <= hi if hi is not None else True)
    return ok


def _runs_at_least(on: np.ndarray, k: int, slot: np.ndarray) -> np.ndarray:
    """True where `on` has held for at least k consecutive points ending here (never across a session)."""
    if k <= 1:
        return on.copy()
    run = np.zeros(on.size, int)
    for i in range(on.size):
        run[i] = run[i - 1] + 1 if on[i] and i and slot[i] == slot[i - 1] else (1 if on[i] else 0)
    return run >= k


def _hold(on: np.ndarray, k: int, slot: np.ndarray) -> np.ndarray:
    """True where `on` was true at this point or within the last k points of the same session."""
    if k <= 0:
        return on.copy()
    idx = np.where(on, np.arange(on.size), -10 ** 9)
    last = np.maximum.accumulate(idx)
    out = (np.arange(on.size) - last) <= k
    first = np.zeros(on.size, int)                                              # the session's first index: a hold never reaches back across a session
    for i in range(1, on.size):
        first[i] = i if slot[i] != slot[i - 1] else first[i - 1]
    return out & (last >= first)


def evaluate(spec: dict, resolve, grid: X.Grid):
    """Evaluate a normalized spec on one event's grid. resolve(ref_node) -> array as in expr.evaluate. Returns (mask, blank) where mask is True at every moment in the
    regime and blank is True where some condition could not be evaluated (it is out of the regime)."""
    per, fins = [], []
    for c in spec["conditions"]:
        text, bands = _expr_and_bands(c)
        v = X.evaluate(X.parse(text), resolve, grid)
        fin = np.isfinite(v)
        inn = _in_bands(np.where(fin, v, np.nan), bands)
        per.append(fin & (~inn if c["invert"] else inn))
        fins.append(fin)
    m = np.logical_and.reduce(per) if spec["combine"] == "all" else np.logical_or.reduce(per)
    blank = ~np.logical_and.reduce(fins) if spec["combine"] == "all" else ~np.logical_or.reduce(fins)          # a point the regime could not be judged at
    step = grid.step_s
    m = _runs_at_least(m, int(math.ceil(spec["confirm_s"] / step)), grid.slot)
    m = _hold(m, int(math.ceil(spec["hold_s"] / step)), grid.slot)
    return m, blank


def episodes(mask: np.ndarray, g: np.ndarray, step_ms: float) -> list:
    """[(from_ms, to_ms), ...]: the runs of True on the grid; an episode ends at the end of its last grid step."""
    if not mask.any():
        return []
    d = np.diff(np.concatenate([[0], mask.astype(int), [0]]))
    starts, ends = np.flatnonzero(d == 1), np.flatnonzero(d == -1)
    return [(float(g[s]), float(g[e - 1] + step_ms)) for s, e in zip(starts, ends)]


def state_info(indicators) -> dict:
    """For the page: which indicator outputs are discrete states and what their values are called. {id: {output: {"values": [...], "names": {...}}}}"""
    out = {}
    for i in indicators:
        lv = [v for v in i.levels if float(v) == int(v)]
        for o in i.outputs:
            if o.style == "step":
                out.setdefault(i.id, {})[o.key] = {"values": sorted(set(lv)) if lv and len(lv) == len(i.levels) else [0, 1], "names": {str(k): v for k, v in STATE_NAMES.get(i.id, {}).items()}}
    return out
