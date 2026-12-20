"""Composite indicators: a new indicator defined as an EXPRESSION over other indicators, saved in user/composites.json and offered like any plug-in.

    {"id": "burst_touch", "name": "Burst x touch", "expr": "gt(rz(kalman_intensity, 1800), 1.5) * touch_share", "pane": "sub", "unit": "%", "step_s": 5}

The expression is the plot page's language (plotting/expr.py): indicator ids with an optional output and parameters (`kalman_intensity.ref`,
`rsi_bars{period=7}`), the builtins price / mid / spread_bps / tod, arithmetic, and the causal functions log sqrt abs lag diff ret roll rollstd rz rpct
ema min max gt lt. Other composites may be used as indicators; a loop is refused. Not allowed: fwd, z, rank (they read the future or the whole day) and
`{lag=...}` (the latency is the chart's, set on the composite like on any indicator).

How it stays inside the indicator contract (look-ahead, zoom, lag, view; the load-time self-test checks all of them):
  * An expression with no windowed function (lag diff ret roll rollstd rz rpct ema) is evaluated at the requested times, point by point: each component
    indicator is run on the same Feed, so it sees exactly what it sees on its own.
  * One with a windowed function is evaluated on a FIXED lattice (every `step_s` seconds from each session's 04:00, up to the cut and no further than the
    last requested time), the windowed functions look back over lattice points, and the value at a requested time is that of the last lattice point at or
    before it. So the value never depends on the zoom or on which times were asked for, at the price of being up to `step_s` stale.
  * Components are blank inside known trading halts, and `ret` / `diff` windows touching a halt are blank, as on the plot page."""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path

import numpy as np

from .. import config as C
from ._feed import H, slot_start
from .base import _ID, PANES, Indicator, Output

PATH = C.USER_DIR / "composites.json"            # {id: spec}; tests point this elsewhere
CATEGORY = "Composite"
_LOCK = threading.RLock()
MAX_STEP_S, MIN_STEP_S = 60.0, 1.0
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


class CompositeError(ValueError):
    """The definition is not acceptable; the message says what to change."""


def _x():
    from ..plotting import expr as X                       # lazily: plotting imports the indicator registry
    return X


# ---------------------------------------------------------------------------------------------------------- the indicator
class Composite(Indicator):
    """An Indicator whose compute evaluates `expr`. Built by `build()`; `spec()` adds the definition so the page can edit it."""

    def __init__(self, spec: dict, node, deps: tuple, windowed: bool, **kw):
        super().__init__(**kw)
        self.definition, self.node, self.deps, self.windowed = spec, node, deps, windowed

    def spec(self) -> dict:
        d = super().spec()
        d["composite"] = {"expr": self.definition["expr"], "step_s": self.definition["step_s"], "deps": list(self.deps), "windowed": self.windowed}
        return d

    def compute(self, feed, grid, p):
        return _evaluate(self, feed, np.asarray(grid, dtype=np.float64))


def _lookup(ind_id: str):
    from . import _registry
    return _registry.get(ind_id)


def _blank(ind, out: dict, feed, g: np.ndarray) -> dict:
    from . import _blank_halts
    return _blank_halts(ind, out, feed, g)


def _lattice(feed, step_s: float, times: np.ndarray, slots=None):
    """(lattice, Grid) for expressions with windows: every `step_s` seconds from the 04:00 of each session the `times` fall in (or of `slots` when given: the backtest's decision
    grid uses the event day only), up to the cut and no further than the last of `times` (causal: nothing past it is needed), with each point's session, halt flag and prints
    seen so far (for windows in ticks). None when there is no point."""
    X = _x()
    lat = feed.lattice(step_s * 1000.0, slots=slots) if slots is not None else feed.lattice(step_s * 1000.0, for_grid=times)
    k = int(np.searchsorted(lat.u, float(np.max(feed.u(times))), "right"))
    lat.u, lat.grid, lat.slot, lat.active = lat.u[:k], lat.grid[:k], lat.slot[:k], lat.active[:k]
    if not lat.u.size:
        return None
    grd = X.Grid(float(step_s), lat.slot, {"halt": ~lat.active})
    tt = np.asarray(feed.trades.t)
    grd.prints = np.searchsorted(tt, lat.u, "right") - np.searchsorted(tt, lat.slot, "left")
    return lat, grd


