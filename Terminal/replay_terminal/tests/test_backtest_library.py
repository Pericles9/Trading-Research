"""Saving, and the strategy library: a result is computed once and kept (a one-event chart run is filed as a saved run, Monte Carlo / walk-forward / figures are cached beside the run, an interrupted batch
resumes from the events it finished), and the library keeps the user's notes, status, tags, log and per-run notes on disk. Everything runs against temporary directories, never user/."""
import asyncio
import json
import time

import numpy as np
import pytest

TK, DATE = "ABOS", "2023-05-05"
BODY = {"strategy": "intensity_burst", "params": {"z": 0.0, "hold_s": 60}, "settings": {"step_s": 5}, "ticker": TK, "date": DATE}


@pytest.fixture()
def dirs(tmp_path, monkeypatch):
    from Terminal.replay_terminal import config as C
    from Terminal.replay_terminal.backtest import library, store
    monkeypatch.setattr(store, "DIR", tmp_path / "backtests")
    monkeypatch.setattr(library, "PATH", tmp_path / "strategy_library.json")
    monkeypatch.setattr(C, "USER_DIR", tmp_path)
    return tmp_path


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
        await asyncio.sleep(0.2)
    raise AssertionError("job did not finish")


# ---------------------------------------------------------------- the notes file
def test_notes_are_validated_normalised_and_kept_on_disk(dirs):
    from Terminal.replay_terminal.backtest import library as L
    assert L.get_strategy("epg_rapid")["notes"] == "" and L.get_strategy("epg_rapid")["status"] == ""
    r = L.set_strategy("epg_rapid", {"status": "testing", "tags": " ported, EPG ,ported,, ", "verdict": "  looks flat  ", "notes": "first thoughts\nline two"})
    assert r["status"] == "testing" and r["tags"] == ["ported", "EPG"] and r["verdict"] == "looks flat" and r["notes"] == "first thoughts\nline two" and r["updated"]
    L.set_strategy("epg_rapid", {"notes": "changed"})                                          # only the fields given change
    got = json.loads((dirs / "strategy_library.json").read_text(encoding="utf-8"))["strategies"]["epg_rapid"]
    assert got["notes"] == "changed" and got["status"] == "testing" and got["tags"] == ["ported", "EPG"]
    for bad, why in (({"status": "great"}, "status"), ({"verdict": "x" * 301}, "verdict"), ({"notes": "x" * 100_001}, "notes"), ({"tags": [str(i) for i in range(21)]}, "tags")):
        with pytest.raises(L.LibraryError, match=why):
            L.set_strategy("epg_rapid", bad)
    with pytest.raises(L.LibraryError):
        L.set_strategy("Bad Id", {"notes": "x"})
    assert L.set_strategy("epg_rapid", {"status": ""})["status"] == ""                         # status can be cleared
    a = L.add_entry("epg_rapid", " tried 300 s ")
    b = L.add_entry("epg_rapid", "second")
    assert [e["text"] for e in b["entries"]] == ["second", "tried 300 s"] and a["entries"][0]["t"] > 0 and len({e["id"] for e in b["entries"]}) == 2
    with pytest.raises(L.LibraryError):
        L.add_entry("epg_rapid", "   ")
    left = L.delete_entry("epg_rapid", b["entries"][1]["id"])
    assert [e["text"] for e in left["entries"]] == ["second"]
    with pytest.raises(KeyError):
        L.delete_entry("epg_rapid", "nope")
    # run notes: kept while there is something to keep, forgotten when there is not
    assert L.set_run("abc123", note="good dev run", star=True) == {"note": "good dev run", "star": True, "updated": pytest.approx(time.time(), abs=5)}
    assert L.set_run("abc123", star=False)["note"] == "good dev run" and "abc123" in L.load()["runs"]
    L.set_run("abc123", note="")
    assert "abc123" not in L.load()["runs"]
    with pytest.raises(L.LibraryError):
        L.set_run("not a hash!", note="x")


