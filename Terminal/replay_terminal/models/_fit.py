"""Walk-forward fitting of a model on its dataset (see base.py for the plug-in, __init__.py for how a fit is used).

Folds. The test periods are calendar years, halves or quarters, from the dataset's first date to 2024 (2025 is sealed, D40). For a test period P:
  train rows  = dataset rows dated before (P's first day - embargo_days), of tickers that have NO in-scope event in P (ticker-blocked: CLAUDE.md "no ticker on both sides"),
                at most max_train_rows of them (the most recent);
  test rows   = dataset rows dated inside P: predicted by this fold only, so the out-of-sample metrics are honest.
A period with fewer than min_train_rows training rows is left untrained: events in it get no prediction (NaN), never a prediction from a later fold.

Checks on every trained fold (a failure stops the fit, nothing is made current):
  rowwise     predict on the test rows equals predict on them in two halves (a prediction must not depend on which other rows are in the batch: that is how a sequence model
              would read the future through the batch)
  determinism predict twice gives the same numbers
  shape       one finite-or-NaN number per row
Out-of-sample metrics per fold and pooled: n, n_tickers, Pearson and Spearman correlation with the target, MSE, the target's mean, and the mean target in each prediction quintile
(the shape, not one number); for task='classification' also AUC and the base rate. Pooled metrics cluster nothing: read them with the per-fold spread."""
from __future__ import annotations

import hashlib
import json
import os
import pickle
import time
from datetime import date, timedelta

import numpy as np

from .base import ModelError
from . import _dataset as DS

SEALED_FROM = "2025-01-01"


def periods(kind: str, first: str, last: str) -> list[dict]:
    """[{key, start, end}] covering first..last (ISO dates), period starts aligned to the calendar."""
    y0, y1 = int(first[:4]), int(min(last, "2024-12-31")[:4])
    out = []
    for y in range(y0, y1 + 1):
        if kind == "year":
            spans = [(f"{y}", date(y, 1, 1), date(y, 12, 31))]
        elif kind == "half":
            spans = [(f"{y}H1", date(y, 1, 1), date(y, 6, 30)), (f"{y}H2", date(y, 7, 1), date(y, 12, 31))]
        else:
            spans = [(f"{y}Q{q}", date(y, 3 * q - 2, 1), (date(y, 3 * q + 1, 1) if q < 4 else date(y + 1, 1, 1)) - timedelta(days=1)) for q in (1, 2, 3, 4)]
        for k, s, e in spans:
            if e.isoformat() < first or s.isoformat() > last:
                continue
            out.append({"key": k, "start": s.isoformat(), "end": e.isoformat()})
    return [p for p in out if p["start"] < SEALED_FROM]


def _metrics(y: np.ndarray, p: np.ndarray, task: str) -> dict:
    ok = np.isfinite(y) & np.isfinite(p)
    y, p = y[ok], p[ok]
    out = {"n": int(y.size)}
    if y.size < 3:
        return out
    from scipy import stats
    out["target_mean"] = float(y.mean())
    out["pred_mean"] = float(p.mean())
    out["mse"] = float(np.mean((y - p) ** 2))
    if np.std(p) > 0 and np.std(y) > 0:
        out["pearson"] = float(np.corrcoef(y, p)[0, 1])
        out["spearman"] = float(stats.spearmanr(y, p).statistic)
    if y.size >= 25:
        qs = np.quantile(p, [0.2, 0.4, 0.6, 0.8])
        b = np.searchsorted(qs, p, "right")
        out["by_pred_quintile"] = [{"q": int(k + 1), "n": int((b == k).sum()), "target_mean": float(y[b == k].mean()) if (b == k).any() else None,
                                    "pred_mean": float(p[b == k].mean()) if (b == k).any() else None} for k in range(5)]
    if task == "classification":
        out["base_rate"] = float(y.mean())
        if 0 < y.sum() < y.size:
            from sklearn.metrics import roc_auc_score
            out["auc"] = float(roc_auc_score(y, p))
    return out


