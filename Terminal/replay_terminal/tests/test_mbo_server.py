"""MBO routes over HTTP (heat / trades / book): gzip wire format, the clock clips before aggregation, the 2025 seal, nothing asked of a day without MBO.
Uses the purchased pilot days on disk (skipped when the manifest is absent)."""
import asyncio
import json

import numpy as np
import pytest

from Terminal.replay_terminal import lod, mbo_store as M

pytestmark = pytest.mark.skipif(not M.MANIFEST.exists(), reason="no purchased MBO data on this machine")
TK, DATE = "WKHS", "2020-06-24"


def _days():
    return {(r["ticker"], r["date"]) for r in map(json.loads, filter(str.strip, M.MANIFEST.read_text(encoding="utf-8").splitlines())) if r.get("status") == "bought"}


def _with_client(monkeypatch, tmp_path, coro):
    from aiohttp.test_utils import TestClient, TestServer
    from Terminal.replay_terminal import server as S
    monkeypatch.setattr(S, "SETTINGS_PATH", tmp_path / "settings.json")          # default settings: 2025 sealed, whatever the human last chose

    async def go():
        async with TestClient(TestServer(S.make_app())) as cl:
            return await coro(cl)
    return asyncio.run(go())


@pytest.mark.skipif((TK, DATE) not in _days(), reason="pilot day not bought")
def test_heat_trades_book_over_http(monkeypatch, tmp_path):
    async def body(cl):
        q = f"ticker={TK}&date={DATE}"
        t0, t1, clock = 28_700_000.0, 29_000_000.0, 28_850_077.0
        r = await cl.get(f"/api/mbo/heat?{q}&t0={t0}&t1={t1}&p0=8.4&p1=9.0&rows_px=300&bin_ns=200000000&agg=peak")
        assert r.status == 200 and r.headers.get("Content-Encoding") == "gzip"            # 1500 x 60 bytes of mostly runs: gzipped on the wire
        h, a = lod.unpack(await r.read())
        assert h["mode"] == "heat" and a["c"].dtype == np.uint8 and a["c"].size == h["nx"] * h["ny"] and a["c"].max() > 0 and h["bin_ns"] == 200_000_000
        r = await cl.get(f"/api/mbo/heat?{q}&t0={t0}&t1={t1}&p0={h['p0']}&p1={h['p0'] + h['ny'] * h['h']}&bin_ns={h['bin_ns']}&h={h['h']}&ny={h['ny']}&agg=peak&clock={clock}")
        h2, a2 = lod.unpack(await r.read())
        full, cut = a["c"].reshape(h["ny"], h["nx"]), a2["c"].reshape(h2["ny"], h2["nx"])
        k = h2["n_cols_done"]
        assert h2["col0"] == h["col0"] and k < h2["nx"] <= h["nx"] and (h2["nx"] - k) <= 1
        np.testing.assert_array_equal(cut[:, :k], full[:, :k])                           # clipped at the clock: complete columns are identical, nothing after it
        assert h2["clock_ms"] == clock and (h2["col0"] + h2["nx"]) * h2["bin_ms"] >= clock and (h2["col0"] + h2["nx"] - 1) * h2["bin_ms"] <= clock
        r = await cl.get(f"/api/mbo/heat?{q}&t0=0&t1=1&p0=8&p1=9&h=0.01")                # h without ny
        assert r.status == 400
        r = await cl.get(f"/api/mbo/trades?{q}&t0={t0}&t1={t1}&clock={clock}")
        ht, at = lod.unpack(await r.read())
        assert ht["has"] and (at["t"] <= clock).all() and set(np.unique(at["side"])) <= {-1, 0, 1} and ht["n"] == at["t"].size > 0
        r = await cl.get(f"/api/mbo/book?{q}&t={clock}&p0=8.4&p1=9.0")
        hb, ab = lod.unpack(await r.read())
        assert hb["has"] and ab["bsz"].dtype == np.int32 and (ab["bsz"] + ab["asz"] > 0).all() and (ab["px"] >= 8.4 - 1e-9).all()
        assert hb["best_bid"] is not None and hb["best_ask"] is not None and hb["best_bid"] <= hb["best_ask"] + 1e-9
    _with_client(monkeypatch, tmp_path, body)


