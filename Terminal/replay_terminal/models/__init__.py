"""Models: learned predictors an indicator or strategy can use, fitted walk-forward so that no prediction ever comes from a model that saw its own date, a later date, or its own ticker.

Three pieces, each one file or folder:
  * a DATASET (models/_dataset.py, user/datasets/<name>/): rows on a fixed decision lattice of many events, each with FEATURES (expressions over indicators, computed exactly as a
    strategy sees them: causal, as of the decision time minus the signal lag) and LABELS (forward returns and excursions over a horizon, which do look ahead: they are the targets);
  * a MODEL plug-in (models/<id>.py, see base.py): which dataset, which target, and a fit(X, y, info) function;
  * a FIT (models/_fit.py, user/models/<id>/): one fitted object per walk-forward fold (test period = a year, half or quarter; training rows strictly before it, minus an embargo, of
    tickers with no event in it), with every fold's out-of-sample metrics.
A fitted model is offered as an indicator, `model_<id>` (category "Models"): its value at a time is the prediction from the features as of that time, by the fold of that session's date.
It is self-tested like any indicator. `feed.model(id).predict(grid)` and `ctx.model(id)` give the same numbers.

Model files are re-imported when they change; a file that fails to import keeps its last good version, as indicators and strategies do. Fits live under user/ (git-ignored)."""
from __future__ import annotations

import hashlib
import importlib
import json
import os
import sys
import threading
import traceback
from collections import OrderedDict
from pathlib import Path

import numpy as np

from .. import config as C
from .base import FOLDS, TASKS, Model, ModelError, model  # noqa: F401  (re-exported)

DIR = Path(__file__).resolve().parent
ART = C.USER_DIR / "models"
SKIP = {"__init__", "base"}
_lock = threading.RLock()
_files: dict[str, dict] = {}
_registry: dict[str, Model] = {}
_FOLD_CACHE: OrderedDict = OrderedDict()
_FOLD_LOCK = threading.Lock()
_MANIFESTS: dict = {}


def plugin_files() -> list[Path]:
    return [f for f in sorted(DIR.glob("*.py")) if f.stem not in SKIP and not f.stem.startswith("_")]


def _collect(mod) -> list[Model]:
    seen, out = set(), []
    for v in list(vars(mod).get("MODELS", ()) or ()) + list(vars(mod).values()):
        if isinstance(v, Model) and id(v) not in seen:
            seen.add(id(v))
            out.append(v)
    return out


def _load(f: Path, sig) -> None:
    name = f.stem
    st = _files.setdefault(name, {"ids": [], "rejected": {}, "import_error": None})
    st["sig"] = sig
    mod_name = f"{__name__}.{name}"
    try:
        from ..indicators import _import_file
        mod = _import_file(mod_name, f)
        found = _collect(mod)
        if not found:
            raise TypeError("defines no model (decorate a fit(X, y, info) function with @model)")
    except Exception:                                                           # noqa: BLE001
        st["import_error"] = traceback.format_exc(limit=4)
        return
    st["import_error"] = None
    for i in st["ids"]:
        if _registry.get(i) is not None and _registry[i]._file == name:
            del _registry[i]
    st["ids"], st["rejected"] = [], {}
    sha = hashlib.sha1(f.read_bytes()).hexdigest()[:12]
    for m in found:
        m._file, m.source_sha = name, sha
        other = _registry.get(m.id)
        if other is not None and other._file != name:
            st["rejected"][m.id] = f"DUPLICATE ID: '{m.id}' is already defined in {other._file}.py"
            continue
        fails = m.problems()
        if fails:
            st["rejected"][str(m.id)] = "\n".join(fails)
            continue
        _registry[m.id] = m
        st["ids"].append(m.id)


def refresh() -> None:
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


def all_models() -> list[Model]:
    refresh()
    with _lock:
        return sorted(_registry.values(), key=lambda m: m.id)


def get(model_id: str) -> Model | None:
    refresh()
    with _lock:
        return _registry.get(model_id)


def status() -> list[dict]:
    refresh()
    out = []
    with _lock:
        for name, st in sorted(_files.items()):
            if st["import_error"]:
                out.append({"file": name, "id": None, "ok": False, "message": f"failed to import\n{st['import_error']}"})
            out += [{"file": name, "id": i, "ok": True, "message": ""} for i in st["ids"]]
            out += [{"file": name, "id": i, "ok": False, "message": m} for i, m in st["rejected"].items()]
    return out


def errors() -> dict[str, str]:
    return {(r["file"] if r["id"] is None else f"{r['file']}:{r['id']}"): r["message"] for r in status() if not r["ok"]}


