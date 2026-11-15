"""A small expression language for the things you plot: any axis, colour or facet is an expression over indicator outputs, builtins and transforms.

    hawkes_excitation                       an indicator's first output
    kalman_intensity.ref                    a named output
    rsi_bars{period=7}                      parameter overrides (numbers or words); {lag=500} is the pipeline latency in ms
    price  mid  spread_bps  tod             builtins: last print, quote mid, quoted spread in bp of mid, hours since 04:00
    log(x)  sqrt(x)  abs(x)                 element-wise
    ret(price, 30)                          BACKWARD log return over 30 s            (causal)
    lag(x, 30)   diff(x, 30)                the value 30 s ago; x - lag(x, 30)       (causal)
    roll(x, 60)  rollstd(x, 60)             trailing mean / std over 60 s            (causal)
    rz(x, 1800)  rpct(x, 1800)              trailing z-score / percentile (0-1) of x among the last 1800 s, itself included   (causal)
    ema(x, 30)                              exponential moving average of x with a 30 s half-life                     (causal)
    min(a, b)  max(a, b)                    the smaller / larger of two values (blank if either is blank)
    gt(a, b)  lt(a, b)                      1 where a > b / a < b, else 0 (blank if either is blank): gates, e.g. gt(rz(x, 1800), 1.5) * y
    fwd(price, 60)                          FORWARD log return over 60 s             (HINDSIGHT: an outcome, not a feature)
    z(x)  rank(x)                           standardised / percentile-ranked within each event over the whole sample   (HINDSIGHT normalisation)
    a + b   a - b   a * b   a / b   -a      arithmetic, with the usual precedence

Windows are in seconds (`roll(x, 60)`), or in TICKS with a `t` after the number: `roll(x, 500t)` is the mean over the last 500 prints, `rz(x, 2000t)` the z-score among them,
`ema(x, 100t)` an EMA with a half-life of 100 prints, `lag(x, 50t)` the value 50 prints ago. A tick window is resolved on the grid: it covers the grid points since the
(N-th last) print, so a busy tape gives a short window in time and a quiet one a long one; it is blank until the session has N prints, and (for std / z / percentile) where the
window holds fewer than two grid points. Prints are counted up to each point (minus the pipeline lag), per session, so it is as causal as the seconds form.

Every node knows whether it uses information from after the time it is stamped; the flag travels up to the chart caption. Windows are in seconds on the active grid."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np

FUNCS = {"log": 1, "sqrt": 1, "abs": 1, "lag": 2, "diff": 2, "ret": 2, "fwd": 2, "roll": 2, "rollstd": 2, "rz": 2, "rpct": 2, "ema": 2,
         "min": 2, "max": 2, "gt": 2, "lt": 2, "z": 1, "rank": 1}
HINDSIGHT = {"fwd", "z", "rank"}
WINDOWED = {"lag", "diff", "ret", "roll", "rollstd", "rz", "rpct", "ema"}      # need a regular grid of points to look back over (a composite indicator runs them on a fixed lattice)
FUNC_DOCS = {                                  # name -> (signature, causal?, one line): what the terminal's plot page shows as help
    "log": ("log(x)", True, "natural log (blank where x <= 0)"),
    "sqrt": ("sqrt(x)", True, "square root (blank where x < 0)"),
    "abs": ("abs(x)", True, "absolute value"),
    "lag": ("lag(x, s)", True, "the value s seconds ago, or Nt prints ago (never across sessions)"),
    "diff": ("diff(x, s)", True, "x - lag(x, s), s in seconds or Nt prints"),
    "ret": ("ret(x, s)", True, "BACKWARD log return over s seconds, or over the last Nt prints (blank across a halt)"),
    "roll": ("roll(x, s)", True, "trailing mean over s seconds, or over the last Nt prints"),
    "rollstd": ("rollstd(x, s)", True, "trailing standard deviation over s seconds, or over the last Nt prints"),
    "rz": ("rz(x, s)", True, "trailing z-score: (x - mean) / std over the last s seconds (or Nt prints), this point included (blank until half the window is filled)"),
    "rpct": ("rpct(x, s)", True, "trailing percentile rank, 0 to 1: where x sits among the last s seconds (or Nt prints) of itself, this point included (blank until half the window is filled)"),
    "ema": ("ema(x, s)", True, "exponential moving average with a half-life of s seconds, or of Nt prints (a blank point holds the average; it decays across the gap)"),
    "min": ("min(a, b)", True, "the smaller of a and b (blank if either is blank)"),
    "max": ("max(a, b)", True, "the larger of a and b (blank if either is blank)"),
    "gt": ("gt(a, b)", True, "1 where a > b, else 0 (blank if either is blank): a gate to multiply by"),
    "lt": ("lt(a, b)", True, "1 where a < b, else 0 (blank if either is blank)"),
    "fwd": ("fwd(x, s)", False, "FORWARD log return over the next s seconds: an outcome (hindsight); blank across a halt"),
    "z": ("z(x)", False, "standardised over the whole day (hindsight normalisation)"),
    "rank": ("rank(x)", False, "percentile rank over the whole day (hindsight normalisation)"),
}
BUILTINS = ("price", "mid", "spread_bps", "tod")
_TOK = re.compile(r"\s*(?:(\d+\.?\d*(?:[eE][-+]?\d+)?)(t(?![A-Za-z0-9_]))?|([A-Za-z_][A-Za-z0-9_]*)|(.))")


@dataclass(frozen=True)
class Node:
    kind: str                                  # num | ref | call | bin | neg
    name: str = ""                              # ref: id; call: function; bin: operator
    output: str = ""
    params: tuple = ()                          # ref: ((key, value), ...)
    args: tuple = ()                            # call / bin / neg: child nodes
    value: float = 0.0
    ticks: bool = False                         # num: written `500t`, a window counted in prints

    def refs(self):
        if self.kind == "ref":
            yield self
        for a in self.args:
            yield from a.refs()

    def hindsight(self) -> bool:
        return (self.kind == "call" and self.name in HINDSIGHT) or any(a.hindsight() for a in self.args)


class ExprError(ValueError):
    pass


def parse(text: str) -> Node:
    toks = []
    pos = 0
    text = text.strip()
    while pos < len(text):
        m = _TOK.match(text, pos)
        if not m:
            break
        pos = m.end()
        if m.group(1) is not None:
            toks.append(("tnum" if m.group(2) else "num", m.group(1)))
        elif m.group(3) is not None:
            toks.append(("id", m.group(3)))
        elif m.group(4).strip():
            toks.append(("op", m.group(4)))
    toks.append(("end", ""))
    p = [0]

    def peek():
        return toks[p[0]]

    def eat(kind=None, val=None):
        t = toks[p[0]]
        if (kind and t[0] != kind) or (val and t[1] != val):
            raise ExprError(f"in '{text}': expected {val or kind}, found '{t[1] or 'end of text'}'")
        p[0] += 1
        return t

    def value():
        t = peek()
        if t[0] == "num":
            eat()
            return float(t[1])
        if t[0] == "op" and t[1] == "-":
            eat()
            return -float(eat("num")[1])
        return eat("id")[1]

    def atom():
        t = peek()
        if t[0] in ("num", "tnum"):
            eat()
            return Node("num", value=float(t[1]), ticks=t[0] == "tnum")
        if t[0] == "op" and t[1] == "(":
            eat()
            n = expr()
            eat("op", ")")
            return n
        if t[0] == "op" and t[1] == "-":
            eat()
            return Node("neg", args=(atom(),))
        name = eat("id")[1]
        if peek() == ("op", "("):
            if name not in FUNCS:
                raise ExprError(f"in '{text}': unknown function '{name}' (have: {', '.join(sorted(FUNCS))})")
            eat()
            args = [expr()]
            while peek() == ("op", ","):
                eat()
                args.append(expr())
            eat("op", ")")
            if len(args) != FUNCS[name]:
                raise ExprError(f"in '{text}': {name}() takes {FUNCS[name]} argument(s), got {len(args)}")
            return Node("call", name=name, args=tuple(args))
        out, params = "", []
        if peek() == ("op", "."):
            eat()
            out = eat("id")[1]
        if peek() == ("op", "{"):
            eat()
            while True:
                k = eat("id")[1]
                eat("op", "=")
                params.append((k, value()))
                if peek() == ("op", ","):
                    eat()
                    continue
                break
            eat("op", "}")
        return Node("ref", name=name, output=out, params=tuple(params))

    def term():
        n = atom()
        while peek()[0] == "op" and peek()[1] in "*/":
            o = eat()[1]
            n = Node("bin", name=o, args=(n, atom()))
        return n

    def expr():
        n = term()
        while peek()[0] == "op" and peek()[1] in "+-":
            o = eat()[1]
            n = Node("bin", name=o, args=(n, term()))
        return n
    n = expr()
    eat("end")
    _check_ticks(n, text)
    return n


def _check_ticks(node: Node, text: str) -> None:
    """A number with a `t` (a window in prints) is only meaningful as the window argument of a windowed function."""
    if node.kind == "num" and node.ticks:
        raise ExprError(f"in '{text}': {node.value:g}t is a window in prints; use it as the second argument of {', '.join(sorted(WINDOWED))}")
    for i, a in enumerate(node.args):
        if not (node.kind == "call" and node.name in WINDOWED and i == 1 and a.kind == "num" and a.ticks):
            _check_ticks(a, text)
        elif a.value < 1:
            raise ExprError(f"in '{text}': a window of {a.value:g}t must be at least 1 print")


def canonical(node: Node) -> str:
    """Normalised text of an expression (used for labels, cache keys and the config hash)."""
    if node.kind == "num":
        return f"{node.value:g}" + ("t" if node.ticks else "")
    if node.kind == "ref":
        s = node.name + (f".{node.output}" if node.output else "")
        return s + ("{" + ",".join(f"{k}={v:g}" if isinstance(v, float) else f"{k}={v}" for k, v in node.params) + "}" if node.params else "")
    if node.kind == "neg":
        return f"-{canonical(node.args[0])}"
    if node.kind == "bin":
        return f"({canonical(node.args[0])} {node.name} {canonical(node.args[1])})"
    return f"{node.name}({', '.join(canonical(a) for a in node.args)})"


# ---------------------------------------------------------------------------------------------------------- evaluation
@dataclass
class Grid:
    """What a transform needs to know about the regular grid it works on: step (s) and the session (slot) of every point, so no shift or window crosses sessions."""
    step_s: float
    slot: np.ndarray
    cache: dict = field(default_factory=dict)
    prints: np.ndarray | None = None            # prints seen in the session at or before each point (non-decreasing within a session), for windows in ticks


def _shift(a: np.ndarray, k: int, slot: np.ndarray) -> np.ndarray:
    """a shifted by k points (positive: the value k points EARLIER), NaN where it would cross a session or run off the end."""
    out = np.full(a.size, np.nan)
    if k == 0:
        return a.copy()
    if abs(k) >= a.size:
        return out
    if k > 0:
        out[k:] = a[:-k]
        bad = np.concatenate([np.ones(k, bool), slot[k:] != slot[:-k]])
    else:
        out[:k] = a[-k:]
        bad = np.concatenate([slot[:k] != slot[-k:], np.ones(-k, bool)])
    out[bad] = np.nan
    return out


def _no_halt(v: np.ndarray, g: Grid, k: int, forward: bool) -> np.ndarray:
    """Blank the returns whose window (k grid steps forward or back) touches a known halt: a reopen gap is not a move over the horizon."""
    h = g.cache.get("halt")
    if h is None or not h.any():
        return v
    n = h.size
    cs = np.concatenate([[0], np.cumsum(h)])
    i = np.arange(n)
    cnt = cs[np.minimum(i + k, n - 1) + 1] - cs[i] if forward else cs[i + 1] - cs[np.maximum(i - k, 0)]
    return np.where(cnt > 0, np.nan, v)


def _roll(a: np.ndarray, w: int, slot: np.ndarray, std: bool) -> np.ndarray:
    """Trailing mean / std over the last w points of the same session (NaN-aware; needs at least half the window to be finite)."""
    out = np.full(a.size, np.nan)
    f = np.isfinite(a)
    z = np.where(f, a, 0.0)
    for s in np.unique(slot):
        m = np.flatnonzero(slot == s)
        zz, ff = z[m], f[m].astype(float)
        c1, c2, cn = np.concatenate([[0], np.cumsum(zz)]), np.concatenate([[0], np.cumsum(zz * zz)]), np.concatenate([[0], np.cumsum(ff)])
        i = np.arange(m.size)
        lo = np.maximum(0, i - w + 1)
        n = cn[i + 1] - cn[lo]
        s1, s2 = c1[i + 1] - c1[lo], c2[i + 1] - c2[lo]
        with np.errstate(invalid="ignore", divide="ignore"):
            mean = s1 / n
            v = np.sqrt(np.maximum(s2 / n - mean * mean, 0.0)) if std else mean
        v[n < max(2, w // 2)] = np.nan
        out[m] = v
    return out


def _roll_pct(a: np.ndarray, w: int, slot: np.ndarray) -> np.ndarray:
    """Mid-rank percentile (0-1) of each point among the last w points of its session, itself included; blank until half the window holds finite values."""
    out = np.full(a.size, np.nan)
    need = max(2, w // 2)
    for s in np.unique(slot):
        m = np.flatnonzero(slot == s)
        x = a[m]
        less, eq, cnt = np.zeros(x.size), np.zeros(x.size), np.zeros(x.size)
        for k in range(min(w, x.size)):                              # k points back, vectorised over every position
            b = np.full(x.size, np.nan)
            b[k:] = x[:x.size - k]
            f = np.isfinite(b) & np.isfinite(x)
            cnt += f
            less += f & (b < x)
            eq += f & (b == x)
        with np.errstate(invalid="ignore", divide="ignore"):
            v = (less + 0.5 * eq) / cnt
        v[(cnt < need) | ~np.isfinite(x)] = np.nan
        out[m] = v
    return out


def _ema(a: np.ndarray, hl: float, slot: np.ndarray) -> np.ndarray:
    """Time-decayed average on the grid, half-life `hl` points, per session. Blank where a is blank; a blank stretch leaves the average to decay
    (weight 2^(-k/hl) after k points), so a value after a long gap barely remembers what came before it."""
    out = np.full(a.size, np.nan)
    for s in np.unique(slot):
        m = np.flatnonzero(slot == s)
        state, last = np.nan, -1
        for j, i in enumerate(m):
            x = a[i]
            if not np.isfinite(x):
                continue
            if last < 0 or not np.isfinite(state):
                state = x
            else:
                w = 2.0 ** (-(j - last) / hl)
                state = state * w + x * (1.0 - w)
            last = j
            out[i] = state
    return out


def _tick_sessions(g: Grid, n_ticks: int):
    """Per session: (positions m, first point of each point's window `lo` (local), enough: the session holds n_ticks prints by then). The window of point i is the
    points j <= i whose print count exceeds count_i - n_ticks, i.e. everything since the n_ticks-th last print."""
    if g.prints is None:
        raise ExprError("a window in ticks needs the print counts of the grid, which are not available here")
    c_all = np.asarray(g.prints, dtype=float)
    for sl in np.unique(g.slot):
        m = np.flatnonzero(g.slot == sl)
        c = c_all[m]
        yield m, np.searchsorted(c, c - n_ticks, "right"), c >= n_ticks


def _sums(a: np.ndarray):
    f = np.isfinite(a)
    z = np.where(f, a, 0.0)
    return np.concatenate([[0], np.cumsum(z)]), np.concatenate([[0], np.cumsum(z * z)]), np.concatenate([[0], np.cumsum(f.astype(float))])


def _tick_moments(a: np.ndarray, g: Grid, n_ticks: int):
    """(mean, std, count of finite points) over each point's tick window; blank (count 0) before the session holds n_ticks prints."""
    mu, sd, cnt = np.full(a.size, np.nan), np.full(a.size, np.nan), np.zeros(a.size)
    for m, lo, ok in _tick_sessions(g, n_ticks):
        c1, c2, cn = _sums(a[m])
        i = np.arange(m.size)
        n = np.where(ok, cn[i + 1] - cn[lo], 0.0)
        s1, s2 = c1[i + 1] - c1[lo], c2[i + 1] - c2[lo]
        with np.errstate(invalid="ignore", divide="ignore"):
            mean = s1 / n
            mu[m] = np.where(n >= 1, mean, np.nan)
            sd[m] = np.where(n >= 2, np.sqrt(np.maximum(s2 / n - mean * mean, 0.0)), np.nan)
        cnt[m] = n
    return mu, sd, cnt


def _tick_lag(a: np.ndarray, g: Grid, n_ticks: int, halt_check: bool = False) -> np.ndarray:
    """The value at the last point whose print count is at most count - n_ticks: the state n_ticks prints ago. halt_check: blank where a halt lies between."""
    out = np.full(a.size, np.nan)
    h = g.cache.get("halt") if halt_check else None
    for m, lo, ok in _tick_sessions(g, n_ticks):
        j = lo - 1
        good = ok & (j >= 0)
        out[m[good]] = a[m][j[good]]
        if h is not None and h.any():
            cs = np.concatenate([[0], np.cumsum(np.asarray(h)[m])])
            i = np.arange(m.size)
            bad = good & ((cs[i + 1] - cs[np.maximum(j, 0)]) > 0)
            out[m[bad]] = np.nan
    return out


def _tick_pct(a: np.ndarray, g: Grid, n_ticks: int) -> np.ndarray:
    out = np.full(a.size, np.nan)
    for m, lo, ok in _tick_sessions(g, n_ticks):
        x = a[m]
        i = np.arange(x.size)
        width = i - lo + 1
        less, eq, cnt = np.zeros(x.size), np.zeros(x.size), np.zeros(x.size)
        idx = np.flatnonzero(width > 0)
        k = 0
        while idx.size:                                       # k points back, over the positions whose window reaches that far
            idx = idx[width[idx] > k]
            idx = idx[idx >= k]
            if not idx.size:
                break
            b, xi = x[idx - k], x[idx]
            f = np.isfinite(b) & np.isfinite(xi)
            cnt[idx] += f
            less[idx] += f & (b < xi)
            eq[idx] += f & (b == xi)
            k += 1
        with np.errstate(invalid="ignore", divide="ignore"):
            v = (less + 0.5 * eq) / cnt
        v[(cnt < 2) | ~ok | ~np.isfinite(x)] = np.nan
        out[m] = v
    return out


def _tick_ema(a: np.ndarray, g: Grid, n_ticks: int) -> np.ndarray:
    """EMA with a half-life of n_ticks prints: between two finite points the average decays by 2^(-prints between / n_ticks)."""
    out = np.full(a.size, np.nan)
    c_all = np.asarray(g.prints, dtype=float) if g.prints is not None else None
    if c_all is None:
        raise ExprError("a window in ticks needs the print counts of the grid, which are not available here")
    for sl in np.unique(g.slot):
        m = np.flatnonzero(g.slot == sl)
        state, last_c = np.nan, None
        for i in m:
            x = a[i]
            if not np.isfinite(x):
                continue
            if last_c is None:
                state = x
            else:
                w = 2.0 ** (-(c_all[i] - last_c) / n_ticks)
                state = state * w + x * (1.0 - w)
            last_c = c_all[i]
            out[i] = state
    return out


def _apply_ticks(fn: str, a: np.ndarray, n_ticks: int, g: Grid) -> np.ndarray:
    with np.errstate(invalid="ignore", divide="ignore"):
        if fn == "lag":
            return _tick_lag(a, g, n_ticks)
        if fn == "diff":
            return a - _tick_lag(a, g, n_ticks)
        if fn == "ret":
            b = np.where(a > 0, a, np.nan)
            return np.log(b / _tick_lag(b, g, n_ticks, halt_check=True))
        if fn == "roll":
            return _tick_moments(a, g, n_ticks)[0]
        if fn == "rollstd":
            return _tick_moments(a, g, n_ticks)[1]
        if fn == "rz":
            mu, sd, _ = _tick_moments(a, g, n_ticks)
            return np.where(sd > 1e-12 * np.maximum(1.0, np.abs(mu)), (a - mu) / np.where(sd > 0, sd, 1.0), np.nan)
        if fn == "rpct":
            return _tick_pct(a, g, n_ticks)
        if fn == "ema":
            return _tick_ema(a, g, n_ticks)
    raise ExprError(f"{fn}() cannot take a window in ticks")


def apply(fn: str, args: list, g: Grid, ticks: bool = False) -> np.ndarray:
    a = args[0]
    if ticks:
        return _apply_ticks(fn, a, max(1, int(round(float(np.asarray(args[1]).ravel()[0])))), g)
    steps = lambda s: max(1, int(round(float(np.asarray(s).ravel()[0]) / g.step_s)))        # noqa: E731
    with np.errstate(invalid="ignore", divide="ignore"):
        if fn == "log":
            return np.log(np.where(a > 0, a, np.nan))
        if fn == "sqrt":
            return np.sqrt(np.where(a >= 0, a, np.nan))
        if fn == "abs":
            return np.abs(a)
        if fn == "lag":
            return _shift(a, steps(args[1]), g.slot)
        if fn == "diff":
            return a - _shift(a, steps(args[1]), g.slot)
        if fn == "ret":
            k = steps(args[1])
            return _no_halt(np.log(np.where(a > 0, a, np.nan) / _shift(np.where(a > 0, a, np.nan), k, g.slot)), g, k, False)
        if fn == "fwd":
            b = np.where(a > 0, a, np.nan)
            k = steps(args[1])
            return _no_halt(np.log(_shift(b, -k, g.slot) / b), g, k, True)
        if fn in ("roll", "rollstd"):
            return _roll(a, steps(args[1]), g.slot, fn == "rollstd")
        if fn == "rz":
            mu, sd = _roll(a, steps(args[1]), g.slot, False), _roll(a, steps(args[1]), g.slot, True)
            return np.where(sd > 1e-12 * np.maximum(1.0, np.abs(mu)), (a - mu) / np.where(sd > 0, sd, 1.0), np.nan)
        if fn == "rpct":
            return _roll_pct(a, steps(args[1]), g.slot)
        if fn == "ema":
            return _ema(a, max(float(np.asarray(args[1]).ravel()[0]) / g.step_s, 1e-9), g.slot)
        if fn == "min":
            return np.minimum(a, args[1])
        if fn == "max":
            return np.maximum(a, args[1])
        if fn in ("gt", "lt"):
            b = args[1]
            return np.where(np.isfinite(a) & np.isfinite(b), ((a > b) if fn == "gt" else (a < b)).astype(float), np.nan)
        if fn in ("z", "rank"):
            out = np.full(a.size, np.nan)
            from .fits import rank as _rank
            for s in np.unique(g.slot):
                m = (g.slot == s) & np.isfinite(a)
                if m.sum() < 3:
                    continue
                out[m] = (a[m] - a[m].mean()) / (a[m].std() or np.nan) if fn == "z" else (_rank(a[m]) - 0.5) / m.sum()
            return out
    raise ExprError(f"unhandled function {fn}")


def evaluate(node: Node, resolve, g: Grid) -> np.ndarray:
    """Evaluate on one event's grid. `resolve(ref_node) -> array` supplies indicator outputs and builtins."""
    n = g.slot.size
    if node.kind == "num":
        return np.full(n, node.value)
    if node.kind == "ref":
        return np.asarray(resolve(node), float)
    if node.kind == "neg":
        return -evaluate(node.args[0], resolve, g)
    if node.kind == "bin":
        a, b = evaluate(node.args[0], resolve, g), evaluate(node.args[1], resolve, g)
        with np.errstate(invalid="ignore", divide="ignore"):
            return {"+": a + b, "-": a - b, "*": a * b, "/": np.where(b != 0, a / np.where(b != 0, b, 1.0), np.nan)}[node.name]
    args = []
    for i, c in enumerate(node.args):
        args.append(np.full(n, c.value) if (c.kind == "num" and i > 0) else evaluate(c, resolve, g))
    ticks = node.name in WINDOWED and len(node.args) > 1 and node.args[1].kind == "num" and node.args[1].ticks
    return apply(node.name, args, g, ticks=ticks)
