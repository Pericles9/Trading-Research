"""Remembers which indicators and strategies have PASSED their load-time self-test, so a restart does not run them all again (the indicators alone take over a minute).

A pass is stored under a hash of everything that decides it: the plug-in's own files, the machinery that runs and tests it, and the Python / numpy / numba versions.
Change any of them and the key changes, so the full self-test runs again. Only passes are stored: a failure is always re-tested, and its reason is always fresh.
One small file per pass under cache/selftest/ (deletable at any time; several processes may write at once)."""
from __future__ import annotations

import hashlib
import json
import os
import platform
import threading
from pathlib import Path

from . import config as C

DIR = C.CACHE_DIR / "selftest"
ENABLED = os.environ.get("RT_SELFTEST_CACHE", "1") != "0"
_SHA: dict = {}


def file_sha(p) -> str:
    """Hash of a file's text, line endings normalised (two checkouts of one commit may differ in them); remembered until the file changes."""
    try:
        s = os.stat(p)
    except OSError:
        return "missing"
    sig, hit = (s.st_mtime_ns, s.st_size), _SHA.get(str(p))
    if hit and hit[0] == sig:
        return hit[1]
    h = hashlib.sha1(Path(p).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    _SHA[str(p)] = (sig, h)
    return h


def machinery() -> dict:
    """Everything shared that a self-test result can depend on."""
    import numba
    import numpy
    A = C.APP_DIR
    files = [f for f in sorted((A / "indicators").glob("*.py")) if (f.stem.startswith("_") and not f.stem.startswith("_agent_")) or f.stem == "base"]
    files += sorted((A / "models").glob("_*.py")) + [A / "plotting" / "expr.py", A / "plotting" / "regime.py", A / "halts.py", A / "day_store.py"]
    return {"env": [platform.python_version(), numpy.__version__, numba.__version__], "files": {f"{f.parent.name}/{f.name}": file_sha(f) for f in files}}


def key(kind: str, ident: str, parts) -> str:
    return hashlib.sha1(json.dumps([kind, ident, parts, machinery()], sort_keys=True, default=str).encode()).hexdigest()


def get(k: str) -> dict | None:
    if not ENABLED:
        return None
    try:
        return json.loads((DIR / f"{k}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def put(k: str, info: dict) -> None:
    if not ENABLED:
        return
    try:
        DIR.mkdir(parents=True, exist_ok=True)
        tmp = DIR / f".{k}.{os.getpid()}.{threading.get_ident()}.tmp"
        tmp.write_text(json.dumps(info), encoding="utf-8")
        os.replace(tmp, DIR / f"{k}.json")
    except OSError:
        pass                                                          # an optimisation, never a failure


# ---------------------------------------------------------------- testing many indicators at once, outside the server's process
def _warm_one(ident: str) -> tuple[str, bool]:
    from . import indicators as IND
    IND.SELFTEST = False                                              # load everything untested, then test just this one
    IND.all_indicators()
    ind = IND._registry.get(ident)
    if ind is None:
        return ident, False
    IND.SELFTEST = True
    try:
        plain = ind._file in IND._files
        return ident, not IND._tested(ind, IND._file_closure(ind._file) if plain else IND.version_of(ident))[0]
    finally:
        IND.SELFTEST = False


def _missing() -> list[str]:
    from . import indicators as IND
    IND.SELFTEST = False
    return [i.id for i in IND.all_indicators()
            if get(key("indicator", i.id, IND._file_closure(i._file) if i._file in IND._files else IND.version_of(i.id))) is None]


def warm(workers: int | None = None) -> int:
    """Self-test every indicator that has no remembered pass, in parallel processes. Returns how many were tested. Run as `python -m Terminal.replay_terminal.passcache`."""
    from concurrent.futures import ProcessPoolExecutor
    ids = _missing()
    if ids:
        with ProcessPoolExecutor(max_workers=workers or max(2, min(6, (os.cpu_count() or 4) // 2))) as ex:
            for ident, ok in ex.map(_warm_one, ids):
                print(f"{ident}: {'passed' if ok else 'not offered'}", flush=True)
    return len(ids)


def _all_key() -> str:
    from . import models as MD
    return key("all", "indicators", [{f.name: file_sha(f) for f in sorted((C.APP_DIR / "indicators").glob("*.py"))}, file_sha(C.USER_DIR / "composites.json"), repr(MD.signature())])


def load_for_server() -> None:
    """What the server runs in the background at start: load every indicator, then every strategy. When the code changed since they last passed, the tests run first in separate low-priority processes
    (a minute or two instead of nine, and the server stays responsive); until then /api/indicators says `loading`."""
    import subprocess
    import sys
    from . import indicators as IND
    k = _all_key()
    with IND._lock:                                                    # requests see "loading" instead of starting the same tests in this process
        if ENABLED and IND.SELFTEST and get(k) is None:
            try:
                subprocess.run([sys.executable, "-m", "Terminal.replay_terminal.passcache"], cwd=C.REPO, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               creationflags=getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0), timeout=1200)
            except (OSError, subprocess.SubprocessError):
                pass                                                   # the load below then tests them here
        IND.refresh()
        put(k, {"n": len(IND._registry)})
    from . import backtest as BT
    BT.refresh()                                                       # then the strategies (self-tested again after a code change, about half a minute), so the strategy library is ready when it is opened


if __name__ == "__main__":
    import time
    t0 = time.time()
    n = warm()
    print(f"{n} indicators tested in {time.time() - t0:.0f} s")
