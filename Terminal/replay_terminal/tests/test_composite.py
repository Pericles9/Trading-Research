"""Composite indicators: an expression over other indicators, saved and offered like a plug-in. The values are checked against the components run on their own, the
windowed ones against a brute-force evaluation on the same lattice, the contract (look-ahead, zoom, lag, view, halts) by the same self-test every plug-in passes, and
every way a definition can be refused is exercised."""
import asyncio
import math

import numpy as np
import pytest

from Terminal.replay_terminal import indicators as I
from Terminal.replay_terminal.indicators import _composite as CP
from Terminal.replay_terminal.indicators import _selftest as ST
from Terminal.replay_terminal.indicators._feed import DAY_MS, H, S
from Terminal.replay_terminal.plotting import expr as X

CTX = dict(ST.CONTEXT)


@pytest.fixture()
def comp(tmp_path, monkeypatch):
    """A private composites file; the registry is rebuilt against it, and again (empty) afterwards."""
    monkeypatch.setattr(CP, "PATH", tmp_path / "composites.json")
    I.refresh()
    yield CP
    monkeypatch.undo()
    I.refresh()


@pytest.fixture(scope="module")
def src():
    return ST.synthetic()


def _run(ind_id, src, grid, clock=None, lag=0.0, verify=False):
    return I.run(I.get(ind_id), src, np.asarray(grid, float), {}, clock_ms=clock, lag_ms=lag, context=CTX, verify=verify)


def _define(comp, expr, **kw):
    return comp.save({"name": kw.pop("name", "T " + expr[:20]), "expr": expr, **kw})


def test_a_pointwise_composite_is_the_arithmetic_of_its_components_on_the_same_feed(comp, src):
    c = _define(comp, "trades_per_min{window_s=30} * 2 + touch_share", id="mix")
    assert I.get("mix") is c or I.get("mix").id == "mix"
    assert not c.windowed and set(c.deps) == {"trades_per_min", "touch_share"}
    g = np.linspace(1 * H, 11 * H, 60)
    v = _run("mix", src, g)["v"]
    f = src.feed(None, 0.0)
    a = I.get("trades_per_min").evaluate(f, g, I.get("trades_per_min").resolve({"window_s": 30}))["value"]
    b = I.get("touch_share").evaluate(f, g, I.get("touch_share").resolve({}))["value"]
    np.testing.assert_allclose(v, a * 2 + b, rtol=1e-12, equal_nan=True)
    assert np.isfinite(v).sum() > 20
    # the latency is the chart's: lag 3 s on the composite is lag 3 s on each component
    vl = _run("mix", src, g, lag=3000.0)["v"]
    fl = src.feed(None, 3000.0)
    al = I.get("trades_per_min").evaluate(fl, g, I.get("trades_per_min").resolve({"window_s": 30}))["value"]
    bl = I.get("touch_share").evaluate(fl, g, I.get("touch_share").resolve({}))["value"]
    np.testing.assert_allclose(vl, al * 2 + bl, rtol=1e-12, equal_nan=True)


def test_a_windowed_composite_runs_on_a_fixed_lattice_and_matches_a_brute_force_evaluation(comp, src):
    c = _define(comp, "rz(trades_per_min, 600) + ema(touch_share, 120) / 100", id="zed", step_s=10)
    assert c.windowed
    g = np.linspace(1.2 * H, 10.9 * H, 80)
    v = _run("zed", src, g)["v"]
    # brute force: components on the lattice, the same expression, read back at the last lattice point
    f = src.feed(None, 0.0)
    lat = f.lattice(10_000.0, for_grid=g)
    k = int(np.searchsorted(lat.u, g.max(), "right"))
    lg, slot = lat.grid[:k], lat.slot[:k]
    tpm = I.get("trades_per_min").evaluate(f, lg, I.get("trades_per_min").resolve({}))["value"]
    ts = I.get("touch_share").evaluate(f, lg, I.get("touch_share").resolve({}))["value"]
    inside = f.halted(lg)
    assert not inside.any()
    grid = X.Grid(10.0, slot, {"halt": ~lat.active[:k]})
    want = X.apply("rz", [tpm, np.full(k, 600.0)], grid) + X.apply("ema", [ts, np.full(k, 120.0)], grid) / 100
    lat.u, lat.slot = lat.u[:k], lat.slot[:k]
    np.testing.assert_allclose(v, lat.at(want, g), rtol=1e-9, equal_nan=True)
    assert np.isfinite(v).sum() > 30
    # zoom: the same times asked on a coarser or a shifted grid give the same numbers; a later last time changes nothing before it
    np.testing.assert_allclose(_run("zed", src, g[::4])["v"], v[::4], rtol=1e-9, equal_nan=True)
    np.testing.assert_allclose(_run("zed", src, g[:50])["v"], v[:50], rtol=1e-9, equal_nan=True)


