"""The indicator plug-in interface. Everything a plug-in needs is importable from here:

    from .base import indicator, Indicator, Number, Int, Choice, Toggle, Output, S, MIN, H, RTH_OPEN, RTH_CLOSE

A plug-in is one `.py` file in this folder (name not starting with `_`). Every Indicator object at module level is registered, so
the shortest plug-in is a decorated function:

    @indicator(id="vwap_rth", name="VWAP since 09:30", pane="price", unit="$")
    def compute(feed, grid, p):
        return feed.trades.mean("price", grid, since=RTH_OPEN, weights="size")

`compute(feed, grid, p)` gets a Feed (see `_feed.py`: `feed.trades`, `feed.quotes`, their helpers, `bars`), the grid of times
(float64 ms since 04:00 ET of the event day, the chart axis) and the resolved parameters, and returns one float per grid time (NaN
where undefined), or a dict {output key: array} when it declares several `outputs`.

No look-ahead, by construction AND by test:
* In Replay the Feed is cut at the clock minus the lag: later rows are not in any array. Every array is read-only.
* Every helper answers from rows stamped at or before u = g - lag, session-local by default.
* When a file is loaded (and whenever it changes) the loader self-tests every indicator in it on synthetic sessions (`_selftest.py`):
  look-ahead (cut vs uncut), zoom (fine vs coarse grid), lag (value at g with lag L == value at g - L without), view (which earlier
  sessions are loaded), empty and one-row days, determinism, output shape. An indicator that fails is not offered; the Indicators
  menu shows why. `python -m Terminal.replay_terminal.indicators check ID` prints the same report plus a run on a real day.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

import numpy as np

from ._feed import (DAY_MS, EULER_GAMMA, H, HG_NEFF_COEF, HG_NORM, LN10, MIN, MIN_HALF_LIFE_MS, RTH_CLOSE, RTH_OPEN, S, Bars, Feed,  # noqa: F401
                    Lattice, Stream, slot_start)  # (re-exported)

KINDS = ("number", "int", "select", "bool")
PANES = ("price", "sub")
STYLES = ("line", "step", "histogram", "dots", "scale")
_ID = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
_KEY = re.compile(r"^[a-z_][a-z0-9_]{0,39}$")
_COLOR = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
_TRUE, _FALSE = {"1", "true", "on", "yes"}, {"0", "false", "off", "no"}


class IndicatorError(Exception):
    """A plug-in did something the interface does not allow (wrong output shape, unknown output key...)."""


# ---------------------------------------------------------------------------------------------------------- parameters
@dataclass(frozen=True)
class Param:
    key: str
    label: str
    default: float | int | str | bool
    kind: str = "number"                 # 'number' | 'int' | 'select' | 'bool'
    min: float | None = None
    max: float | None = None
    options: tuple = ()                  # for 'select': ((value, label), ...)
    step: float | None = None
    doc: str = ""

    def coerce(self, raw):
        """Validated value (the default when raw is missing or invalid): clamped numbers, one of the options, a real bool."""
        if raw is None or raw == "":
            return self.default
        if self.kind == "select":
            allowed = {str(v) for v, _ in self.options}
            return str(raw) if str(raw) in allowed else self.default
        if self.kind == "bool":
            if isinstance(raw, bool):
                return raw
            s = str(raw).strip().lower()
            return True if s in _TRUE else False if s in _FALSE else self.default
        try:
            x = float(raw)
        except (TypeError, ValueError):
            return self.default
        if not math.isfinite(x):
            return self.default
        if self.min is not None:
            x = max(self.min, x)
        if self.max is not None:
            x = min(self.max, x)
        return int(round(x)) if self.kind == "int" else x

    def problems(self) -> list[str]:
        out = []
        if not _KEY.match(self.key or ""):
            out.append(f"param key '{self.key}' must be lower_snake_case")
        if self.kind not in KINDS:
            out.append(f"param '{self.key}': kind must be one of {KINDS}")
        if self.kind == "select" and not self.options:
            out.append(f"param '{self.key}': a select needs options")
        if self.min is not None and self.max is not None and self.min > self.max:
            out.append(f"param '{self.key}': min > max")
        if self.kind in KINDS and self.coerce(self.default) != self.default:
            out.append(f"param '{self.key}': default {self.default!r} is not a valid value (it would become {self.coerce(self.default)!r})")
        return out

    def spec(self) -> dict:
        return {"key": self.key, "label": self.label, "default": self.default, "kind": self.kind, "min": self.min, "max": self.max,
                "step": self.step, "doc": self.doc, "options": [list(o) for o in self.options]}


def Number(key, label, default, min=None, max=None, step=None, doc=""):            # noqa: N802  (reads like a type in a plug-in)
    """A real-valued parameter, clamped to [min, max]."""
    return Param(key, label, float(default), "number", min, max, (), step, doc)


def Int(key, label, default, min=None, max=None, doc=""):                           # noqa: N802
    """A whole-number parameter, rounded and clamped."""
    return Param(key, label, int(default), "int", min, max, (), 1, doc)


def Choice(key, label, default, options, doc=""):                                   # noqa: N802
    """One of several values. options: ["a", "b"] or [("a", "label A"), ("b", "label B")]."""
    opts = tuple((str(o), str(o)) if not isinstance(o, (tuple, list)) else (str(o[0]), str(o[1])) for o in options)
    return Param(key, label, str(default), "select", None, None, opts, None, doc)


def Toggle(key, label, default=False, doc=""):                                      # noqa: N802
    """On / off."""
    return Param(key, label, bool(default), "bool", None, None, (), None, doc)


# ---------------------------------------------------------------------------------------------------------- outputs
@dataclass(frozen=True)
class Output:
    """One line an indicator draws. style: line | step | histogram | dots. color None = the indicator's colour (shaded per line)."""
    key: str
    label: str = ""
    color: str | None = None
    style: str = "line"
    dash: bool = False
    width: float = 1.5

    def problems(self) -> list[str]:
        out = []
        if not _KEY.match(self.key or ""):
            out.append(f"output key '{self.key}' must be lower_snake_case")
        if self.style not in STYLES:
            out.append(f"output '{self.key}': style must be one of {STYLES}")
        if self.color is not None and not _COLOR.match(self.color):
            out.append(f"output '{self.key}': colour {self.color!r} is not #rgb or #rrggbb")
        if not (0.5 <= float(self.width) <= 6):
            out.append(f"output '{self.key}': width must be in [0.5, 6]")
        return out


