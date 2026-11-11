"""Stage 5 server pieces: print filter by condition code (vs brute force), annotation and bookmark storage, and the HTTP
endpoints (indicator no-peek, filter parameter, annotations)."""
import asyncio

import numpy as np
import pytest

from Terminal.replay_terminal import config as C
from Terminal.replay_terminal import lod
from Terminal.replay_terminal import userdata as UD
from Terminal.replay_terminal.day_store import decode_mask

TK, DATE = "ABOS", "2023-05-05"


def _common_codes(day, k=2):
    codes = {}
    for m in np.unique(day.trades.cols["cond"]):
        for c in decode_mask(int(m)):
            codes[c] = codes.get(c, 0) + int((day.trades.cols["cond"] == m).sum())
    return [c for c, _ in sorted(codes.items(), key=lambda kv: -kv[1]) if c][:k]


def test_filter_trades_matches_brute_force(store):
    day = store.get(TK, DATE)
    codes = _common_codes(day)
    assert codes, "the test day should carry condition codes"
    lod.quote_context(day)
    f = lod.filter_trades(day, codes)
    c = day.trades.cols
    keep = np.array([not any(x in codes for x in decode_mask(int(m))) for m in c["cond"]])
    assert f is not day and f.trades.n == int(keep.sum()) < day.trades.n
    assert np.array_equal(f.trades.cols["ts"], c["ts"][keep]) and np.array_equal(f.trades.cols["price"], c["price"][keep])
    assert np.array_equal(f.trades.cols["side"], c["side"][keep])           # colour comes from the full day's quotes, unchanged by hiding prints
    assert f.quotes is day.quotes
    # aggregated volume equals the kept prints' volume
    h, a = lod.trades_view(f, day.t0400, day.t2000, 500, force="agg")
    assert a["vol"].sum() == pytest.approx(c["size"][keep].sum())
    h0, a0 = lod.trades_view(day, day.t0400, day.t2000, 500, force="agg")
    assert a0["vol"].sum() == pytest.approx(c["size"].sum()) and a["vol"].sum() < a0["vol"].sum()


def test_filter_with_no_matching_code_returns_the_same_day(store):
    day = store.get(TK, DATE)
    assert lod.filter_trades(day, [63]) is day or lod.filter_trades(day, [63]).trades.n == day.trades.n


def test_filter_remaps_spill(store):
    day = store.get(TK, DATE)
    f = lod.filter_trades(day, _common_codes(day, 1))
    assert all(0 <= i < f.trades.n for i in f.trades.spill)


@pytest.fixture()
def userdir(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "USER_DIR", tmp_path)
    monkeypatch.setattr(UD, "ANN_PATH", tmp_path / "annotations.json")
    monkeypatch.setattr(UD, "BM_PATH", tmp_path / "bookmarks.json")
    return tmp_path


def test_annotations_roundtrip_and_validation(userdir):
    a = UD.add_annotation("abos", "2023-05-05", {"kind": "note", "t_ms": 1234.5, "price": 3.21, "text": "halt resumed", "color": "#ff0000"})
    UD.add_annotation("ABOS", "2023-05-05", {"kind": "vline", "t_ms": 99})
    assert [x["kind"] for x in UD.list_annotations("ABOS", "2023-05-05")] == ["note", "vline"] and UD.list_annotations("ABOS", "2023-05-06") == []
    assert UD.update_annotation("ABOS", "2023-05-05", a["id"], {"text": "x" * 900, "color": "nope"})["text"] == "x" * 500
    assert UD.list_annotations("ABOS", "2023-05-05")[0]["color"] == "#ff0000"           # an invalid colour is ignored
    for bad in ({"kind": "box", "t_ms": 1}, {"kind": "note", "t_ms": 1}, {"kind": "hline", "t_ms": "a", "price": 1}, {"kind": "note", "t_ms": 1, "price": float("nan")}):
        with pytest.raises(ValueError):
            UD.add_annotation("ABOS", "2023-05-05", bad)
    with pytest.raises(ValueError):
        UD.list_annotations("../evil", "2023-05-05")
    assert UD.delete_annotation("ABOS", "2023-05-05", a["id"]) and not UD.delete_annotation("ABOS", "2023-05-05", a["id"])
    assert len(UD.list_annotations("ABOS", "2023-05-05")) == 1


