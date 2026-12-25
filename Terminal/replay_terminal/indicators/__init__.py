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


AGENT_DIR = None                      # where agents install indicator files (agent/build.py): None = this folder (DIR); the tests point it at a temporary one


def agent_dir() -> Path:
    return Path(AGENT_DIR) if AGENT_DIR is not None else Path(DIR)


def plugin_files() -> list[Path]:
    dirs = [Path(DIR)] + ([agent_dir()] if agent_dir() != Path(DIR) else [])
    return [f for d in dirs for f in sorted(Path(d).glob("*.py")) if f.stem not in SKIP and not f.stem.startswith("_")]


def file_of(stem: str) -> Path:
    """The path of a loaded plug-in file (by its stem)."""
    return Path(_files.get(stem, {}).get("path") or DIR / f"{stem}.py")


def _collect(mod) -> list[Indicator]:
    seen, out = set(), []
    for v in list(vars(mod).get("INDICATORS", ()) or ()) + list(vars(mod).values()):
        if isinstance(v, Indicator) and id(v) not in seen:
            seen.add(id(v))
            out.append(v)
    return out


def _import_file(mod_name: str, f: Path):
    """Import (or re-import) the plug-in file `f` as module `mod_name` of this package, from wherever DIR points (the tests point it at a temporary folder). On failure the
    previous version of the module stays in sys.modules."""
    import importlib.util
    old = sys.modules.get(mod_name)
    spec = importlib.util.spec_from_file_location(mod_name, f)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    try:
        spec.loader.exec_module(mod)
    except BaseException:
        if old is not None:
            sys.modules[mod_name] = old
        else:
            sys.modules.pop(mod_name, None)
        raise
    return mod


def _tested(ind: Indicator, parts) -> tuple[list[str], dict]:
    """(failures, info) of the self-test, skipped when this exact code has passed before (passcache.py). `parts`: what identifies the indicator's own code."""
    from . import _selftest
    if not SELFTEST:
        return ind.problems(), {}
    from .. import passcache as PC
    k = PC.key("indicator", str(ind.id), parts)
    hit = PC.get(k)
    if hit is not None and not ind.problems():
        return [], hit
    fails, info = _selftest.check(ind)
    if not fails:
        PC.put(k, {"id": ind.id, "reads": info.get("reads")})
    return fails, info


def _load(f: Path, sig) -> None:
    name = f.stem
    st = _files.setdefault(name, {"ids": [], "rejected": {}, "import_error": None})
    st["sig"], st["path"] = sig, str(f)
    mod_name = f"{__name__}.{name}"
    try:
        mod = _import_file(mod_name, f)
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
        fails, info = _tested(ind, _file_closure(name))
        if fails:
            st["rejected"][str(ind.id)] = "\n".join(fails)
            continue
        ind.reads = info.get("reads")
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
        _refresh_models()


def _refresh_composites() -> None:
    """(Re)build the saved composites when their file changed or a plug-in was reloaded: drop the old ones, build the definitions against the
    plug-ins, self-test each, register the ones that pass. The rest are reported with the reason in errors()."""
    from . import _composite as CP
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
        fails, info = _tested(ind, version_of(cid))
        if fails:
            errs[cid] = "\n".join(fails)
            del _registry[cid]
        else:
            ind.reads = info.get("reads")
            _comp["ids"].append(cid)
    _comp["errors"] = errs


_mods: dict = {"sig": "unset", "ids": [], "errors": {}}


def _refresh_models() -> None:
    """(Re)build the `model_<id>` indicators when a fit is made current or the plug-ins / composites changed: one per model with a current fit, self-tested like any indicator."""
    try:
        from .. import models as MD
    except Exception:                                                            # noqa: BLE001  (the models package is optional for the chart)
        return
    sig = (MD.signature(), _stamp[0], _comp["sig"])
    if _mods["sig"] == sig:
        return
    _mods["sig"] = sig
    for i in _mods["ids"]:
        if getattr(_registry.get(i), "model_id", None) is not None:
            del _registry[i]
    _mods["ids"], _mods["errors"] = [], {}
    for row in MD.fitted():
        mid = f"model_{row['id']}"
        try:
            ind = MD.make_indicator(row["id"], row["manifest"])
        except Exception as e:                                                   # noqa: BLE001  (a feature no longer builds)
            _mods["errors"][mid] = f"cannot build: {type(e).__name__}: {e}"
            continue
        if mid in _registry:
            _mods["errors"][mid] = f"DUPLICATE ID: '{mid}' is already an indicator ({_registry[mid]._file})"
            continue
        ind._file = "models"
        _registry[mid] = ind
        fails, info = _tested(ind, version_of(mid))
        if fails:
            del _registry[mid]
            _mods["errors"][mid] = "\n".join(fails)
            continue
        ind.reads = info.get("reads")
        _mods["ids"].append(mid)


# ---------------------------------------------------------------------------------------------------------- versions: what a run hash must name
_SHA: dict = {}


def _sha_file(p: Path) -> str:
    try:
        s = os.stat(p)
    except OSError:
        return "missing"
    sig = (s.st_mtime_ns, s.st_size)
    hit = _SHA.get(str(p))
    if hit and hit[0] == sig:
        return hit[1]
    import hashlib
    h = hashlib.sha1(Path(p).read_bytes()).hexdigest()[:12]
    _SHA[str(p)] = (sig, h)
    return h


_IMPORT = __import__("re").compile(r"^\s*from\s+\.([A-Za-z_][A-Za-z0-9_]*)\s+import|^\s*from\s+\.\s+import\s+([A-Za-z_][A-Za-z0-9_, ]*)", __import__("re").M)


