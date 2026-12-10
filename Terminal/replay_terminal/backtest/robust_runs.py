"""Sweeps, grids, walk-forward and Monte Carlo on saved runs: the work behind the results page's robustness cards, shared by the HTTP routes (routes.py) and the agent service, so both
check the same things and draw the same cards. Every run a sweep or a grid starts is an ordinary batch job (jobs.py): sealed dates, the full-tier gate and the run hash apply to each one.

    start_sweep(jobs, strat, body)    one run per value of one parameter or engine setting                  -> {sweep, key, jobs}
    sweep_result(jobs, sid)           the saved points and the sweep card                                    -> (result | None, pending jobs)
    start_grid(jobs, strat, body)     one run per cell of one or two axes (at most 64)                         -> {grid, cells, jobs}
    grid_result(jobs, gid)            the table, the heatmap and the neighbourhood cards                       -> (result | None, pending jobs)
    walkforward_result(gid, **kw)     pick a cell on each train window, read it on the next test window (ticker-blocked)
    robustness_result(rh, **kw)       Monte Carlo (resampled order, skipped trades, slippage) and leave-out cards of one run"""
from __future__ import annotations

import itertools
import uuid

from . import figures, store
from .engine import Settings

SETTING_KEYS = ("signal_lag_ms", "order_latency_ms", "step_s", "fill_model", "session", "max_stale_ms", "eff_window_s", "limit_fill", "fees")


class RobustError(ValueError):
    def __init__(self, message: str, status: int = 400, code: str = "bad_request"):
        super().__init__(message)
        self.status, self.code = status, code


def _cap(cfg, n_closed, extra=""):
    return figures._caption(cfg, {"events": {"n": cfg["n_events"], "n_ok": cfg["n_events"]}, "n_closed": n_closed, "n_open": 0}, extra)


def _lab(v):
    return f"{v:g}" if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v)


def _check_axis(strat, kind, key, values, lo, hi):
    if kind not in ("param", "setting") or not isinstance(values, list) or not lo <= len(values) <= hi or len({str(v) for v in values}) != len(values):
        raise RobustError(f"each axis needs kind (param | setting), a key and {lo} to {hi} distinct values")
    if kind == "param" and key not in {q.key for q in strat.params}:
        raise RobustError(f"'{key}' is not a parameter of {strat.id} (it has {[q.key for q in strat.params]})")
    if kind == "setting" and key not in SETTING_KEYS:
        raise RobustError(f"'{key}' is not an engine setting that can vary (one of {list(SETTING_KEYS)})")


# ---------------------------------------------------------------------------------------------------------- sweeps
def start_sweep(jobs, strat, b: dict) -> dict:
    """b: {params, settings, events, vary: {kind, key, values: [2..12]}, workers?, ack_frozen?, label?, control_reps?}. Every point is prepared (and so checked) first; all start or none."""
    vary = b.get("vary") or {}
    kind, key, values = vary.get("kind"), str(vary.get("key") or ""), vary.get("values")
    _check_axis(strat, kind, key, values, 2, 12)
    sid = uuid.uuid4().hex[:10]
    plans = []
    for v in values:
        p, st = dict(b.get("params") or {}), dict(b.get("settings") or {})
        (p if kind == "param" else st)[key] = v
        settings = Settings.from_dict({**strat.settings, **st})
        plans.append(jobs.prepare(strat, p, settings, b.get("events"), bool(b.get("ack_frozen")), b.get("workers"), str(b.get("label") or "")[:120], int(b.get("control_reps") or 0),
                                  {"id": sid, "kind": kind, "key": key, "value": v, "values": values}))
    return {"sweep": sid, "key": key, "jobs": [jobs.launch(pl).public() for pl in plans]}


def sweep_result(jobs, sid: str):
    pts, sw = [], None
    for r in store.listing():
        if (r.get("sweep") or {}).get("id") != sid:
            continue
        sw = r["sweep"]
        full = store.load(r["hash"])
        pts.append({"value": r["sweep"]["value"], "hash": r["hash"], "trades": full["trades"], "n": r["n"], "mean_net_bp": r["mean_net_bp"], "ci_lo": r.get("ci_lo"), "ci_hi": r.get("ci_hi")})
    pending = [j.public() for j in jobs.jobs.values() if (j.config.get("sweep") or {}).get("id") == sid and j.status in ("queued", "running")]
    if not pts:
        return None, pending
    card = figures.sweep_card(pts, sw["key"], sw["kind"])
    cfg = store.load(pts[0]["hash"])["config"]
    card["caption"] = figures._caption(cfg, {"events": {"n": cfg["n_events"], "n_ok": cfg["n_events"]}, "n_closed": sum(len(p["trades"]) for p in pts), "n_open": 0},
                                       f"sweep of {sw['key']} over {sw['values']}; this caption's run, params and settings are those of the first run, the swept one differs per point")
    return {"id": sid, "key": sw["key"], "kind": sw["kind"], "values": sw["values"], "n_saved": len(pts), "points": [{k: v for k, v in p.items() if k != "trades"} for p in pts], "card": card}, pending