def fit(m, catalog_df, progress=None, cancel=None) -> dict:
    """Fit every fold of model `m` (a base.Model), save the fold objects and the manifest under user/models/<id>/<fit hash>/, and make it current. Returns the manifest."""
    from . import ART, feature_composites, refresh
    df, meta = DS.load(m.dataset)
    cols_by_expr = {f["expr"]: f["col"] for f in meta["features"]}
    cols = [f["col"] for f in meta["features"]]
    if m.features:
        try:
            sel = [cols_by_expr.get(f, f) for f in m.features]
        except KeyError:
            sel = []
        unknown = [f for f, c in zip(m.features, sel) if c not in cols]
        if unknown:
            raise ModelError(f"features {unknown} are not in dataset '{m.dataset}' (it has {list(cols_by_expr)})")
        cols = sel
    exprs = [next(f["expr"] for f in meta["features"] if f["col"] == c) for c in cols]
    labels = {lb["col"] for lb in meta["labels"]}
    if m.target not in labels:
        raise ModelError(f"target '{m.target}' is not a label of dataset '{m.dataset}' (it has {sorted(labels)})")
    feature_composites(exprs, meta["spec"]["step_s"])                          # the features must still build against today's indicators (they are what predicts)
    df = df[df["date"] < SEALED_FROM]
    y_all = df[m.target].to_numpy(dtype=np.float64)
    X_all = df[cols].to_numpy(dtype=np.float64)
    keep = np.isfinite(y_all) & (np.ones(len(df), bool) if m.allow_nan else np.isfinite(X_all).all(axis=1))
    df, X_all, y_all = df[keep], X_all[keep], y_all[keep]
    if m.task == "classification" and len(y_all) and not set(np.unique(y_all)) <= {0.0, 1.0}:
        raise ModelError(f"task='classification' needs a 0/1 target; '{m.target}' is continuous (make the model a regression, or a dataset label that is 0/1)")
    if not len(df):
        raise ModelError("no usable rows (every row has a blank target or feature)")
    dates = df["date"].astype(str).to_numpy()
    tick = df["ticker"].astype(str).to_numpy()
    tms = df["t_ms"].to_numpy(dtype=np.float64)
    cat = catalog_df[catalog_df.in_scope.astype(bool)][["ticker", "date"]].dropna()
    last = max(str(dates.max()), m.predict_through or "")                      # predict_through: folds past the dataset's end, trained on it, with no test rows
    pers = periods(m.folds, str(dates.min()), last)
    fit_hash = hashlib.sha1(json.dumps({"model": m.id, "sha": m.source_sha, "dataset": meta["hash"], "cols": cols, "target": m.target, "folds": m.folds, "embargo": m.embargo_days,
                                        "min": m.min_train_rows, "max": m.max_train_rows, "nan": m.allow_nan, "task": m.task}
                                       | ({"through": m.predict_through} if m.predict_through else {}), sort_keys=True).encode()).hexdigest()[:12]
    out_dir = ART / m.id / fit_hash
    out_dir.mkdir(parents=True, exist_ok=True)
    folds, oos_y, oos_p, oos_fold = [], [], [], []
    t0 = time.time()
    for k, P in enumerate(pers):
        if cancel is not None and cancel.is_set():
            raise ModelError("cancelled")
        cut = (date.fromisoformat(P["start"]) - timedelta(days=float(m.embargo_days))).isoformat()
        blocked = set(cat[(cat.date >= P["start"]) & (cat.date <= P["end"])].ticker)
        tr = (dates < cut) & ~np.isin(tick, list(blocked))
        te = (dates >= P["start"]) & (dates <= P["end"])
        idx = np.flatnonzero(tr)
        if idx.size > m.max_train_rows:
            idx = idx[np.argsort(dates[idx], kind="stable")][-m.max_train_rows:]
        f = {"key": P["key"], "start": P["start"], "end": P["end"], "train_cut": cut, "n_blocked_tickers": len(blocked), "n_train": int(idx.size),
             "n_test": int(te.sum()), "trained": False}
        if idx.size >= m.min_train_rows:
            info = {"features": exprs, "columns": cols, "fold": dict(f), "dates": dates[idx], "tickers": tick[idx], "t_ms": tms[idx], "task": m.task, "seed": m.seed}
            try:
                obj = m.fit(X_all[idx], y_all[idx], info)
            except Exception as e:                                           # noqa: BLE001
                raise ModelError(f"fold {P['key']}: fit raised {type(e).__name__}: {e}") from None
            pred = _predict(obj, m.task, X_all[te] if te.any() else X_all[idx][:64])
            _checks(obj, m.task, X_all[te] if te.sum() >= 4 else X_all[idx][:64], P["key"])
            with open(out_dir / f"fold_{P['key']}.pkl", "wb") as fh:
                pickle.dump(obj, fh)
            f.update({"trained": True, "train_max_date": str(dates[idx].max()), "train_min_date": str(dates[idx].min()), "n_train_tickers": int(len(set(tick[idx]))),
                      "train_tickers": sorted(set(tick[idx]))})
            if te.any():
                f["oos"] = _metrics(y_all[te], pred, m.task)
                f["oos"]["n_tickers"] = int(len(set(tick[te])))
                oos_y.append(y_all[te]); oos_p.append(pred); oos_fold.append(np.full(int(te.sum()), k))
        else:
            f["train_max_date"] = None
            f["why_untrained"] = f"{idx.size} training rows < min_train_rows {m.min_train_rows}"
        folds.append(f)
        if progress:
            progress(k + 1, len(pers), 0)
    if not any(f["trained"] for f in folds):
        raise ModelError(f"no fold had {m.min_train_rows} training rows: the dataset is too small or too short for {m.folds} folds (a dev-sample dataset has few events per period; "
                         f"try folds='year', a smaller min_train_rows, or a larger dataset)")
    pooled = _metrics(np.concatenate(oos_y), np.concatenate(oos_p), m.task) if oos_y else {"n": 0}
    spread = [f["oos"].get("spearman") for f in folds if f.get("oos") and f["oos"].get("spearman") is not None]
    man = {"model": m.id, "name": m.name, "fit_hash": fit_hash, "sha": m.source_sha, "file": m._file, "dataset": m.dataset, "dataset_hash": meta["hash"], "dataset_tier": meta.get("tier"),
           "features": exprs, "columns": cols, "step_s": meta["spec"]["step_s"], "lag_ms": meta["spec"]["lag_ms"], "target": m.target, "task": m.task, "folds_kind": m.folds,
           "embargo_days": m.embargo_days, "allow_nan": m.allow_nan, "predict_through": m.predict_through, "folds": folds, "oos": pooled,
           "oos_spearman_by_fold": {"n_folds": len(spread), "min": min(spread) if spread else None, "median": float(np.median(spread)) if spread else None, "max": max(spread) if spread else None},
           "n_rows": int(len(df)), "created": time.time(), "elapsed_s": time.time() - t0,
           "reading": "Each fold predicts only its own test period, trained on earlier dates (minus the embargo) of tickers absent from that period. Pooled OOS metrics mix periods; "
                      "the per-fold spread says how stable they are. A dev-sample dataset is exploration: tens of events, not evidence."}
    (out_dir / "manifest.json").write_text(json.dumps(man, indent=1, default=str), encoding="utf-8")
    cur = ART / m.id / "current.json"
    tmp = cur.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps({"fit": fit_hash, "made_current": time.time()}), encoding="utf-8")
    os.replace(tmp, cur)
    refresh()
    return man


