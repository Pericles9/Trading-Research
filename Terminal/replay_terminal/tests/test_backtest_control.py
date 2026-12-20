"""The random-entry control (backtest/null.py) on synthetic tapes (its rules: window, halts, one position at a time, determinism, the strategy's exits apply), its summary against a hand calculation,
the sweep and cost-multiple cards, and over HTTP: a batch with the control, and a sweep of one setting (all points queued, saved, drawn; a refused point refuses the whole sweep)."""
import asyncio
import time

import numpy as np
import pandas as pd
import pytest

from Terminal.replay_terminal.backtest import figures, null, store
from Terminal.replay_terminal.backtest.engine import SESSIONS, Settings, simulate
from Terminal.replay_terminal.backtest.strategy import Exits, Plan, Size
from Terminal.replay_terminal.indicators._feed import H, RTH_OPEN

from Terminal.replay_terminal.tests.test_backtest_engine import market, tape
from Terminal.replay_terminal.tests.test_backtest_figures import _vals

SEC = 1000.0
G = RTH_OPEN + np.arange(0, 3 * H, 5 * SEC)


def _plan(**kw):
    n = G.size
    enter = np.zeros(n, bool)
    enter[[40, 300, 900]] = True
    return Plan(enter=enter, exits=kw.pop("exits", Exits(stop_bp=60, target_bp=90, max_hold_s=120)), size=Size(notional=1000.0), **kw)


def test_random_entries_are_in_the_window_do_not_overlap_are_deterministic_and_use_the_strategys_exits():
    arrs, H3 = tape(3)
    mk = market(arrs, H3)
    st = Settings.from_dict({"step_s": 5, "order_latency_ms": 500})
    plan = _plan()
    a = null.random_entries(plan, G, mk, st, 12, np.random.default_rng(1))
    b = null.random_entries(plan, G, mk, st, 12, np.random.default_rng(1))
    c = null.random_entries(plan, G, mk, st, 12, np.random.default_rng(2))
    assert 0 < len(a) <= 12 and [t["entry_t"] for t in a] == [t["entry_t"] for t in b] and [t["entry_t"] for t in a] != [t["entry_t"] for t in c]
    lo, hi = SESSIONS["rth"]
    assert all(lo <= t["t_dec"] < hi and t["status"] == "closed" and t["entry_t"] >= t["t_dec"] + 500 for t in a)
    spans = sorted((t["entry_t"], t["exit_t"]) for t in a)
    assert all(spans[i][1] <= spans[i + 1][0] for i in range(len(spans) - 1))                              # one position at a time
    assert all(t["exit_reason"] in ("stop", "target", "max_hold", "session_end", "flat_at", "data_end") and t["hold_s"] <= 120.5 + 1 for t in a)        # the plan's 120 s hold, stop and target
    assert null.random_entries(plan, G, mk, st, 0, np.random.default_rng(1)) == []
    # the same trade the engine would make for that decision point (a control trade IS an engine trade)
    t0 = a[0]
    one = Plan(enter=np.isin(np.arange(G.size), [t0["i"]]), exits=plan.exits, size=plan.size, edge=False)
    ref, _ = simulate(one, G, mk, st)
    assert len(ref) == 1 and ref[0]["entry_t"] == t0["entry_t"] and ref[0]["exit_t"] == t0["exit_t"] and ref[0]["net_bp"] == pytest.approx(t0["net_bp"])


def test_a_halt_blocks_random_entries_and_a_session_window_is_respected():
    h0, h1 = RTH_OPEN + 0.5 * H, RTH_OPEN + 1.0 * H
    arrs, H3 = tape(5, halts=[(h0, h1, 1)])
    mk = market(arrs, H3)
    st = Settings.from_dict({"step_s": 5, "session": "rth"})
    plan = _plan(exits=Exits(max_hold_s=60))
    tr = null.random_entries(plan, G, mk, st, 40, np.random.default_rng(0))
    assert tr and not any(h0 <= t["t_dec"] <= h1 for t in tr)                                              # nothing is decided inside a known halt
    st2 = Settings.from_dict({"step_s": 5, "session": "pre"})
    assert null.random_entries(plan, G, mk, st2, 10, np.random.default_rng(0)) == []                       # the grid starts at the open: no point in the pre-market window