def _file_closure(stem: str) -> dict:
    """{file stem: sha} of a plug-in file and every sibling module it imports (`from .x import ...`), transitively: a change in a shared helper re-versions its users."""
    seen: dict = {}
    stack = [stem]
    while stack:
        s = stack.pop()
        if s in seen:
            continue
        p = file_of(s)
        seen[s] = _sha_file(p)
        try:
            text = p.read_text(encoding="utf-8")
        except OSError:
            continue
        for a, b in _IMPORT.findall(text):
            for n in ([a] if a else [x.strip() for x in b.split(",")]):
                if n and (file_of(n).exists()) and n not in seen:
                    stack.append(n)
    return seen


def version_of(ind_id: str) -> str:
    """A short hash that changes whenever what `ind_id` computes may change: its file and the files it imports (plug-in), its definition and its components (composite),
    its fit and its features (model). 'missing' when it is not loaded."""
    import hashlib
    import json as _json
    ind = _registry.get(ind_id)
    if ind is None:
        refresh()
        ind = _registry.get(ind_id)
    if ind is None:
        return "missing"
    from . import _composite as CP
    if isinstance(ind, CP.Composite):
        parts = {"def": {k: v for k, v in ind.definition.items() if k != "saved"}, "deps": {d: version_of(d) for d in ind.deps}}
    elif getattr(ind, "model_id", None) is not None:
        parts = {"fit": ind.model_version, "deps": {d: version_of(d) for d in getattr(ind, "dep_ids", ())}}
    else:
        parts = {"files": _file_closure(ind._file)} if ind._file else {"obj": ind_id}
    return hashlib.sha1(_json.dumps(parts, sort_keys=True).encode()).hexdigest()[:12]


def core_version() -> str:
    """The indicator machinery itself (_feed, _market, _selftest, _composite, base and the other underscore modules): a change here can change any value."""
    import hashlib
    h = hashlib.sha1()
    for f in sorted(DIR.glob("*.py")):
        if f.stem.startswith("_agent_"):                                         # an agent's staging file (agent/build.py), there for a moment: not machinery
            continue
        if f.stem.startswith("_") or f.stem == "base":
            h.update(f.stem.encode() + _sha_file(f).encode())
    return h.hexdigest()[:12]


def deps_of_text(text: str) -> dict:
    """{indicator id: version} for every loaded indicator / composite / model id that appears as a word in `text` (a strategy file), with what they depend on. A superset by design:
    an id built at run time from pieces (f"rsi_{n}") is not seen, so say indicator ids literally."""
    import re
    refresh()
    with _lock:
        ids = set(_registry)
    words = set(re.findall(r"[a-z][a-z0-9_]*", text or ""))
    found = sorted(words & ids)
    return {i: version_of(i) for i in found}


def deps_hash(text: str) -> tuple[str, dict]:
    import hashlib
    import json as _json
    d = deps_of_text(text)
    return hashlib.sha1(_json.dumps({"core": core_version(), "deps": d}, sort_keys=True).encode()).hexdigest()[:12], d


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
    """The indicator, after re-reading changed files. While another thread is still loading (the first load can take minutes after a change to the core modules), one that has
    already passed its self-test is served at once instead of waiting for the rest."""
    if not _lock.acquire(timeout=0.25):
        hit = _registry.get(ind_id)
        if hit is not None and any(r["id"] == ind_id and r["ok"] for r in _status_rows()):        # composites and models are registered just before their test: not offered until it passes
            return hit
        _lock.acquire()
    try:
        refresh()
        return _registry.get(ind_id)
    finally:
        _lock.release()


def snapshot() -> dict:
    """{indicators, errors, status, loading}: like all_indicators() and status(), but never waits for a load that another thread is doing: then it is what has passed so far,
    with loading=True (ask again)."""
    loading = not _lock.acquire(timeout=0.25)
    try:
        if not loading:
            refresh()
        rows = _status_rows()
        ok = {r["id"] for r in rows if r["ok"]}
        return {"indicators": sorted((i for i in list(_registry.values()) if not loading or i.id in ok), key=lambda i: (i.category, i.name.lower())), "errors": _error_rows(rows), "status": rows, "loading": loading}
    finally:
        if not loading:
            _lock.release()


def status() -> list[dict]:
    """One row per indicator found (and per file that failed to import): file, id, ok, message."""
    refresh()
    with _lock:
        return _status_rows()


def _status_rows() -> list[dict]:
    out = []
    for name, st in sorted(dict(_files).items()):
        if st["import_error"]:
            kept = ", ".join(st["ids"]) or "nothing"
            out.append({"file": name, "id": None, "ok": False, "stale": bool(st["ids"]),
                        "message": f"failed to import (still serving the last version that loaded: {kept})\n{st['import_error']}"})
        out += [{"file": name, "id": i, "ok": True, "message": ""} for i in list(st["ids"])]
        out += [{"file": name, "id": i, "ok": False, "message": m} for i, m in dict(st["rejected"]).items()]
    for kind, d in (("composites", _comp), ("models", _mods)):
        out += [{"file": kind, "id": i, "ok": True, "message": ""} for i in list(d["ids"])]
        out += [{"file": kind, "id": i, "ok": False, "message": m} for i, m in dict(d["errors"]).items()]
    return out


def _error_rows(rows: list[dict]) -> dict[str, str]:
    return {(r["file"] if r["id"] is None else f"{r['file']}:{r['id']}"): r["message"] for r in rows if not r["ok"]}


def errors() -> dict[str, str]:
    """{file or file:id: message} for everything that is not offered (import failures and rejected indicators)."""
    return _error_rows(status())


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
