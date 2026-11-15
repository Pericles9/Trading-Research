"""The data layer of the relationship plots: evaluate expressions (expr.py) on a common time grid, per event, and pool them into one table.

A `Dataset` holds one indicator `Source` per event (built once). `Dataset.table(...)` evaluates the expressions you ask for on a regular grid of the event day
(default every 10 s), keeps the rows where all of them are finite (and reports how many it dropped and why), and returns a `Table`: columns, the event each row belongs to,
its time and session phase, plus the facts the captions need (which expressions use hindsight, what was dropped). The indicators are computed by the SAME engine the terminal
uses (`indicators.run`: causal, halts blanked, the pipeline lag applied), so a value here is the value on the chart.

Nothing in this module draws or fits; views (views.py) and statistics (fits.py) take a Table."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .. import indicators as IND
from ..indicators._feed import DAY_MS, H, RTH_CLOSE, RTH_OPEN, slot_start
from . import expr as X

PHASES = {"all": (0.0, DAY_MS), "pre": (0.0, RTH_OPEN), "rth": (RTH_OPEN, RTH_CLOSE), "post": (RTH_CLOSE, DAY_MS)}


@dataclass
class Table:
    """Rows are grid points that are complete for every requested expression (pairwise-complete across the whole request)."""
    cols: dict                                   # canonical expression -> 1-D array
    event: np.ndarray                            # event index per row
    event_names: list
    t_ms: np.ndarray                             # axis time (ms after 04:00 of the event day)
    phase: np.ndarray                            # 'pre' | 'rth' | 'post' per row
    n_grid: int                                  # grid points before any dropping
    dropped: dict                                # reason -> rows
    hindsight: list                              # expressions that use data after their own time stamp
    step_s: float
    labels: dict = field(default_factory=dict)   # canonical expression -> display label
    session: str = "all"
    lag_ms: float = 0.0
    meta: dict = field(default_factory=dict)

    def __len__(self):
        return int(self.event.size)

    def __getitem__(self, k):
        return self.cols[k]

    def mask(self, m) -> "Table":
        m = np.asarray(m, bool)
        return Table({k: v[m] for k, v in self.cols.items()}, self.event[m], self.event_names, self.t_ms[m], self.phase[m], self.n_grid, self.dropped, self.hindsight,
                     self.step_s, self.labels, self.session, self.lag_ms, self.meta)

    def n_events(self) -> int:
        return int(np.unique(self.event).size)

    def sess_id(self) -> np.ndarray:
        return self.event                       # one session per event on this grid


class Dataset:
    """Indicator values and builtins for a set of events on a common grid. Build it from sources already in memory (`Dataset(sources)`, used by the tests) or straight from
    disk with `Dataset.from_events([("MLGO", "2024-02-08"), ...])`."""

    def __init__(self, sources: dict, step_s: float = 10.0, lag_ms: float = 0.0, skip_halt_windows: bool = True):
        """sources: {event name: (Source, context dict)}. skip_halt_windows: a forward / backward return whose window touches a known halt is blank (default), so a
        reopen gap is not read as a move over the horizon."""
        if not sources:
            raise ValueError("no events")
        if step_s < 1.0:
            raise ValueError("step_s must be at least 1 second")
        self.sources, self.step_s, self.lag_ms, self.skip_halt_windows = dict(sources), float(step_s), float(lag_ms), bool(skip_halt_windows)
        self._cache: dict = {}

    @classmethod
    def from_events(cls, events, sessions_back: int = 3, **kw) -> "Dataset":
        from .load import Loader
        ld = Loader()
        return cls({f"{tk} {d}": ld.source(tk, d, sessions_back) for tk, d in events}, **kw)

    # ------------------------------------------------------------------ one event
    def grid(self, name: str) -> np.ndarray:
        return np.arange(0.0, DAY_MS, self.step_s * 1000.0)

    def _halt_flags(self, src, g: np.ndarray) -> np.ndarray:
        h = getattr(src, "halts", None)
        flag = np.zeros(g.size, bool)
        if h is None or not len(h):
            return flag
        for s, e, _ in np.asarray(h):
            flag |= (g < e) & (g + self.step_s * 1000.0 > s)
        return flag

    def _resolve(self, name: str, node: X.Node, g: np.ndarray):
        src, ctx = self.sources[name]
        pd = dict(node.params)
        lag = float(pd.pop("lag", self.lag_ms))
        key = (name, node.name, node.output, tuple(sorted(pd.items())), lag)
        if key in self._cache:
            return self._cache[key]
        feed = src.feed(None, lag, context=ctx)
        if node.name == "price":
            v = np.asarray(feed.trades.last("price", g), float)
        elif node.name == "mid":
            v = np.asarray(feed.quotes.last("mid", g, where="valid"), float)
        elif node.name == "spread_bps":
            v = np.asarray(feed.quotes.last("spread_bps", g, where="valid"), float)
        elif node.name == "tod":
            v = g / H
        else:
            ind = IND.get(node.name)
            if ind is None:
                raise X.ExprError(f"unknown indicator or builtin '{node.name}' (builtins: {', '.join(X.BUILTINS)}; see `indicators list`)")
            raw = {k: v for k, v in pd.items()}
            res = IND.run(ind, src, g, raw, lag_ms=lag, context=ctx)
            outs = res["lines"]
            out = node.output or next(iter(outs))
            if out not in outs:
                raise X.ExprError(f"{node.name} has no output '{out}' (has: {', '.join(outs)})")
            v = np.asarray(outs[out], float)
        self._cache[key] = v
        return v

    def sessions_back(self, nodes) -> int:
        back = 0
        for n in nodes:
            for r in n.refs():
                if r.name not in X.BUILTINS:
                    ind = IND.get(r.name)
                    if ind is not None:
                        back = max(back, ind.sessions_back)
        return back

    # ------------------------------------------------------------------ the table
    def table(self, *exprs: str, session: str = "all", ranges: dict | None = None, events=None, labels: dict | None = None, dropna: bool = True) -> Table:
        """Evaluate `exprs` (strings, see expr.py) on every event's grid and pool the complete rows.
        session: 'all' | 'pre' | 'rth' | 'post' (rows outside it are dropped AFTER evaluation, so a window near a boundary still sees across it).
        ranges: {expression: (lo, hi)} keeps rows with lo <= value <= hi (None = open end); these expressions are evaluated too but not returned.
        events: names to use (default: all). dropna=False keeps rows where an expression is blank (NaN) so the grid stays regular, for lead / lag."""
        if session not in PHASES:
            raise ValueError(f"session must be one of {list(PHASES)}")
        nodes = [X.parse(e) for e in exprs]
        keys = [X.canonical(n) for n in nodes]
        rnodes = {k: X.parse(k) for k in (ranges or {})}
        names = list(events) if events is not None else list(self.sources)
        cols = {k: [] for k in keys}
        ev, tt, ph = [], [], []
        dropped = {"not finite": 0, "outside session": 0, "outside range": 0}
        n_grid = 0
        for ei, name in enumerate(names):
            g = self.grid(name)
            tod = g
            phase = np.where(tod < RTH_OPEN, "pre", np.where(tod < RTH_CLOSE, "rth", "post"))
            grid = X.Grid(self.step_s, slot_start(g))
            if self.skip_halt_windows:
                grid.cache["halt"] = self._halt_flags(self.sources[name][0], g)
            res = lambda node, _n=name, _g=g: self._resolve(_n, node, _g)          # noqa: E731
            vals = {k: X.evaluate(n, res, grid) for k, n in zip(keys, nodes)}
            ok = np.ones(g.size, bool)
            for k in keys:
                if dropna:
                    ok &= np.isfinite(vals[k])
            n_grid += g.size
            ok_all = ok.copy()
            lo, hi = PHASES[session]
            inside = (g >= lo) & (g < hi)
            dropped["not finite"] += int((~ok).sum())
            ok &= inside
            dropped["outside session"] += int((ok_all & ~inside).sum())
            for rk, (rlo, rhi) in (ranges or {}).items():
                rv = X.evaluate(rnodes[rk], res, grid)
                keep = np.isfinite(rv) & ((rv >= rlo) if rlo is not None else True) & ((rv <= rhi) if rhi is not None else True)
                dropped["outside range"] += int((ok & ~keep).sum())
                ok &= keep
            for k in keys:
                cols[k].append(vals[k][ok])
            ev.append(np.full(int(ok.sum()), ei))
            tt.append(g[ok])
            ph.append(phase[ok])
        cat = lambda L, dt=float: np.concatenate(L) if L else np.zeros(0, dt)         # noqa: E731
        return Table({k: cat(v) for k, v in cols.items()}, cat(ev, int), names, cat(tt), cat(ph, "U4"), n_grid, dropped, [k for k, n in zip(keys, nodes) if n.hindsight()],
                     self.step_s, dict(labels or {}), session, self.lag_ms)