def test_bookmarks_roundtrip(userdir):
    b = UD.add_bookmark({"ticker": "gme", "date": "2021-01-28", "t_ms": 5.0e6, "label": "squeeze", "note": "n"})
    assert b["ticker"] == "GME" and UD.list_bookmarks()[0]["label"] == "squeeze"
    assert UD.update_bookmark(b["id"], {"label": "peak"})["label"] == "peak"
    with pytest.raises(ValueError):
        UD.add_bookmark({"ticker": "GME", "date": "bad", "t_ms": 1})
    assert UD.delete_bookmark(b["id"]) and UD.list_bookmarks() == []


# ---------------------------------------------------------------- HTTP
def _with_client(coro):
    from aiohttp.test_utils import TestClient, TestServer
    from Terminal.replay_terminal.server import make_app

    async def go():
        async with TestClient(TestServer(make_app())) as cl:
            return await coro(cl)
    return asyncio.run(go())


def test_http_indicator_replay_no_peek_and_filter_param(store, userdir):
    day = store.get(TK, DATE)
    codes = ",".join(str(c) for c in _common_codes(day))

    async def body(cl):
        r = await (await cl.get("/api/indicators")).json()
        assert {"vwap", "trades_per_min", "spread_roll"} <= {i["id"] for i in r["indicators"]}
        clock = 9.0 * 3600 * 1000
        j = await (await cl.get(f"/api/indicator?id=vwap&ticker={TK}&date={DATE}&t0=0&t1=57600000&n=300&clock={clock}&verify=1")).json()
        assert j["peek_free"] is True and max(j["t"]) <= clock and len(j["t"]) < 300 and any(v is not None for v in j["v"])
        h = await (await cl.get(f"/api/indicator?id=trades_per_min&ticker={TK}&date={DATE}&t0=0&t1=57600000&n=100&p_window_s=120&lag=2000")).json()
        assert h["params"]["window_s"] == 120 and h["lag_ms"] == 2000 and len(h["t"]) == 100
        assert (await cl.get(f"/api/indicator?id=nope&ticker={TK}&date={DATE}")).status == 404
        # the filter hides prints: fewer prints in a raw view
        base = f"/api/lod/trades?ticker={TK}&date={DATE}&t0=0&t1=57600000&force=raw&raw_budget=100000"
        from Terminal.replay_terminal import lod as L
        n_all = L.unpack(await (await cl.get(base)).read())[0]["n"]
        n_flt = L.unpack(await (await cl.get(base + f"&cx={codes}")).read())[0]["n"]
        assert n_flt < n_all
        assert (await cl.get(base + "&cx=abc")).status == 400
        # annotations over HTTP
        a = await (await cl.post(f"/api/annotations?ticker={TK}&date={DATE}", json={"kind": "note", "t_ms": 10.0, "price": 4.0, "text": "hi"})).json()
        got = await (await cl.get(f"/api/annotations?ticker={TK}&date={DATE}")).json()
        assert got["annotations"][0]["id"] == a["annotation"]["id"]
        assert (await cl.post(f"/api/annotations?ticker={TK}&date={DATE}", json={"kind": "zzz", "t_ms": 1})).status == 400
        assert (await cl.delete(f"/api/annotations/{a['annotation']['id']}?ticker={TK}&date={DATE}")).status == 200
        bm = await (await cl.post("/api/bookmarks", json={"ticker": TK, "date": DATE, "t_ms": 5e6, "label": "L"})).json()
        assert (await (await cl.get("/api/bookmarks")).json())["bookmarks"][0]["label"] == "L"
        assert (await cl.delete(f"/api/bookmarks/{bm['bookmark']['id']}")).status == 200
    _with_client(body)


def test_a_day_with_no_trades_or_quotes_does_not_crash():
    """A name with no prints at all that day has no columns; every view, step and indicator must answer empty, not raise
    (this was an HTTP 500 on the busiest day's cross-market check)."""
    from Terminal.replay_terminal import indicators as I, replay
    from Terminal.replay_terminal.day_store import Day, Side
    d = Day("ZZ", "2023-05-05", 0, 57600 * 10**9, Side({}), Side({}), {})
    assert lod.trades_view(d, 0, 10**12)[0]["n"] == 0 and lod.bars_view(d, 0, 10**12, 60)[0]["n"] == 0
    assert lod.quotes_view(d, 0, 10**12)[0]["n"] == 0 and replay.step_print(d, 5, 1) is None
    assert I.run(I.get("vwap"), d, np.linspace(0, 1e6, 5), {}, clock_ms=5e5, verify=True)["peek_free"] is True
