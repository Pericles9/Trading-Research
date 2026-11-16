"""HTTP routes for backtests (registered from server.make_app). Heavy work runs through the server's executor, never on the event loop; every route refuses sealed 2025 days (D40).

    GET  /api/strategies             the strategies offered (specs, defaults), why the others are not, the engine settings and the cost stack of record
    POST /api/backtest/event         one strategy on one event: {strategy, params, settings, ticker, date, clock?, cx?} -> trades, diagnostics, a summary
    POST /api/backtest/events        resolve an event set ({kind: dev | list | filter, ...}) -> its tier, count, description and hash (nothing runs)
    POST /api/backtest/jobs          start a batch: {strategy, params, settings, events, workers?, ack_frozen?, label?, force?} -> a job (409 when a full-tier run lacks its dev run / freeze)
    GET  /api/backtest/jobs[/{id}]   progress (polled); DELETE /api/backtest/jobs/{id} cancels
    GET  /api/backtest/runs[/{hash}[/trades|/figures]]   saved runs (user/backtests/): list, one run (config, summary, events), its trades (paged), its figure cards
    GET  /backtest                   the results page

`clock` (ms on the chart axis) runs the strategy as it would have unfolded up to the Replay clock: the market and the signals are cut there, a trade whose exit has not filled is open."""
from __future__ import annotations

from dataclasses import asdict

from aiohttp import web

from ..indicators._feed import DAY_MS