def test_a_composite_never_reads_past_the_clock_and_passes_the_plugin_self_test(comp, src):
    c = _define(comp, "gt(rz(trades_per_min, 900), 0.5) * touch_share", id="gate", step_s=5)
    fails, _ = ST.check(c)
    assert fails == []
    g = np.linspace(2 * H, 9 * H, 70)
    r = _run("gate", src, g, clock=7 * H, verify=True)
    assert r["peek_free"] is True
    # the gate is 0/1 times a share in [0, 100]
    v = r["v"][np.isfinite(r["v"])]
    assert v.size and v.min() >= 0.0 and v.max() <= 100.0


def test_a_composite_may_use_another_composite_and_a_loop_is_refused(comp, src):
    _define(comp, "touch_share / 100", id="frac")
    c = _define(comp, "ema(frac, 60) * 2", id="twice", step_s=10)
    assert c.deps == ("frac",) and c.windowed
    g = np.linspace(2 * H, 9 * H, 30)
    assert np.isfinite(_run("twice", src, g)["v"]).any()
    with pytest.raises(comp.CompositeError, match="used by twice"):
        comp.delete("frac")
    # editing frac to use twice would close a loop
    with pytest.raises(comp.CompositeError, match="itself"):
        comp.save({"id": "frac", "name": "frac", "expr": "twice + touch_share"})
    with pytest.raises(comp.CompositeError, match="cannot use itself"):
        comp.save({"id": "me", "name": "me", "expr": "me + touch_share"})
    assert comp.delete("twice") and comp.delete("frac") and not comp.delete("frac")
    assert I.get("frac") is None and I.get("twice") is None


@pytest.mark.parametrize("expr,why", [
    ("fwd(price, 60) + touch_share", "future"),
    ("rank(touch_share)", "future"),
    ("z(touch_share)", "future"),
    ("2 * 3 + 1", "uses no indicator"),
    ("nosuch_indicator + 1", "unknown indicator"),
    ("touch_share.nope", "no output"),
    ("touch_share{nope=3}", "no parameter"),
    ("touch_share{lag=500}", "latency"),
    ("price{x=1} + touch_share", "builtin"),
    ("touch_share +", "expected"),
    ("foo(touch_share)", "unknown function"),
    ("", "write an expression"),
])
def test_a_bad_definition_is_refused_with_a_message_and_nothing_is_saved(comp, expr, why):
    with pytest.raises(comp.CompositeError, match=why):
        comp.save({"name": "bad", "expr": expr})
    assert comp.read() == {}


def test_the_definition_fields_are_validated_and_ids_are_derived(comp):
    c = _define(comp, "touch_share", name="My Mix 2!")
    assert c.id == "my_mix_2"
    for bad, why in (({"pane": "mid"}, "pane"), ({"step_s": 0.2}, "step_s"), ({"step_s": 600}, "step_s"), ({"color": "red"}, "colour"), ({"levels": ["a"]}, "level"),
                     ({"id": "price"}, "builtin"), ({"id": "touch_share"}, "already a plug-in"), ({"name": " "}, "name")):
        with pytest.raises(comp.CompositeError, match=why):
            comp.save({"name": "x", "expr": "trades_per_min", **bad})


def test_composites_persist_reload_and_a_broken_one_is_reported_not_offered(comp, src, tmp_path):
    _define(comp, "touch_share / 2", id="half", pane="sub", unit="%", color="#336699", levels=[25])
    d = I.get("half").spec()
    assert d["category"] == "Composite" and d["unit"] == "%" and d["levels"] == [25.0] and d["composite"]["expr"] == "touch_share / 2"
    # the file is the record: forget the registry and rebuild it
    I._comp["sig"] = "unset"
    assert I.get("half") is not None
    # a definition whose component is gone is listed with the reason and is not offered
    raw = comp.read()
    raw["orphan"] = {"name": "Orphan", "expr": "removed_plugin + 1", "pane": "sub", "unit": "", "color": "#112233", "step_s": 5.0, "levels": []}
    comp._write(raw)
    I.refresh()
    assert I.get("orphan") is None and "unknown indicator" in I.errors()["composites:orphan"]
    assert any(r["file"] == "composites" and r["id"] == "half" and r["ok"] for r in I.status())
    assert I.get("half") is not None                                   # the good one is unaffected


