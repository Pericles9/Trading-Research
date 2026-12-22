"""Datasets for models: rows on a fixed decision lattice of each event day, FEATURES as a strategy sees them and LABELS that look forward from each row.

    spec = {"name": "burst_v1", "features": ["rz(kalman_intensity, 1800)", "touch_share", "market_attention"], "labels": [{"kind": "fwd_mid_bp", "horizon_s": 60}],
            "step_s": 5, "session": "rth", "lag_ms": 500}

Rows: one per lattice point g (every step_s from 04:00 of the event day, the decision times of a backtest), in the session asked for. A feature at g is computed from data stamped at
or before g - lag_ms (the signal lag), through the composite-indicator machinery, so a row's features are exactly what a strategy or a model_ indicator sees at g. Labels, from g:
  fwd_mid_bp      (mid at g + h) / (mid at g) - 1, in bp
  fwd_max_bp      (highest mid in (g, g + h]) / (mid at g) - 1: the best a long could have marked
  fwd_min_bp      (lowest mid in (g, g + h]) / (mid at g) - 1: the worst
  fwd_cross_bp    (bid at g + h) / (ask at g) - 1: a long bought at the ask and sold at the bid, the round trip's spread included (D19: in bp; cents in fwd_cross_cents)
  fwd_trade_bp    (last print at g + h) / (last print at g) - 1
  fwd_take_bp     a long with a resting take-profit and a time stop (needs take_bp; entry_delay_ms defaults to the engine's order latency): bought at the ask at
                  e = g + entry_delay_ms; if the BID reaches ask * (1 + take_bp) in (e, e + h] the label is +take_bp (the bid crossing the limit, stricter than the
                  mid or a print touching it), otherwise (bid at e + h) / (ask at e) - 1. fees=retail|retail_high subtracts the engine's per-share fees (taker on entry and on a
                  time-stop exit, none on the passive take), in bp of the entry ask. Column fwd_take_bp_<h>_t<take>[_<fees>].
  fwd_short_cross_bp  a SHORT round trip crossing the spread (moonshot, 2026-12-21): sold at the bid at e = g + entry_delay_ms (default the engine's order latency),
                  covered at the ask at e + h: (bid at e - ask at e + h) / (bid at e), in bp; fwd_short_cross_cents in cents per share. fees=retail|retail_high
                  subtracts the engine's per-share fees (commission both sides, taker both legs, TAF and SEC on the sale). No locate or borrow cost is in the label.
                  Column fwd_short_cross_bp_<h>[_<fees>].
Window (optional): {"anchor": "tau", "start_s": a, "end_s": b} keeps only the rows with tau + a <= g <= tau + b, tau being the event's first +30% crossing
(feed.context["tau_ms"]); an event with no crossing gives no row. a >= 0, so a row exists only once the crossing has happened: the row selection is itself causal.
Features and labels are computed exactly as without the window (the window only drops rows), so a windowed dataset is a row subset of the unwindowed one.
Mids and quotes are the last VALID quote (0 < bid <= ask). A label whose horizon leaves the session is blank. Labels are targets, never features: they read the future by design.
The window of fwd_max / fwd_min is active time (a halt does not count toward h)."""
from __future__ import annotations

import concurrent.futures as cf
import hashlib
import json
import os
import re
import time
from pathlib import Path

import numpy as np

from .. import config as C
from .base import ModelError

DIR = C.USER_DIR / "datasets"
_NAME = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
LABEL_KINDS = {"fwd_mid_bp": "mid at g+h over mid at g, bp", "fwd_max_bp": "highest mid in (g, g+h] over mid at g, bp", "fwd_min_bp": "lowest mid in (g, g+h] over mid at g, bp",
               "fwd_cross_bp": "bid at g+h over ask at g, bp (round trip crossing the spread; fwd_cross_cents in cents per share)", "fwd_trade_bp": "last print at g+h over last print at g, bp",
               "fwd_take_bp": "buy at the ask at g + entry_delay_ms; +take_bp if the bid reaches ask * (1 + take_bp) within h, else bid at the horizon over the entry ask, bp (needs take_bp)",
               "fwd_short_cross_bp": "short: sell at the bid at g + entry_delay_ms, cover at the ask h later, bp of the entry bid (optional fees; fwd_short_cross_cents in cents)"}