def _resolver(feed, g: np.ndarray, who: str):
    """resolve(ref) for plotting.expr.evaluate: builtins from the feed, indicators run on the same feed at the times `g` (blank inside halts), each once per (id, parameters)."""
    X = _x()
    memo: dict = {}

    def resolve(ref):
        n = ref.name
        if n == "price":
            return feed.trades.last("price", g)
        if n == "mid":
            return feed.quotes.last("mid", g, where="valid")
        if n == "spread_bps":
            return feed.quotes.last("spread_bps", g, where="valid")
        if n == "tod":
            return feed.time_of_day(g) / H
        ind = _lookup(n)
        if ind is None:
            raise X.ExprError(f"{who}: '{n}' is not an indicator that is loaded now")
        key = (n, tuple(sorted(ref.params)))
        if key not in memo:
            memo[key] = _blank(ind, ind.evaluate(feed, g, ind.resolve(dict(ref.params))), feed, g)
        out = memo[key]
        k = ref.output or ind.outputs[0].key
        if k not in out or np.ndim(out[k]) != 1:
            raise X.ExprError(f"{who}: {n} has no line output '{k}'")
        return out[k]
    return resolve


def _evaluate(comp: Composite, feed, grid: np.ndarray) -> np.ndarray:
    X = _x()
    if grid.size == 0:
        return np.zeros(0)
    lat = None
    if comp.windowed:
        lg = _lattice(feed, comp.definition["step_s"], grid)
        if lg is None:
            return np.full(grid.size, np.nan)
        lat, grd = lg
        g = lat.grid
    else:
        g = grid
        grd = X.Grid(1.0, slot_start(feed.u(grid)))
    v = np.asarray(X.evaluate(comp.node, _resolver(feed, g, comp.id), grd), dtype=np.float64)
    return lat.at(v, grid) if lat is not None else v


# ---------------------------------------------------------------------------------------------------------- definitions
def _calls(node):
    if node.kind == "call":
        yield node.name
    for a in node.args:
        yield from _calls(a)


def clean(spec: dict) -> dict:
    """The definition normalised (and validated as far as its own fields go). Raises CompositeError."""
    X = _x()
    if not isinstance(spec, dict):
        raise CompositeError("a composite is an object with an id, a name and an expression")
    name = str(spec.get("name") or "").strip()
    if not name:
        raise CompositeError("give the composite a name")
    cid = str(spec.get("id") or "").strip() or re.sub(r"_+", "_", re.sub(r"[^a-z0-9]+", "_", name.lower())).strip("_")
    if cid and not cid[0].isalpha():
        cid = "c_" + cid
    cid = cid[:40]
    if not _ID.match(cid):
        raise CompositeError(f"id '{cid}' must be lower_snake_case, start with a letter, at most 40 characters")
    if cid in X.BUILTINS or cid in X.FUNCS:
        raise CompositeError(f"id '{cid}' is a builtin or a function name; choose another")
    text = str(spec.get("expr") or "").strip()
    if not text:
        raise CompositeError("write an expression, e.g. rz(kalman_intensity, 1800) * touch_share")
    pane = spec.get("pane") or "sub"
    if pane not in PANES:
        raise CompositeError(f"pane must be one of {PANES}")
    try:
        step = float(spec.get("step_s", 5.0))
    except (TypeError, ValueError):
        raise CompositeError("step_s must be a number of seconds") from None
    if not (MIN_STEP_S <= step <= MAX_STEP_S):
        raise CompositeError(f"step_s must be between {MIN_STEP_S:g} and {MAX_STEP_S:g} seconds")
    color = str(spec.get("color") or "#e0a526")
    if not _COLOR.match(color):
        raise CompositeError(f"colour {color!r} is not #rrggbb")
    levels = []
    for v in spec.get("levels") or []:
        try:
            f = float(v)
        except (TypeError, ValueError):
            raise CompositeError(f"level {v!r} is not a number") from None
        if not np.isfinite(f):
            raise CompositeError("levels must be finite numbers")
        levels.append(f)
    return {"id": cid, "name": name[:80], "expr": text, "pane": pane, "unit": str(spec.get("unit") or "")[:20], "color": color, "step_s": step,
            "levels": levels, "doc": str(spec.get("doc") or "")[:300]}