# ---------------------------------------------------------------------------------------------------------- features (shared by datasets and predictions)
_COMPS: dict = {}


def feature_composites(exprs, step_s: float):
    """One composite indicator per feature expression (validated: indicators that exist, no hindsight functions, no model_ indicators), cached per process."""
    from .. import indicators as IND
    from ..indicators import _composite as CP
    IND.refresh()                                                                # a fresh process has not loaded the indicators yet (a stat per file once it has)
    out = []
    for k, e in enumerate(exprs):
        key = (e, float(step_s))
        c = _COMPS.get(key)
        if c is None:
            try:
                from ..plotting import expr as X
                refs = [r.name for r in X.parse(e).refs()]
            except Exception as ex:                                     # noqa: BLE001
                raise ModelError(f"feature {k} ({e!r}): {ex}") from None
            bad = [r for r in refs if r.startswith("model_")]
            if bad:
                raise ModelError(f"feature {k} ({e!r}) uses another model ({', '.join(bad)}); a dataset's features are indicators, composites and expressions")
            try:
                c = CP.build({"id": f"mfeat_{hashlib.sha1(e.encode()).hexdigest()[:10]}", "name": f"feature {k}", "expr": e, "step_s": float(step_s)})
            except CP.CompositeError as ex:
                raise ModelError(f"feature {k} ({e!r}): {ex}") from None
            _COMPS[key] = c
        out.append(c)
    return out


def features_at(feed, grid, comps) -> np.ndarray:
    """(len(grid), n_features): every feature as of each grid time minus the feed's lag, blank inside known halts (exactly what a strategy and an indicator see)."""
    from .. import indicators as IND
    g = np.asarray(grid, dtype=np.float64)
    Xm = np.full((g.size, len(comps)), np.nan)
    for j, c in enumerate(comps):
        Xm[:, j] = IND._blank_halts(c, c.evaluate(feed, g, {}), feed, g)["value"]
    return Xm


def sessions_back(comps) -> int:
    return max([0] + [int(c.sessions_back) for c in comps])


# ---------------------------------------------------------------------------------------------------------- fits on disk
def model_dir(model_id: str) -> Path:
    return ART / model_id


