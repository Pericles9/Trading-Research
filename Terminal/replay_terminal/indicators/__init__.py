"""Indicator registry. Every `*.py` in this folder whose name does not start with `_` (and is not `base.py`) is a plug-in file; every
Indicator object at module level in it is registered (a `@indicator` function, `INDICATOR = ...`, `INDICATORS = [...]`, any name).

Files are re-imported when they change (no restart). On every (re)load each indicator is checked (`Indicator.problems()`) and
self-tested on synthetic sessions (`_selftest.py`: look-ahead, zoom, lag, view, empty day, determinism, output shape). Only indicators
that pass are offered; the others are listed by `status()` / `errors()` (the chart's Indicators menu shows them with the reason).
A file that fails to IMPORT keeps serving its last version that loaded, with the error shown, so a typo mid-edit does not blank a chart.
Two indicators may not share an id (the second one found, in file-name order, is rejected).

Composite indicators (user/composites.json, see _composite.py) are expressions over other indicators; they are built after the plug-ins, rebuilt when the
file or any plug-in changes, self-tested like a plug-in, and listed in `status()` / `errors()` under the file name "composites".

See base.py for the interface and README.md ("Adding an indicator").
"""
from __future__ import annotations

import importlib
import os
import sys
import threading
import time
import traceback
from pathlib import Path

import numpy as np

from ._feed import Feed, Source, Warp  # noqa: F401
from .base import Indicator, IndicatorError, Param  # noqa: F401  (re-exported)

DIR = Path(__file__).parent
SKIP = {"__init__", "__main__", "base"}
_lock = threading.RLock()
_files: dict[str, dict] = {}          # file stem -> {"sig", "ids", "import_error", "rejected": {id: message}, "ms"}
_registry: dict[str, Indicator] = {}
_comp: dict = {"sig": "unset", "ids": [], "errors": {}, "stamp": 0}      # composites: file signature, ids registered, {id: message} for the rest, plug-in reload stamp
_stamp = [0]                                                           # bumped whenever a plug-in file is (re)loaded, so composites are rebuilt against it
SELFTEST = os.environ.get("RT_INDICATOR_SELFTEST", "1") != "0"


def plugin_files() -> list[Path]:
    return [f for f in sorted(DIR.glob("*.py")) if f.stem not in SKIP and not f.stem.startswith("_")]


def _collect(mod) -> list[Indicator]:
    seen, out = set(), []
    for v in list(vars(mod).get("INDICATORS", ()) or ()) + list(vars(mod).values()):
        if isinstance(v, Indicator) and id(v) not in seen:
            seen.add(id(v))
            out.append(v)
    return out


def _load(f: Path, sig) -> None:
    name = f.stem
    st = _files.setdefault(name, {"ids": [], "rejected": {}, "import_error": None})
    st["sig"] = sig
    mod_name = f"{__name__}.{name}"
    try:
        mod = importlib.reload(sys.modules[mod_name]) if mod_name in sys.modules else importlib.import_module(mod_name)
        found = _collect(mod)
        if not found:
            raise TypeError("defines no indicator (decorate a compute function with @indicator, or assign an Indicator object)")
    except Exception:                                                           # noqa: BLE001  (a plug-in may raise anything on import)
        st["import_error"] = traceback.format_exc(limit=4)
        return
    st["import_error"] = None
    for i in st["ids"]:                                                         # this file's previous indicators go; accepted ones come back
        if _registry.get(i) is not None and _registry[i]._file == name:
            del _registry[i]
    st["ids"], st["rejected"] = [], {}
    from . import _selftest
    t0 = time.perf_counter()
    for ind in found:
        ind._file, ind.version = name, sig[0]
        other = _registry.get(ind.id)
        if other is not None and other._file != name:
            st["rejected"][str(ind.id)] = f"DUPLICATE ID: '{ind.id}' is already defined in {other._file}.py; give this one another id."
            continue
        if ind.id in st["ids"]:
            st["rejected"][str(ind.id)] = f"DUPLICATE ID: '{ind.id}' is defined twice in this file."
            continue
        fails = ind.problems() if not SELFTEST else _selftest.check(ind)[0]
        if fails:
            st["rejected"][str(ind.id)] = "\n".join(fails)
            continue
        _registry[ind.id] = ind
        st["ids"].append(ind.id)
    st["ms"] = (time.perf_counter() - t0) * 1000.0
    _stamp[0] += 1