def test_a_damaged_notes_file_falls_back_to_the_previous_version_and_nothing_is_lost_on_the_next_write(dirs):
    from Terminal.replay_terminal.backtest import library as L
    L.set_strategy("epg_rapid", {"notes": "version one"})
    L.set_strategy("epg_rapid", {"notes": "version two"})
    bak = dirs / "strategy_library.json.bak"
    assert bak.is_file() and json.loads(bak.read_text(encoding="utf-8"))["strategies"]["epg_rapid"]["notes"] == "version one"
    (dirs / "strategy_library.json").write_text("{ this is not json", encoding="utf-8")        # a crash mid-write elsewhere, a bad hand edit
    assert L.get_strategy("epg_rapid")["notes"] == "version one"
    L.add_entry("epg_rapid", "after the damage")
    assert L.get_strategy("epg_rapid")["entries"][0]["text"] == "after the damage" and L.get_strategy("epg_rapid")["notes"] == "version one"


# ---------------------------------------------------------------- what is kept beside the runs
def test_derived_results_and_checkpoints_round_trip_and_follow_the_code(dirs):
    from Terminal.replay_terminal.backtest import store
    k = store.cache_key("robustness", "abc123", [("reps", 1000), ("seed", 0)])
    assert store.cache_get(k) is None
    store.cache_put(k, {"cards": [{"x": np.arange(3), "y": float("nan")}], "n": 5})
    assert store.cache_get(k) == {"cards": [{"x": [0, 1, 2], "y": None}], "n": 5}                # the server's encoding: arrays as lists, NaN as null
    assert store.cache_key("robustness", "abc123", [("reps", 1000), ("seed", 1)]) != k and store.cache_key("robustness", "abd123", [("reps", 1000), ("seed", 0)]) != k
    assert store.listing() == []                                                                 # the cache folder is not a run
    store.partial_put("abc123", "AA|2023-01-02", {"ok": True, "trades": [{"net_bp": 1.5}]})
    store.partial_put("abc123", "BB|2023-01-03", {"ok": True, "trades": []})
    got = store.partial_get("abc123")
    assert set(got) == {"AA|2023-01-02", "BB|2023-01-03"} and got["AA|2023-01-02"]["trades"][0]["net_bp"] == 1.5
    (store.partial_dir("abc123") / "BB_2023-01-03.pkl").write_bytes(b"torn write")               # an unreadable checkpoint: that event just runs again
    assert set(store.partial_get("abc123")) == {"AA|2023-01-02"}
    store.partial_clear("abc123")
    assert store.partial_get("abc123") == {}
    assert store.listing() == []


# ---------------------------------------------------------------- an interrupted batch continues
def test_a_cancelled_batch_keeps_its_finished_events_and_the_same_run_continues_from_them(dirs, monkeypatch):
    from Terminal.replay_terminal.backtest import jobs as J, store
    from Terminal.replay_terminal.backtest.events import dev_sample
    ev = [f"{e['ticker']}:{e['date']}" for e in dev_sample()[:3]]
    calls = []

    def fake(self, task):
        calls.append(task["ticker"])
        if len(calls) == 1:                                       # the user presses Cancel while the first event is running
            for j in self.jobs.values():
                j.cancel.set()
        return {"ok": True, "error": None, "trades": [], "diag": {}, "n_grid": 10, "compute_ms": 1.0, "control": None}
    monkeypatch.setattr(J.Jobs, "_run_local", fake)

    async def body(cl):
        req = {"strategy": "intensity_burst", "params": {}, "settings": {}, "events": {"kind": "list", "events": ev}, "workers": 0}
        first = await (await cl.post("/api/backtest/jobs", json=req)).json()
        done = await _wait(cl, first["id"])
        assert done["status"] == "cancelled" and done["n_done"] == 1 and "kept" in done["message"], done
        rh = first["run_hash"]
        kept = store.partial_get(rh)
        assert not store.exists(rh) and len(kept) == 1 and next(iter(kept)).split("|")[0] == calls[0], "exactly the event that finished is kept"
        n_first = len(calls)
        again = await (await cl.post("/api/backtest/jobs", json=req)).json()
        assert again["run_hash"] == rh
        fin = await _wait(cl, again["id"])
        assert fin["status"] == "done" and fin["resumed"] == 1 and fin["n_done"] == 3, fin
        assert len(calls) - n_first == 2, "only the two events that had not finished were computed"
        assert store.exists(rh) and store.partial_get(rh) == {} and "earlier interrupted run" in fin["message"]
        runs = (await (await cl.get("/api/backtest/runs")).json())["runs"]
        assert [r["hash"] for r in runs] == [rh]
    _with_client(body)


