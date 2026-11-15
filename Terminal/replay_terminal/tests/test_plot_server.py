"""The terminal's relationship-plots feature over HTTP: the page, Plotly.js served offline, the meta endpoint, /api/plot (figure + caption + statistics), the replay-clock cut, the
dataset cache, and the errors."""
import asyncio

import pytest

TK, DATE = "ABOS", "2023-05-05"


def _with_client(body):
    from aiohttp.test_utils import TestClient, TestServer
    from Terminal.replay_terminal.server import make_app

    async def go():
        async with TestClient(TestServer(make_app())) as cl:
            return await body(cl)
    return asyncio.run(go())


def _req(**kw):
    r = {"events": [f"{TK}:{DATE}"], "session": "all", "step": 60, "view": "regplot", "opts": {"x": "trades_per_min", "y": "fwd(price, 300)"}}
    r.update(kw)
    return r


def test_the_plot_page_plotly_and_meta_are_served_offline(store):
    async def body(cl):
        page = await cl.get("/plots")
        assert page.status == 200 and "/vendor-plotly/plotly.min.js" in await page.text()
        js = await cl.get("/vendor-plotly/plotly.min.js")
        assert js.status == 200 and len(await js.read()) > 1_000_000
        m = await (await cl.get("/api/plots/meta")).json()
        assert {"regplot", "binned", "resid", "qq", "acf", "leadlag", "matrix", "rolling", "forest", "dist"} <= {v["name"] for v in m["views"]}
        fn = {f["name"]: f for f in m["functions"]}
        assert fn["fwd"]["causal"] is False and fn["ret"]["causal"] is True and "price" in m["builtins"]
        assert {"hawkes_excitation", "trades_per_min"} <= {i["id"] for i in m["indicators"]}
        assert "ols" in m["choices"]["fits"]["multi"]
    _with_client(body)


def test_plot_endpoint_returns_a_figure_its_caption_and_the_numbers(store):
    async def body(cl):
        r = await cl.post("/api/plot", json=_req())
        j = await r.json()
        assert r.status == 200 and j["figure"]["data"] and j["figure"]["layout"]
        m = j["meta"]
        assert m["n"] > 20 and len(m["hash"]) == 10 and "Hindsight" in m["caption"] and f"n = {m['n']:,}" in m["caption"] and m["hindsight"] == ["fwd(price, 300)"]
        f = m["stats"]["facets"][0]["fit"]
        assert f["n"] == m["n"] and f["n_eff"] <= f["n"]
        # same request again: same hash and numbers (seeded), and a different view reuses the cached dataset
        j2 = await (await cl.post("/api/plot", json=_req())).json()
        assert j2["meta"]["hash"] == m["hash"] and j2["meta"]["stats"] == m["stats"]
        b = await (await cl.post("/api/plot", json=_req(view="binned", opts={"x": "trades_per_min", "y": "fwd(price, 300)", "bins": 5}))).json()
        assert b["meta"]["stats"]["bin_n"] and sum(b["meta"]["stats"]["bin_n"]) == b["meta"]["n"]
        # the same plots for every view the page offers
        for v, o in (("resid", {"x": "trades_per_min", "y": "price"}), ("qq", {"x": "trades_per_min", "y": "price"}), ("dist", {"x": "spread_bps"}),
                     ("leadlag", {"x": "trades_per_min", "y": "price", "max_lag_s": 600}), ("forest", {"y": "price", "xs": ["trades_per_min", "spread_bps"]}),
                     ("matrix", {"vars": ["trades_per_min", "price"]})):
            rr = await cl.post("/api/plot", json=_req(view=v, opts=o))
            assert rr.status == 200, (v, await rr.text())
    _with_client(body)


def test_the_replay_clock_cuts_what_is_read(store):
    async def body(cl):
        full = await (await cl.post("/api/plot", json=_req(view="dist", opts={"x": "trades_per_min"}))).json()
        clock = 9.0 * 3600 * 1000
        cut = await (await cl.post("/api/plot", json=_req(view="dist", opts={"x": "trades_per_min"}, until=clock))).json()
        assert 0 < cut["meta"]["n"] < full["meta"]["n"] and "as of the replay clock" in cut["meta"]["caption"]
        assert cut["meta"]["hash"] != full["meta"]["hash"]
        # a forward return is blank where its window would pass the clock: a 1-hour horizon leaves fewer rows than a 1-minute one
        short = await (await cl.post("/api/plot", json=_req(opts={"x": "trades_per_min", "y": "fwd(price, 60)"}, until=clock))).json()
        long_ = await (await cl.post("/api/plot", json=_req(opts={"x": "trades_per_min", "y": "fwd(price, 3600)"}, until=clock))).json()
        assert long_["meta"]["n"] < short["meta"]["n"]
    _with_client(body)


