"""Finished batch runs on disk: user/backtests/<run_hash>/{config.json, trades.parquet, events.parquet, summary.json}  (user/ is git-ignored: a run is research output of this machine, not the dataset).

The CONFIG hash covers what decides a trade: the strategy's id and source sha, its resolved parameters, the engine settings (resolved, cost stack included) and the engine version. The RUN hash adds the
event set. The same hashes name the figures' captions, so a picture can always be traced to the exact run that drew it. A run is immutable: asking for the same hash again returns the saved run.
Writes go to a temporary folder that is renamed into place, so a crash never leaves half a run that looks complete."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import threading
import time
from pathlib import Path

import orjson
import pandas as pd

from .. import config as C

DIR = C.USER_DIR / "backtests"
_lock = threading.Lock()
SCHEMA = 1


def _h(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:12]


def config_hash(strategy_id: str, sha: str, params: dict, settings: dict, engine: str, deps: str | None = None) -> str:
    """deps: the version hash of the indicators, composites and models the strategy names (indicators.deps_hash), so a changed indicator is a new configuration."""
    d = {"strategy": strategy_id, "sha": sha, "params": params, "settings": settings, "engine": engine}
    if deps is not None:
        d["deps"] = deps
    return _h(d)


def run_hash(chash: str, ehash: str, control: dict | None = None) -> str:
    """The run's name: its configuration and event set, and the random-entry control when one is asked for (a run without it keeps the name it always had)."""
    d = {"config": chash, "events": ehash, "schema": SCHEMA}
    if control and control.get("reps"):
        d["control"] = {"reps": int(control["reps"]), "seed": int(control.get("seed", 0))}
    return _h(d)


def path(rh: str) -> Path:
    if not rh or not all(c in "0123456789abcdef" for c in rh) or len(rh) > 32:
        raise KeyError(rh)
    return DIR / rh


def exists(rh: str) -> bool:
    try:
        return (path(rh) / "summary.json").is_file()
    except KeyError:
        return False


def _clean_df(df: pd.DataFrame) -> pd.DataFrame:
    """Parquet needs one type per column: an all-None column or a mixed one becomes plain object -> string/float."""
    df = df.copy()
    for c in df.columns:
        if df[c].dtype == object:
            vals = df[c].dropna()
            if vals.empty:
                df[c] = pd.Series([None] * len(df), dtype="float64")
            elif vals.map(lambda x: isinstance(x, bool)).all():
                df[c] = df[c].astype("boolean")
            elif vals.map(lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)).all():
                df[c] = pd.to_numeric(df[c], errors="coerce")
            else:
                df[c] = df[c].map(lambda x: None if x is None else str(x))
    return df


def save(rh: str, config: dict, trades: pd.DataFrame, events: pd.DataFrame, summary: dict) -> Path:
    dest = path(rh)
    DIR.mkdir(parents=True, exist_ok=True)
    tmp = DIR / f".{rh}.{os.getpid()}.{threading.get_ident()}.tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        (tmp / "config.json").write_text(json.dumps(config, indent=1, default=str), encoding="utf-8")
        _clean_df(trades).to_parquet(tmp / "trades.parquet", index=False)
        _clean_df(events).to_parquet(tmp / "events.parquet", index=False)
        (tmp / "summary.json").write_text(json.dumps(summary, indent=1, default=str), encoding="utf-8")        # last: its presence marks a complete run
        with _lock:
            shutil.rmtree(dest, ignore_errors=True)
            os.replace(tmp, dest)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return dest


def load(rh: str) -> dict:
    """{config, summary, trades (DataFrame), events (DataFrame)}; KeyError when there is no such complete run."""
    p = path(rh)
    if not (p / "summary.json").is_file():
        raise KeyError(rh)
    return {"config": json.loads((p / "config.json").read_text(encoding="utf-8")), "summary": json.loads((p / "summary.json").read_text(encoding="utf-8")),
            "trades": pd.read_parquet(p / "trades.parquet"), "events": pd.read_parquet(p / "events.parquet")}


_HEADS: dict = {"dir": None, "rows": {}}                # {run hash: [signature, row]}: the list's rows, so the config and summary of every run are not re-read each time
_HEADS_V = 1


def _heads_file() -> Path:
    return DIR / ".cache" / f"listing_v{_HEADS_V}.json"


def listing() -> list[dict]:
    """Every complete run, newest first: its config header and the few numbers a list needs. A run's row is read once and kept (in memory and in .cache/) until its files change."""
    if not DIR.is_dir():
        return []
    with _lock:
        if _HEADS["dir"] != str(DIR):
            try:
                rows = json.loads(_heads_file().read_text(encoding="utf-8"))
            except (OSError, ValueError):
                rows = {}
            _HEADS.update(dir=str(DIR), rows=rows if isinstance(rows, dict) else {})
        old = _HEADS["rows"]
    new, fresh = {}, 0
    for e in os.scandir(DIR):
        if e.name.startswith("."):
            continue
        p = Path(e.path)
        try:
            a, b = os.stat(p / "summary.json"), os.stat(p / "config.json")
        except OSError:
            continue
        sig = [a.st_mtime_ns, a.st_size, b.st_mtime_ns, b.st_size]
        hit = old.get(e.name)
        if hit and hit[0] == sig:
            new[e.name] = hit
            continue
        row = _head(p)
        if row is not None:
            new[e.name] = [sig, row]
            fresh += 1
    with _lock:
        if _HEADS["dir"] == str(DIR):
            _HEADS["rows"] = new
    if fresh or len(new) != len(old):
        cache_put(_heads_file().stem, new)
    return sorted((dict(r) for _, r in new.values()), key=lambda r: r.get("created") or 0, reverse=True)


