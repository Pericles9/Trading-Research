"""Indicator registry: every `*.py` in this folder (except `base.py` and names starting with `_`) that defines `INDICATOR` is
offered in the chart's Indicators menu. Files are re-imported when they change, so a new or edited plug-in appears without
restarting the server. See base.py for the interface and its no-look-ahead guarantees."""
from __future__ import annotations

import importlib
import os
import sys
import traceback
from pathlib import Path

import numpy as np

from .base import Feed, Indicator, Param  # noqa: F401  (re-exported for plug-ins)

DIR = Path(__file__).parent
_mtimes: dict[str, float] = {}
_registry: dict[str, Indicator] = {}
_errors: dict[str, str] = {}


def refresh() -> None:
    """(Re)load changed plug-in files; a file that fails to import is reported in `errors()` and skipped."""
    seen = set()
    for f in sorted(DIR.glob("*.py")):
        name = f.stem
        if name == "__init__" or name == "base" or name.startswith("_"):
            continue
        seen.add(name)
        mt = os.stat(f).st_mtime
        if _mtimes.get(name) == mt:
            continue
        _mtimes[name] = mt
        mod_name = f"{__name__}.{name}"
        try:
            mod = importlib.reload(sys.modules[mod_name]) if mod_name in sys.modules else importlib.import_module(mod_name)
            ind = getattr(mod, "INDICATOR", None)
            if not isinstance(ind, Indicator):
                raise TypeError("no INDICATOR (an Indicator instance) defined")
            for k, v in list(_registry.items()):
                if v is not ind and getattr(v, "_file", None) == name:
                    del _registry[k]
            ind._file = name
            _registry[ind.id] = ind
            _errors.pop(name, None)
        except Exception:
            _errors[name] = traceback.format_exc(limit=3)
    for k, v in list(_registry.items()):                      # a deleted file's indicator goes away
        if getattr(v, "_file", None) not in seen:
            del _registry[k]


def all_indicators() -> list[Indicator]:
    refresh()
    return list(_registry.values())


def get(ind_id: str) -> Indicator | None:
    refresh()
    return _registry.get(ind_id)


def errors() -> dict[str, str]:
    return dict(_errors)


def make_feed(day, cut_ns: int | None, lag_ms: float, prior_close: float | None = None) -> Feed:
    """A Feed over `day`. `cut_ns`: nothing stamped after it is included (None = everything). Times become ms since 04:00."""
    t0 = day.t0400
    e_i, e_f = np.zeros(0, np.int64), np.zeros(0, np.float64)               # a day with no trades / quotes has no columns at all
    tr = day.trades.cols if day.trades.n else {"ts": e_i, "price": e_f, "size": e_i}
    qu = day.quotes.cols if day.quotes.n else {"ts": e_i, "bid": e_f, "ask": e_f, "bsz": e_i, "asz": e_i}
    k = int(np.searchsorted(tr["ts"], cut_ns, "right")) if cut_ns is not None else int(day.trades.n)
    kq = int(np.searchsorted(qu["ts"], cut_ns, "right")) if cut_ns is not None else int(day.quotes.n)
    return Feed((tr["ts"][:k] - t0) / 1e6, tr["price"][:k], tr["size"][:k],
                (qu["ts"][:kq] - t0) / 1e6, qu["bid"][:kq], qu["ask"][:kq], qu["bsz"][:kq], qu["asz"][:kq],
                lag_ms, None if cut_ns is None else (cut_ns - t0) / 1e6, prior_close)


def run(ind: Indicator, day, grid_ms: np.ndarray, raw_params: dict, clock_ms: float | None = None, lag_ms: float = 0.0,
        verify: bool = False, prior_close: float | None = None) -> dict:
    """Evaluate `ind` on `grid_ms`. With a clock, the grid is cut at it and the Feed holds only rows stamped by clock - lag.

    verify=True also evaluates the same grid from the UNCUT day and reports whether the numbers are identical (`peek_free`)."""
    p = ind.resolve(raw_params)
    grid = np.asarray(grid_ms, dtype=np.float64)
    cut_ns = None
    if clock_ms is not None:
        grid = grid[grid <= clock_ms]
        if grid.size == 0:
            return {"t": grid, "v": np.zeros(0), "params": p, "n_trades_seen": 0, "n_quotes_seen": 0, **({"peek_free": True} if verify else {})}
        cut_ns = day.t0400 + int(round((clock_ms - lag_ms) * 1e6))
    feed = make_feed(day, cut_ns, lag_ms, prior_close)
    vals = np.asarray(ind.compute(feed, grid, p), dtype=np.float64)
    if vals.shape != grid.shape:
        raise ValueError(f"{ind.id}: compute() returned shape {vals.shape}, expected {grid.shape}")
    out = {"t": grid, "v": vals, "params": p, "n_trades_seen": int(feed.t.size), "n_quotes_seen": int(feed.qt.size)}
    if verify:
        full = np.asarray(ind.compute(make_feed(day, None, lag_ms, prior_close), grid, p), dtype=np.float64)
        same = np.array_equal(np.isnan(vals), np.isnan(full)) and bool(np.allclose(vals[~np.isnan(vals)], full[~np.isnan(full)], rtol=1e-9, atol=1e-9))
        out["peek_free"] = bool(same)
    return out
