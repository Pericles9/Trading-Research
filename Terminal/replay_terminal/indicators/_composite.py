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


def _evaluate(comp: Composite, feed, grid: np.ndarray) -> np.ndarray:
    X = _x()
    if grid.size == 0:
        return np.zeros(0)
    lat = None
    if comp.windowed:
        lat = feed.lattice(comp.definition["step_s"] * 1000.0, for_grid=grid)
        k = int(np.searchsorted(lat.u, float(np.max(feed.u(grid))), "right"))          # causal: nothing past the last requested time is needed
        lat.u, lat.grid, lat.slot, lat.active = lat.u[:k], lat.grid[:k], lat.slot[:k], lat.active[:k]
        if not lat.u.size:
            return np.full(grid.size, np.nan)
        g = lat.grid
        grd = X.Grid(float(comp.definition["step_s"]), lat.slot, {"halt": ~lat.active})
    else:
        g = grid
        grd = X.Grid(1.0, slot_start(feed.u(grid)))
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
            raise X.ExprError(f"{comp.id}: '{n}' is not an indicator that is loaded now")
        key = (n, tuple(sorted(ref.params)))
        if key not in memo:
            memo[key] = _blank(ind, ind.evaluate(feed, g, ind.resolve(dict(ref.params))), feed, g)
        out = memo[key]
        k = ref.output or ind.outputs[0].key
        if k not in out or np.ndim(out[k]) != 1:
            raise X.ExprError(f"{comp.id}: {n} has no line output '{k}'")
        return out[k]
    v = np.asarray(X.evaluate(comp.node, resolve, grd), dtype=np.float64)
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
