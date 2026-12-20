"""The decision context a strategy's `signals(ctx, p)` receives: the event day on a fixed decision grid, and causal ways to evaluate indicators, composites, expressions and regimes on it.

The grid is a lattice every `step_s` seconds from 04:00 of the event day (Feed.lattice, the same machinery composite indicators use). A point `u` is the time its values are computed AS OF; the
decision is made at `g = u + signal_lag` (the information arrives after the pipeline latency), which is what `ctx.g` holds. Everything read through `value` / `ind` / `regime` is stamped
at or before `u`: in Replay the Feed is physically cut at the clock minus the lag, so there is nothing later to read. Functions that read the future (fwd, z, rank) are refused."""
from __future__ import annotations

import numpy as np

from ..indicators import _composite as CP
from ..indicators._feed import H, RTH_CLOSE, RTH_OPEN
from ..plotting import expr as X
from ..plotting import regime as RG
from .strategy import StrategyError


class Ctx:
    def __init__(self, feed, step_s: float, context: dict | None = None):
        from .. import indicators
        indicators.refresh()                                     # the indicator registry (a fresh process has not loaded it; this is a stat per file once it has)
        self.feed, self.step_s, self.context = feed, float(step_s), dict(context or {})
        lg = CP._lattice(feed, self.step_s, np.array([np.inf]), slots=[0.0])      # the event day, every step up to the feed's own cut (the clock minus the lag in Replay)
        if lg is None:
            self.lat, self._grd, self.u, self.g = None, None, np.zeros(0), np.zeros(0)
        else:
            self.lat, self._grd = lg
            self.u, self.g = np.asarray(self.lat.u), np.asarray(self.lat.grid)
        self.n = int(self.g.size)
        self._cache: dict = {}
        self._resolve = CP._resolver(feed, self.g, "strategy") if self.n else None

    # ------------------------------------------------------------------ time
    @property
    def tod(self) -> np.ndarray:
        """Hours since 04:00 ET at each decision time."""
        return self.g / H

    def rth(self) -> np.ndarray:
        """True where the decision time is inside the regular session (09:30 to 16:00 ET)."""
        return (self.g >= RTH_OPEN) & (self.g < RTH_CLOSE)

    def halted(self) -> np.ndarray:
        """True where a trading halt known at that time is running (indicators are blank there too)."""
        return np.asarray(self.feed.halted(self.g), dtype=bool) if self.n else np.zeros(0, bool)

    # ------------------------------------------------------------------ values
    def value(self, text: str) -> np.ndarray:
        """Evaluate an expression (the plot page's language: indicator ids and outputs, id{param=value}, price / mid / spread_bps / tod, + - * /, log sqrt abs lag diff ret roll rollstd rz rpct ema min max gt
        lt, windows in seconds or ticks) on the decision grid. Blank = NaN. A composite indicator id works like any other id."""
        if text in self._cache:
            return self._cache[text]
        try:
            node = X.parse(text)
        except X.ExprError as e:
            raise StrategyError(str(e)) from None
        bad = sorted({c for c in CP._calls(node) if c in X.HINDSIGHT})
        if bad:
            raise StrategyError(f"{', '.join(bad)}() reads the future or the whole day, so a strategy cannot use it (use rz / rpct for a causal normalisation)")
        if not self.n:
            return np.zeros(0)
        try:
            v = np.asarray(X.evaluate(node, self._resolve, self._grd), dtype=np.float64)
        except X.ExprError as e:
            raise StrategyError(str(e)) from None
        v.flags.writeable = False
        self._cache[text] = v
        return v

    def model(self, model_id: str) -> np.ndarray:
        """A fitted model's walk-forward prediction on the decision grid (the indicator `model_<id>`: this event is predicted by the fold of its own date, trained on earlier dates of other tickers)."""
        return self.value(f"model_{model_id}")

    @property
    def market(self):
        """The other names of the day (indicators/_market.py), cut like everything else: ctx.market.reduce('dollar', ctx.g, 'sum', window_ms=60_000). Values are as of u = g - signal lag."""
        return self.feed.market

    def ind(self, ind_id: str, output: str | None = None, **params) -> np.ndarray:
        """One indicator's output on the decision grid: ctx.ind("rsi_bars", period=7) is the same as ctx.value("rsi_bars{period=7}")."""
        pp = ",".join(f"{k}={v:g}" if isinstance(v, (int, float)) and not isinstance(v, bool) else f"{k}={v}" for k, v in params.items())
        return self.value(f"{ind_id}{'.' + output if output else ''}{'{' + pp + '}' if pp else ''}")

    def regime(self, spec) -> np.ndarray:
        """A regime (plotting/regime.py: conditions on indicators, states / value bands / rolling z-score or percentile, all / any, confirm / hold) as a bool array on the grid; True only where it could be judged."""
        rg = RG.normalize(spec)
        if rg is None:
            raise StrategyError("the regime has no conditions")
        for n in RG.nodes(rg):
            bad = sorted({c for c in CP._calls(n) if c in X.HINDSIGHT})
            if bad:
                raise StrategyError(f"{', '.join(bad)}() reads the future or the whole day, so a regime in a strategy cannot use it")
        if not self.n:
            return np.zeros(0, bool)
        mask, blank = RG.evaluate(rg, self._resolve, self._grd)
        return np.asarray(mask & ~blank, dtype=bool)