def build(spec: dict, known=None) -> Composite:
    """A Composite from a definition. Checks the expression against the indicators loaded now (`known`: id -> Indicator, default the registry plus
    the composites in `PATH` being built). Raises CompositeError with a message that says what to fix. Does not register it or self-test it."""
    X = _x()
    d = clean(spec)
    try:
        node = X.parse(d["expr"])
    except X.ExprError as e:
        raise CompositeError(str(e)) from None
    bad = sorted({c for c in _calls(node) if c in X.HINDSIGHT})
    if bad:
        raise CompositeError(f"{', '.join(bad)}() reads the future or the whole day, so it cannot be part of an indicator (use rz / rpct for a causal normalisation)")
    refs = list(node.refs())
    if not refs:
        raise CompositeError("the expression uses no indicator or price; start from one, e.g. kalman_intensity or touch_share")
    reg = known if known is not None else _registry_snapshot()
    back, deps = 0, []
    for r in refs:
        pd = dict(r.params)
        if "lag" in pd:
            raise CompositeError(f"{r.name}{{lag=...}}: the latency belongs to the composite (set Lag on it in the menu), not to a component")
        if r.name in X.BUILTINS:
            if r.output or pd:
                raise CompositeError(f"'{r.name}' is a builtin; it takes no output or parameters")
            continue
        if r.name == d["id"]:
            raise CompositeError("a composite cannot use itself")
        ind = reg.get(r.name)
        if ind is None:
            near = ", ".join(sorted(k for k in reg if r.name[:3] in k)[:6]) or "see the Indicators menu for the ids"
            raise CompositeError(f"unknown indicator '{r.name}' ({near})")
        keys = [o.key for o in ind.outputs if ind.heatmap is None or o.key != ind.heatmap.key]
        if r.output and r.output not in keys:
            raise CompositeError(f"{r.name} has no output '{r.output}' (it has: {', '.join(keys)})")
        have = {q.key for q in ind.params}
        for k in pd:
            if k not in have:
                raise CompositeError(f"{r.name} has no parameter '{k}' (it has: {', '.join(sorted(have)) or 'none'})")
        back = max(back, ind.sessions_back)
        if r.name not in deps:
            deps.append(r.name)
    if _reaches(d["id"], deps, reg):
        raise CompositeError(f"'{d['id']}' would depend on itself through the composites it uses")
    windowed = any(c in X.WINDOWED for c in _calls(node))
    c = Composite(d, node, tuple(deps), windowed, id=d["id"], name=d["name"], pane=d["pane"], unit=d["unit"], color=d["color"], levels=tuple(d["levels"]),
                  doc=d["doc"] or f"{d['expr']}  (composite)", outputs=(Output("value", d["name"]),), sessions_back=back, category=CATEGORY,
                  selftest="light", halts="blank")
    c._file = "composites"
    return c


def _reaches(target: str, deps, reg) -> bool:
    seen, stack = set(), list(deps)
    while stack:
        n = stack.pop()
        if n == target:
            return True
        if n in seen:
            continue
        seen.add(n)
        ind = reg.get(n)
        if isinstance(ind, Composite):
            stack += list(ind.deps)
    return False


def _registry_snapshot() -> dict:
    from . import _registry
    return dict(_registry)