def _predict(obj, task, Xm):
    if task == "classification" and hasattr(obj, "predict_proba"):
        return np.asarray(obj.predict_proba(Xm))[:, 1].astype(np.float64)
    if not hasattr(obj, "predict"):
        raise ModelError("fit() must return an object with predict(X) (or predict_proba for a classification)")
    return np.asarray(obj.predict(Xm), dtype=np.float64).reshape(-1)


def _checks(obj, task, Xm, key):
    a = _predict(obj, task, Xm)
    if a.shape != (Xm.shape[0],):
        raise ModelError(f"fold {key}: predict returned shape {a.shape} for {Xm.shape[0]} rows (one number per row)")
    b = _predict(obj, task, Xm)
    if not np.allclose(a, b, equal_nan=True, rtol=1e-9, atol=1e-12):
        raise ModelError(f"fold {key}: NONDETERMINISTIC predict (two calls on the same rows differ)")
    h = Xm.shape[0] // 2
    c = np.concatenate([_predict(obj, task, Xm[:h]), _predict(obj, task, Xm[h:])])
    if not np.allclose(a, c, equal_nan=True, rtol=1e-7, atol=1e-9):
        raise ModelError(f"fold {key}: ROWWISE: predict on the rows in two halves differs from predict on them all at once, so a prediction depends on the other rows in the batch "
                         f"(a model that reads later rows through the batch would see the future). Predict each row from that row alone.")