def test_control_sums_are_deterministic_and_the_summary_matches_a_hand_calculation():
    arrs, H3 = tape(7)
    mk = market(arrs, H3)
    st = Settings.from_dict({"step_s": 5})
    plan = _plan()
    s1 = null.control_sums(plan, G, mk, st, 6, 4, 0, "ABC 2023-01-02")
    assert s1 == null.control_sums(plan, G, mk, st, 6, 4, 0, "ABC 2023-01-02") and s1 != null.control_sums(plan, G, mk, st, 6, 4, 0, "XYZ 2023-01-02") and len(s1) == 4 and all(len(r) == 5 for r in s1)
    # two events, three replicates: pooled mean = (sum net) / (sum n)
    ev1 = [[2, 10.0, 0, 0, 0], [2, -4.0, 0, 0, 0], [2, 6.0, 0, 0, 0]]
    ev2 = [[3, 30.0, 0, 0, 0], [3, 3.0, 0, 0, 0], [0, 0.0, 0, 0, 0]]
    s = null.summarize({"n": 5, "mean_net_bp": 7.0, "total_pnl_usd": 1.0}, [ev1, ev2], 3, 0)
    assert s["null_mean_net_bp"] == pytest.approx([40 / 5, -1 / 5, 6 / 2]) and s["n_reps_ok"] == 3 and s["null_n"] == [5.0, 5.0, 2.0]   # the third replicate drew 2 trades in all (event 2 drew none)
    assert s["reps"] == 3 and s["null_mean"] == pytest.approx((8 - 0.2 + 3) / 3)
    # one-sided rank with the strategy counted as one replicate: controls >= 7.0 are {8.0}: (1 + 1) / (1 + 3)
    assert s["p_ge"] == pytest.approx(2 / 4) and s["real_mean_net_bp"] == 7.0
    assert null.summarize({"n": 1, "mean_net_bp": 0.0}, [], 3, 0) == {}


def test_the_cost_multiple_card_follows_gross_minus_multiple_times_the_spread_paid():
    rng = np.random.default_rng(0)
    n = 120
    gross = rng.normal(30, 50, n)
    spread = np.abs(rng.normal(20, 5, n)) + 1
    t = pd.DataFrame({"ticker": [f"T{i % 6}" for i in range(n)], "gross_bp": gross, "net_bp": gross - spread, "status": "closed"})
    c = figures.cost_multiple_card(t, {"round_trip_bp": 70.98, "round_trip_cents": 2.512})
    be = gross.mean() / spread.mean()
    assert c["id"] == "cost_multiple" and c["n"] == n and any(f"{be:.2f}×" in x for x in c["notes"])
    ys = _vals(c["figure"]["data"][0]["y"])
    assert ys[0] == pytest.approx(gross.mean()) and ys[2] == pytest.approx((gross - spread).mean())            # 0x spread = gross, 1x = what the fills paid


def test_the_sweep_card_draws_every_point_with_its_n_and_chooses_none():
    rng = np.random.default_rng(1)

    def pts(v, shift):
        n = 60
        net = rng.normal(shift, 40, n)
        return {"value": v, "hash": f"h{v}", "trades": pd.DataFrame({"status": "closed", "ticker": [f"T{i % 5}" for i in range(n)], "net_bp": net, "gross_bp": net + 30})}
    c = figures.sweep_card([pts(2000, -50), pts(250, -10), pts(500, -20), pts(1000, -35)], "order_latency_ms", "setting")
    assert c["id"] == "sweep" and c["n"] == 240 and any("none is chosen" in x for x in c["notes"])
    names = [t.get("name") for t in c["figure"]["data"] if t.get("type") == "violin"]
    assert names == ["250 (n=60)", "500 (n=60)", "1000 (n=60)", "2000 (n=60)"]                               # numeric order, n on every point


# ---------------------------------------------------------------------------------------------------------- HTTP
TK, DATE = "ABOS", "2023-05-05"
REQ = {"strategy": "intensity_burst", "params": {"z": 0.5, "hold_s": 120}, "settings": {"step_s": 5, "order_latency_ms": 750}, "events": {"kind": "list", "events": [f"{TK}:{DATE}"]}, "workers": 0}


@pytest.fixture()
def runs_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DIR", tmp_path / "backtests")
    return tmp_path / "backtests"


def _with_client(body):
    from aiohttp.test_utils import TestClient, TestServer
    from Terminal.replay_terminal.server import make_app

    async def go():
        async with TestClient(TestServer(make_app())) as cl:
            return await body(cl)
    return asyncio.run(go())


async def _wait(cl, jid, timeout=300):
    t0 = time.time()
    while time.time() - t0 < timeout:
        j = await (await cl.get(f"/api/backtest/jobs/{jid}")).json()
        if j["status"] in ("done", "error", "cancelled"):
            return j
        await asyncio.sleep(0.3)
    raise AssertionError("job did not finish")