SESSIONS = {"rth": (5.5, 12.0), "all": (0.0, 16.0), "pre": (0.0, 5.5), "post": (12.0, 16.0)}
MAX_FEATURES, MAX_LABELS = 64, 16
MAX_ROWS = 5_000_000
VERSION = 1


def clean_spec(spec: dict) -> dict:
    if not isinstance(spec, dict):
        raise ModelError("a dataset spec is an object {name, features, labels, step_s, session, lag_ms}")
    name = str(spec.get("name") or "")
    if not _NAME.match(name):
        raise ModelError(f"dataset name {name!r} must be lower_snake_case, start with a letter, at most 40 characters")
    feats = spec.get("features")
    if not isinstance(feats, list) or not 1 <= len(feats) <= MAX_FEATURES or not all(isinstance(f, str) and f.strip() for f in feats):
        raise ModelError(f"features must be a list of 1 to {MAX_FEATURES} expressions (indicator ids, composites, causal functions)")
    feats = [f.strip() for f in feats]
    if len(set(feats)) != len(feats):
        raise ModelError("two features are the same expression")
    labs = spec.get("labels") or [{"kind": "fwd_mid_bp", "horizon_s": 60}]
    if not isinstance(labs, list) or not 1 <= len(labs) <= MAX_LABELS:
        raise ModelError(f"labels must be a list of 1 to {MAX_LABELS} {{kind, horizon_s}}")
    out_l = []
    for lb in labs:
        if not isinstance(lb, dict) or lb.get("kind") not in LABEL_KINDS:
            raise ModelError(f"each label needs kind in {sorted(LABEL_KINDS)} and horizon_s")
        try:
            h = float(lb.get("horizon_s"))
        except (TypeError, ValueError):
            raise ModelError("horizon_s must be a number of seconds") from None
        if not 1.0 <= h <= 4 * 3600.0:
            raise ModelError("horizon_s must be between 1 s and 4 h")
        col = f"{lb['kind']}_{h:g}".replace(".", "p")
        extra = {}
        if lb["kind"] == "fwd_take_bp":
            try:
                take = float(lb.get("take_bp"))
                from ..backtest.engine import Settings
                delay = float(lb.get("entry_delay_ms", Settings().order_latency_ms))
            except (TypeError, ValueError):
                raise ModelError("fwd_take_bp needs take_bp (a number of bp) and optionally entry_delay_ms") from None
            if not 1.0 <= take <= 10_000.0 or not 0.0 <= delay <= 60_000.0:
                raise ModelError("take_bp must be between 1 and 10000 and entry_delay_ms between 0 and 60000")
            fees = lb.get("fees", "none")
            if fees not in ("none", "retail", "retail_high"):
                raise ModelError("fwd_take_bp fees must be none, retail or retail_high (the engine's schedules)")
            extra = {"take_bp": take, "entry_delay_ms": delay, "fees": fees}
            col = f"{col}_t{take:g}".replace(".", "p") + ("" if fees == "none" else f"_{fees}")
        elif lb["kind"] == "fwd_short_cross_bp":
            try:
                from ..backtest.engine import Settings
                delay = float(lb.get("entry_delay_ms", Settings().order_latency_ms))
            except (TypeError, ValueError):
                raise ModelError("fwd_short_cross_bp entry_delay_ms must be a number") from None
            if not 0.0 <= delay <= 60_000.0:
                raise ModelError("entry_delay_ms must be between 0 and 60000")
            fees = lb.get("fees", "none")
            if fees not in ("none", "retail", "retail_high"):
                raise ModelError("fwd_short_cross_bp fees must be none, retail or retail_high (the engine's schedules)")
            extra = {"entry_delay_ms": delay, "fees": fees}
            col = col + ("" if fees == "none" else f"_{fees}")
        out_l.append({"kind": lb["kind"], "horizon_s": h, "col": col, **extra})
    if len({x["col"] for x in out_l}) != len(out_l):
        raise ModelError("two labels are the same")
    try:
        step = float(spec.get("step_s", 5.0))
        from ..backtest.engine import Settings
        lag = float(spec.get("lag_ms", Settings().signal_lag_ms))
    except (TypeError, ValueError):
        raise ModelError("step_s and lag_ms must be numbers") from None
    if not 1.0 <= step <= 60.0:
        raise ModelError("step_s must be between 1 and 60 seconds")
    if not 0.0 <= lag <= 60_000.0:
        raise ModelError("lag_ms must be between 0 and 60000")
    session = spec.get("session", "rth")
    if session not in SESSIONS:
        raise ModelError(f"session must be one of {sorted(SESSIONS)}")
    out = {"name": name, "features": feats, "labels": out_l, "step_s": step, "lag_ms": lag, "session": session, "doc": str(spec.get("doc") or "")[:500]}
    w = spec.get("window")
    if w not in (None, {}):
        try:
            if not isinstance(w, dict) or w.get("anchor", "tau") != "tau":
                raise ValueError
            a, b = float(w.get("start_s", 0.0)), float(w["end_s"])
        except (TypeError, ValueError, KeyError):
            raise ModelError('window must be {"anchor": "tau", "start_s": seconds >= 0, "end_s": seconds}') from None
        if not 0.0 <= a < b <= 16 * 3600.0:
            raise ModelError("window needs 0 <= start_s < end_s <= 57600 (a row before the crossing would be chosen by something not yet known)")
        out["window"] = {"anchor": "tau", "start_s": a, "end_s": b}
    return out