# ---------------------------------------------------------------------------------------------------------- grids
def start_grid(jobs, strat, b: dict) -> dict:
    """b: {params, settings, events, axes: [{kind, key, values: [2..8]}, ...] (one or two), workers?, ack_frozen?, label?}. At most 64 cells; all start or none."""
    axes = b.get("axes")
    if not isinstance(axes, list) or not 1 <= len(axes) <= 2:
        raise RobustError("axes needs one or two entries {kind, key, values}")
    keys = set()
    for a in axes:
        if not isinstance(a, dict):
            raise RobustError("each axis is an object {kind, key, values}")
        _check_axis(strat, a.get("kind"), str(a.get("key") or ""), a.get("values"), 2, 8)
        k = (a["kind"], str(a["key"]))
        if k in keys:
            raise RobustError("the two axes vary the same thing")
        keys.add(k)
    combos = list(itertools.product(*[a["values"] for a in axes]))
    if len(combos) > 64:
        raise RobustError(f"{len(combos)} cells is more than the 64 one grid may run")
    gid = uuid.uuid4().hex[:10]
    ax = [{"kind": a["kind"], "key": str(a["key"]), "values": a["values"]} for a in axes]
    plans = []
    for co in combos:
        p, st = dict(b.get("params") or {}), dict(b.get("settings") or {})
        for a, v in zip(ax, co):
            (p if a["kind"] == "param" else st)[a["key"]] = v
        settings = Settings.from_dict({**strat.settings, **st})
        plans.append(jobs.prepare(strat, p, settings, b.get("events"), bool(b.get("ack_frozen")), b.get("workers"), str(b.get("label") or "")[:120], 0, None, {"id": gid, "axes": ax, "coords": list(co)}))
    return {"grid": gid, "cells": len(combos), "jobs": [jobs.launch(pl).public() for pl in plans]}


def grid_cells(gid: str):
    cells, cfg0, ax = [], None, None
    for r in store.listing():
        g = r.get("grid")
        if not g or g.get("id") != gid:
            continue
        full = store.load(r["hash"])
        cfg0, ax = cfg0 or full["config"], g["axes"]
        co = g["coords"]
        cells.append({"coords": co, "label": " / ".join(_lab(v) for v in co), "hash": r["hash"], "trades": full["trades"], "events": full["events"]})
    return cells, cfg0, ax


def _cell_hashes(gid):
    return sorted(r["hash"] for r in store.listing() if (r.get("grid") or {}).get("id") == gid)


def grid_result(jobs, gid: str):
    from . import robust, robust_figures as RF
    pending = [j.public() for j in jobs.jobs.values() if (j.config.get("grid") or {}).get("id") == gid and j.status in ("queued", "running")]
    key = store.cache_key("grid", gid, _cell_hashes(gid))
    hit = store.cache_get(key)
    if hit is not None:
        return hit, pending
    cells, cfg0, ax = grid_cells(gid)
    if not cells:
        return None, pending
    gt = robust.grid_table(cells, ax)
    nb = robust.neighbourhood(gt)
    cards = RF.grid_cards(gt, nb) if len(ax) == 2 else []
    cap = _cap(cfg0, sum(r["n"] for r in gt["rows"]), f"grid {gid} of {' x '.join(a['key'] for a in ax)}: {len(cells)} saved cells, each a separate run; this caption's params and settings are the first cell's")
    for c in cards:
        c["caption"], c["hash"] = cap, gid
    n_total = 1
    for a in ax:
        n_total *= len(a["values"])
    res = {"id": gid, "axes": gt["axes"], "table": {"mean": gt["mean"], "n": gt["n"]}, "rows": gt["rows"], "n_saved": len(cells), "n_cells": n_total, "cards": cards, "neighbourhood": nb}
    store.cache_put(key, res)
    return res, pending


WF_DEFAULTS = {"train_months": 24, "test_months": 12, "step_months": 12, "mode": "anchored", "criterion": "mean_net_bp", "min_trades": 20, "reps": 1000, "seed": 0}


