"""The indicator plug-in interface.

An indicator is a small Python file in this folder that defines one `INDICATOR` object (see the three examples next to this
file). The interface is built so that an indicator CANNOT see data after the replay clock:

* The server hands `compute()` a `Feed`, not the day. In Replay the Feed's arrays are cut at the clock (minus the lag), so rows
  after it are simply not there. Every array is read-only.
* The Feed answers "how many trades / quotes had happened by time t" through `feed.n_trades(t)` / `feed.n_quotes(t)`, which
  already subtract the lag. An indicator built from those counts (prefix sums, `searchsorted` results) is causal by
  construction: the value at a grid time t depends only on rows stamped at or before t - lag.
* `compute()` is asked for values on a grid of times that never goes past the clock.
* `verify=1` on the API (and tests/test_indicators.py for every plug-in found here) recomputes the same grid from the UNCUT
  day and requires identical numbers. An indicator that peeks fails it. See `apps/replay_terminal/README.md`
  ("Adding an indicator").

Times are float64 milliseconds since 04:00 ET of the event day (the chart's axis); prices are the tick prices as collected
(D4: nothing here reads a spine column).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass(frozen=True)
class Param:
    key: str
    label: str
    default: float | str
    kind: str = "number"                 # 'number' | 'select'
    min: float | None = None
    max: float | None = None
    options: tuple = ()                  # for 'select': ((value, label), ...)

    def coerce(self, raw):
        """Validated value (the default when raw is missing or invalid): clamped for numbers, one of the options for selects."""
        if raw is None or raw == "":
            return self.default
        if self.kind == "select":
            allowed = {str(v) for v, _ in self.options}
            return str(raw) if str(raw) in allowed else self.default
        try:
            x = float(raw)
        except (TypeError, ValueError):
            return self.default
        if not np.isfinite(x):
            return self.default
        if self.min is not None:
            x = max(self.min, x)
        if self.max is not None:
            x = min(self.max, x)
        return x


class Feed:
    """What an indicator may read. Cut at `as_of_ms` (the replay clock minus the lag); read-only.

    trades: `t` (ms since 04:00), `price`, `size`.   quotes: `qt`, `bid`, `ask`, `bsz`, `asz`.
    `lag_ms`: the pipeline latency the user asked to apply; `n_trades(t)` / `n_quotes(t)` already honour it.
    """

    def __init__(self, t, price, size, qt, bid, ask, bsz, asz, lag_ms: float, as_of_ms: float | None, prior_close: float | None):
        ro = lambda a: _readonly(a)
        self.t, self.price, self.size = ro(t), ro(price), ro(size)
        self.qt, self.bid, self.ask, self.bsz, self.asz = ro(qt), ro(bid), ro(ask), ro(bsz), ro(asz)
        self.lag_ms = float(lag_ms)
        self.as_of_ms = as_of_ms                  # None = nothing was cut (Hindsight, or the uncut verification feed)
        self.prior_close = prior_close

    def n_trades(self, grid_ms) -> np.ndarray:
        """For each time in `grid_ms`: how many trades are stamped at or before (time - lag)."""
        return np.searchsorted(self.t, np.asarray(grid_ms, dtype=np.float64) - self.lag_ms, side="right")

    def n_quotes(self, grid_ms) -> np.ndarray:
        return np.searchsorted(self.qt, np.asarray(grid_ms, dtype=np.float64) - self.lag_ms, side="right")


def _readonly(a):
    a = np.asarray(a)
    v = a.view()
    v.flags.writeable = False
    return v


@dataclass
class Indicator:
    """Subclass (or instantiate) and implement `compute`."""
    id: str
    name: str
    pane: str                                  # 'price': drawn over the price pane in price units; 'sub': its own pane under the chart
    unit: str = ""
    color: str = "#e0a526"
    params: tuple = field(default_factory=tuple)
    doc: str = ""

    def compute(self, feed: Feed, grid_ms: np.ndarray, p: dict) -> np.ndarray:    # pragma: no cover - interface
        raise NotImplementedError

    def spec(self) -> dict:
        return {"id": self.id, "name": self.name, "pane": self.pane, "unit": self.unit, "color": self.color, "doc": self.doc,
                "params": [{"key": q.key, "label": q.label, "default": q.default, "kind": q.kind, "min": q.min, "max": q.max,
                            "options": [list(o) for o in q.options]} for q in self.params]}

    def resolve(self, raw: dict) -> dict:
        return {q.key: q.coerce((raw or {}).get(q.key)) for q in self.params}
