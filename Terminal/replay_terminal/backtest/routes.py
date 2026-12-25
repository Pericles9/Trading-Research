"""HTTP routes for backtests (registered from server.make_app). Heavy work runs through the server's executor, never on the event loop; every route refuses sealed 2025 days (D40).

    GET  /api/strategies             the strategies offered (specs, defaults), why the others are not, the engine settings and the cost stack of record
    POST /api/backtest/event         one strategy on one event: {strategy, params, settings, ticker, date, clock?, cx?} -> trades, diagnostics, a summary
    POST /api/backtest/events        resolve an event set ({kind: dev | list | filter, ...}) -> its tier, count, description and hash (nothing runs)
    POST /api/backtest/jobs          start a batch: {strategy, params, settings, events, workers?, ack_frozen?, label?, force?} -> a job (409 when a full-tier run lacks its dev run / freeze)
    GET  /api/backtest/jobs[/{id}]   progress (polled); DELETE /api/backtest/jobs/{id} cancels
    GET  /api/backtest/runs[/{hash}[/trades|/figures]]   saved runs (user/backtests/): list, one run (config, summary, events), its trades (paged), its figure cards
    GET  /api/file?path= , /api/file/raw/<path>   read-only viewer for a repository file (a finding's evidence): text, parquet head, folder listing; charts and images raw (backtest/fileview.py)
    GET  /api/studies[/{collection}/{study}[/charts/{chart}?bet=]] , /api/studies/{collection}/conversation   study collections: work written up in order, with charts computed from committed files (backtest/studies.py)
    GET  /backtest                   the results page

`clock` (ms on the chart axis) runs the strategy as it would have unfolded up to the Replay clock: the market and the signals are cut there, a trade whose exit has not filled is open."""
from __future__ import annotations

from dataclasses import asdict

from aiohttp import web

from ..indicators._feed import DAY_MS