def _head(p: Path) -> dict | None:
    try:
        cfg = json.loads((p / "config.json").read_text(encoding="utf-8"))
        sm = json.loads((p / "summary.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    nb = (sm.get("net_bp") or {})
    ci = sm.get("net_bp_ci_by_ticker") or {}
    wr = sm.get("win_rate") or {}
    return {"hash": p.name, "config_hash": cfg.get("config_hash"), "strategy": cfg.get("strategy"), "strategy_name": cfg.get("strategy_name"), "tier": cfg.get("tier"),
                "events_desc": cfg.get("events_desc"), "n_events": cfg.get("n_events"), "created": cfg.get("created"), "elapsed_s": cfg.get("elapsed_s"),
                "n": sm.get("n", 0), "mean_net_bp": nb.get("mean"), "total_pnl_usd": sm.get("total_pnl_usd"), "params": cfg.get("params"), "label": cfg.get("label"), "control": bool(cfg.get("control")), "sweep": cfg.get("sweep"), "grid": cfg.get("grid"),
                "single": bool(cfg.get("single")), "n_closed": sm.get("n_closed"), "n_tickers": sm.get("n_tickers"), "median_net_bp": nb.get("median"),
                "ci_lo": ci.get("lo"), "ci_hi": ci.get("hi"), "ci_clusters": ci.get("n_clusters"), "win_share": wr.get("share"),
                "mean_stack_bp": (sm.get("net_stack_bp") or {}).get("mean"), "settings": cfg.get("settings"), "sha": cfg.get("sha"),
                "mean_net_cents": (sm.get("net_cents") or {}).get("mean"), "control_p_ge": (sm.get("control") or {}).get("p_ge"), "control_null_mean": (sm.get("control") or {}).get("null_mean")}


# ---------------------------------------------------------------- computed results kept beside the runs (Monte Carlo, walk-forward, figures)
def _code_sha() -> str:
    """A fingerprint of the code that computes derived results: a cached figure or Monte Carlo is only reused while the code that drew it is unchanged."""
    h = hashlib.sha256()
    here = Path(__file__).resolve().parent
    for f in ("figures.py", "metrics.py", "robust.py", "robust_figures.py", "null.py"):
        try:
            h.update((here / f).read_bytes())
        except OSError:
            pass
    return h.hexdigest()[:10]


CODE_SHA = _code_sha()


def cache_key(*parts) -> str:
    return _h({"parts": parts, "code": CODE_SHA, "schema": SCHEMA})


def cache_get(key: str):
    """A saved derived result (a dict), or None. A run is immutable, so a result computed from it stays valid until the code that computed it changes (the key carries the code's fingerprint)."""
    f = DIR / ".cache" / f"{key}.json"
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def cache_put(key: str, obj) -> None:
    d = DIR / ".cache"
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / f".{key}.{os.getpid()}.{threading.get_ident()}.tmp"
    try:
        tmp.write_bytes(orjson.dumps(obj, option=orjson.OPT_SERIALIZE_NUMPY | orjson.OPT_NON_STR_KEYS))        # the same encoding the server answers with (numpy arrays, NaN as null)
        os.replace(tmp, d / f"{key}.json")
    except OSError:
        tmp.unlink(missing_ok=True)


# ---------------------------------------------------------------- checkpoints: the events of a batch that has finished, kept until the whole run is saved
def partial_dir(rh: str) -> Path:
    return DIR / ".partial" / path(rh).name


def partial_put(rh: str, key: str, res: dict) -> None:
    """One finished event of a run in progress (key = 'TICKER|DATE'). A run interrupted by a cancel, a crash or a restart then continues from these instead of from nothing."""
    import pickle
    d = partial_dir(rh)
    d.mkdir(parents=True, exist_ok=True)
    safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in key)
    tmp = d / f".{safe}.{threading.get_ident()}.tmp"
    try:
        tmp.write_bytes(pickle.dumps({"key": key, "res": res}, protocol=4))
        os.replace(tmp, d / f"{safe}.pkl")
    except OSError:
        tmp.unlink(missing_ok=True)


def partial_get(rh: str) -> dict:
    """{'TICKER|DATE': result} of the events already finished for this run (an unreadable file is skipped: that event simply runs again)."""
    import pickle
    out = {}
    d = partial_dir(rh)
    if d.is_dir():
        for f in d.glob("*.pkl"):
            try:
                o = pickle.loads(f.read_bytes())
                out[o["key"]] = o["res"]
            except Exception:                                     # noqa: BLE001
                continue
    return out


def partial_clear(rh: str) -> None:
    shutil.rmtree(partial_dir(rh), ignore_errors=True)


def now() -> float:
    return time.time()