# ---------------------------------------------------------------------------------------------------------- the file
def read() -> dict:
    with _LOCK:
        try:
            d = json.loads(Path(PATH).read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except Exception:                                                     # noqa: BLE001  (missing or unreadable: no composites)
            return {}


def signature():
    try:
        s = os.stat(PATH)
        return (s.st_mtime_ns, s.st_size)
    except OSError:
        return None


def _write(d: dict) -> None:
    Path(PATH).parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(PATH).with_suffix(".tmp")
    tmp.write_text(json.dumps(d, indent=1), encoding="utf-8")
    os.replace(tmp, PATH)


def check(spec: dict) -> tuple[Composite | None, list[str]]:
    """Build and self-test a definition against the registry as it is now: (composite, []) when it can be saved, else (None, [messages])."""
    from . import _selftest
    try:
        c = build(spec)
    except CompositeError as e:
        return None, [str(e)]
    from . import _registry
    other = _registry.get(c.id)
    if other is not None and not isinstance(other, Composite):
        return None, [f"id '{c.id}' is already a plug-in ({other._file}.py); choose another"]
    fails, _ = _selftest.check(c)
    return (None, fails) if fails else (c, [])


def save(spec: dict) -> Composite:
    """Validate, self-test and store a definition (new, or replacing the one with the same id). Raises CompositeError with the reasons."""
    from . import adopt_composite, refresh
    refresh()                                                             # pick up anything changed outside first
    c, fails = check(spec)
    if c is None:
        raise CompositeError("\n".join(fails))
    with _LOCK:
        d = read()
        d[c.id] = {**c.definition, "saved": time.strftime("%Y-%m-%dT%H:%M:%S")}
        _write(d)
    adopt_composite(c)                                                    # offered now, without rebuilding (and re-testing) the others
    return c


def users_of(cid: str) -> list[str]:
    """Composites in the file whose expression mentions `cid` as an indicator."""
    X = _x()
    out = []
    for k, v in read().items():
        try:
            if k != cid and any(r.name == cid for r in X.parse(v.get("expr", "")).refs()):
                out.append(k)
        except Exception:                                                     # noqa: BLE001
            continue
    return out


def delete(cid: str) -> bool:
    from . import forget_composite, refresh
    refresh()
    users = users_of(cid)
    if users:
        raise CompositeError(f"'{cid}' is used by {', '.join(users)}; change or delete those first")
    with _LOCK:
        d = read()
        if cid not in d:
            return False
        del d[cid]
        _write(d)
    forget_composite(cid)
    return True


def load_all(known: dict) -> tuple[dict, dict]:
    """Build every saved definition against `known` (the plug-ins; composites join it as they succeed, so one may use another regardless of file order).
    Returns ({id: Composite}, {id: message}) for the ones that built and the ones that did not. Self-testing is done by the caller."""
    defs = read()
    built: dict = {}
    errors: dict = {}
    pending = dict(defs)
    reg = dict(known)
    for _ in range(len(pending) + 1):
        progress = False
        for cid, d in list(pending.items()):
            try:
                c = build({**d, "id": cid}, reg)
            except CompositeError as e:
                errors[cid] = str(e)
                continue
            built[cid] = reg[cid] = c
            pending.pop(cid)
            errors.pop(cid, None)
            progress = True
        if not progress or not pending:
            break
    for cid in pending:
        errors.setdefault(cid, "could not be built")
    return built, errors


# ---------------------------------------------------------------------------------------------------------- documentation (the popup)
GUIDE = [
    ("What a composite is", [
        "A composite is an indicator you define by writing an expression over other indicators, instead of writing a Python plug-in. It is saved, and from then on it is offered like any other indicator: in the chart's Indicators menu, on the Relate page, in regimes, and inside other composites.",
        "Open Indicators ▾ → ＋ New composite…, give it a name, write the expression, press Check, then Save. Check runs the same load-time self-test every plug-in passes (look-ahead, zoom, lag, view, halts) without saving; Save does it again and stores the definition in `user/composites.json` (git-ignored).",
    ]),
    ("Writing an expression", [
        "Name an indicator by its id: `touch_share`. If it has several outputs pick one with a dot: `kalman_intensity.ref`; without one you get its first output. Override parameters in braces: `trades_per_min{window_s=30}`, `rsi_bars{period=7}` (a number or a word; the Indicators tab lists the parameters and defaults).",
        "Builtins `price` (last print), `mid` (quote midpoint), `spread_bps` and `tod` (hours since 04:00) can be used beside indicators. Numbers, `+ - * /`, brackets and the functions in the Functions tab complete the language. A blank (no value yet, a halt, a warming-up window) stays blank through every operation, and a division by zero is blank.",
        "The same language is used for the axes on the Relate page, so an expression that works there works here, except for the functions that read the future (`fwd`, `z`, `rank`), which a composite refuses.",
    ]),
    ("Windows: seconds or ticks", [
        "The functions with a window (`roll`, `rollstd`, `rz`, `rpct`, `ema`, `lag`, `diff`, `ret`) take it in seconds: `roll(x, 60)` is the mean over the last minute.",
        "Put a `t` after the number and the window is counted in TICKS (prints) instead: `roll(x, 500t)` is the mean over the last 500 prints, `rz(x, 2000t)` the z-score among them, `ema(x, 100t)` an average whose half-life is 100 prints, `lag(x, 50t)` the value 50 prints ago.",
        "A tick window is resolved on the composite's grid: it covers the grid points since the N-th last print, so on a busy tape it is short in time and on a quiet tape long. It is blank until the session has N prints, and (for the standard deviation, z-score and percentile) where the window holds fewer than two grid points; a shorter Step gives a finer tick window. Prints are counted up to each point minus the pipeline lag, per session, and the tape with halts removed, so it is as causal as the seconds form.",
        "Ticks are only accepted as the window argument: `roll(x, 500t)` is fine, `x + 5t` and `fwd(x, 5t)` are refused. The Relate page's regimes have the same choice (the unit next to the window of a z-score or percentile condition).",
    ]),
    ("Gates and combinations", [
        "`gt(a, b)` and `lt(a, b)` give 1 where the condition holds and 0 where it does not, so multiplying by one switches a value on and off: `gt(rz(kalman_intensity, 1800), 1.5) * touch_share` is the touch share, but only while the intensity is more than 1.5 standard deviations above its trailing 30-minute average (0 otherwise; blank while either side is blank). `min` and `max` cap a value: `min(hawkes_excitation, 10)`.",
        "A composite may use another composite; a loop (A uses B uses A) is refused, as is a composite that uses itself. A composite cannot be deleted while another one uses it.",
    ]),
    ("How it stays causal", [
        "Everything is computed from data stamped at least the pipeline lag before each time, the same as the components. The chart's Lag setting applies to the composite as a whole, so a component cannot be given its own lag (`{lag=…}` is refused).",
        "An expression with no window function is evaluated point by point at the times the chart asks for: its value is exactly the arithmetic of its components' values. One with a window function is evaluated on a fixed grid every Step seconds (default 5, 1 to 60) from each session's 04:00, the window functions look back over those grid points, and the value at any time is that of the last grid point at or before it. So it never depends on the zoom, at the price of being up to one Step stale. Use a smaller Step for finer windows; a larger one is cheaper.",
        "Components are blank inside trading halts, and a `ret` or `diff` whose window touches a halt is blank. Components that need earlier sessions (some use the prior day) make the composite read them too.",
    ]),
    ("What is refused, and why", [
        "`fwd`, `z`, `rank` (they use data after the time they are stamped, or the whole day); a window in ticks anywhere but a window; `{lag=…}` on a component; an unknown indicator, output or parameter; a loop; an id that is a builtin, a function or an existing plug-in; an expression with no indicator or price in it; and anything the self-test catches (a value that changes when later data is removed, depends on the zoom, or on which earlier sessions are loaded). The message says which.",
        "A composite has one output line, drawn in its own pane or over the price (the Pane setting), with optional reference Levels. It does not mark crossings on the price chart.",
    ]),
    ("Where the numbers go", [
        "On the chart, a composite is added from the menu like any indicator (colour, lag and pane settings apply). On the Relate page it is an indicator id you can use on any axis, in a regression, or in a regime. The definitions live in `user/composites.json`; editing a definition (✎) replaces it under the same id, and anything already using that id picks up the new expression.",
    ]),
]

BUILTIN_DOCS = {"price": "the last print's price", "mid": "the quote midpoint of the last valid quote", "spread_bps": "the quoted spread in basis points of the mid (last valid quote)",
                "tod": "time of day in hours since 04:00 ET"}

EXAMPLES = [
    ("Touch share over the last 200 prints", "ema(touch_share, 200t)", "How often prints trade at the bid or ask, averaged over a fixed number of prints instead of a fixed time."),
    ("Intensity z-score, 30 minutes", "rz(kalman_intensity, 1800)", "How unusual the current print intensity is against the last half hour of itself."),
    ("Intensity z-score, last 2,000 prints", "rz(kalman_intensity, 2000t)", "The same, but over a fixed number of prints: the window shrinks in time when the tape is busy."),
    ("Touch share during a burst", "gt(rz(kalman_intensity, 1800), 1.5) * touch_share", "The touch share while the intensity z-score is above 1.5, and 0 otherwise."),
    ("Spread against its own 10-minute average", "effective_spread / roll(effective_spread, 600)", "Above 1 when trading is costlier than it has recently been."),
    ("Return over the last 100 prints (bp)", "ret(price, 100t) * 1e4", "A burst-scale momentum measured in prints, blank across a halt."),
    ("Where the intensity sits in the last hour", "rpct(kalman_intensity, 3600)", "0 to 1: its trailing percentile rank (a causal alternative to a whole-day rank)."),
    ("Excitation, capped", "min(hawkes_excitation, 10)", "The Hawkes excitation with the spikes cut at 10, for a readable scale."),
]


def _long_doc(ind) -> str:
    import sys
    mod = sys.modules.get(f"{__package__}.{ind._file}") if ind._file and ind._file != "composites" else None
    text = (mod.__doc__ or "").strip() if mod else ""
    paras = [" ".join(p.split()) for p in re.split(r"\n\s*\n", text) if p.strip()]          # the source wraps lines; the popup wraps to its own width
    return "\n\n".join(paras)[:1800]


def docs() -> dict:
    """Everything the documentation popup shows: the guide, the functions and builtins, runnable examples, and every indicator that can be a building block."""
    X = _x()
    from . import all_indicators
    inds = []
    for ind in all_indicators():
        heat = ind.heatmap.key if ind.heatmap is not None else None
        d = {"id": ind.id, "name": ind.name, "category": ind.category, "pane": ind.pane, "unit": ind.unit, "doc": ind.doc, "long": _long_doc(ind),
             "outputs": [{"key": o.key, "label": o.label or ind.name} for o in ind.outputs if o.key != heat], "sessions_back": ind.sessions_back,
             "params": [{"key": q.key, "label": q.label, "default": q.default, "kind": q.kind, "min": q.min, "max": q.max, "options": [list(o) for o in q.options], "doc": q.doc}
                        for q in ind.params],
             "composite": None}
        if isinstance(ind, Composite):
            d["composite"] = {"expr": ind.definition["expr"], "deps": list(ind.deps), "step_s": ind.definition["step_s"], "windowed": ind.windowed}
        inds.append(d)
    return {"guide": [{"title": t, "paragraphs": ps} for t, ps in GUIDE],
            "functions": [{"name": k, "sig": v[0], "causal": v[1], "doc": v[2], "windowed": k in X.WINDOWED} for k, v in X.FUNC_DOCS.items()],
            "builtins": [{"name": b, "doc": BUILTIN_DOCS.get(b, "")} for b in X.BUILTINS],
            "examples": [{"title": t, "expr": e, "note": n} for t, e, n in EXAMPLES],
            "indicators": inds}