# ---------------------------------------------------------------- a chart run is a saved run
def test_a_chart_run_is_filed_as_a_saved_run_and_never_computed_twice(dirs, monkeypatch):
    from Terminal.replay_terminal.backtest import runner, store
    real, calls = runner.run_event, []
    monkeypatch.setattr(runner, "run_event", lambda *a, **k: (calls.append(1), real(*a, **k))[1])            # counts the engine's calls (the routes bind it when the app is made, below)

    async def body(cl):
        r1 = await cl.post("/api/backtest/event", json=BODY)
        a = await r1.json()
        assert r1.status == 200 and a["cached"] is False and a["run_hash"] and store.exists(a["run_hash"]), a.get("error")
        rh = a["run_hash"]
        runs = (await (await cl.get("/api/backtest/runs")).json())["runs"]
        assert [x["hash"] for x in runs] == [rh] and runs[0]["single"] is True and runs[0]["n_events"] == 1 and runs[0]["label"] == "chart run"
        assert not store.has_dev_run(runs[0]["config_hash"]), "a one-event chart run must not unlock a full-tier run"
        assert len(calls) == 1
        # the second time the saved run is returned: the engine is not called at all
        r2 = await cl.post("/api/backtest/event", json=BODY)
        b = await r2.json()
        assert r2.status == 200 and b["cached"] is True and b["run_hash"] == rh and len(calls) == 1, "served from the saved run"
        r3 = await cl.post("/api/backtest/event", json={**BODY, "refresh": True})
        assert (await r3.json())["cached"] is False and len(calls) == 2, "an explicit refresh recomputes"
        assert len(b["trades"]) == len(a["trades"]) and len(a["trades"]) > 0
        for t1, t2 in zip(a["trades"], b["trades"]):
            for k, v in t1.items():
                w = t2.get(k)
                assert (v is None and w is None) or v == pytest.approx(w, rel=1e-9, abs=1e-9) or v == w, (k, v, w)
        assert b["params"] == a["params"] and b["settings"] == a["settings"] and b["summary"]["n"] == a["summary"]["n"] and b["diag"] == a["diag"]
    _with_client(body)


def test_a_replay_up_to_a_clock_is_not_saved(dirs):
    from Terminal.replay_terminal.backtest import store

    async def body(cl):
        full = await (await cl.post("/api/backtest/event", json=BODY)).json()
        n_before = len(store.listing())
        clock = full["trades"][0]["entry_t"] + 1000.0
        r = await cl.post("/api/backtest/event", json={**BODY, "clock": clock})
        j = await r.json()
        assert r.status == 200 and j["clock_ms"] == clock and j["run_hash"] is None and j["cached"] is False
        assert len(store.listing()) == n_before
    _with_client(body)


# ---------------------------------------------------------------- Monte Carlo and the figures are kept
def test_figures_and_monte_carlo_are_computed_once_per_run_and_settings(dirs, monkeypatch):
    from Terminal.replay_terminal.backtest import figures, robust, store

    async def body(cl):
        req = {"strategy": "intensity_burst", "params": {"z": 0.0, "hold_s": 60}, "settings": {"step_s": 5}, "events": {"kind": "list", "events": [f"{TK}:{DATE}"]}, "workers": 0}
        j = await _wait(cl, (await (await cl.post("/api/backtest/jobs", json=req)).json())["id"])
        rh = j["run_hash"]
        assert j["status"] == "done" and j["n_trades"] >= 5, j
        f1 = await (await cl.get(f"/api/backtest/runs/{rh}/figures")).json()
        assert len(f1["cards"]) >= 5
        monkeypatch.setattr(figures, "cards", lambda r: (_ for _ in ()).throw(AssertionError("figures recomputed")))
        f2 = await (await cl.get(f"/api/backtest/runs/{rh}/figures")).json()
        assert [c["id"] for c in f2["cards"]] == [c["id"] for c in f1["cards"]] and f2["cards"][0]["caption"] == f1["cards"][0]["caption"]
        m1 = await (await cl.get(f"/api/backtest/runs/{rh}/robustness?reps=60&seed=3")).json()
        assert m1["cards"]
        monkeypatch.setattr(robust, "monte_carlo", lambda *a, **k: (_ for _ in ()).throw(AssertionError("monte carlo recomputed")))
        m2 = await (await cl.get(f"/api/backtest/runs/{rh}/robustness?reps=60&seed=3")).json()
        assert [c["id"] for c in m2["cards"]] == [c["id"] for c in m1["cards"]]
        r3 = await cl.get(f"/api/backtest/runs/{rh}/robustness?reps=60&seed=4")                # another seed is another question: it is computed (here the stub is called)
        assert r3.status == 500
    _with_client(body)