def test_a_batch_with_the_random_entry_control_saves_its_distribution_and_draws_its_card(store, runs_dir):
    async def body(cl):
        plain = await (await cl.post("/api/backtest/jobs", json=REQ)).json()
        ctl = await (await cl.post("/api/backtest/jobs", json={**REQ, "control_reps": 20})).json()
        assert plain["run_hash"] != ctl["run_hash"]                                                          # the control is part of the run's name
        assert (await cl.post("/api/backtest/jobs", json={**REQ, "control_reps": 3})).status == 400
        done = await _wait(cl, ctl["id"])
        assert done["status"] == "done" and done["n_trades"] > 0
        await _wait(cl, plain["id"])
        run = await (await cl.get(f"/api/backtest/runs/{ctl['run_hash']}")).json()
        c = run["summary"]["control"]
        assert c["reps"] == 20 and c["n_real"] == done["n_trades"] and len(c["null_mean_net_bp"]) == c["n_reps_ok"] and 0 < c["p_ge"] <= 1 and c["real_mean_net_bp"] == pytest.approx(run["summary"]["net_bp"]["mean"])
        assert "control" not in (await (await cl.get(f"/api/backtest/runs/{plain['run_hash']}")).json())["summary"]
        ids = [x["id"] for x in (await (await cl.get(f"/api/backtest/runs/{ctl['run_hash']}/figures")).json())["cards"]]
        assert ids[:2] == ["equity", "control"] and "cost_multiple" in ids
        assert "control" not in [x["id"] for x in (await (await cl.get(f"/api/backtest/runs/{plain['run_hash']}/figures")).json())["cards"]]
    _with_client(body)


def test_a_sweep_queues_one_run_per_value_and_draws_all_of_them_and_a_refused_point_refuses_the_sweep(store, runs_dir, monkeypatch):
    async def body(cl):
        bad = await cl.post("/api/backtest/sweeps", json={**REQ, "vary": {"kind": "setting", "key": "nonsense", "values": [1, 2]}})
        assert bad.status == 400
        assert (await cl.post("/api/backtest/sweeps", json={**REQ, "vary": {"kind": "param", "key": "z", "values": [1]}})).status == 400
        assert (await cl.post("/api/backtest/sweeps", json={**REQ, "vary": {"kind": "setting", "key": "order_latency_ms", "values": [100, 100]}})).status == 400
        r = await cl.post("/api/backtest/sweeps", json={**REQ, "vary": {"kind": "setting", "key": "order_latency_ms", "values": [250, 1000, 3000]}})
        j = await r.json()
        assert r.status == 200 and len(j["jobs"]) == 3 and len({x["run_hash"] for x in j["jobs"]}) == 3
        for x in j["jobs"]:
            assert (await _wait(cl, x["id"]))["status"] == "done"
        s = await (await cl.get(f"/api/backtest/sweeps/{j['sweep']}")).json()
        assert s["key"] == "order_latency_ms" and s["n_saved"] == 3 and sorted(p["value"] for p in s["points"]) == [250, 1000, 3000] and s["card"]["id"] == "sweep" and not s["pending"]
        run = await (await cl.get(f"/api/backtest/runs/{j['jobs'][0]['run_hash']}")).json()
        assert run["config"]["sweep"]["id"] == j["sweep"] and run["config"]["settings"]["order_latency_ms"] in (250.0, 1000.0, 3000.0)
        # a parameter sweep; and the full-tier gate refuses the whole sweep before anything is queued
        p = await (await cl.post("/api/backtest/sweeps", json={**REQ, "vary": {"kind": "param", "key": "z", "values": [0.4, 0.8]}})).json()
        assert len(p["jobs"]) == 2
        for x in p["jobs"]:
            await _wait(cl, x["id"])
        before = len((await (await cl.get("/api/backtest/jobs")).json())["jobs"])
        full = {"kind": "filter", "date_from": "2023-01-01", "date_to": "2023-02-28", "sample": 2}
        g = await cl.post("/api/backtest/sweeps", json={**REQ, "events": full, "vary": {"kind": "param", "key": "z", "values": [0.4, 0.8]}})
        assert g.status == 409 and len((await (await cl.get("/api/backtest/jobs")).json())["jobs"]) == before
        assert (await cl.get("/api/backtest/sweeps/nosuch")).status == 404
    _with_client(body)
