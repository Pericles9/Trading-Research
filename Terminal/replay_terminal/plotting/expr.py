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
    "lag": ("lag(x, s)", True, "the value s seconds ago (never across sessions)"),
    "diff": ("diff(x, s)", True, "x - lag(x, s)"),
    "ret": ("ret(x, s)", True, "BACKWARD log return over s seconds (blank across a halt)"),
    "roll": ("roll(x, s)", True, "trailing mean over s seconds"),
    "rollstd": ("rollstd(x, s)", True, "trailing standard deviation over s seconds"),
    "rz": ("rz(x, s)", True, "trailing z-score: (x - mean) / std over the last s seconds, this point included (blank until half the window is filled)"),
    "rpct": ("rpct(x, s)", True, "trailing percentile rank, 0 to 1: where x sits among the last s seconds of itself, this point included (blank until half the window is filled)"),
    "ema": ("ema(x, s)", True, "exponential moving average with a half-life of s seconds (a blank point holds the average; it decays across the gap)"),
    "min": ("min(a, b)", True, "the smaller of a and b (blank if either is blank)"),
    "max": ("max(a, b)", True, "the larger of a and b (blank if either is blank)"),
    "gt": ("gt(a, b)", True, "1 where a > b, else 0 (blank if either is blank): a gate to multiply by"),
    "lt": ("lt(a, b)", True, "1 where a < b, else 0 (blank if either is blank)"),
    "fwd": ("fwd(x, s)", False, "FORWARD log return over the next s seconds: an outcome (hindsight); blank across a halt"),
    "z": ("z(x)", False, "standardised over the whole day (hindsight normalisation)"),
    "rank": ("rank(x)", False, "percentile rank over the whole day (hindsight normalisation)"),
}
BUILTINS = ("price", "mid", "spread_bps", "tod")
_TOK = re.compile(r"\s*(?:(\d+\.?\d*(?:[eE][-+]?\d+)?)|([A-Za-z_][A-Za-z0-9_]*)|(.))")


@dataclass(frozen=True)
class Node:
    kind: str                                  # num | ref | call | bin | neg
    name: str = ""                              # ref: id; call: function; bin: operator
    output: str = ""
    params: tuple = ()                          # ref: ((key, value), ...)
    args: tuple = ()                            # call / bin / neg: child nodes
    value: float = 0.0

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
            toks.append(("num", m.group(1)))
        elif m.group(2) is not None:
            toks.append(("id", m.group(2)))
        elif m.group(3).strip():
            toks.append(("op", m.group(3)))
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
        if t[0] == "num":
            eat()
            return Node("num", value=float(t[1]))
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
    return n


def canonical(node: Node) -> str:
    """Normalised text of an expression (used for labels, cache keys and the config hash)."""
    if node.kind == "num":
        return f"{node.value:g}"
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


def apply(fn: str, args: list, g: Grid) -> np.ndarray:
    a = args[0]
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
    return apply(node.name, args, g)