def add_routes(routes, A, run, _json) -> None:
    from pathlib import Path
    from . import DIR, all_strategies, errors, get, status
    from . import events as EV, figures, library as LIB, metrics, store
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

    _EXTRA = ("ticker", "date", "year", "first_seen", "segment", "momentum_pct")                  # columns the saved run adds to each trade

    def single_from_saved(rh, strat, tk, date):
        """The response of a one-event run rebuilt from its saved run, so a chart run is never computed twice. None when the saved run is not a one-event run of this event."""
        import pandas as pd
        try:
            sv = store.load(rh)
        except (KeyError, OSError):
            return None
        cfg, ev = sv["config"], sv["events"]
        if len(ev) != 1 or ev.iloc[0]["ticker"] != tk or str(ev.iloc[0]["date"]) != date:
            return None

        def clean(v):
            try:
                if v is None or pd.isna(v):
                    return None
            except (TypeError, ValueError):
                pass
            return v.item() if hasattr(v, "item") else v
        trades = [{k: clean(v) for k, v in row.items() if k not in _EXTRA} for row in sv["trades"].to_dict("records")]
        row = ev.iloc[0]
        diag = {k[5:]: clean(row[k]) for k in ev.columns if k.startswith("diag_") and clean(row[k]) is not None}
        return {"trades": trades, "diag": diag, "n_grid": int(row["n_grid"]), "settings": cfg["settings"], "params": cfg["params"], "clock_ms": None, "compute_ms": float(row["compute_ms"]),
                "engine": cfg.get("engine"), "meta": {"ticker": tk, "date": date}, "summary": metrics.with_execution(sv["summary"], sv["trades"]), "strategy": {"id": strat.id, "name": strat.name, "sha": strat.source_sha, "version": strat.version},
                "ticker": tk, "date": date, "run_hash": rh, "cached": True}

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
            pl = jobs.single_prepare(strat, b.get("params") or {}, settings, tk, date) if clock is None else None      # a full-day run is a saved run like any other; a replay up to a clock is transient
            if pl is not None and store.exists(pl["run_hash"]) and not b.get("refresh"):
                got = single_from_saved(pl["run_hash"], strat, tk, date)
                if got is not None:
                    return got
            lay = A.multi.layout(tk, date)
            hi = DAY_MS if clock is None else min(DAY_MS, clock)
            src = A.indicator_source(lay, 0.0, hi, strat.sessions_back, cx)
            r = run_event(src, strat, b.get("params") or {}, settings, context=A.event_context(tk, date), clock_ms=clock, meta={"ticker": tk, "date": date})
            tf = metrics.to_frame(r["trades"], {"ticker": tk, "date": date})
            r["summary"] = metrics.summarize(tf, reps=500)
            r["summary"]["execution"] = metrics.execution(tf, r["diag"])
            r["strategy"] = {"id": strat.id, "name": strat.name, "sha": strat.source_sha, "version": strat.version}
            r["ticker"], r["date"] = tk, date
            r["run_hash"], r["cached"] = None, False
            if pl is not None:
                try:
                    jobs.single_save(pl, r, r["compute_ms"] / 1000.0)
                    r["run_hash"] = pl["run_hash"]
                except Exception:                                           # noqa: BLE001  (a run that cannot be filed is still shown)
                    import traceback
                    traceback.print_exc()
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
        def work():
            notes = LIB.load()["runs"]
            return [{**r, "note": (notes.get(r["hash"]) or {}).get("note", ""), "star": bool((notes.get(r["hash"]) or {}).get("star"))} for r in store.listing()]
        return _json({"runs": await run(work)})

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
        summ = metrics.with_execution(r["summary"], r["trades"])
        return _json({"config": r["config"], "summary": summ, "events": r["events"].to_dict("records"), "n_trades": int(len(r["trades"]))})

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
        key = store.cache_key("figures", req.match_info["rh"])
        hit = await run(store.cache_get, key)
        if hit is not None:
            return _json(hit)
        try:
            out = {"cards": await run(figures.cards, r)}
            await run(store.cache_put, key, out)
            return _json(out)
        except Exception as e:                                      # noqa: BLE001
            import traceback
            traceback.print_exc()
            return _json({"error": f"{type(e).__name__}: {e}"}, 422)

    # ------------------------------------------------------------------ robustness: sweeps, grids, walk-forward, Monte Carlo (robust_runs.py, shared with the agent service)
    from . import robust_runs as RR

    async def _start(req, fn):
        b = await body_json(req)
        strat = await run(get, str(b.get("strategy") or ""))
        if strat is None:
            return _json({"error": f"unknown strategy '{b.get('strategy')}'", "errors": errors()}, 404)
        try:
            return _json(await run(fn, jobs, strat, b))
        except RR.RobustError as e:
            return _json({"error": str(e)}, e.status)
        except JobError as e:
            return _json({"error": e.code, "detail": str(e)}, e.status)
        except (TypeError, ValueError, StrategyError) as e:
            return _json({"error": str(e)}, 400)

    @routes.post("/api/backtest/sweeps")
    async def bt_sweep(req):
        """One run per value of one strategy parameter or engine setting, everything else equal: {strategy, params, settings, events, vary: {kind: param | setting, key, values: [2..12]}, workers?,
        ack_frozen?, label?, control_reps?}. Every point is checked first (sealed dates, the full-tier gate) and all are queued, or none."""
        return await _start(req, RR.start_sweep)

    @routes.get("/api/backtest/sweeps/{sid}")
    async def bt_sweep_get(req):
        """The runs of a sweep that are saved, each summarised, and the sweep card drawn from them (all points, none chosen)."""
        out, pending = await run(RR.sweep_result, jobs, req.match_info["sid"])
        if out is None:
            return _json({"error": "no saved run in this sweep (yet)", "pending": pending}, 404)
        out["pending"] = pending
        return _json(out)

    @routes.post("/api/backtest/grids")
    async def bt_grid(req):
        """A grid of runs over one or two axes (each a strategy parameter or an engine setting), everything else equal: {strategy, params, settings, events, axes: [{kind, key, values: [2..8]}, ...],
        workers?, ack_frozen?, label?}. At most 64 cells. Every cell is checked first (sealed dates, the full-tier gate) and all are queued, or none."""
        return await _start(req, RR.start_grid)

    @routes.get("/api/backtest/grids/{gid}")
    async def bt_grid_get(req):
        """The saved cells of a grid, the table (mean net bp per cell, n) and the heatmap and neighbourhood cards."""
        out, pending = await run(RR.grid_result, jobs, req.match_info["gid"])
        if out is None:
            return _json({"error": "no saved run in this grid (yet)", "pending": pending}, 404)
        out = {k: v for k, v in out.items() if k != "neighbourhood"}
        out["pending"] = pending
        return _json(out)

    @routes.get("/api/backtest/grids/{gid}/walkforward")
    async def bt_walkforward(req):
        """Walk-forward over the saved cells of a grid (no re-run). Query: train_months=24 test_months=12 step_months=12 mode=anchored|rolling criterion=mean_net_bp|median_net_bp|total_pnl_usd|t_stat
        min_trades=20 reps=1000 seed=0. Ticker-blocked: a test event whose ticker is in the train window is dropped."""
        try:
            kw = RR.walkforward_kw(req.query)
            out = await run(RR.walkforward_result, req.match_info["gid"], kw)
        except ValueError as e:
            return _json({"error": str(e)}, 400)
        if out is None:
            return _json({"error": "no saved run in this grid"}, 404)
        return _json(out)

    @routes.get("/api/backtest/runs/{rh}/robustness")
    async def bt_robustness(req):
        """Monte Carlo and leave-out cards for one saved run. Query: reps=1000 seed=0 skip=0.2 slip=10 limit=<dollars>."""
        rh = req.match_info["rh"]
        try:
            kw = RR.robustness_kw(req.query)
        except ValueError as e:
            return _json({"error": str(e)}, 400)
        r = await run(load_run, rh)
        if r is None:
            return _json({"error": "no such run"}, 404)
        out = await run(RR.robustness_result, r, rh, kw)
        if "error" in out:
            return _json(out, 422)
        return _json({k: v for k, v in out.items() if k != "summary"})

    # ------------------------------------------------------------------ the strategy library: every strategy, its saved runs, and the user's notes (user/strategy_library.json)
    def _file_doc(s):
        import ast
        try:
            return ast.get_docstring(ast.parse((DIR / f"{s._file}.py").read_text(encoding="utf-8"))) or ""
        except (OSError, SyntaxError):
            return ""

    @routes.get("/api/backtest/library")
    async def bt_library(req):
        return _json(await run(LIB.overview))

    @routes.get("/api/backtest/library/{sid}")
    async def bt_library_one(req):
        sid = req.match_info["sid"]

        def work():
            if not LIB._SID.match(sid):
                return None
            s, lib = get(sid), LIB.load()
            rec = {**LIB.blank_strategy(), **(lib["strategies"].get(sid) or {})}
            rs = [r for r in store.listing() if r["strategy"] == sid]
            if s is None and not rs and sid not in lib["strategies"]:
                return None
            defaults = {q.key: q.default for q in s.params} if s else {}
            out_runs = []
            for r in rs:
                n = lib["runs"].get(r["hash"]) or {}
                p = r.get("params") or {}
                out_runs.append({**{k: v for k, v in r.items() if k not in ("settings", "grid", "sweep")}, "grid": bool(r.get("grid")), "sweep": bool(r.get("sweep")),
                                 "changed": [[k, v] for k, v in p.items() if k in defaults and v != defaults[k]], "note": n.get("note", ""), "star": bool(n.get("star")),
                                 "current": bool(s) and r.get("sha") == s.source_sha, "settings_changed": bool(s) and any((r.get("settings") or {}).get(k) != v for k, v in (s.settings or {}).items())})
            return {"id": sid, "offered": s is not None, "spec": s.spec() if s else None, "file_doc": _file_doc(s) if s else "", "notes": rec, "runs": out_runs, "statuses": list(LIB.STATUSES),
                    "message": next((m["message"] for m in status() if m["id"] == sid), "") if s is None else ""}
        out = await run(work)
        return _json(out) if out is not None else _json({"error": "unknown strategy"}, 404)

    async def _lib_call(req, fn, *a):
        try:
            return _json(await run(fn, *a))
        except LIB.LibraryError as e:
            return _json({"error": str(e)}, 400)
        except KeyError:
            return _json({"error": "not found"}, 404)

    @routes.put("/api/backtest/library/{sid}")
    async def bt_library_put(req):
        return await _lib_call(req, LIB.set_strategy, req.match_info["sid"], await body_json(req))

    @routes.post("/api/backtest/library/{sid}/entries")
    async def bt_library_entry(req):
        return await _lib_call(req, LIB.add_entry, req.match_info["sid"], (await body_json(req)).get("text"))

    @routes.delete("/api/backtest/library/{sid}/entries/{eid}")
    async def bt_library_entry_del(req):
        return await _lib_call(req, LIB.delete_entry, req.match_info["sid"], req.match_info["eid"])

    @routes.put("/api/backtest/runs/{rh}/note")
    async def bt_run_note(req):
        rh, b = req.match_info["rh"], await body_json(req)
        if not await run(store.exists, rh):
            return _json({"error": "no such run"}, 404)
        return await _lib_call(req, LIB.set_run, rh, b.get("note"), b.get("star"))

    # ------------------------------------------------------------------ the findings library (backtest/findings.py): tracked files, one per finding; the page's "Findings" tab
    async def _find_call(fn, *a, **k):
        from . import findings as FND
        try:
            return _json(await run(lambda: fn(*a, **k)))
        except FND.FindingError as e:
            return _json({"error": str(e)}, 404 if str(e).startswith("no finding") else 400)

    @routes.get("/api/findings")
    async def bt_findings(req):
        from . import findings as FND
        q = req.query
        rows = await run(lambda: [FND.row(d, 400) for d in FND.search(q.get("q", ""), q.get("status", ""), q.get("tag", ""), int(q.get("limit", 500) or 500))])
        return _json({"findings": rows, "n": len(rows), "statuses": list(FND.STATUSES), "kinds": list(FND.KINDS)})

    @routes.get("/api/findings/{fid}")
    async def bt_finding(req):
        from . import findings as FND
        return await _find_call(FND.get, req.match_info["fid"])

    @routes.post("/api/findings")
    async def bt_finding_new(req):
        from . import findings as FND
        b = await body_json(req)
        return await _find_call(FND.record, title=b.get("title"), looked_at=b.get("looked_at"), found=b.get("found"), status=b.get("status"), kind=b.get("kind") or "study",
                                data=b.get("data") or "", not_tried=b.get("not_tried") or "", evidence=b.get("evidence"), strategies=b.get("strategies"), tags=b.get("tags"), author="human")

    @routes.post("/api/findings/{fid}/updates")
    async def bt_finding_update(req):
        from . import findings as FND
        b = await body_json(req)
        return await _find_call(FND.amend, req.match_info["fid"], text=b.get("text"), status=b.get("status") or None, evidence=b.get("evidence"), not_tried=b.get("not_tried") or "",
                                author="human")

    # ------------------------------------------------------------------ study collections (backtest/studies.py): work written up in order, its charts and its conversation; read-only
    async def _study_call(fn):
        from . import studies as ST
        try:
            return _json(await run(lambda: fn(ST)))
        except ST.StudyError as e:
            return _json({"error": str(e)}, e.status)

    @routes.get("/api/studies")
    async def bt_studies(req):
        return await _study_call(lambda ST: {"collections": ST.listing()})

    @routes.get("/api/studies/{cid}/conversation")
    async def bt_study_conversation(req):
        return await _study_call(lambda ST: ST.conversation_page(req.match_info["cid"]))

    @routes.get("/api/studies/{cid}/{sid}")
    async def bt_study(req):
        return await _study_call(lambda ST: ST.study(req.match_info["cid"], req.match_info["sid"]))

    @routes.get("/api/studies/{cid}/{sid}/charts/{chart}")
    async def bt_study_chart(req):
        try:
            bet = float(req.query["bet"]) if "bet" in req.query else None
        except ValueError:
            return _json({"error": "bet must be a number"}, 400)
        return await _study_call(lambda ST: ST.chart(req.match_info["cid"], req.match_info["sid"], req.match_info["chart"], bet))

    # ------------------------------------------------------------------ agent runs (agent/runs.py): every step the agents took, from their transcripts; read-only
    async def _runs_call(fn, *a):
        from ..agent import runs as AR
        try:
            return _json(await run(lambda: fn(AR, *a)))
        except AR.RunError as e:
            return _json({"error": str(e)}, 404)

    @routes.get("/api/agent-runs")
    async def agent_runs(req):
        return await _runs_call(lambda AR: {"runs": AR.listing_rows()})

    @routes.post("/api/agent-runs/sync")
    async def agent_runs_sync(req):
        return await _runs_call(lambda AR: AR.sync())

    @routes.get("/api/agent-runs/{rid}")
    async def agent_run(req):
        return await _runs_call(lambda AR: AR.get(req.match_info["rid"]))

    @routes.get("/api/agent-runs/{rid}/agents/{aid}")
    async def agent_run_agent(req):
        return await _runs_call(lambda AR: AR.get_agent(req.match_info["rid"], req.match_info["aid"]))

    @routes.get("/api/agent-runs/{rid}/files/{name}")
    async def agent_run_file(req):
        from ..agent import runs as AR
        try:
            p = await run(lambda: AR.chart_path(req.match_info["rid"], req.match_info["name"]))
        except AR.RunError as e:
            return _json({"error": str(e)}, 404)
        return web.FileResponse(p, headers={"Content-Type": "text/html" if p.suffix == ".html" else "image/png", "Content-Security-Policy": "sandbox allow-scripts", "X-Content-Type-Options": "nosniff"})

    # ------------------------------------------------------------------ the evidence viewer (backtest/fileview.py): a finding's evidence path opens in the Terminal, read-only
    @routes.get("/api/file")
    async def bt_file(req):
        from . import fileview as FV
        try:
            return _json(await run(lambda: FV.read(req.query.get("path", ""))))
        except FV.FileViewError as e:
            return _json({"error": str(e)}, e.status)

    @routes.get("/api/file/raw/{path:.*}")
    async def bt_file_raw(req):
        from . import fileview as FV
        try:
            p, ctype = FV.raw_path(req.match_info["path"])
        except FV.FileViewError as e:
            return _json({"error": str(e)}, e.status)
        return web.FileResponse(p, headers={"Content-Type": ctype, "Content-Security-Policy": "sandbox allow-scripts", "X-Content-Type-Options": "nosniff"})

    @routes.get("/backtest")
    async def bt_page(req):
        return web.FileResponse(STATIC / "backtest.html")

    # ------------------------------------------------------------------ the agent interface over HTTP (agent/): the same tools as the MCP server and the CLI, sharing this server's jobs
    from ..agent.routes import add_routes as _agent_routes
    _agent_routes(routes, A, jobs, run, _json)


__all__ = ["add_routes", "web"]