def feature_cols(spec: dict) -> list[str]:
    return [f"x{k}" for k in range(len(spec["features"]))]


# ---------------------------------------------------------------------------------------------------------- one event
def event_rows(spec: dict, src, context: dict, ev: dict) -> dict:
    """The rows of one event: {column: array}."""
    from . import feature_composites, features_at
    from ..indicators._feed import H
    comps = feature_composites(spec["features"], spec["step_s"])
    feed = src.feed(None, spec["lag_ms"], None, context)
    lat = feed.lattice(spec["step_s"] * 1000.0, slots=[0.0])
    g = np.asarray(lat.grid, dtype=np.float64)
    lo, hi = SESSIONS[spec["session"]]
    g = g[(g / H >= lo) & (g / H < hi) & (g < 16 * H)]
    w = spec.get("window")
    if w:
        tau = (context or {}).get("tau_ms")
        if tau is None or not np.isfinite(tau):
            g = g[:0]
        else:
            g = g[(g >= tau + w["start_s"] * 1000.0) & (g <= tau + w["end_s"] * 1000.0)]
    out = {"ticker": np.array([ev["ticker"]] * g.size, dtype=object), "date": np.array([ev["date"]] * g.size, dtype=object), "t_ms": g}
    if not g.size:
        return out
    Xm = features_at(feed, g, comps)
    for j, col in enumerate(feature_cols(spec)):
        out[col] = Xm[:, j]
    f0 = src.feed(None, 0.0, None, context)                                    # the market itself: labels read what happened after g
    q = f0.quotes
    with np.errstate(invalid="ignore", divide="ignore"):
        mid0 = q.last("mid", g, where="valid")
        for lb in spec["labels"]:
            h = lb["horizon_s"] * 1000.0
            gh = g + h
            bad = np.floor(gh / (16 * H)) != np.floor(g / (16 * H))              # the horizon leaves the session slot
            k = lb["kind"]
            if k == "fwd_mid_bp":
                v = (q.last("mid", gh, where="valid") / mid0 - 1.0) * 1e4
            elif k == "fwd_max_bp":
                v = (q.max("mid", gh, window_ms=h, where="valid") / mid0 - 1.0) * 1e4
            elif k == "fwd_min_bp":
                v = (q.min("mid", gh, window_ms=h, where="valid") / mid0 - 1.0) * 1e4
            elif k == "fwd_take_bp":
                ge = g + lb["entry_delay_ms"]
                geh = ge + h
                bad = bad | (np.floor(geh / (16 * H)) != np.floor(g / (16 * H)))
                ask_e = q.last("ask", ge, where="valid")
                hit = q.max("bid", geh, window_ms=h, where="valid") >= ask_e * (1.0 + lb["take_bp"] / 1e4)
                exit_px = np.where(hit, ask_e * (1.0 + lb["take_bp"] / 1e4), q.last("bid", geh, where="valid"))
                v = np.where(hit, lb["take_bp"], (exit_px / ask_e - 1.0) * 1e4)
                if lb.get("fees", "none") != "none":                        # the engine's schedule per share: commission both sides, taker on entry and on a
                    from ..backtest.engine import FEES                          # time-stop exit (the take is passive), TAF and SEC on the sale
                    f = FEES[lb["fees"]]
                    per_sh = 2 * f["comm"] + f["take"] + np.where(hit, 0.0, f["take"]) + f["taf"] + f["sec"] * exit_px
                    v = v - per_sh / ask_e * 1e4
                v[~np.isfinite(ask_e)] = np.nan
            elif k == "fwd_short_cross_bp":
                ge = g + lb["entry_delay_ms"]
                geh = ge + h
                bad = bad | (np.floor(geh / (16 * H)) != np.floor(g / (16 * H)))
                bid_e = q.last("bid", ge, where="valid")
                ask_h = q.last("ask", geh, where="valid")
                v = (bid_e - ask_h) / bid_e * 1e4
                cents = (bid_e - ask_h) * 100.0
                if lb.get("fees", "none") != "none":
                    from ..backtest.engine import FEES
                    f = FEES[lb["fees"]]
                    per_sh = 2 * f["comm"] + 2 * f["take"] + f["taf"] + f["sec"] * bid_e
                    v = v - per_sh / bid_e * 1e4
                    cents = cents - per_sh * 100.0
                cents = np.asarray(cents, dtype=np.float64)
                cents[bad | ~np.isfinite(cents)] = np.nan
                out[lb["col"].replace("fwd_short_cross_bp", "fwd_short_cross_cents")] = cents
            elif k == "fwd_cross_bp":
                ask0 = q.last("ask", g, where="valid")
                bidh = q.last("bid", gh, where="valid")
                v = (bidh / ask0 - 1.0) * 1e4
                cents = (bidh - ask0) * 100.0
                cents[bad] = np.nan
                out[lb["col"].replace("fwd_cross_bp", "fwd_cross_cents")] = cents
            else:
                p0 = f0.trades.last("price", g)
                v = (f0.trades.last("price", gh) / p0 - 1.0) * 1e4
            v = np.asarray(v, dtype=np.float64)
            v[bad | ~np.isfinite(v)] = np.nan
            out[lb["col"]] = v
    return out


