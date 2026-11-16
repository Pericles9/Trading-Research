"""HTTP routes for backtests (registered from server.make_app). Heavy work runs through the server's executor, never on the event loop; every route refuses sealed 2025 days (D40).

    GET  /api/strategies             the strategies offered (specs, defaults), why the others are not, the engine settings and the cost stack of record
    POST /api/backtest/event         one strategy on one event: {strategy, params, settings, ticker, date, clock?, cx?} -> trades, diagnostics, a summary

`clock` (ms on the chart axis) runs the strategy as it would have unfolded up to the Replay clock: the market and the signals are cut there, a trade whose exit has not filled is open."""
from __future__ import annotations

from dataclasses import asdict

from aiohttp import web

from ..indicators._feed import DAY_MS


def add_routes(routes, A, run, _json) -> None:
    from . import all_strategies, errors, get, status
    from . import metrics
    from .engine import FILL_MODELS, SESSIONS, Settings, cost_stack
    from .runner import run_event
    from .strategy import StrategyError
    from ..plotting import expr as PX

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


__all__ = ["add_routes", "web"]
