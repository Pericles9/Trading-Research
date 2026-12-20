"""Batch backtests over HTTP: event-set resolution and tiers, the full-tier gate, a job's life (progress, saved run, reuse, listing), cancel, the figure cards, and one run through the worker-process pool.
Runs are saved to a temporary directory, never to user/backtests."""
import asyncio
import time

import pytest

TK, DATE = "ABOS", "2023-05-05"
REQ = {"strategy": "intensity_burst", "params": {"z": 0.5, "hold_s": 120}, "settings": {"step_s": 5, "order_latency_ms": 750}}


@pytest.fixture()
def runs_dir(tmp_path, monkeypatch):
    from Terminal.replay_terminal.backtest import store
    monkeypatch.setattr(store, "DIR", tmp_path / "backtests")
    return tmp_path / "backtests"


def _with_client(body):
    from aiohttp.test_utils import TestClient, TestServer
    from Terminal.replay_terminal.server import make_app

    async def go():
        async with TestClient(TestServer(make_app())) as cl:
            return await body(cl)
    return asyncio.run(go())


async def _wait(cl, jid, timeout=240):
    t0 = time.time()
    while time.time() - t0 < timeout:
        j = await (await cl.get(f"/api/backtest/jobs/{jid}")).json()
        if j["status"] in ("done", "error", "cancelled"):
            return j
        await asyncio.sleep(0.3)
    raise AssertionError("job did not finish")


def test_event_sets_resolve_to_a_tier_and_refuse_what_they_must(store, runs_dir):
    async def body(cl):
        r = await cl.post("/api/backtest/events", json={"kind": "dev"})
        j = await r.json()
        assert r.status == 200 and j["tier"] == "dev" and j["n"] >= 45 and j["description"].startswith("dev sample v3") and len(j["hash"]) == 12
        j2 = await (await cl.post("/api/backtest/events", json={"events": {"kind": "list", "events": [f"{TK}:{DATE}"]}})).json()
        assert j2["tier"] == "adhoc" and j2["n"] == 1 and j2["n_first_seen"] in (0, 1)
        f = await (await cl.post("/api/backtest/events", json={"kind": "filter", "date_from": "2023-01-01", "date_to": "2023-03-31", "sample": 12, "seed": 1})).json()
        again = await (await cl.post("/api/backtest/events", json={"kind": "filter", "date_from": "2023-01-01", "date_to": "2023-03-31", "sample": 12, "seed": 1})).json()
        assert f["tier"] == "full" and f["n"] == 12 and f["hash"] == again["hash"] and all("2023-0" in e for e in f["events"])        # a filter is full tier; the sample is seeded
        r = await cl.post("/api/backtest/events", json={"kind": "list", "events": [f"{TK}:2025-03-03"]})
        assert r.status == 403 and (await r.json())["error"] == "sealed"
        far = await (await cl.post("/api/backtest/events", json={"kind": "filter", "date_from": "2024-06-01", "date_to": "2026-01-01", "sample": 40})).json()
        assert max(e.split(":")[1] for e in far["events"]) < "2025-01-01"                                    # a filter never reaches the sealed year
        assert (await cl.post("/api/backtest/events", json={"kind": "list", "events": ["nonsense"]})).status == 400
        assert (await cl.post("/api/backtest/events", json={"kind": "list", "events": ["ZZZZ:2023-05-05"]})).status == 400
        assert (await cl.post("/api/backtest/events", json={"kind": "magic"})).status == 400
    _with_client(body)


