"""The backtest routes over HTTP on the real small test event: the strategy list, a run, the Replay clock, the refusals (sealed 2025, unknown strategy, bad settings, a strategy's error)."""
import asyncio

import pytest

TK, DATE = "ABOS", "2023-05-05"
H = 3_600_000.0


def _with_client(body):
    from aiohttp.test_utils import TestClient, TestServer
    from Terminal.replay_terminal.server import make_app

    async def go():
        async with TestClient(TestServer(make_app())) as cl:
            return await body(cl)
    return asyncio.run(go())


def _req(**kw):
    r = {"strategy": "intensity_burst", "params": {"z": 0.5, "hold_s": 120}, "settings": {"step_s": 5, "order_latency_ms": 750}, "ticker": TK, "date": DATE}
    r.update(kw)
    return r


def test_strategies_are_listed_with_their_parameters_the_defaults_and_the_cost_stack(store):
    async def body(cl):
        j = await (await cl.get("/api/strategies")).json()
        ids = {s["id"]: s for s in j["strategies"]}
        assert {"intensity_burst", "regime_gate", "buy_open_control"} <= set(ids)
        ib = ids["intensity_burst"]
        assert ib["category"] == "Examples" and ib["sha"] and {p["key"] for p in ib["params"]} >= {"z", "window_s", "stop_bp", "hold_s"} and ib["sessions_back"] == 1
        assert j["defaults"]["fill_model"] == "touch" and j["defaults"]["order_latency_ms"] == 500.0 and j["defaults"]["round_trip_bp"] == pytest.approx(70.98)
        assert j["cost_stack"]["round_trip_cents"] == pytest.approx(2.512) and set(j["fill_models"]) == {"touch", "next_print", "eff_spread"} and "rth" in j["sessions"]
    _with_client(body)


def test_a_backtest_returns_trades_diagnostics_and_a_summary_and_replay_is_cut_at_the_clock(store):
    async def body(cl):
        r = await cl.post("/api/backtest/event", json=_req())
        j = await r.json()
        assert r.status == 200 and j["ticker"] == TK and j["strategy"]["id"] == "intensity_burst" and j["n_grid"] > 1000
        assert j["engine"] and j["settings"]["order_latency_ms"] == 750.0 and j["params"]["z"] == 0.5
        trades = j["trades"]
        assert all(t["status"] == "closed" for t in trades)
        if trades:
            t = trades[0]
            assert t["entry_px"] > 0 and t["exit_px"] > 0 and t["shares"] > 0 and t["net_stack_bp"] == pytest.approx(t["gross_bp"] - 70.98)
            assert j["summary"]["n"] == len(trades) and j["summary"]["n_closed"] == len(trades)
        # the same strategy as of 10:30 ET: the market and the signals stop at the clock; what is closed matches the full run
        clock = 6.5 * H
        c = await (await cl.post("/api/backtest/event", json=_req(clock=clock))).json()
        assert c["clock_ms"] == clock and all(t["entry_t"] <= clock for t in c["trades"]) and all(t["exit_t"] <= clock for t in c["trades"] if t["status"] == "closed")
        full = {t["entry_t"]: t for t in trades}
        for t in c["trades"]:
            assert t["entry_t"] in full and t["entry_px"] == full[t["entry_t"]]["entry_px"]
            if t["status"] == "closed":
                assert t["exit_t"] == full[t["entry_t"]]["exit_t"] and t["exit_px"] == full[t["entry_t"]]["exit_px"]
        # an overriding setting changes the fills; the control strategy runs too
        ctl = await (await cl.post("/api/backtest/event", json=_req(strategy="buy_open_control", params={"hold_min": 20}, settings={"step_s": 5, "fill_model": "next_print"}))).json()
        assert len(ctl["trades"]) == 1 and ctl["trades"][0]["fill_model"] == "next_print" and ctl["trades"][0]["hold_s"] == pytest.approx(1200, abs=60)
    _with_client(body)


def test_the_backtest_routes_refuse_what_they_cannot_run(store):
    async def body(cl):
        r = await cl.post("/api/backtest/event", json=_req(date="2025-03-03"))
        assert r.status == 403 and (await r.json())["error"] == "sealed"
        r = await cl.post("/api/backtest/event", json=_req(strategy="nope"))
        assert r.status == 404 and "unknown strategy" in (await r.json())["error"]
        r = await cl.post("/api/backtest/event", json=_req(settings={"fill_model": "magic"}))
        assert r.status == 400 and "fill_model" in (await r.json())["error"]
        r = await cl.post("/api/backtest/event", json=_req(settings={"step_s": 0.1}))
        assert r.status == 400
        r = await cl.post("/api/backtest/event", json=_req(ticker=""))
        assert r.status == 400
    _with_client(body)
