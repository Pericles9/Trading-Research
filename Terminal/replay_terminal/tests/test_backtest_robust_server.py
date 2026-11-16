"""Robustness over HTTP: Monte Carlo + leave-out cards for a saved run, a grid (table, heatmap, neighbours), walk-forward over its saved cells, the refusals, and a real 2x2 grid run through the engine.
Most tests write synthetic runs straight into a temporary store (no tape needed)."""
import asyncio
import time

import numpy as np
import pandas as pd
import pytest

from Terminal.replay_terminal.backtest import store as bstore

TK, DATE = "ABOS", "2023-05-05"
CFG = {"schema": 1, "tier": "dev", "strategy": "intensity_burst", "strategy_name": "Intensity burst (long)", "sha": "abc", "params": {"z": 1.0}, "engine": "1", "events_kind": "list", "events_desc": "synthetic",
       "n_events": 60, "excluded": {}, "n_excluded": 0, "label": "", "cost_stack": {"round_trip_bp": 70.98, "round_trip_cents": 2.512}, "exclude_halts": True, "control": None, "sweep": None,
       "settings": {"signal_lag_ms": 500.0, "order_latency_ms": 500.0, "fill_model": "touch", "step_s": 1.0, "session": "rth", "max_stale_ms": 60000.0, "eff_window_s": 60.0, "round_trip_bp": 70.98, "round_trip_cents": 2.512}}


@pytest.fixture()
def runs_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(bstore, "DIR", tmp_path / "backtests")
    return tmp_path / "backtests"


def _events(n=60):
    return pd.DataFrame({"ticker": [f"T{i}" for i in range(n)], "date": [str((pd.Timestamp("2020-02-03") + pd.Timedelta(days=int(30 * i))).date()) for i in range(n)], "ok": True})


def _trades(ev, mean, seed, reps=3):
    rng = np.random.default_rng(seed)
    t = pd.concat([ev[["ticker", "date"]]] * reps, ignore_index=True)
    t["net_bp"] = rng.normal(mean, 40, len(t))
    t["status"] = "closed"
    t["exit_t"] = 1.0
    t["entry_px"] = 3.0
    t["shares"] = 600
    t["pnl_usd"] = t["net_bp"] / 1e4 * 1800
    t["gross_bp"] = t["net_bp"] + 25
    t["net_stack_bp"] = t["gross_bp"] - 70.98
    t["net_cents"] = t["net_bp"] * 0.03
    t["gross_cents"] = t["gross_bp"] * 0.03
    t["net_stack_cents"] = t["gross_cents"] - 2.512
    t["exit_reason"] = "max_hold"
    t["hold_s"] = 100.0
    t["mfe_bp"], t["mae_bp"] = 50.0, -50.0
    t["entry_t"] = 6e6
    t["year"] = t["date"].str[:4].astype(int)
    t["first_seen"] = True
    t["segment"] = "rth"
    return t


def _save(rh, mean, seed, grid=None, run=None):
    ev = _events()
    cfg = {**CFG, "run_hash": rh, "config_hash": rh[::-1], "events_hash": "e" * 12, "created": time.time() + seed, "grid": grid}
    t = _trades(ev, mean, seed)
    bstore.save(rh, cfg, t, ev, {"n": len(t), "n_closed": len(t), "n_open": 0, "events": {"n": 60, "n_ok": 60}, "net_bp": {"mean": float(t.net_bp.mean())}})


def _grid(edges):
    """A 3x3 grid (a in 1..3, b in 10..30); the cell means from `edges[(a, b)]`."""
    ax = [{"kind": "param", "key": "z", "values": [1, 2, 3]}, {"kind": "setting", "key": "order_latency_ms", "values": [10, 20, 30]}]
    k = 0
    for a in (1, 2, 3):
        for b in (10, 20, 30):
            k += 1
            _save(f"{k:012x}", edges.get((a, b), -20.0), k, {"id": "g1", "axes": ax, "coords": [a, b]})


def _with_client(body):
    from aiohttp.test_utils import TestClient, TestServer
    from Terminal.replay_terminal.server import make_app

    async def go():
        async with TestClient(TestServer(make_app())) as cl:
            return await body(cl)
    return asyncio.run(go())


def test_robustness_cards_for_a_saved_run_and_their_refusals(store, runs_dir):
    _save("aaaaaaaaaaaa", 15.0, 1)
    _save("bbbbbbbbbbbb", 15.0, 2)
    t = _trades(_events(), 15.0, 3).iloc[:3]
    bstore.save("cccccccccccc", {**CFG, "run_hash": "cccccccccccc", "config_hash": "c" * 12, "events_hash": "e" * 12, "created": 1.0}, t, _events(), {"n": 3})

    async def body(cl):
        r = await cl.get("/api/backtest/runs/aaaaaaaaaaaa/robustness?reps=200&seed=3&skip=0.3&slip=15&limit=4000")
        j = await r.json()
        assert r.status == 200 and [c["id"] for c in j["cards"]] == ["mc_fan", "mc_final", "mc_dd", "leave_out"] and j["limit_usd"] == 4000.0
        for c in j["cards"]:
            assert c["question"] and c["failure"] and "aaaaaaaaaaaa" in c["caption"] and "Monte Carlo: 200 replicates, seed 3" in c["caption"] and c["n"] > 0 and c["figure"]["data"]
        again = await (await cl.get("/api/backtest/runs/aaaaaaaaaaaa/robustness?reps=200&seed=3&skip=0.3&slip=15&limit=4000")).json()
        assert again["cards"][1]["figure"] == j["cards"][1]["figure"]                                          # deterministic for a seed
        assert (await cl.get("/api/backtest/runs/aaaaaaaaaaaa/robustness?skip=1.5")).status == 400
        assert (await cl.get("/api/backtest/runs/aaaaaaaaaaaa/robustness?reps=abc")).status == 400
        assert (await cl.get("/api/backtest/runs/ffffffffffff/robustness")).status == 404
        assert (await cl.get("/api/backtest/runs/cccccccccccc/robustness")).status == 422                      # 3 trades are too few
    _with_client(body)