def test_a_full_tier_run_needs_a_finished_dev_run_of_the_same_configuration_and_the_freeze(store, runs_dir, monkeypatch):
    from Terminal.replay_terminal.backtest import store as bstore

    async def body(cl):
        full = {"kind": "filter", "date_from": "2023-01-01", "date_to": "2023-02-28", "sample": 2}
        r = await cl.post("/api/backtest/jobs", json={**REQ, "events": full})
        assert r.status == 409 and (await r.json())["error"] == "full_tier_needs_dev_run"
        r = await cl.post("/api/backtest/jobs", json={**REQ, "strategy": "nope", "events": full})
        assert r.status == 404
        r = await cl.post("/api/backtest/jobs", json={**REQ, "events": {"kind": "list", "events": [f"{TK}:2025-03-03"]}})
        assert r.status == 403
        r = await cl.post("/api/backtest/jobs", json={**REQ, "settings": {"fill_model": "magic"}, "events": full})
        assert r.status == 400
        # with a dev run of the same config on record the freeze acknowledgement is the next gate; with it the job starts and is labelled full
        monkeypatch.setattr(bstore, "has_dev_run", lambda chash: True)
        r = await cl.post("/api/backtest/jobs", json={**REQ, "events": full, "workers": 0})
        assert r.status == 409 and (await r.json())["error"] == "full_tier_needs_freeze"
        r = await cl.post("/api/backtest/jobs", json={**REQ, "events": {**full, "sample": 1}, "workers": 0, "ack_frozen": True})
        j = await r.json()
        assert r.status == 200 and j["tier"] == "full" and j["n_total"] == 1
        assert (await _wait(cl, j["id"]))["status"] in ("done", "error")
    _with_client(body)


def test_a_job_runs_saves_a_run_that_reloads_and_a_repeat_reuses_it(store, runs_dir):
    async def body(cl):
        ev = {"kind": "list", "events": [f"{TK}:{DATE}"]}
        r = await cl.post("/api/backtest/jobs", json={**REQ, "events": ev, "workers": 0, "label": "unit"})
        assert r.status == 200
        job = await r.json()
        assert job["n_total"] == 1 and job["tier"] == "adhoc" and job["strategy"] == "intensity_burst"
        done = await _wait(cl, job["id"])
        assert done["status"] == "done" and done["n_done"] == 1 and done["n_err"] == 0 and done["run_hash"] == job["run_hash"], done
        rh = done["run_hash"]
        runs = (await (await cl.get("/api/backtest/runs")).json())["runs"]
        assert done["n_trades"] > 0
        assert [x["hash"] for x in runs] == [rh] and runs[0]["tier"] == "adhoc" and runs[0]["n"] == done["n_trades"] and runs[0]["label"] == "unit"
        run = await (await cl.get(f"/api/backtest/runs/{rh}")).json()
        c = run["config"]
        assert c["run_hash"] == rh and len(c["config_hash"]) == 12 and c["params"]["z"] == 0.5 and c["settings"]["order_latency_ms"] == 750.0 and c["cost_stack"]["round_trip_bp"] == pytest.approx(70.98)
        assert run["events"][0]["ticker"] == TK and run["events"][0]["ok"] and run["n_trades"] == done["n_trades"] and run["summary"]["events"]["n"] == 1
        tr = await (await cl.get(f"/api/backtest/runs/{rh}/trades?limit=5")).json()
        assert tr["n"] == run["n_trades"] and len(tr["trades"]) == min(5, tr["n"])
        if tr["n"]:
            t = tr["trades"][0]
            assert t["ticker"] == TK and t["date"] == DATE and t["year"] == 2023 and "first_seen" in t and t["net_stack_bp"] == pytest.approx(t["gross_bp"] - 70.98)
            f = await (await cl.get(f"/api/backtest/runs/{rh}/figures")).json()
            ids = [x["id"] for x in f["cards"]]
            assert ids == ["equity", "dist_bp", "dist_cents", "reasons", "hold", "mfe", "tod", "years", "costs", "cost_multiple", "concentration"]
            for card in f["cards"]:
                assert card["question"] and card["failure"] and rh in card["caption"] and c["config_hash"] in card["caption"] and card["n"] > 0 and card["figure"]["data"]
        # the same run again is not recomputed
        again = await (await cl.post("/api/backtest/jobs", json={**REQ, "events": ev, "workers": 0})).json()
        assert again["status"] == "done" and again["reused"] and again["run_hash"] == rh
        # another parameter set is another run, another config hash
        other = await (await cl.post("/api/backtest/jobs", json={**REQ, "params": {"z": 0.7, "hold_s": 120}, "events": ev, "workers": 0})).json()
        assert other["run_hash"] != rh
        await _wait(cl, other["id"])
        assert len((await (await cl.get("/api/backtest/runs")).json())["runs"]) == 2
        assert (await cl.get("/api/backtest/runs/ffffffffffff")).status == 404
        assert (await cl.get("/api/backtest/runs/..%2f..")).status in (400, 404)
    _with_client(body)