def test_sealed_year_refused_on_every_mbo_route(monkeypatch, tmp_path):
    d25 = sorted(d for (_, d) in _days() if d >= "2025-01-01")
    if not d25:
        pytest.skip("no 2025 MBO day bought")
    tk = sorted(t for (t, d) in _days() if d == d25[0])[0]

    async def body(cl):
        for path in ("/api/mbo/heat?p0=1&p1=2", "/api/mbo/trades?", "/api/mbo/book?", "/api/mbo/ladder?", "/api/mbo?"):
            r = await cl.get(f"{path}{'&' if '?' in path and not path.endswith('?') else ''}ticker={tk}&date={d25[0]}&t0=0&t1=1000&t=5")
            assert r.status == 403 and (await r.json())["error"] == "sealed", path
        r = await cl.get("/api/mbo/events")
        assert all(e["year"] < 2025 for e in (await r.json())["events"])                 # the list hides sealed days too
    _with_client(monkeypatch, tmp_path, body)


def test_a_day_without_mbo_answers_has_false_and_costs_nothing(monkeypatch, tmp_path):
    async def body(cl):
        for path in ("/api/mbo/heat?p0=1&p1=2&", "/api/mbo/trades?", "/api/mbo/book?", "/api/mbo/ladder?"):
            r = await cl.get(f"{path}ticker=ZZZZ&date=2021-03-03&t0=0&t1=1000&t=5")
            h, a = lod.unpack(await r.read())
            assert r.status == 200 and h["has"] is False and not a
    _with_client(monkeypatch, tmp_path, body)


@pytest.mark.skipif((TK, DATE) not in _days(), reason="pilot day not bought")
def test_ladder_over_http_matches_the_book_route_and_stops_at_the_clock(monkeypatch, tmp_path):
    async def body(cl):
        q = f"ticker={TK}&date={DATE}"
        clock = 28_850_077.0
        r = await cl.get(f"/api/mbo/ladder?{q}&t={clock}&clock={clock}&depth=10")
        assert r.status == 200
        h, a = lod.unpack(await r.read())
        assert h["has"] and h["depth"] == 10 and a["bpx"].size <= 10 and a["apx"].size <= 10 and a["bsz"].dtype == np.int32 and a["bn"].dtype == np.int32
        assert h["best_bid"] == a["bpx"][0] and h["best_ask"] == a["apx"][0] and h["best_bid"] <= h["best_ask"] + 1e-9
        r = await cl.get(f"/api/mbo/book?{q}&t={clock}&p0=0&p1=1e6")                        # the level-by-level route says the same about the whole book
        hb, ab = lod.unpack(await r.read())
        assert hb["best_bid"] == h["best_bid"] and hb["best_ask"] == h["best_ask"] and int(ab["bsz"].sum()) == h["bid_total"] and int(ab["asz"].sum()) == h["ask_total"]
        r = await cl.get(f"/api/mbo/ladder?{q}&t={clock + 9e6}&clock={clock}&depth=10")       # asked for the future of the clock: the book at the clock
        h2, a2 = lod.unpack(await r.read())
        assert h2["t_ms"] == clock and np.array_equal(a2["bpx"], a["bpx"]) and np.array_equal(a2["asz"], a["asz"])
        r = await cl.get(f"/api/mbo/ladder?{q}&t={clock}&depth=100000")                       # depth is capped
        h3, a3 = lod.unpack(await r.read())
        assert h3["depth"] == 400
    _with_client(monkeypatch, tmp_path, body)
