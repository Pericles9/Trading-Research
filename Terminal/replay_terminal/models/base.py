"""The model plug-in interface. A model is one `.py` file in this folder (name not starting with `_`) with one decorated fit function:

    from .base import model

    @model(id="burst_ridge", name="Burst ridge", dataset="burst_v1", target="fwd_mid_bp_60", folds="half", embargo_days=5)
    def fit(X, y, info):
        from sklearn.linear_model import Ridge
        return Ridge(alpha=10.0).fit(X, y)

`fit(X, y, info)` gets the training rows of ONE walk-forward fold (X: float64 array rows x features, y: the target column) and returns a fitted object with
`predict(X)` (or `predict_proba(X)` for task="classification": the second column is used). `info` has the feature expressions, the fold, and per-row dates, tickers
and times, for a model that wants sample weights or groups. The object is pickled, so it must not hold open files or lambdas.

The harness, not the plug-in, decides what each fold may learn from (models/_fit.py): for a test period P (a year, half or quarter), the training rows are those dated
before P's first day minus `embargo_days`, of tickers that have NO in-scope event in P (ticker-blocked). An event is then predicted only by the fold of its own date, so a
model never sees its own date, anything later, or its own ticker's future. 2025 is never a test period (D40).

`predict_through="YYYY-MM-DD"` adds folds for the periods after the dataset's last date up to that date: each is trained on the dataset's rows (earlier dates, minus the embargo,
of tickers with no event in the period) and has no test rows, so no label after the dataset's end is read, and its events can still be predicted by `model_<id>`. This is how a
model developed on early years is read, frozen, on a held-out later slice."""
from __future__ import annotations

import re

_ID = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
FOLDS = ("year", "half", "quarter")
TASKS = ("regression", "classification")


class ModelError(ValueError):
    pass


class Model:
    def __init__(self, id, name, dataset, target, fit, features=None, folds="half", embargo_days=5, task="regression", min_train_rows=500, allow_nan=False,
                 doc="", category="Agent", max_train_rows=2_000_000, seed=0, predict_through=None):
        self.id, self.name, self.dataset, self.target, self._fit = id, name, dataset, target, fit
        self.features = None if features is None else tuple(features)
        self.folds, self.embargo_days, self.task = folds, embargo_days, task
        self.min_train_rows, self.allow_nan, self.doc, self.category = min_train_rows, bool(allow_nan), doc, category
        self.max_train_rows, self.seed = max_train_rows, seed
        self.predict_through = predict_through
        self._file = None
        self.source_sha = ""

    def __repr__(self):
        return f"<Model {self.id} on {self.dataset}:{self.target}>"

    def fit(self, X, y, info):
        return self._fit(X, y, info)

    def problems(self) -> list[str]:
        out = []
        if not isinstance(self.id, str) or not _ID.match(self.id):
            out.append(f"id {self.id!r} must be lower_snake_case, start with a letter, at most 40 characters")
        if not self.name:
            out.append("name is empty")
        if not isinstance(self.dataset, str) or not _ID.match(self.dataset):
            out.append(f"dataset {self.dataset!r} must name a dataset (build_dataset); lower_snake_case")
        if not isinstance(self.target, str) or not self.target:
            out.append("target must name a label column of the dataset (e.g. fwd_mid_bp_60)")
        if self.folds not in FOLDS:
            out.append(f"folds must be one of {FOLDS}")
        if not isinstance(self.embargo_days, (int, float)) or not 0 <= self.embargo_days <= 120:
            out.append("embargo_days must be between 0 and 120")
        if self.task not in TASKS:
            out.append(f"task must be one of {TASKS}")
        if not isinstance(self.min_train_rows, int) or self.min_train_rows < 20:
            out.append("min_train_rows must be an integer >= 20")
        if not isinstance(self.max_train_rows, int) or self.max_train_rows < self.min_train_rows:
            out.append("max_train_rows must be an integer >= min_train_rows")
        if self.features is not None and (not self.features or not all(isinstance(f, str) and f for f in self.features)):
            out.append("features must be None (every feature of the dataset) or a list of the dataset's feature expressions / columns")
        if self.predict_through is not None and (not isinstance(self.predict_through, str) or not re.match(r"^\d{4}-\d{2}-\d{2}$", self.predict_through)
                                                 or self.predict_through >= "2025-01-01"):
            out.append("predict_through must be None or an ISO date before 2025-01-01 (2025 is sealed, D40)")
        if not callable(self._fit):
            out.append("no fit function")
        return out

    def spec(self) -> dict:
        return {"id": self.id, "name": self.name, "dataset": self.dataset, "target": self.target, "features": list(self.features) if self.features else None,
                "folds": self.folds, "embargo_days": self.embargo_days, "task": self.task, "min_train_rows": self.min_train_rows, "max_train_rows": self.max_train_rows,
                "allow_nan": self.allow_nan, "predict_through": self.predict_through, "doc": self.doc, "category": self.category, "file": self._file, "sha": self.source_sha, "indicator": f"model_{self.id}"}


def model(**kw):
    """Decorator: turns `def fit(X, y, info)` into a registered Model. Takes the Model arguments; `doc` defaults to the function's docstring's first paragraph."""
    def wrap(fn):
        if "doc" not in kw:
            kw["doc"] = " ".join((fn.__doc__ or "").strip().split("\n\n")[0].split())
        return Model(fit=fn, **kw)
    return wrap


__all__ = ["Model", "model", "ModelError", "FOLDS", "TASKS"]
