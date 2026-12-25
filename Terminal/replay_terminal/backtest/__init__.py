"""Strategy registry. Every `*.py` in Terminal/replay_terminal/strategies/ whose name does not start with `_` is a plug-in file; every Strategy object at module level in it is registered.

Files are re-imported when they change (no restart). On every (re)load each strategy is checked (`Strategy.problems()`) and self-tested on synthetic sessions (`selftest.py`: determinism, empty days, replay
equivalence, halts, sane trades). Only strategies that pass are offered; the others are listed by `status()` / `errors()`. A file that fails to IMPORT keeps serving its last good version, with the error shown.
Two strategies may not share an id (the second one found, in file-name order, is rejected). See strategy.py for the contract and README.md ("Backtesting")."""
from __future__ import annotations

import hashlib
import importlib
import importlib.util
import os
import sys
import threading
import time
import traceback
from pathlib import Path

from .strategy import Strategy, StrategyError  # noqa: F401  (re-exported)

DIR = Path(__file__).resolve().parents[1] / "strategies"
SKIP = {"__init__"}
SELFTEST = os.environ.get("RT_STRATEGY_SELFTEST", "1") != "0"
_lock = threading.RLock()
_files: dict[str, dict] = {}
_registry: dict[str, Strategy] = {}


def plugin_files() -> list[Path]:
    return [f for f in sorted(DIR.glob("*.py")) if f.stem not in SKIP and not f.stem.startswith("_")] if DIR.is_dir() else []


def _collect(mod) -> list[Strategy]:
    seen, out = set(), []
    for v in list(vars(mod).get("STRATEGIES", ()) or ()) + list(vars(mod).values()):
        if isinstance(v, Strategy) and id(v) not in seen:
            seen.add(id(v))
            out.append(v)
    return out


def _import(f: Path):
    name = f"Terminal.replay_terminal.strategies.{f.stem}"
    spec = importlib.util.spec_from_file_location(name, f)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _fits() -> str:
    """Which model fits are current: a strategy may read a model_<id> indicator."""
    try:
        from .. import models as MD
        return repr(MD.signature())
    except Exception:                                                           # noqa: BLE001  (the models package is optional)
        return ""


def _load(f: Path, sig) -> None:
    name = f.stem
    st = _files.setdefault(name, {"ids": [], "rejected": {}, "import_error": None})
    st["sig"] = sig
    try:
        mod = _import(f)
        found = _collect(mod)
        if not found:
            raise TypeError("defines no strategy (decorate a signals function with @strategy, or assign a Strategy object)")
    except Exception:                                                           # noqa: BLE001  (a plug-in may raise anything on import)
        st["import_error"] = traceback.format_exc(limit=4)
        return
    st["import_error"] = None
    for i in st["ids"]:
        if _registry.get(i) is not None and _registry[i]._file == name:
            del _registry[i]
    st["ids"], st["rejected"] = [], {}
    from . import selftest
    from .. import passcache as PC
    sha = hashlib.sha1(f.read_bytes()).hexdigest()[:12]
    t0 = time.perf_counter()
    for s in found:
        s._file, s.version, s.source_sha = name, sig[0], sha
        other = _registry.get(s.id)
        if other is not None and other._file != name:
            st["rejected"][str(s.id)] = f"DUPLICATE ID: '{s.id}' is already defined in {other._file}.py; give this one another id."
            continue
        if s.id in st["ids"]:
            st["rejected"][str(s.id)] = f"DUPLICATE ID: '{s.id}' is defined twice in this file."
            continue
        if SELFTEST:
            k = PC.key("strategy", str(s.id), [sha, {p.name: PC.file_sha(p) for d in (Path(__file__).parent, DIR.parent / "indicators") for p in sorted(d.glob("*.py"))},
                                               {p.name: PC.file_sha(p) for p in sorted(DIR.glob("_*.py"))}, PC.file_sha(PC.C.USER_DIR / "composites.json"), _fits()])
            fails = s.problems() if PC.get(k) is not None else selftest.check(s)[0]
            if not fails:
                PC.put(k, {"id": s.id})
        else:
            fails = s.problems()
        if fails:
            st["rejected"][str(s.id)] = "\n".join(fails)
            continue
        _registry[s.id] = s
        st["ids"].append(s.id)
    st["ms"] = (time.perf_counter() - t0) * 1000.0


def refresh() -> None:
    """(Re)load changed strategy files; drop the strategies of deleted files."""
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


def all_strategies() -> list[Strategy]:
    refresh()
    with _lock:
        return sorted(_registry.values(), key=lambda s: (s.category, s.name.lower()))


def get(strategy_id: str) -> Strategy | None:
    refresh()
    with _lock:
        return _registry.get(strategy_id)


def status() -> list[dict]:
    """One row per strategy found (and per file that failed to import): file, id, ok, message."""
    refresh()
    out = []
    with _lock:
        for name, st in sorted(_files.items()):
            if st["import_error"]:
                kept = ", ".join(st["ids"]) or "nothing"
                out.append({"file": name, "id": None, "ok": False, "stale": bool(st["ids"]), "message": f"failed to import (still serving the last version that loaded: {kept})\n{st['import_error']}"})
            out += [{"file": name, "id": i, "ok": True, "message": ""} for i in st["ids"]]
            out += [{"file": name, "id": i, "ok": False, "message": m} for i, m in st["rejected"].items()]
    return out


def errors() -> dict[str, str]:
    return {(r["file"] if r["id"] is None else f"{r['file']}:{r['id']}"): r["message"] for r in status() if not r["ok"]}