def walkforward_kw(q: dict) -> dict:
    kw = {"train_months": int(q.get("train_months", 24)), "test_months": int(q.get("test_months", 12)), "step_months": int(q.get("step_months", 12)), "mode": q.get("mode", "anchored"),
          "criterion": q.get("criterion", "mean_net_bp"), "min_trades": int(q.get("min_trades", 20)), "reps": min(5000, max(50, int(q.get("reps", 1000)))), "seed": int(q.get("seed", 0))}
    if not (1 <= kw["train_months"] <= 120 and 1 <= kw["test_months"] <= 60 and 1 <= kw["step_months"] <= 60 and kw["min_trades"] >= 1):
        raise RobustError("months must be positive (train up to 120, test and step up to 60) and min_trades at least 1")
    if kw["mode"] not in ("anchored", "rolling"):
        raise RobustError("mode must be anchored or rolling")
    return kw


def walkforward_result(gid: str, kw: dict):
    from . import robust, robust_figures as RF
    key = store.cache_key("walkforward", gid, _cell_hashes(gid), sorted(kw.items()))
    hit = store.cache_get(key)
    if hit is not None:
        return hit
    cells, cfg0, ax = grid_cells(gid)
    if not cells:
        return None
    wf = robust.walk_forward(cells, cells[0]["events"], **kw)
    cards = RF.wf_cards(wf)
    cap = _cap(cfg0, wf.get("oos", {}).get("n", 0), f"walk-forward over the {len(cells)} cells of grid {gid} ({', '.join(f'{k}={v}' for k, v in kw.items() if k != 'seed')}, seed {kw['seed']}); test sides are ticker-blocked")
    for c in cards:
        c["caption"], c["hash"] = cap, gid
    res = {"walkforward": wf, "cards": cards}
    store.cache_put(key, res)
    return res


def robustness_kw(q: dict) -> dict:
    kw = {"reps": min(5000, max(50, int(q.get("reps", 1000)))), "seed": int(q.get("seed", 0)), "skip_frac": float(q.get("skip", q.get("skip_frac", 0.2))),
          "slip_bp": float(q.get("slip", q.get("slip_bp", 10.0))), "limit_usd": float(q["limit"]) if q.get("limit") else (float(q["limit_usd"]) if q.get("limit_usd") else None)}
    if not (0 <= kw["skip_frac"] < 1 and 0 <= kw["slip_bp"] <= 1000):
        raise RobustError("skip must be in [0, 1) and slip between 0 and 1000 bp")
    return kw


def robustness_result(r: dict, rh: str, kw: dict) -> dict:
    """r: the loaded run (store.load). Cached per (run, settings, seed)."""
    from . import robust, robust_figures as RF
    key = store.cache_key("robustness", rh, sorted(kw.items()))
    hit = store.cache_get(key)
    if hit is not None:
        return hit
    t = r["trades"]
    closed = t[t["status"] == "closed"] if len(t) else t
    if len(closed) < 5:
        return {"error": "needs at least 5 closed trades"}
    mc, lo = robust.monte_carlo(closed, **kw), robust.leave_out(closed)
    cards = RF.mc_cards(mc, lo)
    cap = figures._caption(r["config"], r["summary"], f"Monte Carlo: {kw['reps']} replicates, seed {kw['seed']}, skips {kw['skip_frac']:.0%}, slippage mean {kw['slip_bp']:g} bp")
    for c in cards:
        c["caption"], c["hash"] = cap, rh
    out = {"cards": cards, "limit_usd": mc.get("limit_usd"), "summary": summarize(mc, lo)}
    store.cache_put(key, out)
    return out


def summarize(mc: dict, lo: dict) -> dict:
    """The numbers behind the Monte Carlo and leave-out cards without the replicate arrays: per mode the probabilities and quantiles, and who carries the result."""
    keep = ("reps", "p_final_lt0", "p_mean_gt0", "p_dd_limit", "q_final", "q_dd", "n_tickers")
    modes = {m: {k: v for k, v in (d or {}).items() if k in keep} for m, d in (mc.get("modes") or {}).items()}
    act = {k: v for k, v in (mc.get("actual") or {}).items() if k != "path"}
    loto = lo.get("loto") or []
    lm = [x["mean_net_bp"] for x in loto if x.get("mean_net_bp") is not None]
    return {"n": mc.get("n"), "n_tickers": mc.get("n_tickers"), "seed": mc.get("seed"), "skip_frac": mc.get("skip_frac"), "slip_bp": mc.get("slip_bp"), "actual": act, "modes": modes,
            "mean_net_bp": lo.get("mean_net_bp"), "drop_tickers": lo.get("drop_tickers"), "drop_events": lo.get("drop_events"), "drop_trades": lo.get("drop_trades"),
            "leave_one_ticker_out": {"n": len(lm), "min_mean_net_bp": min(lm) if lm else None, "max_mean_net_bp": max(lm) if lm else None},
            "modes_note": "iid = trades resampled; cluster = whole tickers resampled (D38); shuffle = order only; skip = a share of trades missed; slippage = extra cost per trade"}