# ---------------------------------------------------------------- the library routes
def test_the_library_lists_every_strategy_with_its_runs_and_keeps_notes_between_server_starts(dirs):
    from Terminal.replay_terminal.backtest import store

    async def body(cl):
        lib = await (await cl.get("/api/backtest/library")).json()
        ids = {s["id"] for s in lib["strategies"]}
        assert {"intensity_burst", "epg_momentum", "hawkes_gate3", "phase4_baseline"} <= ids and lib["statuses"] == ["idea", "testing", "promising", "parked", "rejected"]
        ports = [s for s in lib["strategies"] if s["category"].startswith("Ported")]
        assert len(ports) >= 9 and all(s["offered"] for s in lib["strategies"] if s["id"] in ids)
        # a batch run (2 events is not enough to be a batch: use a list of one, filed by the batch route) and a chart run
        req = {"strategy": "intensity_burst", "params": {"z": 0.0, "hold_s": 60}, "settings": {"step_s": 5}, "events": {"kind": "list", "events": [f"{TK}:{DATE}"]}, "workers": 0, "label": "lib test"}
        j = await _wait(cl, (await (await cl.post("/api/backtest/jobs", json=req)).json())["id"])
        rh = j["run_hash"]
        one = await (await cl.get("/api/backtest/library/intensity_burst")).json()
        assert one["offered"] and one["spec"]["id"] == "intensity_burst" and one["file_doc"].startswith("Example strategy") and [r["hash"] for r in one["runs"]] == [rh]
        run = one["runs"][0]
        assert run["n"] == j["n_trades"] and run["current"] is True and run["changed"] == [["z", 0.0], ["hold_s", 60]]
        assert run["note"] == "" and run["star"] is False and "mean_net_bp" in run and "ci_lo" in run
        # notes
        r = await cl.put("/api/backtest/library/intensity_burst", json={"status": "testing", "tags": "example, burst", "verdict": "a control, not a candidate", "notes": "see D25"})
        rec = await r.json()
        assert r.status == 200 and rec["status"] == "testing" and rec["tags"] == ["example", "burst"]
        assert (await cl.put("/api/backtest/library/intensity_burst", json={"status": "amazing"})).status == 400
        assert (await cl.put("/api/backtest/library/Not-An-Id", json={"notes": "x"})).status in (400, 404)
        e = await (await cl.post("/api/backtest/library/intensity_burst/entries", json={"text": "ran the dev sample"})).json()
        assert e["entries"][0]["text"] == "ran the dev sample"
        assert (await cl.post("/api/backtest/library/intensity_burst/entries", json={"text": " "})).status == 400
        assert (await cl.delete("/api/backtest/library/intensity_burst/entries/zzz")).status == 404
        assert (await cl.put(f"/api/backtest/runs/{rh}/note", json={"note": "first dev run", "star": True})).status == 200
        assert (await cl.put("/api/backtest/runs/deadbeef/note", json={"note": "x"})).status == 404
        runs = (await (await cl.get("/api/backtest/runs")).json())["runs"]
        assert runs[0]["note"] == "first dev run" and runs[0]["star"] is True
        item = next(s for s in (await (await cl.get("/api/backtest/library")).json())["strategies"] if s["id"] == "intensity_burst")
        assert item["status"] == "testing" and item["has_notes"] and item["n_entries"] == 1 and item["n_runs"] == 1 and item["n_starred"] == 1
        assert item["latest"]["hash"] == rh and item["latest"]["n"] == j["n_trades"]                  # the latest run, not the best one
        return rh
    rh = _with_client(body)

    async def again(cl):                                                                             # a new server over the same files: everything is still there
        one = await (await cl.get("/api/backtest/library/intensity_burst")).json()
        assert one["notes"]["status"] == "testing" and one["notes"]["notes"] == "see D25" and one["notes"]["verdict"] == "a control, not a candidate"
        assert [e["text"] for e in one["notes"]["entries"]] == ["ran the dev sample"]
        assert one["runs"][0]["hash"] == rh and one["runs"][0]["note"] == "first dev run" and one["runs"][0]["star"] is True
    _with_client(again)