def refresh() -> None:
    """(Re)load changed plug-in files; drop the indicators of deleted files."""
    with _lock:
        files = plugin_files()
        for f in files:
            try:
                s = os.stat(f)
            except OSError:
                continue
            sig = (s.st_mtime_ns, s.st_size)
            if _files.get(f.stem, {}).get("sig") != sig:
                _load(f, sig)
        live = {f.stem for f in files}
        for name in [n for n in _files if n not in live]:
            for i in _files[name]["ids"]:
                if _registry.get(i) is not None and _registry[i]._file == name:
                    del _registry[i]
            del _files[name]
            _stamp[0] += 1
        _refresh_composites()


def _refresh_composites() -> None:
    """(Re)build the saved composites when their file changed or a plug-in was reloaded: drop the old ones, build the definitions against the
    plug-ins, self-test each, register the ones that pass. The rest are reported with the reason in errors()."""
    from . import _composite as CP, _selftest
    sig = (CP.signature(), str(CP.PATH))
    if _comp["sig"] == sig and _comp["stamp"] == _stamp[0]:
        return
    _comp["sig"], _comp["stamp"] = sig, _stamp[0]
    for i in _comp["ids"]:
        if isinstance(_registry.get(i), CP.Composite):
            del _registry[i]
    _comp["ids"], _comp["errors"] = [], {}
    known = {k: v for k, v in _registry.items() if not isinstance(v, CP.Composite)}
    built, errs = CP.load_all(known)
    for cid, ind in built.items():                       # only now are the ones that built registered: a composite may use another, so all join `known` first
        if cid in known:
            errs[cid] = f"DUPLICATE ID: '{cid}' is already a plug-in ({known[cid]._file}.py); give the composite another id."
            continue
        _registry[cid] = ind
    for cid, ind in built.items():
        if cid in errs:
            continue
        fails = ind.problems() if not SELFTEST else _selftest.check(ind)[0]
        if fails:
            errs[cid] = "\n".join(fails)
            del _registry[cid]
        else:
            _comp["ids"].append(cid)
    _comp["errors"] = errs


def adopt_composite(c) -> None:
    """Offer a composite that has just been saved (checked and stored by _composite.save) without rebuilding the others."""
    from . import _composite as CP
    with _lock:
        _registry[c.id] = c
        if c.id not in _comp["ids"]:
            _comp["ids"].append(c.id)
        _comp["errors"].pop(c.id, None)
        _comp["sig"] = (CP.signature(), str(CP.PATH))


def forget_composite(cid: str) -> None:
    from . import _composite as CP
    with _lock:
        _registry.pop(cid, None)
        _comp["ids"] = [i for i in _comp["ids"] if i != cid]
        _comp["errors"].pop(cid, None)
        _comp["sig"] = (CP.signature(), str(CP.PATH))


def all_indicators() -> list[Indicator]:
    refresh()
    with _lock:
        return sorted(_registry.values(), key=lambda i: (i.category, i.name.lower()))


def get(ind_id: str) -> Indicator | None:
    refresh()
    with _lock:
        return _registry.get(ind_id)


def status() -> list[dict]:
    """One row per indicator found (and per file that failed to import): file, id, ok, message."""
    refresh()
    out = []
    with _lock:
        for name, st in sorted(_files.items()):
            if st["import_error"]:
                kept = ", ".join(st["ids"]) or "nothing"
                out.append({"file": name, "id": None, "ok": False, "stale": bool(st["ids"]),
                            "message": f"failed to import (still serving the last version that loaded: {kept})\n{st['import_error']}"})
            out += [{"file": name, "id": i, "ok": True, "message": ""} for i in st["ids"]]
            out += [{"file": name, "id": i, "ok": False, "message": m} for i, m in st["rejected"].items()]
        out += [{"file": "composites", "id": i, "ok": True, "message": ""} for i in _comp["ids"]]
        out += [{"file": "composites", "id": i, "ok": False, "message": m} for i, m in _comp["errors"].items()]
    return out


def errors() -> dict[str, str]:
    """{file or file:id: message} for everything that is not offered (import failures and rejected indicators)."""
    return {(r["file"] if r["id"] is None else f"{r['file']}:{r['id']}"): r["message"] for r in status() if not r["ok"]}


# ---------------------------------------------------------------------------------------------------------- running
def make_feed(day, cut_ns: int | None, lag_ms: float, prior_close: float | None = None) -> Feed:
    """A Feed over one Day. `cut_ns`: nothing stamped after it is included (None = everything). Times are ms since 04:00."""
    src = Source.from_days([(day, 0.0)], [getattr(day, "date", "")])
    return Feed(src, None if cut_ns is None else (cut_ns - day.t0400) / 1e6, lag_ms, prior_close)