def current(model_id: str) -> dict | None:
    """The manifest of a model's current fit (user/models/<id>/current.json -> <fit hash>/manifest.json), cached by file signature."""
    p = model_dir(model_id) / "current.json"
    try:
        st = os.stat(p)
    except OSError:
        return None
    sig = (st.st_mtime_ns, st.st_size)
    hit = _MANIFESTS.get(model_id)
    if hit and hit[0] == sig:
        return hit[1]
    try:
        fh = json.loads(p.read_text(encoding="utf-8"))["fit"]
        man = json.loads((model_dir(model_id) / fh / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, KeyError):
        return None
    _MANIFESTS[model_id] = (sig, man)
    return man


def fitted() -> list[dict]:
    """Every model with a current fit: [{id, manifest}] (the file may since have been removed: its fit still predicts, from the pickles)."""
    out = []
    if ART.is_dir():
        for d in sorted(ART.iterdir()):
            if d.is_dir():
                m = current(d.name)
                if m is not None:
                    out.append({"id": d.name, "manifest": m})
    return out


def signature() -> tuple:
    """Changes whenever a fit is made current (the indicator registry rebuilds the model_ indicators then)."""
    out = []
    if ART.is_dir():
        for d in sorted(ART.iterdir()):
            try:
                s = os.stat(d / "current.json")
                out.append((d.name, s.st_mtime_ns, s.st_size))
            except OSError:
                continue
    return tuple(out)


def _fold_object(model_id: str, fit_hash: str, fold_key: str):
    key = (model_id, fit_hash, fold_key)
    with _FOLD_LOCK:
        if key in _FOLD_CACHE:
            _FOLD_CACHE.move_to_end(key)
            return _FOLD_CACHE[key]
    import pickle
    refresh()                                                                      # an object of a class defined in a model file needs that module imported
    with open(model_dir(model_id) / fit_hash / f"fold_{fold_key}.pkl", "rb") as fh:
        obj = pickle.load(fh)
    with _FOLD_LOCK:
        _FOLD_CACHE[key] = obj
        while len(_FOLD_CACHE) > 32:
            _FOLD_CACHE.popitem(last=False)
    return obj


def fold_for(man: dict, date: str | None, ticker: str | None):
    """The fold that may predict an event on `date` of `ticker`: the one whose test period holds the date, if its training rows all predate the date and exclude the ticker.
    None when there is none (before the first trained period, an untrained fold, 2025). With no date (the synthetic self-test tape) the last trained fold."""
    folds = [f for f in man["folds"] if f.get("trained")]
    if not folds:
        return None
    if not date or date == "synthetic":
        return folds[-1]
    for f in folds:
        if f["start"] <= date <= f["end"]:
            if f["train_max_date"] is not None and f["train_max_date"] >= date:
                return None
            if ticker and ticker in set(f.get("train_tickers") or ()):
                return None
            return f
    return None


def predict_rows(model_id: str, man: dict, fold: dict, Xm: np.ndarray) -> np.ndarray:
    obj = _fold_object(model_id, man["fit_hash"], fold["key"])
    out = np.full(Xm.shape[0], np.nan)
    ok = np.ones(Xm.shape[0], dtype=bool) if man.get("allow_nan") else np.isfinite(Xm).all(axis=1)
    if ok.any():
        if man.get("task") == "classification" and hasattr(obj, "predict_proba"):
            v = np.asarray(obj.predict_proba(Xm[ok]))[:, 1]
        else:
            v = np.asarray(obj.predict(Xm[ok]), dtype=np.float64).reshape(-1)
        out[ok] = v
    return out


class View:
    """`feed.model(id)`: the model's predictions on this feed. predict(grid) -> one value per grid time, NaN where a feature is blank or no fold may predict that session's date."""

    def __init__(self, model_id: str, feed):
        self.id, self.feed = model_id, feed
        self.manifest = current(model_id)

    def _check(self):
        if self.manifest is None:
            raise ModelError(f"model '{self.id}' has no fit: write models/{self.id}.py and run fit_model")

    def folds(self) -> list[dict]:
        self._check()
        return [{k: f.get(k) for k in ("key", "start", "end", "trained", "n_train", "train_max_date")} for f in self.manifest["folds"]]

    def predict(self, grid) -> np.ndarray:
        self._check()
        man = self.manifest
        src = getattr(self.feed, "_src", None)
        if src is not None:
            src.models_touched = True                                         # the self-test lists 'model' among what an indicator reads
        g = np.asarray(grid, dtype=np.float64)
        out = np.full(g.size, np.nan)
        if not g.size:
            return out
        comps = feature_composites(man["features"], man["step_s"])
        Xm = features_at(self.feed, g, comps)
        from ..indicators._feed import slot_start
        ss = slot_start(g - self.feed.lag_ms)
        dates = dict(zip([float(s) for s in self.feed.sessions], self.feed.dates)) if len(self.feed.dates) == len(self.feed.sessions) else {}
        tk = (self.feed.context or {}).get("ticker")
        for s in sorted(set(ss.tolist())):
            d = dates.get(float(s)) if dates else None
            fold = fold_for(man, d if (d and tk) else None, tk)
            if fold is None:
                continue
            idx = np.flatnonzero(ss == s)
            out[idx] = predict_rows(self.id, man, fold, Xm[idx])
        return out


def view(model_id: str, feed) -> View:
    return View(model_id, feed)


# ---------------------------------------------------------------------------------------------------------- the model_ indicators
def make_indicator(model_id: str, man: dict):
    """The indicator `model_<id>`: the current fit's prediction. Its version names the fit, so a strategy that uses it is re-hashed when it is refitted."""
    from ..indicators.base import Indicator, Output
    mid = model_id

    def compute(feed, grid, p):
        return feed.model(mid).predict(grid)
    unit = "p" if man.get("task") == "classification" else man.get("target_unit", "")
    ind = Indicator(id=f"model_{mid}", name=f"Model: {man.get('name') or mid}", pane="sub", unit=unit, color="#c58af9", category="Models", compute=compute,
                    doc=f"Walk-forward prediction of {man['target']} by model '{mid}' (fit {man['fit_hash']}, {man['folds_kind']} folds, embargo {man['embargo_days']} d, ticker-blocked): "
                        f"each session is predicted by the fold whose test period holds its date. Blank where a feature is blank or no fold may predict the date.",
                    outputs=(Output("value", f"model {mid}"),), sessions_back=sessions_back(feature_composites(man["features"], man["step_s"])), selftest="light")
    ind.model_id, ind.model_version = mid, f"m:{man['fit_hash']}"
    ind.dep_ids = tuple(sorted({d for c in feature_composites(man["features"], man["step_s"]) for d in c.deps}))
    return ind


__all__ = ["Model", "model", "ModelError", "View", "view", "current", "fitted", "fold_for", "feature_composites", "features_at", "all_models", "get", "status", "errors"]