def _worker(task: dict) -> dict:
    """In a worker process (backtest/jobs.py's initializer: a headless Loader, no self-tests)."""
    t0 = time.perf_counter()
    try:
        from ..backtest.jobs import _loader
        from . import feature_composites, sessions_back
        spec = task["spec"]
        back = sessions_back(feature_composites(spec["features"], spec["step_s"]))
        src, ctx = _loader(task.get("exclude_halts")).source(task["ev"]["ticker"], task["ev"]["date"], back)
        rows = event_rows(spec, src, ctx, task["ev"])
        return {"ok": True, "rows": rows, "ms": (time.perf_counter() - t0) * 1000.0}
    except Exception as e:                                                       # noqa: BLE001
        return {"ok": False, "error": f"{type(e).__name__}: {e}", "ms": (time.perf_counter() - t0) * 1000.0}


# ---------------------------------------------------------------------------------------------------------- the whole set
def path(name: str) -> Path:
    return DIR / name


def exists(name: str) -> bool:
    return (path(name) / "meta.json").is_file()


def meta(name: str) -> dict:
    p = path(name) / "meta.json"
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ModelError(f"no dataset '{name}' (build_dataset makes one)") from None


def load(name: str):
    import pandas as pd
    m = meta(name)
    return pd.read_parquet(path(name) / "data.parquet"), m


