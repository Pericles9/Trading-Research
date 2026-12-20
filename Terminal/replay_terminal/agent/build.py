"""Agent tools that BUILD things: indicators (plug-in files), composites (saved expressions), datasets and models. Mixed into service.Service.

The rules, enforced here:
  * An indicator file is staged, imported and self-tested on synthetic sessions (look-ahead at several clocks and lags, zoom, lag, view, halts, the event's crossing time, the market
    panel's membership), then checked for look-ahead on a REAL event (the values at three Replay clocks must equal the full day's, `peek_free`), and only then installed into
    indicators/. A file that already exists is replaced only with overwrite=true, keeps a backup (user/agent/indicator_backups/), and must be one an agent wrote (the human's own files
    are not replaced unless RT_AGENT_EDIT_HUMAN=1).
  * A composite is checked by the composite machinery (no hindsight functions, known indicators, no loops) and self-tested before it is saved; replacing one needs overwrite=true.
  * A dataset's events are resolved with 2025 sealed; a full-tier dataset needs RT_AGENT_FULL_TIER=1. Features are causal, labels look forward and are targets only.
  * A model's fit is walk-forward and ticker-blocked by the harness (models/_fit.py), whatever the plug-in does."""
from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import os
import sys
import threading
import time
import traceback

import numpy as np

from .service import AGENT_TAG, MAX_SOURCE, ToolError, _need_date, _need_id, clean, clock


def _authored_path():
    from .. import config as C
    return C.USER_DIR / "agent" / "authored.json"


_AUTH_LOCK = threading.Lock()