def _blank_halts(ind: Indicator, out: dict, feed: Feed, grid: np.ndarray) -> dict:
    """NaN at every grid time inside a halt known by the cut (the 2-D heat output blanks its whole row of values). Plug-ins that opt out
    (halts='show') are left alone."""
    if ind.halts != "blank" or not feed.warp.n:
        return out
    inside = feed.halted(grid)
    if not inside.any():
        return out
    res = {}
    for k, a in out.items():
        res[k] = np.where(inside[:, None] if a.ndim == 2 else inside, np.nan, a)
    return res


def _same(a: np.ndarray, b: np.ndarray) -> bool:
    na, nb = np.isnan(a), np.isnan(b)
    return bool(np.array_equal(na, nb) and np.allclose(a[~na], b[~nb], rtol=1e-9, atol=1e-9))


def run(ind: Indicator, src, grid_ms: np.ndarray, raw_params: dict, clock_ms: float | None = None, lag_ms: float = 0.0,
        verify: bool = False, prior_close: float | None = None, context: dict | None = None) -> dict:
    """Evaluate `ind` on `grid_ms` over `src` (a Source, or one Day). With a clock, the grid is cut at it and the Feed holds only rows
    stamped by clock - lag. verify=True also evaluates the same grid from the UNCUT source and reports whether every output is
    identical (`peek_free`)."""
    if not isinstance(src, Source):
        src = Source.from_days([(src, 0.0)], [getattr(src, "date", "")])
    p = ind.resolve(raw_params)
    lag = max(float(lag_ms or 0.0), 0.0)
    grid = np.asarray(grid_ms, dtype=np.float64)
    as_of = None
    if clock_ms is not None:
        grid = grid[grid <= clock_ms]
        as_of = clock_ms - lag
    keys = [o.key for o in ind.outputs]
    if grid.size == 0:
        z = np.zeros(0)
        return {"t": grid, "v": z, "lines": {k: z for k in keys if ind.heatmap is None or k != ind.heatmap.key}, "heat": {}, "params": p, "n_trades_seen": 0, "n_quotes_seen": 0, "compute_ms": 0.0,
                **({"peek_free": True} if verify else {})}
    feed = Feed(src, as_of, lag, prior_close, context)
    t0 = time.perf_counter()
    lines = _blank_halts(ind, ind.evaluate(feed, grid, p), feed, grid)
    ms = (time.perf_counter() - t0) * 1000.0
    heat = {}
    if ind.heatmap is not None:                                    # the 2-D output goes to `heat`, with its row axis and colour scale
        hk = ind.heatmap.key
        vmin, vmax, pal, label = ind.heatmap.scale(p)
        heat[hk] = {"axis": [float(x) for x in np.asarray(ind.heatmap.axis(p))], "z": np.round(lines.pop(hk), 4), "vmin": vmin, "vmax": vmax, "palette": pal, "label": label}
    out = {"t": grid, "v": lines[keys[0]], "lines": lines, "heat": heat, "params": p, "n_trades_seen": len(feed.trades), "n_quotes_seen": len(feed.quotes),
           "compute_ms": ms}
    if ind.profile is not None:                                    # a distribution over price, as of the last grid time (the cut at the clock in Replay)
        out["profile"] = ind.profile(feed, float(grid[-1]), p)
    if ind.overlays:                                               # the last print's price at each time: where a crossing marker sits on the chart
        out["px"] = np.round(feed.trades.last("price", grid), 6)
    if verify:
        hfeed = Feed(src, None, lag, prior_close, context)
        full = _blank_halts(ind, ind.evaluate(hfeed, grid, p), hfeed, grid)
        hk = ind.heatmap.key if ind.heatmap is not None else None
        ok = ~src.warp.inside(grid - lag) if src.warp.n else np.ones(grid.size, dtype=bool)    # inside a halt not yet knowable at the clock the replay may show a value the hindsight blanks
        pf_ok = True
        if ind.profile is not None:
            a, b = out.get("profile"), ind.profile(hfeed, float(grid[-1]), p)
            pf_ok = (a is None and b is None) or (a is not None and b is not None and all(np.array_equal(np.asarray(a[k]), np.asarray(b[k])) for k in ("lo", "hi", "vol", "hvn")))
        out["peek_free"] = pf_ok and all(_same(lines[k][ok], full[k][ok]) for k in keys if k != hk) and (hk is None or _same(heat[hk]["z"][ok], np.round(full[hk], 4)[ok]))
    return out