def add_routes(routes, A, run, _json) -> None:
    from pathlib import Path
    from . import all_strategies, errors, get, status
    from . import events as EV, figures, metrics, store
    from .jobs import Jobs, JobError
    from .engine import FILL_MODELS, SESSIONS, Settings, cost_stack
    from .runner import run_event
    from .strategy import StrategyError
    from ..plotting import expr as PX

    jobs = Jobs(A)
    STATIC = Path(__file__).resolve().parents[1] / "static"

    @routes.get("/api/backtest/docs")
    async def bt_docs(req):
        from . import docs
        return _json(await run(docs.docs))

    @routes.get("/api/strategies")
    async def strategies_list(req):
        sts = await run(all_strategies)
        return _json({"strategies": [s.spec() for s in sts], "errors": errors(), "status": status(), "defaults": asdict(Settings().resolved()), "cost_stack": cost_stack(),
                      "fill_models": list(FILL_MODELS), "sessions": list(SESSIONS)})

    @routes.post("/api/backtest/event")
    async def backtest_event(req):
        b = await req.json()
        tk, date = str(b.get("ticker") or "").upper(), str(b.get("date") or "")
        if not tk or not date:
            return _json({"error": "ticker and date required"}, 400)
        if A.sealed_blocked(date):
            return _json({"error": "sealed", "detail": "2025 is sealed (D40); enable show_sealed_2025"}, 403)
        strat = await run(get, str(b.get("strategy") or ""))
        if strat is None:
            return _json({"error": f"unknown strategy '{b.get('strategy')}'", "errors": errors()}, 404)
        raw_cx = b.get("cx") or []
        try:
            cx = tuple(sorted({int(x) for x in (raw_cx.split(",") if isinstance(raw_cx, str) else raw_cx) if str(x).strip() != ""}))[:64]
            clock = None if b.get("clock") is None else float(b["clock"])
            settings = Settings.from_dict({**strat.settings, **(b.get("settings") or {})})
        except (TypeError, ValueError) as e:
            return _json({"error": str(e)}, 400)

        def work():
            lay = A.multi.layout(tk, date)
            hi = DAY_MS if clock is None else min(DAY_MS, clock)
            src = A.indicator_source(lay, 0.0, hi, strat.sessions_back, cx)
            r = run_event(src, strat, b.get("params") or {}, settings, context=A.event_context(tk, date), clock_ms=clock, meta={"ticker": tk, "date": date})
            r["summary"] = metrics.summarize(metrics.to_frame(r["trades"], {"ticker": tk, "date": date}), reps=500)
            r["strategy"] = {"id": strat.id, "name": strat.name, "sha": strat.source_sha, "version": strat.version}
            r["ticker"], r["date"] = tk, date
            return r
        try:
            return _json(await run(work))
        except (StrategyError, PX.ExprError, ValueError) as e:
            return _json({"error": str(e)}, 422)
        except Exception as e:                                                  # noqa: BLE001  (a strategy may raise anything: report it, keep serving)
            import traceback
            tb = traceback.extract_tb(e.__traceback__)
            mine = [f for f in tb if "strategies" in f.filename.replace("\\", "/")]
            at = f" (at {mine[-1].filename.replace(chr(92), '/').split('/')[-1]}:{mine[-1].lineno})" if mine else ""
            return _json({"error": f"{type(e).__name__}: {e}{at}"}, 422)

    # ------------------------------------------------------------------ batch
    async def body_json(req):
        try:
            b = await req.json()
            return b if isinstance(b, dict) else {}
        except Exception:                                           # noqa: BLE001
            return {}

    @routes.post("/api/backtest/events")
    async def bt_events(req):
        b = await body_json(req)

        def work():
            es = EV.resolve(b if "kind" in b else (b.get("events") if isinstance(b.get("events"), dict) else None), A.catalog, bool(A.settings.get("show_sealed_2025")))
            ev = es["events"]
            years: dict = {}
            for e in ev:
                years[e["date"][:4]] = years.get(e["date"][:4], 0) + 1
            return {"kind": es["kind"], "tier": es["tier"], "n": len(ev), "n_excluded": es["n_excluded"], "excluded": es["excluded"], "description": es["description"], "hash": es["hash"],
                    "n_tickers": len({e["ticker"] for e in ev}), "n_first_seen": sum(1 for e in ev if e["first_seen"]), "years": years, "events": [f"{e['ticker']}:{e['date']}" for e in ev[:200]]}
        try:
            return _json(await run(work))
        except EV.Sealed as e:
            return _json({"error": "sealed", "detail": str(e)}, 403)
        except (EV.EventSetError, ValueError, TypeError) as e:
            return _json({"error": str(e)}, 400)

    @routes.post("/api/backtest/jobs")
    async def bt_start(req):
        b = await body_json(req)
        strat = await run(get, str(b.get("strategy") or ""))
        if strat is None:
            return _json({"error": f"unknown strategy '{b.get('strategy')}'", "errors": errors()}, 404)
        try:
            settings = Settings.from_dict({**strat.settings, **(b.get("settings") or {})})
            strat.resolve(b.get("params") or {})
            int(b.get("control_reps") or 0)
        except (TypeError, ValueError, StrategyError) as e:
            return _json({"error": str(e)}, 400)
        try:
            job = await run(lambda: jobs.start(strat, b.get("params") or {}, settings, b.get("events"), bool(b.get("ack_frozen")), b.get("workers"), str(b.get("label") or "")[:120], bool(b.get("force")), int(b.get("control_reps") or 0)))
        except JobError as e:
            return _json({"error": e.code, "detail": str(e)}, e.status)
        return _json(job.public())

    @routes.get("/api/backtest/jobs")
    async def bt_jobs(req):
        return _json({"jobs": jobs.listing()})

    @routes.get("/api/backtest/jobs/{jid}")
    async def bt_job(req):
        j = jobs.get(req.match_info["jid"])
        return _json(j.public()) if j else _json({"error": "no such job"}, 404)

    @routes.delete("/api/backtest/jobs/{jid}")
    async def bt_cancel(req):
        j = jobs.cancel(req.match_info["jid"])
        return _json(j.public()) if j else _json({"error": "no such job"}, 404)

    @routes.get("/api/backtest/runs")
    async def bt_runs(req):
        return _json({"runs": await run(store.listing)})

    def load_run(rh):
        try:
            return store.load(rh)
        except (KeyError, OSError):
            return None

    @routes.get("/api/backtest/runs/{rh}")
    async def bt_run(req):
        r = await run(load_run, req.match_info["rh"])
        if r is None:
            return _json({"error": "no such run"}, 404)
        return _json({"config": r["config"], "summary": r["summary"], "events": r["events"].to_dict("records"), "n_trades": int(len(r["trades"]))})

    @routes.get("/api/backtest/runs/{rh}/trades")
    async def bt_run_trades(req):
        r = await run(load_run, req.match_info["rh"])
        if r is None:
            return _json({"error": "no such run"}, 404)
        t = r["trades"]
        try:
            off, lim = max(0, int(req.query.get("offset", 0))), min(5000, max(1, int(req.query.get("limit", 1000))))
        except ValueError:
            return _json({"error": "offset and limit must be integers"}, 400)
        if "ticker" in req.query:
            t = t[t["ticker"] == req.query["ticker"].upper()]
        if "date" in req.query:
            t = t[t["date"] == req.query["date"]]
        return _json({"n": int(len(t)), "offset": off, "trades": t.iloc[off:off + lim].to_dict("records")})

    @routes.get("/api/backtest/runs/{rh}/figures")
    async def bt_run_figs(req):
        r = await run(load_run, req.match_info["rh"])
        if r is None:
            return _json({"error": "no such run"}, 404)
        try:
            return _json({"cards": await run(figures.cards, r)})
        except Exception as e:                                      # noqa: BLE001
            import traceback
            traceback.print_exc()
            return _json({"error": f"{type(e).__name__}: {e}"}, 422)

    @routes.post("/api/backtest/sweeps")
    async def bt_sweep(req):
        """One run per value of one strategy parameter or engine setting, everything else equal: {strategy, params, settings, events, vary: {kind: param | setting, key, values: [2..12]}, workers?,
        ack_frozen?, label?, control_reps?}. Every point is checked first (sealed dates, the full-tier gate) and all are queued, or none."""
        import uuid
        b = await body_json(req)
        strat = await run(get, str(b.get("strategy") or ""))
        if strat is None:
            return _json({"error": f"unknown strategy '{b.get('strategy')}'", "errors": errors()}, 404)
        vary = b.get("vary") or {}
        kind, key, values = vary.get("kind"), str(vary.get("key") or ""), vary.get("values")
        if kind not in ("param", "setting") or not isinstance(values, list) or not 2 <= len(values) <= 12 or len({str(v) for v in values}) != len(values):
            return _json({"error": "vary needs kind (param | setting), a key and 2 to 12 distinct values"}, 400)
        if kind == "param" and key not in {q.key for q in strat.params}:
            return _json({"error": f"'{key}' is not a parameter of {strat.id}"}, 400)
        if kind == "setting" and key not in {"signal_lag_ms", "order_latency_ms", "step_s", "fill_model", "session", "max_stale_ms", "eff_window_s"}:
            return _json({"error": f"'{key}' is not an engine setting a sweep can vary"}, 400)
        sid = uuid.uuid4().hex[:10]

        def work():
            plans = []
            for v in values:
                p, st = dict(b.get("params") or {}), dict(b.get("settings") or {})
                (p if kind == "param" else st)[key] = v
                settings = Settings.from_dict({**strat.settings, **st})
                plans.append(jobs.prepare(strat, p, settings, b.get("events"), bool(b.get("ack_frozen")), b.get("workers"), str(b.get("label") or "")[:120], int(b.get("control_reps") or 0),
                                          {"id": sid, "kind": kind, "key": key, "value": v, "values": values}))
            return [jobs.launch(pl).public() for pl in plans]
        try:
            return _json({"sweep": sid, "key": key, "jobs": await run(work)})
        except JobError as e:
            return _json({"error": e.code, "detail": str(e)}, e.status)
        except (TypeError, ValueError, StrategyError) as e:
            return _json({"error": str(e)}, 400)

    @routes.get("/api/backtest/sweeps/{sid}")
    async def bt_sweep_get(req):
        """The runs of a sweep that are saved, each summarised, and the sweep card drawn from them (all points, none chosen)."""
        sid = req.match_info["sid"]

        def work():
            pts, sw = [], None
            for r in store.listing():
                if (r.get("sweep") or {}).get("id") != sid:
                    continue
                sw = r["sweep"]
                full = store.load(r["hash"])
                pts.append({"value": r["sweep"]["value"], "hash": r["hash"], "trades": full["trades"], "n": r["n"], "mean_net_bp": r["mean_net_bp"]})
            pending = [j.public() for j in jobs.jobs.values() if (j.config.get("sweep") or {}).get("id") == sid and j.status in ("queued", "running")]
            if not pts:
                return None, pending
            card = figures.sweep_card(pts, sw["key"], sw["kind"])
            cfg = store.load(pts[0]["hash"])["config"]
            card["caption"] = figures._caption(cfg, {"events": {"n": cfg["n_events"], "n_ok": cfg["n_events"]}, "n_closed": sum(len(p["trades"]) for p in pts), "n_open": 0},
                                              f"sweep of {sw['key']} over {sw['values']}; this caption's run, params and settings are those of the first run, the swept one differs per point")
            return {"id": sid, "key": sw["key"], "kind": sw["kind"], "values": sw["values"], "n_saved": len(pts), "points": [{k: v for k, v in p.items() if k != "trades"} for p in pts], "card": card}, pending
        out, pending = await run(work)
        if out is None:
            return _json({"error": "no saved run in this sweep (yet)", "pending": pending}, 404)
        out["pending"] = pending
        return _json(out)

    # ------------------------------------------------------------------ robustness: grids, walk-forward, Monte Carlo (robust.py)
    def _cap(cfg, n_closed, extra=""):
        return figures._caption(cfg, {"events": {"n": cfg["n_events"], "n_ok": cfg["n_events"]}, "n_closed": n_closed, "n_open": 0}, extra)

    @routes.post("/api/backtest/grids")
    async def bt_grid(req):
        """A grid of runs over one or two axes (each a strategy parameter or an engine setting), everything else equal: {strategy, params, settings, events, axes: [{kind, key, values: [2..8]}, ...],
        workers?, ack_frozen?, label?}. At most 64 cells. Every cell is checked first (sealed dates, the full-tier gate) and all are queued, or none."""
        import itertools
        import uuid
        b = await body_json(req)
        strat = await run(get, str(b.get("strategy") or ""))
        if strat is None:
            return _json({"error": f"unknown strategy '{b.get('strategy')}'", "errors": errors()}, 404)
        axes = b.get("axes")
        if not isinstance(axes, list) or not 1 <= len(axes) <= 2:
            return _json({"error": "axes needs one or two entries {kind, key, values}"}, 400)
        keys = set()
        for a in axes:
            vals = a.get("values") if isinstance(a, dict) else None
            if not isinstance(a, dict) or a.get("kind") not in ("param", "setting") or not isinstance(vals, list) or not 2 <= len(vals) <= 8 or len({str(v) for v in vals}) != len(vals):
                return _json({"error": "each axis needs kind (param | setting), a key and 2 to 8 distinct values"}, 400)
            k = (a["kind"], str(a.get("key") or ""))
            if k in keys:
                return _json({"error": "the two axes vary the same thing"}, 400)
            keys.add(k)
            if a["kind"] == "param" and k[1] not in {q.key for q in strat.params}:
                return _json({"error": f"'{k[1]}' is not a parameter of {strat.id}"}, 400)
            if a["kind"] == "setting" and k[1] not in {"signal_lag_ms", "order_latency_ms", "step_s", "fill_model", "session", "max_stale_ms", "eff_window_s"}:
                return _json({"error": f"'{k[1]}' is not an engine setting a grid can vary"}, 400)
        combos = list(itertools.product(*[a["values"] for a in axes]))
        if len(combos) > 64:
            return _json({"error": f"{len(combos)} cells is more than the 64 one grid may run"}, 400)
        gid = uuid.uuid4().hex[:10]
        ax = [{"kind": a["kind"], "key": str(a["key"]), "values": a["values"]} for a in axes]

        def work():
            plans = []
            for co in combos:
                p, st = dict(b.get("params") or {}), dict(b.get("settings") or {})
                for a, v in zip(ax, co):
                    (p if a["kind"] == "param" else st)[a["key"]] = v
                settings = Settings.from_dict({**strat.settings, **st})
                plans.append(jobs.prepare(strat, p, settings, b.get("events"), bool(b.get("ack_frozen")), b.get("workers"), str(b.get("label") or "")[:120], 0, None, {"id": gid, "axes": ax, "coords": list(co)}))
            return [jobs.launch(pl).public() for pl in plans]
        try:
            return _json({"grid": gid, "cells": len(combos), "jobs": await run(work)})
        except JobError as e:
            return _json({"error": e.code, "detail": str(e)}, e.status)
        except (TypeError, ValueError, StrategyError) as e:
            return _json({"error": str(e)}, 400)

    def grid_cells(gid, with_trades=True):
        cells, cfg0, ax = [], None, None
        for r in store.listing():
            g = r.get("grid")
            if not g or g.get("id") != gid:
                continue
            full = store.load(r["hash"])
            cfg0, ax = cfg0 or full["config"], g["axes"]
            co = g["coords"]
            cells.append({"coords": co, "label": " / ".join(figures_lab(v) for v in co), "hash": r["hash"], "trades": full["trades"], "events": full["events"]})
        return cells, cfg0, ax

    def figures_lab(v):
        return f"{v:g}" if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v)

    @routes.get("/api/backtest/grids/{gid}")
    async def bt_grid_get(req):
        """The saved cells of a grid, the table (mean net bp per cell, n) and the heatmap and neighbourhood cards."""
        from . import robust, robust_figures as RF
        gid = req.match_info["gid"]

        def work():
            cells, cfg0, ax = grid_cells(gid)
            pending = [j.public() for j in jobs.jobs.values() if (j.config.get("grid") or {}).get("id") == gid and j.status in ("queued", "running")]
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
            return {"id": gid, "axes": gt["axes"], "table": {"mean": gt["mean"], "n": gt["n"]}, "rows": gt["rows"], "n_saved": len(cells), "n_cells": n_total, "cards": cards}, pending
        out, pending = await run(work)
        if out is None:
            return _json({"error": "no saved run in this grid (yet)", "pending": pending}, 404)
        out["pending"] = pending
        return _json(out)

    @routes.get("/api/backtest/grids/{gid}/walkforward")
    async def bt_walkforward(req):
        """Walk-forward over the saved cells of a grid (no re-run). Query: train_months=24 test_months=12 step_months=12 mode=anchored|rolling criterion=mean_net_bp|median_net_bp|total_pnl_usd|t_stat
        min_trades=20 reps=1000 seed=0. Ticker-blocked: a test event whose ticker is in the train window is dropped."""
        from . import robust, robust_figures as RF
        gid, q = req.match_info["gid"], req.query
        try:
            kw = {"train_months": int(q.get("train_months", 24)), "test_months": int(q.get("test_months", 12)), "step_months": int(q.get("step_months", 12)), "mode": q.get("mode", "anchored"),
                  "criterion": q.get("criterion", "mean_net_bp"), "min_trades": int(q.get("min_trades", 20)), "reps": min(5000, max(50, int(q.get("reps", 1000)))), "seed": int(q.get("seed", 0))}
            if not (1 <= kw["train_months"] <= 120 and 1 <= kw["test_months"] <= 60 and 1 <= kw["step_months"] <= 60 and kw["min_trades"] >= 1):
                raise ValueError("months must be positive (train up to 120, test and step up to 60) and min_trades at least 1")
        except ValueError as e:
            return _json({"error": str(e)}, 400)

        def work():
            cells, cfg0, ax = grid_cells(gid)
            if not cells:
                return None
            wf = robust.walk_forward(cells, cells[0]["events"], **kw)
            cards = RF.wf_cards(wf)
            cap = _cap(cfg0, wf.get("oos", {}).get("n", 0), f"walk-forward over the {len(cells)} cells of grid {gid} ({', '.join(f'{k}={v}' for k, v in kw.items() if k != 'seed')}, seed {kw['seed']}); test sides are ticker-blocked")
            for c in cards:
                c["caption"], c["hash"] = cap, gid
            return {"walkforward": wf, "cards": cards}
        try:
            out = await run(work)
        except ValueError as e:
            return _json({"error": str(e)}, 400)
        if out is None:
            return _json({"error": "no saved run in this grid"}, 404)
        return _json(out)

    @routes.get("/api/backtest/runs/{rh}/robustness")
    async def bt_robustness(req):
        """Monte Carlo and leave-out cards for one saved run. Query: reps=1000 seed=0 skip=0.2 slip=10 limit=<dollars>."""
        from . import robust, robust_figures as RF
        rh, q = req.match_info["rh"], req.query
        try:
            kw = {"reps": min(5000, max(50, int(q.get("reps", 1000)))), "seed": int(q.get("seed", 0)), "skip_frac": float(q.get("skip", 0.2)), "slip_bp": float(q.get("slip", 10.0)),
                  "limit_usd": float(q["limit"]) if q.get("limit") else None}
            if not (0 <= kw["skip_frac"] < 1 and 0 <= kw["slip_bp"] <= 1000):
                raise ValueError("skip must be in [0, 1) and slip between 0 and 1000 bp")
        except ValueError as e:
            return _json({"error": str(e)}, 400)
        r = await run(load_run, rh)
        if r is None:
            return _json({"error": "no such run"}, 404)

        def work():
            t = r["trades"]
            closed = t[t["status"] == "closed"] if len(t) else t
            if len(closed) < 5:
                return {"error": "needs at least 5 closed trades"}
            mc, lo = robust.monte_carlo(closed, **kw), robust.leave_out(closed)
            cards = RF.mc_cards(mc, lo)
            cap = figures._caption(r["config"], r["summary"], f"Monte Carlo: {kw['reps']} replicates, seed {kw['seed']}, skips {kw['skip_frac']:.0%}, slippage mean {kw['slip_bp']:g} bp")
            for c in cards:
                c["caption"], c["hash"] = cap, rh
            return {"cards": cards, "limit_usd": mc.get("limit_usd")}
        out = await run(work)
        return _json(out, 422 if "error" in out else 200)

    @routes.get("/backtest")
    async def bt_page(req):
        return web.FileResponse(STATIC / "backtest.html")


__all__ = ["add_routes", "web"]