def test_a_grid_is_tabulated_drawn_and_walked_forward_from_its_saved_cells(store, runs_dir):
    _grid({(2, 20): 60.0})                                                                                    # one good cell in the middle, the rest -20 bp

    async def body(cl):
        g = await (await cl.get("/api/backtest/grids/g1")).json()
        assert g["n_saved"] == 9 and g["n_cells"] == 9 and not g["pending"] and [c["id"] for c in g["cards"]] == ["grid", "neighbours"]
        assert g["axes"][0]["values"] == [1, 2, 3] and np.array(g["table"]["mean"]).shape == (3, 3) and g["table"]["mean"][1][1] > 40 and np.array(g["table"]["n"]).sum() == 9 * 180
        assert all("g1" in c["caption"] for c in g["cards"]) and g["cards"][0]["n"] == 9 * 180
        assert (await cl.get("/api/backtest/grids/nosuch")).status == 404
        w = await (await cl.get("/api/backtest/grids/g1/walkforward?train_months=24&test_months=12&step_months=12&min_trades=15&reps=300&seed=1")).json()
        wf = w["walkforward"]
        assert [c["id"] for c in w["cards"]] == ["wf_folds", "wf_null"] and wf["n_folds_used"] >= 2 and all(f["chosen"] == "2 / 20" for f in wf["folds"] if f["chosen"])
        assert wf["oos"]["mean_net_bp"] > 30 and wf["null"]["p_ge"] < 0.3 and len(wf["fixed"]) == 9
        for f in wf["folds"]:
            assert f["train_to"] == f["test_from"] and f["n_test_events"] + f["n_test_blocked"] == f["n_test_events_raw"]
        for bad in ("train_months=0", "mode=expanding", "criterion=sharpe", "min_trades=0", "train_months=x"):
            assert (await cl.get(f"/api/backtest/grids/g1/walkforward?{bad}")).status == 400, bad
        assert (await cl.get("/api/backtest/grids/nosuch/walkforward")).status == 404
    _with_client(body)


def test_grid_requests_are_validated_before_anything_is_queued(store, runs_dir):
    base = {"strategy": "intensity_burst", "events": {"kind": "list", "events": [f"{TK}:{DATE}"]}, "workers": 0}
    ok = [{"kind": "param", "key": "z", "values": [0.5, 1.0]}, {"kind": "setting", "key": "order_latency_ms", "values": [250, 1000]}]

    async def body(cl):
        for axes in ([], ok + ok[:1], [{"kind": "param", "key": "nope", "values": [1, 2]}], [{"kind": "setting", "key": "foo", "values": [1, 2]}], [{"kind": "param", "key": "z", "values": [1]}],
                     [ok[0], {"kind": "param", "key": "z", "values": [3, 4]}], [{"kind": "param", "key": "z", "values": list(range(9))}], "x"):
            assert (await cl.post("/api/backtest/grids", json={**base, "axes": axes})).status == 400, axes
        assert (await cl.post("/api/backtest/grids", json={**base, "strategy": "nope", "axes": ok})).status == 404
        assert (await cl.post("/api/backtest/grids", json={**base, "events": {"kind": "list", "events": [f"{TK}:2025-03-03"]}, "axes": ok})).status == 403
        full = {"kind": "filter", "date_from": "2023-01-01", "date_to": "2023-02-28", "sample": 2}
        r = await cl.post("/api/backtest/grids", json={**base, "events": full, "axes": ok})
        assert r.status == 409 and (await (await cl.get("/api/backtest/jobs")).json())["jobs"] == []         # the gate refuses the whole grid before a cell is queued
    _with_client(body)


def test_a_real_two_by_two_grid_runs_and_walks_through_the_endpoints(store, runs_dir):
    async def body(cl):
        r = await cl.post("/api/backtest/grids", json={"strategy": "intensity_burst", "params": {"hold_s": 120}, "settings": {"step_s": 5}, "events": {"kind": "list", "events": [f"{TK}:{DATE}"]}, "workers": 0,
                                                       "axes": [{"kind": "param", "key": "z", "values": [0.5, 1.0]}, {"kind": "setting", "key": "order_latency_ms", "values": [250, 1000]}]})
        j = await r.json()
        assert r.status == 200 and j["cells"] == 4 and len({x["run_hash"] for x in j["jobs"]}) == 4
        t0 = time.time()
        while time.time() - t0 < 400:
            js = (await (await cl.get("/api/backtest/jobs")).json())["jobs"]
            if all(x["status"] in ("done", "error", "cancelled") for x in js):
                break
            await asyncio.sleep(1)
        g = await (await cl.get(f"/api/backtest/grids/{j['grid']}")).json()
        assert g["n_saved"] == 4 and g["cards"][0]["id"] == "grid" and np.array(g["table"]["n"]).sum() > 0 and not g["pending"]
        cfg = (await (await cl.get(f"/api/backtest/runs/{j['jobs'][0]['run_hash']}")).json())["config"]
        assert cfg["grid"]["id"] == j["grid"] and len(cfg["grid"]["coords"]) == 2
        rb = await (await cl.get(f"/api/backtest/runs/{j['jobs'][0]['run_hash']}/robustness?reps=100")).json()
        assert [c["id"] for c in rb["cards"]][:3] == ["mc_fan", "mc_final", "mc_dd"]
    _with_client(body)