@dataclass(frozen=True)
class HeatMap:
    """An output that is a 2-D field drawn as a colour map in the indicator's pane: compute() returns, under `key`, an array of shape
    (len(grid), rows). `axis(p)` gives the value of each row (ascending, e.g. kernel widths in seconds; log-spaced when `log`), `scale(p)` the colour
    range as (vmin, vmax, palette 'seq' | 'div', label). `weight`: the pane's height relative to an ordinary sub-pane. Other outputs of the indicator
    are drawn over it as lines; an Output with style 'scale' is in the row axis' units (e.g. the resolution floor, in seconds)."""
    key: str
    axis: object
    scale: object
    unit: str = ""
    log: bool = True
    weight: float = 2.5


@dataclass(frozen=True)
class Overlay:
    """What an indicator marks ON THE PRICE CHART (not only in its own pane), derived from one of its outputs:
      op 'above' / 'below'  shade the price pane over every stretch where the output is above / below `level`
      op 'up' / 'down'      put a triangle at the price of each moment the output crosses `level` upward / downward
    `label` names it (tooltip and legend); `color` None = the output's colour. `level` is the default: the user can change it per indicator in the menu
    (a display threshold, not a fitted one). Computed in the page from the values the indicator already returned, so it can never see past the clock."""
    output: str
    op: str
    level: float
    label: str = ""
    color: str | None = None

    def problems(self, keys) -> list[str]:
        out = []
        if self.output not in keys:
            out.append(f"overlay on '{self.output}': no such output")
        if self.op not in OVERLAY_OPS:
            out.append(f"overlay op must be one of {OVERLAY_OPS}")
        if not isinstance(self.level, (int, float)) or not math.isfinite(self.level):
            out.append("overlay level must be a finite number")
        if self.color is not None and not _COLOR.match(self.color):
            out.append(f"overlay colour {self.color!r} is not #rgb or #rrggbb")
        return out


OVERLAY_OPS = ("above", "below", "up", "down")