def _authored() -> dict:
    try:
        d = json.loads(_authored_path().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _mark_authored(kind: str, name: str, note: str = "") -> None:
    with _AUTH_LOCK:
        d = _authored()
        rec = d.setdefault(kind, {}).setdefault(name, {"created": time.strftime("%Y-%m-%dT%H:%M:%S")})
        rec["updated"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        if note:
            rec["last_log"] = note[:300]
        p = _authored_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(d, indent=1), encoding="utf-8")
        os.replace(tmp, p)


def _is_authored(kind: str, name: str) -> bool:
    return name in (_authored().get(kind) or {})


def _check_source(source: str):
    if not isinstance(source, str) or not source.strip():
        raise ToolError("bad_source", "source must be the full text of a Python file")
    if len(source) > MAX_SOURCE:
        raise ToolError("bad_source", f"source is limited to {MAX_SOURCE} characters")
    try:
        ast.parse(source)
    except SyntaxError as e:
        raise ToolError("syntax_error", f"line {e.lineno}: {e.msg}", 422, {"line": e.lineno, "text": (e.text or "").rstrip()}) from None


def _stage_import(folder, package: str, stem: str, source: str):
    """Write the source to a staging file in `folder` (a leading underscore: no registry loads it), import it as a module of `package`, return (module, cleanup)."""
    stage = folder / f"_agent_stage_{stem}_{os.getpid()}_{threading.get_ident()}.py"
    modname = f"{package}._agent_stage_{stem}"
    stage.write_text(source, encoding="utf-8")

    def cleanup():
        sys.modules.pop(modname, None)
        try:
            stage.unlink()
        except OSError:
            pass
    try:
        spec = importlib.util.spec_from_file_location(modname, stage)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[modname] = mod
        spec.loader.exec_module(mod)
    except Exception as e:                                                       # noqa: BLE001
        tb = traceback.format_exc(limit=4)
        cleanup()
        raise ToolError("import_error", f"{type(e).__name__}: {e}", 422, {"traceback": tb}) from None
    return mod, cleanup


def _install(folder, stem: str, source: str, backup_kind: str):
    from .. import config as C
    target = folder / f"{stem}.py"
    backup = None
    if target.exists():
        bdir = C.USER_DIR / "agent" / f"{backup_kind}_backups"
        bdir.mkdir(parents=True, exist_ok=True)
        backup = bdir / f"{stem}.{time.strftime('%Y%m%d-%H%M%S')}.py"
        backup.write_bytes(target.read_bytes())
    tmp = folder / f"_agent_install_{stem}_{os.getpid()}.tmp"
    tmp.write_text(source, encoding="utf-8")
    os.replace(tmp, target)
    return backup


def _describe(v: np.ndarray, g: np.ndarray) -> dict:
    h = g / 3_600_000.0
    m = (h >= 5.5) & (h < 12.0)
    w = v[m]
    fin = w[np.isfinite(w)]
    out = {"n_rth": int(w.size), "n_blank": int(w.size - fin.size)}
    if fin.size:
        q = np.quantile(fin, [0.0, 0.05, 0.25, 0.5, 0.75, 0.95, 1.0])
        out["quantiles"] = dict(zip(("min", "p05", "p25", "p50", "p75", "p95", "max"), (float(x) for x in q)))
    idx = np.flatnonzero(m)
    pick = idx[np.linspace(0, len(idx) - 1, min(12, len(idx))).round().astype(int)] if len(idx) else []
    out["points"] = [[clock(g[i]), None if not np.isfinite(v[i]) else float(v[i])] for i in pick]
    return out


REAL_CLOCKS = (6.0 * 3_600_000.0, 8.5 * 3_600_000.0, 11.0 * 3_600_000.0)        # 10:00, 12:30, 15:00 ET
REAL_LAG = 500.0

INDICATOR_TEMPLATE = '''"""{name}: one paragraph on what it measures, its unit, and what it reads. (The first paragraph is the tooltip.)"""
import numpy as np

from .base import S, MIN, RTH_OPEN, Number, Int, Choice, Toggle, Output, indicator


@indicator(id="{id}", name="{name}", pane="sub", unit="", color="#7fb8ff", category="Agent",
           params=(Number("window_s", "Window (s)", 60, min=5, max=3600, step=5),))
def compute(feed, grid, p):
    """Prints per second over the last window, as of each grid time minus the lag (feed.trades.* helpers stop at g - lag; never index the arrays directly)."""
    w = p["window_s"] * S
    return feed.trades.count(grid, window_ms=w) / p["window_s"]
'''

MARKET_TEMPLATE = '''"""{name}: a cross-name attention measure from feed.market (the other momentum names of the day, each in the panel only from when its selection was knowable:
post-event names from 04:00, event-day names from their +30% crossing). Conditional on the archive's selection (indicators/_market.py)."""
import numpy as np

from .base import S, MIN, Number, Choice, Output, indicator


@indicator(id="{id}", name="{name}", pane="sub", unit="names", color="#f0a35e", category="Agent",
           outputs=(Output("up30", "names up 30%+"), Output("dollar_share", "this name's share of panel $ (5 min)")),
           params=(Number("window_s", "Dollar window (s)", 300, min=10, max=3600, step=10),))
def compute(feed, grid, p):
    """How many panel names are 30%+ over their pre-event close, and this name's share of the panel's dollar volume over the window (all as of g - lag)."""
    m = feed.market
    up = m.reduce("ret_ref", grid, how="count", above=0.30)
    w = p["window_s"] * S
    tot = m.reduce("dollar", grid, how="sum", window_ms=w, include_self=True)
    own = feed.trades.sum("dollar", grid, window_ms=w)
    with np.errstate(invalid="ignore", divide="ignore"):
        share = np.where(tot > 0, own / tot, np.nan)
    return {{"up30": up, "dollar_share": share}}
'''

LATTICE_TEMPLATE = '''"""{name}: a state machine on a fixed lattice (the pattern for recursions, filters and online learners: compute on lat.grid, loop, read back with lat.at)."""
import numpy as np

from .base import S, Number, indicator


@indicator(id="{id}", name="{name}", pane="sub", unit="", color="#9be28f", category="Agent", selftest="light",
           params=(Number("alpha", "Smoothing", 0.1, min=0.001, max=1.0, step=0.01),))
def compute(feed, grid, p):
    """An exponentially smoothed 5-second return, updated point by point on a 1-second lattice of each session (causal by construction: point i sees rows up to its own time)."""
    lat = feed.lattice(1 * S, for_grid=grid)
    if not len(lat):
        return np.full(len(grid), np.nan)
    px = feed.trades.last("price", lat.grid)
    prev = feed.trades.last("price", lat.grid - 5 * S)
    r = np.log(px / prev)
    out = np.full(len(lat), np.nan)
    s, slot = np.nan, None
    for i in range(len(lat)):
        if lat.slot[i] != slot:                                      # restart at each session (session-local, like the helpers)
            s, slot = np.nan, lat.slot[i]
        if not lat.active[i] or not np.isfinite(r[i]):               # hold the state through halts and gaps
            out[i] = s
            continue
        s = r[i] if not np.isfinite(s) else (1 - p["alpha"]) * s + p["alpha"] * r[i]
        out[i] = s
    return lat.at(out * 1e4, grid)
'''

MODEL_TEMPLATE = '''"""{name}: what it predicts, from what, and why this learner."""
from .base import model


@model(id="{id}", name="{name}", dataset="{dataset}", target="{target}", folds="year", embargo_days=5, task="regression", min_train_rows=500)
def fit(X, y, info):
    """Fit on one walk-forward fold's training rows (the harness chose them: earlier dates, other tickers). Return an object with predict(X)."""
    from sklearn.ensemble import HistGradientBoostingRegressor
    return HistGradientBoostingRegressor(max_iter=200, learning_rate=0.05, max_leaf_nodes=15, l2_regularization=1.0, random_state=info["seed"]).fit(X, y)
'''


class BuildMixin:
    # ------------------------------------------------------------------ tasks (dataset builds, fits)
    @property
    def tasks(self):
        with self._lock:
            if getattr(self, "_tasks", None) is None:
                from .tasks import Tasks
                self._tasks = Tasks()
        return self._tasks

    def task_status(self, task_id: str, wait_s: float = 0.0) -> dict:
        from .service import MAX_WAIT_S
        t = self.tasks.get(str(task_id or ""))
        if t is None:
            raise ToolError("unknown_task", f"no task '{task_id}' in this session (tasks live in the process that started them; datasets and fits outlive them)", 404)
        end = time.time() + max(0.0, min(float(wait_s or 0.0), MAX_WAIT_S))
        while t.status in ("queued", "running") and time.time() < end:
            time.sleep(0.25)
        return clean(t.public())

    def cancel_task(self, task_id: str) -> dict:
        t = self.tasks.get(str(task_id or ""))
        if t is None:
            raise ToolError("unknown_task", f"no task '{task_id}'", 404)
        t.cancel.set()
        return clean(t.public())

    def list_tasks(self) -> dict:
        return clean({"tasks": self.tasks.listing()})

    def _wait(self, t, wait_s):
        if wait_s and float(wait_s) > 0:
            return self.task_status(t.id, wait_s)
        return clean({**t.public(), "poll": "task_status(task_id, wait_s)"})

    # ------------------------------------------------------------------ indicators: reading
    def indicator_docs(self, examples: bool = False) -> dict:
        """The indicator contract, generated from the code (docstrings of the Feed, its streams, the lattice, the market panel, the self-test) plus templates and, with examples, shipped plug-ins."""
        from .. import indicators as IND
        from ..indicators import _feed as F, _market as MK, _selftest as ST, base as BASE
        from ..plotting import expr as X
        d = {"contract": BASE.__doc__, "indicator_arguments": BASE.Indicator.__doc__, "feed": F.Feed.__doc__, "feed_module": F.__doc__, "stream": F.Stream.__doc__,
             "stream_helpers": {n: (getattr(F.Stream, n).__doc__ or "").strip() for n in ("count", "sum", "mean", "std", "max", "min", "last", "first", "rate", "ema", "decayed_sum", "adaptive_rate",
                                                                                          "kernel_neff", "kernel_rate", "kernel_concentration", "kernel_mean", "kernel_rate_quantile", "times", "scan",
                                                                                          "tw_mean", "volume_path", "bars") if getattr(F.Stream, n, None)},
             "feed_methods": {n: (getattr(F.Feed, n).__doc__ or "").strip() for n in ("u", "active", "back", "since_start", "halted", "session_start", "time_of_day", "lattice", "n_trades", "model")},
             "lattice": F.Lattice.__doc__, "bars": F.Bars.__doc__,
             "market": {"module": MK.__doc__, "api": MK.Market.__doc__, "fields": MK.FIELD_DOCS, "caveat": MK.CAVEAT},
             "context": "feed.context: prior_close (tick-derived prior RTH close), shares_outstanding (SEC cover page before t0, F1), tau_ms (the event's first +30% crossing, ms after 04:00: ONLY "
                        "usable at times >= it; the self-test moves and removes it and rejects any value before it that changes), ticker, date, prior_events (dates of this name's earlier "
                        "in-scope events), first_seen (no earlier event: D38).",
             "models": "feed.model('id').predict(grid): a fitted model's walk-forward prediction (models/); or simply use the indicator model_<id> in an expression.",
             "selftest": ST.__doc__,
             "expression_functions": {k: {"signature": v[0], "causal": v[1], "doc": v[2]} for k, v in X.FUNC_DOCS.items()},
             "available_libraries": "numpy, scipy, numba, scikit-learn, xgboost, pandas (offline: nothing else can be installed, D14). numba-compiled loops on a lattice are the fast path for recursions.",
             "templates": {"basic": INDICATOR_TEMPLATE.format(id="my_indicator", name="My indicator"), "market": MARKET_TEMPLATE.format(id="my_attention", name="My attention measure"),
                           "lattice": LATTICE_TEMPLATE.format(id="my_state", name="My state machine")},
             "rules": ["Read data only through feed helpers (they stop at g - lag); never a whole-array statistic (x.max(), x[-1], np.roll(x, -k), sorting the day).",
                       "Do time arithmetic on u = feed.u(grid); durations on the active clock (feed.active, feed.back).",
                       "Compute each value from rows, not by recursing over grid points (the grid changes with the zoom): recursions go on feed.lattice(step) and back through lat.at.",
                       "Session-local by default; reading earlier sessions needs session_back=N (0..3) declared and session_local=False.",
                       "feed.market.names and a column's raw arrays are the panel AS CUT: using them for an earlier time is a look-ahead the self-test catches.",
                       "No random numbers, no state kept between calls, no files, no network."]}
        if examples:
            ex = {}
            for stem in ("vwap", "trades_per_min", "touch_share", "epg_gate", "scale_rate", "hawkes_intensity"):
                p = IND.file_of(stem)
                if p.is_file():
                    ex[stem] = p.read_text(encoding="utf-8")
            d["examples"] = ex
        else:
            d["examples_note"] = "pass examples=true for the source of several shipped plug-ins (vwap, trades_per_min, touch_share, epg_gate, scale_rate, hawkes_intensity)"
        return clean(d)

    def indicator_template(self, indicator: str, name: str = "", kind: str = "basic") -> dict:
        iid = _need_id(indicator)
        t = {"basic": INDICATOR_TEMPLATE, "market": MARKET_TEMPLATE, "lattice": LATTICE_TEMPLATE}.get(kind)
        if t is None:
            raise ToolError("bad_kind", "kind must be basic, market or lattice")
        return {"id": iid, "kind": kind, "source": t.format(id=iid, name=name or iid.replace("_", " ").capitalize()),
                "next": "edit compute(), then write_indicator(indicator, source). It is self-tested on synthetic sessions and checked for look-ahead on a real event before it is installed."}

    def get_indicator(self, indicator: str) -> dict:
        from .. import backtest as B
        from .. import indicators as IND
        from ..indicators import _composite as CP
        iid = _need_id(indicator)
        ind = IND.get(iid)
        msg = next((r["message"] for r in IND.status() if r["id"] == iid), "")
        if ind is None and not msg:
            raise ToolError("unknown_indicator", f"no indicator '{iid}' (list_indicators shows them)", 404)
        out = {"id": iid, "offered": ind is not None, "message": msg or None}
        if ind is not None:
            out["spec"] = ind.spec()
            out["version"] = IND.version_of(iid)
            if isinstance(ind, CP.Composite):
                out["kind"], out["definition"] = "composite", ind.definition
                out["authored_by_agent"] = _is_authored("composites", iid)
            elif getattr(ind, "model_id", None):
                out["kind"], out["model"] = "model", ind.model_id
            else:
                out["kind"] = "plugin"
                f = IND.file_of(ind._file)
                out["file"] = f"Terminal/replay_terminal/indicators/{f.name}"
                out["source"] = f.read_text(encoding="utf-8") if f.is_file() else None
                out["authored_by_agent"] = _is_authored("indicators", ind._file)
        users = {"composites": CP.users_of(iid), "strategies": []}
        import re
        for f in B.plugin_files():
            try:
                if re.search(rf"\b{re.escape(iid)}\b", f.read_text(encoding="utf-8")):
                    users["strategies"].append(f.stem)
            except OSError:
                pass
        out["used_by"] = users
        return clean(out)

    # ------------------------------------------------------------------ indicators: writing
    def _verify_event(self, verify_event):
        """(ticker, date) of the real event used for the look-ahead check: the one given ('TICKER:YYYY-MM-DD') or the dev sample's first event with quotes."""
        if verify_event:
            s = str(verify_event)
            if ":" not in s:
                raise ToolError("bad_event", "verify_event is 'TICKER:YYYY-MM-DD'")
            tk, d = s.split(":", 1)
            tk, d = tk.strip().upper(), _need_date(d.strip())
            if self.A.catalog.event(tk, d) is None:
                raise ToolError("unknown_event", f"{tk} {d} is not an event in the catalog", 404)
            return tk, d
        es = self._events({"kind": "dev"})
        evs = sorted(es["events"], key=lambda e: (e["date"], e["ticker"]))
        e = evs[len(evs) // 2]
        return e["ticker"], e["date"]

    def _real_check(self, inds, tk, d) -> tuple[list[str], dict]:
        """Look-ahead on a real day: each indicator at three Replay clocks (10:00, 12:30, 15:00 ET, lag 500 ms) must give exactly the full day's values up to the clock."""
        from .. import indicators as IND
        from ..indicators._feed import DAY_MS
        A = self.A
        lay = A.multi.layout(tk, d)
        ctx = A.event_context(tk, d)
        grid = np.arange(0.0, 16 * 3_600_000.0, 5_000.0)
        fails, info = [], {}
        for ind in inds:
            src = A.indicator_source(lay, 0.0, DAY_MS, ind.sessions_back, ())
            t0 = time.perf_counter()
            try:
                full = IND.run(ind, src, grid, {}, None, REAL_LAG, context=ctx)
                ms_full = (time.perf_counter() - t0) * 1000.0
                bad = []
                for c in REAL_CLOCKS:
                    r = IND.run(ind, src, grid, {}, clock_ms=c, lag_ms=REAL_LAG, verify=True, context=ctx)
                    if not r.get("peek_free", True):
                        bad.append(clock(c))
            except Exception as e:                                       # noqa: BLE001
                fails.append(f"REAL EVENT {tk} {d}: {ind.id} crashes: {type(e).__name__}: {e}")
                continue
            if bad:
                fails.append(f"REAL-EVENT LOOK-AHEAD: {ind.id} on {tk} {d} gives different values up to the Replay clock {', '.join(bad)} (lag {REAL_LAG:g} ms) than the full day does at the "
                             f"same times: something reads rows, halts or panel names after the clock. Use only the feed helpers (they stop at g - lag).")
            info[ind.id] = {"event": f"{tk}:{d}", "compute_ms_full_day": round(ms_full, 1), "values": _describe(np.asarray(full["v"], dtype=np.float64), np.asarray(full["t"], dtype=np.float64)),
                            "n_trades_seen": full.get("n_trades_seen")}
        return fails, info

    def write_indicator(self, indicator: str, source: str, overwrite: bool = False, log: str = "", verify_event: str | None = None) -> dict:
        """Stage, self-test (synthetic), check for look-ahead on a real event, and install indicators/<indicator>.py; nothing changes when any check fails."""
        from .. import indicators as IND
        from ..indicators import _selftest
        stem = _need_id(indicator)
        if stem in IND.SKIP:
            raise ToolError("bad_id", f"'{stem}' is reserved")
        _check_source(source)
        from pathlib import Path
        target = IND.agent_dir() / f"{stem}.py"
        if (IND.DIR / f"{stem}.py").exists() and IND.agent_dir() != Path(IND.DIR):
            target = IND.DIR / f"{stem}.py"                             # a file of that name in the human's folder: the same rules as replacing it
        if target.exists():
            if not overwrite:
                raise ToolError("exists", f"indicators/{stem}.py already exists: pass overwrite=true to replace it (backed up first), or choose another file name", 409)
            if not _is_authored("indicators", stem) and os.environ.get("RT_AGENT_EDIT_HUMAN") != "1":
                raise ToolError("human_file", f"indicators/{stem}.py was not written by an agent: research already depends on it, so agents do not replace it (the human can allow it with "
                                              f"RT_AGENT_EDIT_HUMAN=1). Write a new file with another name.", 403)
        IND.refresh()
        mod, cleanup = _stage_import(IND.agent_dir(), IND.__name__, stem, source)
        try:
            found = IND._collect(mod)
            if not found:
                raise ToolError("no_indicator", "the file defines no indicator: decorate compute(feed, grid, p) with @indicator(id=..., name=...)", 422)
            ids = [i.id for i in found]
            if len(set(ids)) != len(ids):
                raise ToolError("duplicate_id", f"two indicators in the file share an id ({ids})", 422)
            for i in found:
                other = IND._registry.get(i.id)
                if other is not None and other._file != stem:
                    raise ToolError("duplicate_id", f"id '{i.id}' is already defined in {other._file}{'' if other._file in ('composites', 'models') else '.py'}; choose another id", 409)
                if i.id.startswith("model_"):
                    raise ToolError("bad_id", "ids starting with model_ are the fitted models' indicators", 422)
            problems, st_info = [], {}
            for i in found:
                i._file = stem
                fails, inf = _selftest.check(i)
                problems += [f"{i.id}: {f}" for f in fails]
                st_info[i.id] = {"ms": round(inf.get("ms", 0.0), 1), "reads": inf.get("reads")}
            if problems:
                raise ToolError("selftest_failed", "the indicator did not pass its self-test on synthetic sessions; nothing was installed", 422, {"problems": problems})
            tk, d = self._verify_event(verify_event)
            problems, real = self._real_check(found, tk, d)
            if problems:
                raise ToolError("real_event_failed", "the indicator failed on a real event; nothing was installed", 422, {"problems": problems, "event": f"{tk}:{d}"})
        finally:
            cleanup()
        backup = _install(target.parent, stem, source, "indicator")
        _mark_authored("indicators", stem, log)
        IND.refresh()
        installed, not_offered = [], {}
        for i in ids:
            ind = IND.get(i)
            if ind is None:
                not_offered[i] = next((r["message"] for r in IND.status() if r["id"] == i), "unknown reason")
            else:
                installed.append({"id": i, "version": IND.version_of(i), "reads": ind.reads, "outputs": [o.key for o in ind.outputs], "params": [q.key for q in ind.params]})
        if not_offered:
            raise ToolError("not_offered_after_install", "the file was installed but the registry does not offer every indicator in it", 500, {"not_offered": not_offered})
        return clean({"installed": True, "file": f"Terminal/replay_terminal/indicators/{stem}.py", "indicators": installed, "selftest": st_info, "real_event_check": real,
                      "backup": str(backup) if backup else None,
                      "next": "use it: probe(ticker, date, ['" + ids[0] + "']), ctx.value('" + ids[0] + "') in a strategy, a dataset feature, or plot(...). It is on the terminal's Indicators menu "
                              "(category Agent) as soon as the terminal reloads the folder."})

    def check_indicator(self, indicator: str, verify_event: str | None = None) -> dict:
        from .. import indicators as IND
        from ..indicators import _selftest
        iid = _need_id(indicator)
        ind = IND.get(iid)
        if ind is None:
            raise ToolError("unknown_indicator", f"indicator '{iid}' is not offered: " + (next((r["message"] for r in IND.status() if r["id"] == iid), "") or "no such id")[:600], 404)
        fails, info = _selftest.check(ind)
        tk, d = self._verify_event(verify_event)
        rf, real = self._real_check([ind], tk, d)
        return clean({"id": iid, "passed": not fails and not rf, "problems": fails + rf, "selftest_ms": info.get("ms"), "reads": info.get("reads"), "real_event_check": real,
                      "what_is_checked": "synthetic: look-ahead (4 clocks x 2 lags), zoom, lag, view, empty days, determinism, halts, the crossing time (context), the market panel's membership; "
                                         "real event: values at 3 Replay clocks equal the full day's"})

    # ------------------------------------------------------------------ composites
    def save_composite(self, definition: dict, overwrite: bool = False, check_only: bool = False) -> dict:
        from .. import indicators as IND
        from ..indicators import _composite as CP
        if not isinstance(definition, dict):
            raise ToolError("bad_definition", "definition is {id, name, expr, step_s?, pane?, unit?, levels?, doc?}")
        IND.refresh()
        try:
            d = CP.clean(definition)
            CP.build(definition)                                                 # the expression itself: hindsight functions, unknown ids, loops (before any self-test)
        except CP.CompositeError as e:
            raise ToolError("bad_definition", str(e), 422) from None
        if d["id"].startswith("model_"):
            raise ToolError("bad_id", "ids starting with model_ are the fitted models' indicators", 422)
        exists = d["id"] in CP.read()
        if exists and not overwrite and not check_only:
            raise ToolError("exists", f"composite '{d['id']}' exists: overwrite=true replaces its definition (everything using it then uses the new one)", 409)
        if exists and overwrite and not _is_authored("composites", d["id"]) and os.environ.get("RT_AGENT_EDIT_HUMAN") != "1":
            raise ToolError("human_file", f"composite '{d['id']}' was not made by an agent; agents do not replace the human's composites (RT_AGENT_EDIT_HUMAN=1 allows it)", 403)
        if check_only:
            c, fails = CP.check(definition)
            return clean({"ok": c is not None, "problems": fails, "id": d["id"], "deps": list(c.deps) if c else None})
        try:
            c = CP.save(definition)
        except CP.CompositeError as e:
            raise ToolError("selftest_failed", "the composite was not saved", 422, {"problems": str(e).split("\n")}) from None
        _mark_authored("composites", c.id, definition.get("doc", ""))
        return clean({"saved": True, "id": c.id, "definition": c.definition, "deps": list(c.deps), "windowed": c.windowed, "sessions_back": c.sessions_back, "version": IND.version_of(c.id),
                      "next": f"use it like any indicator: probe(..., ['{c.id}']), ctx.value('{c.id}')"})

    # ------------------------------------------------------------------ datasets
    def build_dataset(self, spec: dict, events: dict | None = None, workers: int | None = None, overwrite: bool = False, wait_s: float = 0.0) -> dict:
        from .. import models as MD
        from ..models import _dataset as DS
        try:
            sp = DS.clean_spec(spec)
            MD.feature_composites(sp["features"], sp["step_s"])
        except MD.ModelError as e:
            raise ToolError("bad_spec", str(e), 422) from None
        if DS.exists(sp["name"]) and not overwrite:
            raise ToolError("exists", f"dataset '{sp['name']}' exists: overwrite=true rebuilds it (fits made from the old one keep their own copy of what they need)", 409)
        es = self._events(events)
        if es["tier"] == "full" and os.environ.get("RT_AGENT_FULL_TIER") != "1":
            raise ToolError("full_tier_human_only", "A full-tier dataset reads the whole universe: agents may build one only when the human has set RT_AGENT_FULL_TIER=1 (CLAUDE.md two-tier rule: "
                                                    "develop on the dev sample first).", 403, {"tier": "full", "n_events": len(es["events"])})
        n_w = self.jobs._workers(workers)
        A = self.A
        halts = bool(A.settings.get("exclude_halts"))
        t = self.tasks.start("dataset", f"{sp['name']} on {es['description']}", lambda task: _ds_view(DS.build(sp, es, n_w, task.progress, task.cancel, app=A, exclude_halts=halts)))
        return self._wait(t, wait_s)

    def list_datasets(self) -> dict:
        from ..models import _dataset as DS
        return clean({"datasets": DS.listing(), "label_kinds": DS.LABEL_KINDS})

    def describe_dataset(self, dataset: str) -> dict:
        from ..models import _dataset as DS
        from ..models.base import ModelError
        try:
            return clean(DS.describe(_need_id(dataset)))
        except ModelError as e:
            raise ToolError("unknown_dataset", str(e), 404) from None

    # ------------------------------------------------------------------ models
    def model_template(self, model: str, dataset: str, target: str, name: str = "") -> dict:
        mid = _need_id(model)
        return {"id": mid, "source": MODEL_TEMPLATE.format(id=mid, name=name or mid.replace("_", " ").capitalize(), dataset=_need_id(dataset), target=str(target)),
                "next": "edit fit(), then write_model(model, source) and fit_model(model). Libraries: scikit-learn, xgboost, scipy, numpy (offline)."}

    def write_model(self, model: str, source: str, overwrite: bool = False, log: str = "") -> dict:
        from .. import models as MD
        mid = _need_id(model)
        _check_source(source)
        target = MD.DIR / f"{mid}.py"
        if target.exists():
            if not overwrite:
                raise ToolError("exists", f"models/{mid}.py exists: overwrite=true replaces it (backed up first)", 409)
            if not _is_authored("models", mid) and os.environ.get("RT_AGENT_EDIT_HUMAN") != "1":
                raise ToolError("human_file", f"models/{mid}.py was not written by an agent; agents do not replace it (RT_AGENT_EDIT_HUMAN=1 allows it)", 403)
        MD.refresh()
        mod, cleanup = _stage_import(MD.DIR, MD.__name__, mid, source)
        try:
            found = MD._collect(mod)
            if len(found) != 1:
                raise ToolError("not_one_model", f"the file must define exactly one model (found {len(found)}): decorate fit(X, y, info) with @model(id=\"{mid}\", ...)", 422)
            m = found[0]
            if m.id != mid:
                raise ToolError("id_mismatch", f"the file defines id '{m.id}' but was written as '{mid}'", 422)
            probs = m.problems()
            if probs:
                raise ToolError("bad_model", "; ".join(probs), 422, {"problems": probs})
        finally:
            cleanup()
        from ..models import _dataset as DS
        warn = None if DS.exists(m.dataset) else f"dataset '{m.dataset}' does not exist yet: build_dataset it before fit_model"
        backup = _install(MD.DIR, mid, source, "model")
        _mark_authored("models", mid, log)
        MD.refresh()
        if MD.get(mid) is None:
            raise ToolError("not_offered_after_install", MD.errors().get(mid, "unknown reason"), 500)
        return clean({"installed": True, "file": f"Terminal/replay_terminal/models/{mid}.py", "spec": MD.get(mid).spec(), "warning": warn, "backup": str(backup) if backup else None,
                      "next": f"fit_model('{mid}')"})

    def fit_model(self, model: str, wait_s: float = 0.0) -> dict:
        from .. import models as MD
        from ..models import _dataset as DS, _fit as FT
        mid = _need_id(model)
        m = MD.get(mid)
        if m is None:
            raise ToolError("unknown_model", f"model '{mid}' is not offered: " + (MD.errors().get(mid) or "no file defines it (write_model)")[:600], 404)
        if not DS.exists(m.dataset):
            raise ToolError("unknown_dataset", f"dataset '{m.dataset}' does not exist (build_dataset)", 404)
        cat = self.A.catalog.df

        def work(task):
            from .. import indicators as IND
            man = FT.fit(m, cat, task.progress, task.cancel)
            IND.refresh()
            st = next((r for r in IND.status() if r["id"] == f"model_{mid}"), None)
            return {**_man_view(man), "indicator": f"model_{mid}", "indicator_ok": bool(st and st["ok"]), "indicator_message": (st or {}).get("message") or None,
                    "next": f"probe(ticker, date, ['model_{mid}']), ctx.model('{mid}') in a strategy, plot(view='binned', x='model_{mid}', y='fwd(mid, 60)')"}
        t = self.tasks.start("fit", f"fit {mid}", work)
        return self._wait(t, wait_s)

    def get_model(self, model: str) -> dict:
        from .. import indicators as IND
        from .. import models as MD
        mid = _need_id(model)
        m = MD.get(mid)
        man = MD.current(mid)
        if m is None and man is None:
            raise ToolError("unknown_model", f"no model '{mid}': " + (MD.errors().get(mid) or "no file and no fit"), 404)
        out = {"id": mid, "offered": m is not None, "spec": m.spec() if m else None, "error": MD.errors().get(mid)}
        if m is not None:
            f = MD.DIR / f"{m._file}.py"
            out["source"] = f.read_text(encoding="utf-8") if f.is_file() else None
            out["file"] = f"Terminal/replay_terminal/models/{f.name}"
        out["fit"] = _man_view(man) if man else None
        st = next((r for r in IND.status() if r["id"] == f"model_{mid}"), None)
        out["indicator"] = {"id": f"model_{mid}", "ok": bool(st and st["ok"]), "message": (st or {}).get("message") or None} if man else None
        if man and m is not None and man.get("sha") != m.source_sha:
            out["stale"] = "the model file changed since this fit: fit_model again (the indicator still predicts with the old fit)"
        return clean(out)

    def list_models(self) -> dict:
        from .. import models as MD
        rows = []
        for m in MD.all_models():
            man = MD.current(m.id)
            rows.append({**{k: v for k, v in m.spec().items() if k in ("id", "name", "dataset", "target", "folds", "task")}, "fitted": man is not None,
                         "oos": (man or {}).get("oos", {}) and {k: man["oos"].get(k) for k in ("n", "pearson", "spearman", "auc")}, "stale": bool(man and man.get("sha") != m.source_sha)})
        return clean({"models": rows, "errors": MD.errors(), "fitted_without_file": [r["id"] for r in MD.fitted() if MD.get(r["id"]) is None]})


def _ds_view(m: dict) -> dict:
    return {k: m.get(k) for k in ("name", "hash", "n_rows", "n_events", "n_failed", "tier", "events_desc", "features", "labels")} | {"failed": (m.get("failed") or [])[:10],
                                                                                                                                     "next": "describe_dataset(name), then write_model / fit_model"}


def _man_view(man: dict) -> dict:
    folds = [{k: v for k, v in f.items() if k != "train_tickers"} for f in man.get("folds", [])]
    return {**{k: v for k, v in man.items() if k not in ("folds",)}, "folds": folds}