def listing() -> list[dict]:
    out = []
    if DIR.is_dir():
        for d in sorted(DIR.iterdir()):
            try:
                m = json.loads((d / "meta.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            out.append({k: m.get(k) for k in ("name", "hash", "n_rows", "n_events", "n_failed", "tier", "events_desc", "created", "step_s", "session")} |
                       {"features": [f["expr"] for f in m.get("features", [])], "labels": [lb["col"] for lb in m.get("labels", [])]})
    return out


def build(spec: dict, es: dict, workers: int = 0, progress=None, cancel=None, app=None, exclude_halts=None) -> dict:
    """Build and save the dataset of resolved event set `es` (backtest/events.resolve). workers > 0: a process pool (each worker loads its own days); 0: in this process with `app`.
    progress(n_done, n_total, n_err) is called as events finish; cancel (an Event) stops it (nothing is saved). Returns the meta."""
    import pandas as pd
    from . import feature_composites
    from .. import indicators as IND
    spec = clean_spec(spec)
    comps = feature_composites(spec["features"], spec["step_s"])              # validated here, before any work: a bad expression fails at once
    events = es["events"]
    lo, hi = SESSIONS[spec["session"]]
    span = (hi - lo) * 3600.0
    if spec.get("window"):
        span = min(span, spec["window"]["end_s"] - spec["window"]["start_s"] + spec["step_s"])
    most = int(len(events) * span / spec["step_s"])                # known before any work: a full-tier build that cannot be saved must not run for hours first
    if most > MAX_ROWS:
        raise ModelError(f"{len(events):,} events at step_s={spec['step_s']:g} is up to {most:,} rows, more than the {MAX_ROWS:,} a dataset may hold: use step_s of at least "
                         f"{int(np.ceil(len(events) * (hi - lo) * 3600.0 / MAX_ROWS))}, a narrower session, or fewer events")
    tasks = [{"spec": spec, "ev": e, "exclude_halts": exclude_halts} for e in events]
    results: list = [None] * len(tasks)
    n_err = 0

    def done(i, r):
        nonlocal n_err
        results[i] = r
        if not r["ok"]:
            n_err += 1
        if progress:
            progress(sum(x is not None for x in results), len(tasks), n_err)
    if workers and workers > 0:
        from ..backtest.jobs import _init_worker
        with cf.ProcessPoolExecutor(max_workers=int(workers), initializer=_init_worker) as pool:
            futs = {pool.submit(_worker, t): i for i, t in enumerate(tasks)}
            for f in cf.as_completed(futs):
                try:
                    r = f.result()
                except Exception as e:                                       # noqa: BLE001
                    r = {"ok": False, "error": f"{type(e).__name__}: {e}"}
                done(futs[f], r)
                if cancel is not None and cancel.is_set():
                    for x in futs:
                        x.cancel()
                    raise ModelError("cancelled")
    else:
        from ..indicators._feed import DAY_MS
        from . import sessions_back
        back = sessions_back(comps)
        for i, t in enumerate(tasks):
            if cancel is not None and cancel.is_set():
                raise ModelError("cancelled")
            t0 = time.perf_counter()
            try:
                e = t["ev"]
                lay = app.multi.layout(e["ticker"], e["date"])
                src = app.indicator_source(lay, 0.0, DAY_MS, back, ())
                r = {"ok": True, "rows": event_rows(spec, src, app.event_context(e["ticker"], e["date"]), e), "ms": (time.perf_counter() - t0) * 1000.0}
            except Exception as ex:                                          # noqa: BLE001
                r = {"ok": False, "error": f"{type(ex).__name__}: {ex}", "ms": (time.perf_counter() - t0) * 1000.0}
            done(i, r)
    frames, failed = [], []
    for e, r in zip(events, results):
        if r is None or not r["ok"]:
            failed.append({"ticker": e["ticker"], "date": e["date"], "error": (r or {}).get("error", "not run")})
            continue
        df = pd.DataFrame(r["rows"])
        if len(df):
            df["first_seen"] = bool(e.get("first_seen"))
            df["segment"] = e.get("segment")
            df["year"] = int(e["date"][:4])
            frames.append(df)
    if not frames:
        raise ModelError("no event produced any row: " + (failed[0]["error"] if failed else "the event set is empty"))
    data = pd.concat(frames, ignore_index=True)
    if len(data) > MAX_ROWS:
        raise ModelError(f"{len(data):,} rows is more than the {MAX_ROWS:,} a dataset may hold: use a larger step_s or a narrower session")
    deps = {d: IND.version_of(d) for c in comps for d in c.deps}
    h = hashlib.sha1(json.dumps({"spec": {k: v for k, v in spec.items() if k != "doc"}, "events": es["hash"], "deps": deps, "v": VERSION}, sort_keys=True).encode()).hexdigest()[:12]
    out_dir = path(spec["name"])
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = out_dir / f"data.{os.getpid()}.tmp.parquet"
    data.to_parquet(tmp, index=False)
    os.replace(tmp, out_dir / "data.parquet")
    m = {"name": spec["name"], "hash": h, "version": VERSION, "spec": spec, "features": [{"col": c, "expr": e} for c, e in zip(feature_cols(spec), spec["features"])],
         "labels": spec["labels"] + [{"kind": "fwd_cross_cents", "horizon_s": lb["horizon_s"], "col": lb["col"].replace("fwd_cross_bp", "fwd_cross_cents")} for lb in spec["labels"] if lb["kind"] == "fwd_cross_bp"],
         "events_hash": es["hash"], "events_desc": es["description"], "tier": es["tier"], "events": [{k: e.get(k) for k in ("ticker", "date", "first_seen", "segment")} for e in events],
         "n_events": len(events), "n_failed": len(failed), "failed": failed[:50], "n_rows": int(len(data)), "deps": deps, "created": time.time(),
         "note": "features are causal (as of the decision time minus lag_ms); labels look forward by design and are targets only"}
    (out_dir / "meta.json").write_text(json.dumps(m, indent=1, default=str), encoding="utf-8")
    return m


def describe(name: str, max_cols: int = 80) -> dict:
    """The dataset's meta plus a distribution summary of every feature and label (n, blanks, quantiles), overall and for first-seen tickers."""
    df, m = load(name)
    cols = [f["col"] for f in m["features"]] + [lb["col"] for lb in m["labels"]]
    summ = {}
    for c in cols[:max_cols]:
        v = df[c].to_numpy(dtype=np.float64)
        f = v[np.isfinite(v)]
        summ[c] = {"n": int(v.size), "n_blank": int(v.size - f.size)}
        if f.size:
            q = np.quantile(f, [0.0, 0.05, 0.25, 0.5, 0.75, 0.95, 1.0])
            summ[c].update({"quantiles": dict(zip(("min", "p05", "p25", "p50", "p75", "p95", "max"), (float(x) for x in q))), "mean": float(f.mean())})
    by_year = df.groupby("year").size().to_dict()
    return {**{k: m.get(k) for k in ("name", "hash", "n_rows", "n_events", "n_failed", "tier", "events_desc", "created", "features", "labels", "spec", "deps")},
            "columns": summ, "rows_by_year": {str(k): int(v) for k, v in by_year.items()}, "n_tickers": int(df["ticker"].nunique()),
            "n_rows_first_seen": int(df["first_seen"].sum()) if "first_seen" in df else None, "failed": m.get("failed", [])[:10]}
