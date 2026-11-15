"""The data layer of the relationship plots: evaluate expressions (expr.py) on a common time grid, per event, and pool them into one table.

A `Dataset` holds one indicator `Source` per event (built once). `Dataset.table(...)` evaluates the expressions you ask for on a regular grid of the event day
(default every 10 s), keeps the rows where all of them are finite (and reports how many it dropped and why), and returns a `Table`: columns, the event each row belongs to,
its time and session phase, plus the facts the captions need (which expressions use hindsight, what was dropped). The indicators are computed by the SAME engine the terminal
uses (`indicators.run`: causal, halts blanked, the pipeline lag applied), so a value here is the value on the chart.

Nothing in this module draws or fits; views (views.py) and statistics (fits.py) take a Table."""
from __future__ import annotations

import threading
from dataclasses import dataclass, field

import numpy as np

from .. import indicators as IND
from ..indicators._feed import DAY_MS, H, RTH_CLOSE, RTH_OPEN, slot_start
from . import expr as X
from . import regime as RG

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

    def __init__(self, sources: dict | None = None, step_s: float = 10.0, lag_ms: float = 0.0, skip_halt_windows: bool = True, *, loader=None, names=None, until_ms: float | None = None):
        """sources: {event name: (Source, context dict)}, or `loader(name, sessions_back) -> (Source, context)` with `names` (sources are then built on first use, with the
        earlier sessions the expressions need). skip_halt_windows: a forward / backward return whose window touches a known halt is blank (default), so a reopen gap is not read as a move
        over the horizon. until_ms: the replay clock (ms on the axis): nothing after it is read, so `fwd()` is blank where its window would pass it."""
        if not sources and not loader:
            raise ValueError("no events")
        if step_s < 1.0:
            raise ValueError("step_s must be at least 1 second")
        self._fixed = dict(sources or {})
        self._loader = loader
        self.names = list(names) if names is not None else list(self._fixed)
        if not self.names:
            raise ValueError("no events")
        self._srcs: dict = {}
        self._back = 0
        self.step_s, self.lag_ms, self.skip_halt_windows, self.until_ms = float(step_s), float(lag_ms), bool(skip_halt_windows), until_ms
        self._cache: dict = {}
        self.lock = threading.RLock()                 # one table() at a time per dataset: the per-event cache is shared

    @property
    def sources(self) -> dict:
        """Name -> (Source, context) of a fixed dataset (the tests); a lazily loaded one has them in `_srcs`."""
        return dict(self._fixed)

    def _source(self, name: str, back: int):
        if name in self._fixed:
            return self._fixed[name]
        key = (name, back)
        if key not in self._srcs:
            self._srcs[key] = self._loader(name, back)
        return self._srcs[key]

    @classmethod
    def from_events(cls, events, sessions_back: int = 3, **kw) -> "Dataset":
        """Load from disk with the terminal's own source builder (a fresh Loader: slow the first time, for scripts and the command line)."""
        from .load import Loader
        ld = Loader()
        names = [f"{tk} {d}" for tk, d in events]
        by = dict(zip(names, events))
        return cls(loader=lambda n, back: ld.source(by[n][0], by[n][1], max(back, sessions_back)), names=names, **kw)

    @classmethod
    def from_app(cls, app, events, **kw) -> "Dataset":
        """Build from the running terminal's App (its caches, settings and halts), events = [(ticker, date), ...]. Used by the server's /api/plot."""
        from ..indicators._feed import DAY_MS as _D
        names = [f"{tk} {d}" for tk, d in events]
        by = dict(zip(names, events))

        def load(n, back):
            tk, d = by[n]
            lay = app.multi.layout(tk, d)
            return app.indicator_source(lay, 0.0, _D, back), app.event_context(tk, d)
        return cls(loader=load, names=names, **kw)

    # ------------------------------------------------------------------ one event
    def grid(self, name: str) -> np.ndarray:
        g = np.arange(0.0, DAY_MS, self.step_s * 1000.0)
        return g if self.until_ms is None else g[g <= self.until_ms]

    def _halt_flags(self, src, g: np.ndarray) -> np.ndarray:
        h = getattr(src, "halts", None)
        flag = np.zeros(g.size, bool)
        if h is None or not len(h):
            return flag
        for s, e, _ in np.asarray(h):
            flag |= (g < e) & (g + self.step_s * 1000.0 > s)
        return flag

    def _grid_for(self, name: str, g: np.ndarray) -> X.Grid:
        """The grid a transform works on: step, session of each point, prints seen so far in the session (for windows in ticks; as of g minus the lag), halt flags."""
        src = self._source(name, self._back)[0]
        grid = X.Grid(self.step_s, slot_start(g))
        tt, u = np.asarray(src.tr.t), g - self.lag_ms
        grid.prints = np.searchsorted(tt, u, "right") - np.searchsorted(tt, slot_start(u), "left")
        if self.skip_halt_windows:
            grid.cache["halt"] = self._halt_flags(src, g)
        return grid

    def _resolve(self, name: str, node: X.Node, g: np.ndarray):
        src, ctx = self._source(name, self._back)
        pd = dict(node.params)
        lag = float(pd.pop("lag", self.lag_ms))
        key = (name, self._back, node.name, node.output, tuple(sorted(pd.items())), lag)
        if key in self._cache:
            return self._cache[key]
        feed = src.feed(self.until_ms, lag, context=ctx)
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
            res = IND.run(ind, src, g, raw, lag_ms=lag, clock_ms=self.until_ms, context=ctx)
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
    def table(self, *exprs: str, session: str = "all", ranges: dict | None = None, events=None, labels: dict | None = None, dropna: bool = True, crop: tuple | None = None, regime: dict | None = None) -> Table:
        """Evaluate `exprs` (strings, see expr.py) on every event's grid and pool the complete rows.
        session: 'all' | 'pre' | 'rth' | 'post' (rows outside it are dropped AFTER evaluation, so a window near a boundary still sees across it).
        ranges: {expression: (lo, hi)} keeps rows with lo <= value <= hi (None = open end); these expressions are evaluated too but not returned.
        crop: (from_ms, to_ms) on the axis (0 = 04:00): only rows stamped inside it are kept. The indicators and transforms are still evaluated on the whole day first, so a value at the
        start of the crop already carries what came before it (they are causal); `fwd()` may read past the crop's end unless the Dataset was built with until_ms. regime: a spec from plotting.regime (conditions on indicators: states, value bands, rolling z-score or percentile): only rows at moments inside it are kept
        (and only where the session and crop also hold). events: names to use (default: all). dropna=False keeps rows where an expression is blank (NaN) so the grid stays regular, for lead / lag."""
        if session not in PHASES:
            raise ValueError(f"session must be one of {list(PHASES)}")
        nodes = [X.parse(e) for e in exprs]
        keys = [X.canonical(n) for n in nodes]
        rnodes = {k: X.parse(k) for k in (ranges or {})}
        rg = RG.normalize(regime)
        gnodes = RG.nodes(rg) if rg else []
        names = list(events) if events is not None else list(self.names)
        self._back = self.sessions_back(nodes + list(rnodes.values()) + gnodes)
        cols = {k: [] for k in keys}
        ev, tt, ph = [], [], []
        dropped = {"not finite": 0, "outside session": 0, "outside range": 0, "outside crop": 0, "outside regime": 0}
        rinfo: dict = {}
        c0, c1 = (None, None) if not crop else (None if crop[0] is None else float(crop[0]), None if crop[1] is None else float(crop[1]))
        n_grid = 0
        for ei, name in enumerate(names):
            g = self.grid(name)
            tod = g
            phase = np.where(tod < RTH_OPEN, "pre", np.where(tod < RTH_CLOSE, "rth", "post"))
            grid = self._grid_for(name, g)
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
            if c0 is not None or c1 is not None:
                inc = np.ones(g.size, bool)
                if c0 is not None:
                    inc &= g >= c0
                if c1 is not None:
                    inc &= g <= c1
                dropped["outside crop"] += int((ok & ~inc).sum())
                ok &= inc
            if rg:
                rm, rblank = RG.evaluate(rg, res, grid)
                dropped["outside regime"] += int((ok & ~rm).sum())
                win = inside & (inc if (c0 is not None or c1 is not None) else True)
                on = rm & win
                rinfo[name] = {"coverage": float(on.sum() / max(win.sum(), 1)), "episodes": len(RG.episodes(on, g, self.step_s * 1000.0)), "n_on": int(on.sum()), "n_window": int(win.sum()),
                               "n_blank": int((rblank & win).sum())}
                ok &= rm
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
        t = Table({k: cat(v) for k, v in cols.items()}, cat(ev, int), names, cat(tt), cat(ph, "U4"), n_grid, dropped, [k for k, n in zip(keys, nodes) if n.hindsight()],
                  self.step_s, dict(labels or {}), session, self.lag_ms)
        t.meta["crop"] = None if (c0 is None and c1 is None) else [c0, c1]
        if rg:
            t.meta["regime"] = {"spec": rg, "text": RG.describe(rg), "events": rinfo}
            if any(n_.hindsight() for n_ in gnodes):
                t.hindsight = t.hindsight + ["the regime (" + RG.describe(rg) + ")"]
        return t

    def regime(self, spec, *, session: str = "all", crop: tuple | None = None, events=None) -> dict:
        """When is each event in the regime? spec: see plotting.regime. Returns {event name: {"episodes": [(from_ms, to_ms), ...], "coverage": share of the session-and-crop window,
        "n_on", "n_window", "n_blank" (window points where the regime could not be judged: an indicator still warming up, a halt)}, ...} plus "_all": the pooled totals and the words.
        Times are ms on the axis (0 = 04:00). Same causal rules as table(regime=...): a moment is in or out using only what came before it."""
        rg = RG.normalize(spec)
        if rg is None:
            raise ValueError("no regime: give at least one condition")
        if session not in PHASES:
            raise ValueError(f"session must be one of {list(PHASES)}")
        gnodes = RG.nodes(rg)
        c0, c1 = (None, None) if not crop else (None if crop[0] is None else float(crop[0]), None if crop[1] is None else float(crop[1]))
        names = list(events) if events is not None else list(self.names)
        out, tot_on, tot_win = {}, 0, 0
        with self.lock:
            self._back = self.sessions_back(gnodes)
            for name in names:
                g = self.grid(name)
                grid = self._grid_for(name, g)
                res = lambda node, _n=name, _g=g: self._resolve(_n, node, _g)          # noqa: E731
                rm, rblank = RG.evaluate(rg, res, grid)
                lo, hi = PHASES[session]
                win = (g >= lo) & (g < hi)
                if c0 is not None:
                    win &= g >= c0
                if c1 is not None:
                    win &= g <= c1
                on = rm & win
                out[name] = {"episodes": RG.episodes(on, g, self.step_s * 1000.0), "coverage": float(on.sum() / max(win.sum(), 1)), "n_on": int(on.sum()), "n_window": int(win.sum()),
                             "n_blank": int((rblank & win).sum())}
                tot_on += int(on.sum())
                tot_win += int(win.sum())
        out["_all"] = {"coverage": tot_on / max(tot_win, 1), "n_on": tot_on, "n_window": tot_win, "text": RG.describe(rg), "hindsight": any(n_.hindsight() for n_ in gnodes),
                       "episodes": sum(len(v["episodes"]) for k, v in out.items())}
        return out