def test_a_strategy_that_is_no_longer_offered_keeps_its_runs_and_notes_in_the_library(dirs):
    from Terminal.replay_terminal.backtest import library as L, store

    async def body(cl):
        req = {"strategy": "intensity_burst", "params": {"z": 0.0}, "settings": {"step_s": 5}, "events": {"kind": "list", "events": [f"{TK}:{DATE}"]}, "workers": 0}
        rh = (await _wait(cl, (await (await cl.post("/api/backtest/jobs", json=req)).json())["id"]))["run_hash"]
        # the saved run says it was made by a strategy that has since been renamed away; and a note exists for another that never loaded
        import json as _j
        p = store.path(rh) / "config.json"
        c = _j.loads(p.read_text(encoding="utf-8"))
        c["strategy"], c["strategy_name"] = "old_idea", "Old idea"
        p.write_text(_j.dumps(c), encoding="utf-8")
        L.set_strategy("gone_one", {"notes": "this file was deleted"})
        lib = await (await cl.get("/api/backtest/library")).json()
        gone = {s["id"]: s for s in lib["strategies"] if not s["offered"]}
        assert set(gone) == {"old_idea", "gone_one"} and gone["old_idea"]["n_runs"] == 1 and gone["old_idea"]["name"] == "Old idea" and gone["gone_one"]["has_notes"]
        one = await (await cl.get("/api/backtest/library/old_idea")).json()
        assert one["offered"] is False and one["spec"] is None and len(one["runs"]) == 1
        assert (await cl.get("/api/backtest/library/never_existed")).status == 404
    _with_client(body)


def test_the_overview_shows_each_strategys_newest_run_per_tier_not_its_best(dirs):
    from Terminal.replay_terminal.backtest import store

    async def body(cl):
        lib = await (await cl.get("/api/backtest/library")).json()
        never = next(s for s in lib["strategies"] if s["id"] == "epg_rapid")
        assert never["recent"] == {"any": None, "dev": None, "full": None, "adhoc": None, "single": None, "last_tried": None}
        base = {"strategy": "intensity_burst", "settings": {"step_s": 5}, "events": {"kind": "list", "events": [f"{TK}:{DATE}"]}, "workers": 0}
        older = (await _wait(cl, (await (await cl.post("/api/backtest/jobs", json={**base, "params": {"z": 0.0, "hold_s": 60}})).json())["id"]))["run_hash"]
        p = store.path(older) / "config.json"                                    # make the first run unmistakably older than the second
        c = json.loads(p.read_text(encoding="utf-8")); c["created"] -= 3600; p.write_text(json.dumps(c), encoding="utf-8")
        newer = (await _wait(cl, (await (await cl.post("/api/backtest/jobs", json={**base, "params": {"z": 0.0, "hold_s": 120}})).json())["id"]))["run_hash"]
        chart = (await (await cl.post("/api/backtest/event", json={**BODY, "params": {"z": 0.0, "hold_s": 90}})).json())["run_hash"]     # parameters of its own: the same config as a saved batch run is that run
        lib = await (await cl.get("/api/backtest/library")).json()
        rec = next(s for s in lib["strategies"] if s["id"] == "intensity_burst")["recent"]
        a = rec["any"]
        assert a["hash"] == newer and a["hash"] != older, "the newest run, whatever its result"
        assert a["tier"] == rec[a["tier"]]["tier"] and rec[a["tier"]]["hash"] == newer
        assert a["changed"] == [["z", 0.0], ["hold_s", 120]] and a["current"] is True and a["kind"] == ""
        for k in ("n", "n_events", "mean_net_bp", "median_net_bp", "ci_lo", "ci_hi", "win_share", "total_pnl_usd", "mean_stack_bp", "mean_net_cents", "created", "control_p_ge"):
            assert k in a, k
        assert rec["single"]["hash"] == chart and rec["any"]["hash"] != chart, "a single-event chart run is kept apart from the batch runs"
        assert rec["last_tried"] >= a["created"]
    _with_client(body)


def test_the_page_serves_the_library_tab_and_its_script(dirs):
    async def body(cl):
        page = await (await cl.get("/backtest")).text()
        assert 'id="tabLib"' in page and 'id="libside"' in page and 'id="libmain"' in page
        js = await cl.get("/static/app/library.js")
        assert js.status == 200 and "api/backtest/library" in await js.text()
    _with_client(body)
