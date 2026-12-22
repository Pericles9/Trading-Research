"""Order map / queue / legs / pause-call routes: the clock clips, the sealed year is refused, and the pause list never tells how a pause ended before the call."""
import asyncio
import json

import numpy as np
import pytest

from Terminal.replay_terminal import lod, mbo_store as M
from Terminal.replay_terminal.pause_calls import PauseCalls, wilson

LIST = {"note": "n", "pauses": [dict(id=f"T{i}_2023-01-0{i + 3}_0", ticker=f"T{i}", date=f"2023-01-0{i + 3}", t_low=0, t_high=1000, t_known=61000, high=2.0, up_at=2.1, down_at=1.8, exit=e, t_end=100000)
                                for i, e in enumerate(["up", "down", "up"])]}


def _calls(tmp_path):
    (tmp_path / "list.json").write_text(json.dumps(LIST), encoding="utf-8")
    return PauseCalls(tmp_path / "list.json", tmp_path / "calls.json")


def _client(monkeypatch, tmp_path, coro):
    from aiohttp.test_utils import TestClient, TestServer
    from Terminal.replay_terminal import server as S
    monkeypatch.setattr(S, "SETTINGS_PATH", tmp_path / "settings.json")          # default settings: 2025 sealed
    monkeypatch.setattr(S, "PauseCalls", lambda: _calls(tmp_path))               # never the human's own calls file

    async def go():
        async with TestClient(TestServer(S.make_app())) as cl:
            return await coro(cl)
    return asyncio.run(go())


def test_the_list_hides_the_answer_until_the_call_and_the_first_call_stands(tmp_path):
    p = _calls(tmp_path); a, b, c = (x["id"] for x in LIST["pauses"])
    for r in p.listing()["pauses"]:
        assert r["call"] is None and not {"exit", "t_end"} & set(r)
    r = p.call(a, "up", 70000)
    assert r["call"]["exit"] == "up" and not r["call"]["late"] and r["score"]["n"] == r["score"]["right"] == 1
    assert p.call(a, "down", 71000)["call"]["call"] == "up"                      # no second try
    assert p.call(b, "down", 100000)["call"]["late"]                             # the clock had already reached the break
    s = p.call(c, "down", 99999)["score"]
    assert (s["n"], s["right"], s["late"], s["always_one_way"]) == (2, 1, 1, 1.0) and s["by_call"]["down"] == {"n": 1, "broke_up": 1}
    rows = {r["id"]: r for r in _calls(tmp_path).listing()["pauses"]}            # kept on disk
    assert rows[a]["call"]["exit"] == "up" and rows[b]["call"]["exit"] == "down"
    assert not p.listing(lambda d: d == "2023-01-03")["pauses"][0]["id"] == a    # a blocked date is not listed
    with pytest.raises(ValueError):
        p.call(a, "sideways", 0)
    with pytest.raises(KeyError):
        p.call("nope", "up", 0)


def test_wilson():
    assert wilson(0, 0) is None
    lo, hi = wilson(5, 10)
    assert lo == pytest.approx(.2366, abs=1e-3) and hi == pytest.approx(.7634, abs=1e-3)


def test_pause_routes(monkeypatch, tmp_path):
    async def body(cl):
        t = await (await cl.get("/api/mbo/pauses")).text()
        assert '"exit"' not in t and "t_end" not in t and len(json.loads(t)["pauses"]) == 3
        i = LIST["pauses"][0]["id"]
        assert (await (await cl.post("/api/mbo/pauses/call", json={"id": i, "call": "up", "clock_ms": 1})).json())["call"]["exit"] == "up"
        assert (await cl.post("/api/mbo/pauses/call", json={"id": "nope", "call": "up", "clock_ms": 1})).status == 404
        assert (await cl.post("/api/mbo/pauses/call", json={"id": i, "call": "x", "clock_ms": 1})).status == 400
    _client(monkeypatch, tmp_path, body)


@pytest.mark.skipif(not M.MANIFEST.exists(), reason="no purchased MBO data on this machine")
def test_order_routes_stop_at_the_clock_and_the_sealed_year_is_refused(monkeypatch, tmp_path):
    days = sorted((r["date"], r["ticker"]) for r in map(json.loads, filter(str.strip, M.MANIFEST.read_text(encoding="utf-8").splitlines())) if r.get("status") == "bought")
    if ("2023-01-05", "MEGL") not in days:
        pytest.skip("day not bought")

    async def body(cl):
        q, T = "ticker=MEGL&date=2023-01-05", 25_300_000.0
        get = lambda p: cl.get(p)
        h, a = lod.unpack(await (await get(f"/api/mbo/orders?{q}&t0=25000000&t1=26000000&p0=1&p1=5&clock={T}&budget=60000")).read())
        assert h["n"] > 100 and (a["t0"] <= T).all() and (a["t1"][a["end"] > 0] <= T).all() and (a["ht"] <= T).all()
        h2, a2 = lod.unpack(await (await get(f"/api/mbo/orders?{q}&t0=25000000&t1=26000000&p0=1&p1=5&budget=60000")).read())
        end = dict(zip(a2["id"].tolist(), a2["end"].tolist())); rest = a["id"][a["end"] == 0].tolist()
        assert sum(end.get(i, 0) > 0 for i in rest) > 10                          # some of them do end later, and the clocked read did not say so
        _, f = lod.unpack(await (await get(f"/api/mbo/flow?{q}&t0=25000000&t1=26000000&clock={T}")).read())
        assert f["t"].size and f["t"].min() <= T and f["t"][-1] - T < 60_000
        hq, _ = lod.unpack(await (await get(f"/api/mbo/queue?{q}&t=26000000&clock={T}")).read()); assert hq["t_ms"] == T
        g = await (await get(f"/api/mbo/legs?{q}&clock={T}")).json(); assert g["segments"] and all(s["t1"] <= T + 1 for s in g["segments"])
        for bad in ("p0=2&p1=1", "p0=1&p1=2&show=x"):
            assert (await get(f"/api/mbo/orders?{q}&{bad}")).status == 400
        for r in ("orders?p0=1&p1=2&", "flow?", "queue?", "legs?"):
            assert (await get(f"/api/mbo/{r}ticker=AAA&date=2025-03-03")).status == 403
    _client(monkeypatch, tmp_path, body)