def test_the_time_crop_selects_rows_and_can_stop_the_read_at_its_end(store):
    async def body(cl):
        H = 3_600_000.0
        base = dict(view="dist", opts={"x": "trades_per_min"}, session="all")
        full = await (await cl.post("/api/plot", json=_req(**base))).json()
        crop = await (await cl.post("/api/plot", json=_req(**base, crop=[6 * H, 9 * H]))).json()
        assert 0 < crop["meta"]["n"] < full["meta"]["n"] and "time crop 10:00:00 to 13:00:00 ET" in crop["meta"]["caption"] and crop["meta"]["hash"] != full["meta"]["hash"]
        open_end = await (await cl.post("/api/plot", json=_req(**base, crop=[6 * H, None]))).json()
        assert open_end["meta"]["n"] >= crop["meta"]["n"] and "to open ET" in open_end["meta"]["caption"]
        # a forward return near the crop's end: reading past it (default) keeps more rows than stopping at it
        fw = dict(opts={"x": "trades_per_min", "y": "fwd(price, 1800)"}, crop=[6 * H, 9 * H])
        past = await (await cl.post("/api/plot", json=_req(**fw))).json()
        stop = await (await cl.post("/api/plot", json=_req(**fw, stop_at_crop=True))).json()
        assert 0 < stop["meta"]["n"] < past["meta"]["n"] and "as of the replay clock" in stop["meta"]["caption"]
        r = await cl.post("/api/plot", json=_req(**base, crop=[9 * H, 6 * H]))
        assert r.status == 400 and "end after" in (await r.json())["error"]
    _with_client(body)


def test_a_regime_selects_rows_is_reported_as_episodes_and_is_validated(store):
    async def body(cl):
        base = dict(view="dist", opts={"x": "trades_per_min"}, session="all")
        full = await (await cl.post("/api/plot", json=_req(**base))).json()
        assert "regime" not in full["meta"]["caption"]
        cut = full["meta"]["stats"].get("median") or 0
        reg = {"conditions": [{"expr": "trades_per_min", "kind": "range", "bands": [[None, None]]}, {"expr": "trades_per_min", "kind": "pctile", "bands": [[None, 50]], "window_s": 600}], "combine": "all", "confirm_s": 0, "hold_s": 0}
        r = await (await cl.post("/api/plot", json=_req(**base, regime=reg))).json()
        assert 0 < r["meta"]["n"] < full["meta"]["n"] and "regime: all of" in r["meta"]["caption"] and r["meta"]["hash"] != full["meta"]["hash"]
        e = await (await cl.post("/api/regime", json=_req(regime=reg))).json()
        assert e["total"]["n_on"] == r["meta"]["n"] and e["total"]["episodes"] >= 1 and e["total"]["hindsight"] is False and "percentile" in e["total"]["text"]
        ev = e["events"][f"{TK} {DATE}"]
        assert ev["episodes"] and all(a < b for a, b in ev["episodes"]) and 0 < ev["coverage"] < 1 and ev["n_window"] > ev["n_on"]
        crop = await (await cl.post("/api/regime", json=_req(regime=reg, crop=[6 * 3_600_000, 9 * 3_600_000]))).json()
        assert crop["total"]["n_window"] < e["total"]["n_window"] and all(6 * 3_600_000 <= a and b <= 9 * 3_600_000 + 60_000 for a, b in crop["events"][f"{TK} {DATE}"]["episodes"])
        for bad, text in [({"conditions": [{"expr": "trades_per_min", "kind": "states", "states": []}]}, "at least one state"), ({"conditions": [{"expr": "", "kind": "range", "bands": [[0, 1]]}]}, "needs an expression"),
                          (None, "no regime")]:
            r = await cl.post("/api/regime", json=_req(regime=bad))
            assert r.status == 400 and text in (await r.json())["error"]
        r = await cl.post("/api/plot", json=_req(**base, regime={"conditions": [{"expr": "trades_per_min", "kind": "range", "bands": [[5, 1]]}]}))
        assert r.status == 400 and "min <= max" in (await r.json())["error"]
        r = await cl.post("/api/plot", json=_req(**base, regime={"conditions": [{"expr": "nope_indicator", "kind": "range", "bands": [[0, 1]]}]}))
        assert r.status == 422 and "nope_indicator" in (await r.json())["error"]
        m = await (await cl.get("/api/plots/meta")).json()
        assert m["states"]["hawkes_regime"]["state"]["values"] == [0, 1, 2, 3] and m["states"]["hawkes_regime"]["state"]["names"]["1"] == "Building" and m["states"]["intensity_regime"]["state"]["names"]["0"] == "Quiet"
        assert {"rz", "rpct"} <= {f["name"] for f in m["functions"]}
    _with_client(body)


def test_bad_requests_get_a_status_and_a_message(store):
    async def body(cl):
        r = await cl.post("/api/plot", json=_req(opts={"x": "nope_nope", "y": "price"}))
        assert r.status == 422 and "unknown indicator" in (await r.json())["error"]
        r = await cl.post("/api/plot", json=_req(opts={"x": "trades_per_min"}))
        assert r.status == 422 and "needs y" in (await r.json())["error"]
        assert (await cl.post("/api/plot", json=_req(events=[]))).status == 400
        assert (await cl.post("/api/plot", json=_req(events=["ABOS"]))).status == 400
        assert (await cl.post("/api/plot", json=_req(events=["A:2023-01-02"] * 41))).status == 400
        assert (await cl.post("/api/plot", json=_req(events=["ABOS:2025-03-03"]))).status == 403            # D40: 2025 is sealed
        assert (await cl.post("/api/plot", json=_req(view="nope"))).status == 422
        assert (await cl.post("/api/plot", data=b"not json")).status == 400
    _with_client(body)