def test_a_queued_job_can_be_cancelled_and_an_unknown_job_is_a_404(store, runs_dir):
    async def body(cl):
        ev = {"kind": "list", "events": [f"{TK}:{DATE}"]}
        first = await (await cl.post("/api/backtest/jobs", json={**REQ, "events": ev, "workers": 0, "params": {"z": 0.4, "hold_s": 60}})).json()
        second = await (await cl.post("/api/backtest/jobs", json={**REQ, "events": ev, "workers": 0, "params": {"z": 0.9, "hold_s": 60}})).json()
        c = await (await cl.delete(f"/api/backtest/jobs/{second['id']}")).json()
        assert c["status"] in ("cancelled", "running")
        await _wait(cl, first["id"])
        fin = await _wait(cl, second["id"])
        assert fin["status"] == "cancelled" or c["status"] == "running"
        if fin["status"] == "cancelled":
            assert all(r["hash"] != second["run_hash"] for r in (await (await cl.get("/api/backtest/runs")).json())["runs"])          # a cancelled job saves nothing
        assert (await cl.get("/api/backtest/jobs/j999")).status == 404 and (await cl.delete("/api/backtest/jobs/j999")).status == 404
        assert len((await (await cl.get("/api/backtest/jobs")).json())["jobs"]) >= 2
    _with_client(body)


def test_the_worker_pool_gives_the_same_trades_as_the_in_process_run(store, runs_dir):
    async def body(cl):
        ev = {"kind": "list", "events": [f"{TK}:{DATE}", "MLGO:2024-02-08"]}
        a = await (await cl.post("/api/backtest/jobs", json={**REQ, "events": ev, "workers": 2})).json()
        da = await _wait(cl, a["id"], 400)
        assert da["status"] == "done" and da["n_err"] == 0 and da["workers"] == 2, da
        b = await (await cl.post("/api/backtest/jobs", json={**REQ, "events": ev, "workers": 0, "force": True})).json()
        db = await _wait(cl, b["id"], 400)
        assert db["status"] == "done" and db["run_hash"] == da["run_hash"] and db["n_trades"] == da["n_trades"]
        got = (await (await cl.get(f"/api/backtest/runs/{da['run_hash']}/trades?limit=5000")).json())["trades"]
        assert len({(t["ticker"], t["entry_t"]) for t in got}) == len(got) == db["n_trades"]
    _with_client(body)


def test_the_skip_halts_setting_is_part_of_a_runs_configuration(store, runs_dir):
    async def body(cl):
        ev = {"kind": "list", "events": [f"{TK}:{DATE}"]}
        A = cl.app["A"]
        A.settings["exclude_halts"] = True
        a = await (await cl.post("/api/backtest/jobs", json={**REQ, "events": ev, "workers": 0})).json()
        await _wait(cl, a["id"])
        A.settings["exclude_halts"] = False
        b = await (await cl.post("/api/backtest/jobs", json={**REQ, "events": ev, "workers": 0})).json()
        await _wait(cl, b["id"])
        assert a["run_hash"] != b["run_hash"]                                                          # the engine knows the halts only when the setting is on: a different configuration
        ca = (await (await cl.get(f"/api/backtest/runs/{a['run_hash']}")).json())["config"]
        cb = (await (await cl.get(f"/api/backtest/runs/{b['run_hash']}")).json())["config"]
        assert ca["exclude_halts"] is True and cb["exclude_halts"] is False and ca["config_hash"] != cb["config_hash"]
        cards = (await (await cl.get(f"/api/backtest/runs/{b['run_hash']}/figures")).json())["cards"]
        assert cards and "NOT applied" in cards[0]["caption"]
        A.settings["exclude_halts"] = True
    _with_client(body)