def test_a_composite_blank_inside_a_halt_and_blank_where_a_component_is(comp):
    hs = ST.synthetic(halts=True)
    _define(comp, "ret(price, 30) * 1e4", id="r30", step_s=5)
    g = np.linspace(5.4 * H, 9.8 * H, 400)
    r = I.run(I.get("r30"), hs, g, {}, context=CTX)
    inside = hs.feed(None, 0.0).halted(g)
    assert inside.any() and not np.isfinite(r["v"][inside]).any()
    assert np.isfinite(r["v"][~inside]).sum() > 100


def test_the_new_expression_functions_match_brute_force():
    n = 60
    slot = np.zeros(n)
    rng = np.random.default_rng(3)
    a = rng.normal(size=n)
    a[[7, 8, 9, 30]] = np.nan
    g = X.Grid(2.0, slot)
    got = X.apply("ema", [a, np.full(n, 10.0)], g)                      # half-life 10 s = 5 points
    state, last, want = np.nan, -1, np.full(n, np.nan)
    for i in range(n):
        if not math.isfinite(a[i]):
            continue
        state = a[i] if last < 0 else state * 2.0 ** (-(i - last) / 5.0) + a[i] * (1 - 2.0 ** (-(i - last) / 5.0))
        last, want[i] = i, state
    np.testing.assert_allclose(got, want, rtol=1e-12, equal_nan=True)
    b = rng.normal(size=n)
    for fn, ref in (("min", np.minimum), ("max", np.maximum)):
        np.testing.assert_array_equal(X.apply(fn, [a, b], g), ref(a, b))
    gt, lt = X.apply("gt", [a, b], g), X.apply("lt", [a, b], g)
    ok = np.isfinite(a) & np.isfinite(b)
    assert np.array_equal(gt[ok], (a > b)[ok].astype(float)) and np.array_equal(lt[ok], (a < b)[ok].astype(float)) and np.isnan(gt[~ok]).all()
    # parsed through the language, with its arity checked
    assert X.canonical(X.parse("gt(rz(x, 60), 1.5) * min(y, 3)")) == "(gt(rz(x, 60), 1.5) * min(y, 3))"
    with pytest.raises(X.ExprError, match="2 argument"):
        X.parse("ema(x)")
    assert X.parse("ema(x, 30)").hindsight() is False and set(X.WINDOWED) >= {"ema", "rz", "ret"}


def test_composites_are_served_saved_checked_and_deleted_over_http(comp, store):
    from aiohttp.test_utils import TestClient, TestServer
    from Terminal.replay_terminal.server import make_app

    async def go():
        async with TestClient(TestServer(make_app())) as cl:
            ok = {"name": "Half touch", "expr": "touch_share / 2", "unit": "%"}
            r = await cl.post("/api/composites", json={**ok, "check": True})
            j = await r.json()
            assert r.status == 200 and j["saved"] is False and j["id"] == "half_touch" and j["deps"] == ["touch_share"]
            assert (await (await cl.get("/api/composites")).json())["composites"] == []          # a check stores nothing
            r = await cl.post("/api/composites", json=ok)
            assert r.status == 200 and (await r.json())["saved"] is True
            lst = await (await cl.get("/api/composites")).json()
            assert [c["id"] for c in lst["composites"]] == ["half_touch"] and lst["composites"][0]["ok"] is True
            assert "ema" in lst["functions"] and "fwd" not in lst["functions"] and "price" in lst["builtins"]
            ind = {i["id"]: i for i in (await (await cl.get("/api/indicators")).json())["indicators"]}
            assert ind["half_touch"]["category"] == "Composite" and ind["half_touch"]["composite"]["expr"] == "touch_share / 2"
            meta = await (await cl.get("/api/plots/meta")).json()
            assert "half_touch" in {i["id"] for i in meta["indicators"]}                          # usable on the plot page as an indicator
            for bad in ({"name": "f", "expr": "fwd(price, 5) + touch_share"}, {"name": "g", "expr": "nope + 1"}, {"expr": "touch_share"}):
                r = await cl.post("/api/composites", json=bad)
                assert r.status == 422 and (await r.json())["error"]
            await cl.post("/api/composites", json={"name": "User", "expr": "half_touch + 1"})
            r = await cl.delete("/api/composites/half_touch")
            assert r.status == 409 and "used by user" in (await r.json())["error"]
            assert (await cl.delete("/api/composites/user")).status == 200
            assert (await cl.delete("/api/composites/half_touch")).status == 200
            assert (await cl.delete("/api/composites/half_touch")).status == 404
    asyncio.run(go())