# ---------------------------------------------------------------------------------------------------------- indicator
class Indicator:
    """An indicator. Subclass it and implement `compute`, instantiate it with `compute=fn`, or use the `@indicator` decorator.

    id            lower_snake_case, unique across the folder
    name, doc     shown in the menu (doc: the tooltip; first paragraph of the function's docstring when using @indicator)
    pane          'price' (drawn over the prices, in price units) | 'sub' (its own pane under the chart)
    unit          shown next to the value
    color         default colour (#rrggbb)
    params        (Number / Int / Choice / Toggle, ...)
    outputs       (Output, ...): several lines; compute then returns {key: array}. Default: one line.
    levels        reference values drawn as faint horizontal lines in a sub-pane (e.g. (30, 70))
    fills         ((upper_key, lower_key), ...): shade between two outputs (bands)
    y_range       (lo, hi) fixed sub-pane scale; None = fit what is in view
    zero_based    sub-pane scale starts at 0 (None = automatic: counts and rates do)
    sessions_back extra earlier sessions to load, for an indicator that reads across sessions (session_local=False)
    category      groups the menu
    selftest      'full' (default) or 'light': a costly plug-in is self-tested with its default parameters only
    overlays      (Overlay, ...): what the indicator marks on the price chart (shaded stretches, crossing markers); see Overlay
    profile       fn(feed, grid_time, params) -> dict | None: a distribution over PRICE as of the last grid time (the right edge of the view, the clock in Replay), drawn
                  on the price chart as bars at the right edge (volume profile). Must use only rows at or before grid_time - lag; the self-test checks it.
    halts         'blank' (default): the value is blank at every time inside a known trading halt (and every duration the helpers measure
                  skips halts, see feed.active); 'show': the plug-in draws through halts itself (e.g. the LULD bands)
    """

    def __init__(self, id, name, pane="sub", unit="", color="#e0a526", params=(), doc="", outputs=(), levels=(), fills=(),
                 y_range=None, zero_based=None, sessions_back=0, category="", compute=None, selftest="full", selftest_params=None, heatmap=None,
                 halts="blank", overlays=(), profile=None):
        self.id, self.name, self.pane, self.unit, self.color = id, name, pane, unit, color
        self.params, self.doc = tuple(params), doc
        self.outputs = tuple(outputs) or (Output("value", name),)
        self.levels, self.fills = tuple(levels), tuple(tuple(f) for f in fills)
        self.y_range, self.zero_based, self.sessions_back = (tuple(y_range) if y_range is not None else None), zero_based, int(sessions_back)
        self.category = category
        self.selftest = selftest                      # 'light': the load-time self-test tries only the default parameters (for a costly plug-in)
        self.selftest_params = dict(selftest_params or {})      # 'light' only: parameter values the self-test uses instead of the defaults (a cheaper configuration)
        self.heatmap = heatmap
        self.halts = halts
        self.overlays = tuple(overlays)
        self.profile = profile
        self._fn = compute
        self._file = None
        self.version = 0

    def __repr__(self):
        return f"<Indicator {self.id} ({self.name}) pane={self.pane}>"

    def compute(self, feed: Feed, grid: np.ndarray, p: dict):
        if self._fn is None:
            raise NotImplementedError(f"{self.id}: implement compute(feed, grid, p) or pass compute=")
        return self._fn(feed, grid, p)

    # ------------------------------------------------------------------ checks and evaluation
    def problems(self) -> list[str]:
        """Definition errors (empty when the indicator is well formed)."""
        out = []
        if not isinstance(self.id, str) or not _ID.match(self.id):
            out.append(f"id {self.id!r} must be lower_snake_case, start with a letter, at most 40 characters")
        if not self.name or not isinstance(self.name, str):
            out.append("name is empty")
        if self.pane not in PANES:
            out.append(f"pane must be one of {PANES}")
        if not isinstance(self.color, str) or not _COLOR.match(self.color):
            out.append(f"colour {self.color!r} is not #rgb or #rrggbb")
        keys = [q.key for q in self.params]
        if len(set(keys)) != len(keys):
            out.append("two params share a key")
        for q in self.params:
            out += q.problems() if isinstance(q, Param) else [f"params must be Param objects (got {type(q).__name__})"]
        oks = [o.key for o in self.outputs if isinstance(o, Output)]
        if len(oks) != len(self.outputs):
            out.append("outputs must be Output objects")
        if len(set(oks)) != len(oks):
            out.append("two outputs share a key")
        for o in self.outputs:
            if isinstance(o, Output):
                out += o.problems()
        for f in self.fills:
            if len(f) != 2 or any(k not in oks for k in f):
                out.append(f"fill {f!r} must name two outputs")
        if any(not isinstance(v, (int, float)) or not math.isfinite(v) for v in self.levels):
            out.append("levels must be finite numbers")
        if self.y_range is not None and (len(self.y_range) != 2 or not all(math.isfinite(float(v)) for v in self.y_range) or self.y_range[0] >= self.y_range[1]):
            out.append("y_range must be (lo, hi) with lo < hi")
        if self.heatmap is not None:
            if not isinstance(self.heatmap, HeatMap) or self.heatmap.key not in oks:
                out.append("heatmap must be a HeatMap whose key is one of the outputs")
            elif oks[0] == self.heatmap.key:
                out.append("the first output must be an ordinary line (the heat map cannot be the first output)")
            if self.pane != "sub":
                out.append("a heat map needs pane='sub'")
        if self.selftest not in ("full", "light"):
            out.append("selftest must be 'full' or 'light'")
        if self.halts not in ("blank", "show"):
            out.append("halts must be 'blank' or 'show'")
        for ov in self.overlays:
            out += ov.problems(oks) if isinstance(ov, Overlay) else ["overlays must be Overlay objects"]
        if not 0 <= self.sessions_back <= 3:
            out.append("sessions_back must be 0..3")
        if type(self).compute is Indicator.compute and self._fn is None:
            out.append("no compute: implement compute(feed, grid, p) or pass compute=")
        return out

    def resolve(self, raw: dict | None) -> dict:
        return {q.key: q.coerce((raw or {}).get(q.key)) for q in self.params}

    def evaluate(self, feed: Feed, grid: np.ndarray, p: dict) -> dict[str, np.ndarray]:
        """compute(), normalised: {output key: float64 array of len(grid)}, +-inf -> NaN. Raises IndicatorError on a malformed result."""
        g = np.asarray(grid, dtype=np.float64)
        r = self.compute(feed, g, p)
        keys = [o.key for o in self.outputs]
        if isinstance(r, dict):
            missing, extra = [k for k in keys if k not in r], [k for k in r if k not in keys]
            if missing or extra:
                raise IndicatorError(f"{self.id}: compute() returned keys {sorted(r)}; the declared outputs are {keys}")
        elif isinstance(r, tuple) and len(keys) > 1:
            if len(r) != len(keys):
                raise IndicatorError(f"{self.id}: compute() returned {len(r)} arrays for {len(keys)} outputs")
            r = dict(zip(keys, r))
        else:
            if len(keys) != 1:
                raise IndicatorError(f"{self.id}: compute() returned one array but {len(keys)} outputs are declared; return {{key: array}}")
            r = {keys[0]: r}
        out = {}
        for k in keys:
            try:
                a = np.array(r[k], dtype=np.float64)                 # a copy: never hand back a read-only view of the feed
            except (TypeError, ValueError) as e:
                raise IndicatorError(f"{self.id}: output '{k}' is not numeric ({e})") from None
            if self.heatmap is not None and k == self.heatmap.key:
                rows = len(np.asarray(self.heatmap.axis(p)))
                if a.shape != (g.size, rows):
                    raise IndicatorError(f"{self.id}: heat map '{k}' has shape {a.shape}, expected {(g.size, rows)} (one row of values per grid time, one column per axis value)")
            elif a.shape != g.shape:
                raise IndicatorError(f"{self.id}: output '{k}' has shape {a.shape}, expected {g.shape} (one value per grid time)")
            a[~np.isfinite(a)] = np.nan
            out[k] = a
        return out

    def spec(self) -> dict:
        shades = _shades(self.color, len(self.outputs))
        return {"id": self.id, "name": self.name, "pane": self.pane, "unit": self.unit, "color": self.color, "doc": self.doc,
                "category": self.category, "file": self._file, "version": self.version,
                "params": [q.spec() for q in self.params],
                "outputs": [{"key": o.key, "label": o.label or (self.name if len(self.outputs) == 1 else o.key), "color": o.color or shades[i],
                             "style": o.style, "dash": o.dash, "width": o.width} for i, o in enumerate(self.outputs)],
                "levels": list(self.levels), "fills": [list(f) for f in self.fills], "y_range": list(self.y_range) if self.y_range else None,
                "zero_based": self.zero_based, "sessions_back": self.sessions_back, "halts": self.halts,
                "profile": self.profile is not None, "reads": getattr(self, "reads", None),
                "overlays": [{"output": o.output, "op": o.op, "level": o.level, "label": o.label, "color": o.color} for o in self.overlays],
                "heatmap": None if self.heatmap is None else {"key": self.heatmap.key, "unit": self.heatmap.unit, "log": self.heatmap.log, "weight": self.heatmap.weight}}


def _shades(color: str, n: int) -> list[str]:
    """n colours from one: the first is the colour itself, the rest step lighter / darker so the lines of one indicator stay a family."""
    c = color.lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    rgb = [int(c[i:i + 2], 16) for i in (0, 2, 4)]
    out = []
    for i in range(n):
        f = 0.0 if i == 0 else (0.45 if i % 2 else -0.35) * (1 + (i - 1) // 2) / (1 + (n - 1) // 2)
        mix = [round(v + (255 - v) * f) if f > 0 else round(v * (1 + f)) for v in rgb]
        out.append("#" + "".join(f"{max(0, min(255, v)):02x}" for v in mix))
    return out


def indicator(**kw):
    """Decorator: turns `def compute(feed, grid, p)` into a registered Indicator. Takes the Indicator arguments; `doc` defaults to the
    first paragraph of the function's docstring."""
    def wrap(fn):
        if "doc" not in kw:
            kw["doc"] = " ".join((fn.__doc__ or "").strip().split("\n\n")[0].split())
        return Indicator(compute=fn, **kw)
    return wrap
