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
            dd = await (await cl.get("/api/composites/docs")).json()
            assert {"guide", "functions", "builtins", "examples", "indicators"} <= set(dd) and "half_touch" in {i["id"] for i in dd["indicators"]}
            assert (await cl.get("/static/app/compdocs.js")).status == 200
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


# ---------------------------------------------------------------------------------------------------------- windows in ticks
def _tick_grid(seed=5, n=90):
    rng = np.random.default_rng(seed)
    slot = np.repeat([0.0, DAY_MS], n // 2)
    inc = rng.choice([0, 0, 1, 3, 12], size=n)                          # prints per grid step: quiet, busy, bursts
    c = np.concatenate([np.cumsum(inc[: n // 2]), np.cumsum(inc[n // 2:])]).astype(float)
    a = rng.normal(size=n)
    a[[11, 12, 50]] = np.nan
    halt = np.zeros(n, bool)
    halt[20:23] = True
    g = X.Grid(5.0, slot, {"halt": halt}, c)
    return g, a, c, slot, halt


def _window(i, N, c, slot):
    return [j for j in range(i + 1) if slot[j] == slot[i] and c[j] > c[i] - N]


def _same(got, want, **kw):
    return (math.isnan(got) and math.isnan(want)) or math.isclose(got, want, rel_tol=1e-9, abs_tol=1e-12, **kw)


def test_windows_in_ticks_match_brute_force_for_every_function():
    g, a, c, slot, halt = _tick_grid()
    n, N = a.size, 6
    two = np.full(n, float(N))
    got_all = {fn: X.apply(fn, [a, two], g, ticks=True) for fn in ("roll", "rollstd", "rz", "rpct", "lag", "diff")}
    for i in range(n):
        w = [j for j in _window(i, N, c, slot) if np.isfinite(a[j])]
        enough = c[i] >= N
        m, s = (np.mean(a[w]), np.std(a[w])) if w else (np.nan, np.nan)
        assert _same(got_all["roll"][i], m if (enough and len(w) >= 1) else np.nan), i
        assert _same(got_all["rollstd"][i], s if (enough and len(w) >= 2) else np.nan), i
        wz = (a[i] - m) / s if (enough and len(w) >= 2 and s > 1e-12 and np.isfinite(a[i])) else np.nan
        assert _same(got_all["rz"][i], wz), i
        if enough and len(w) >= 2 and np.isfinite(a[i]):
            wp = (sum(a[j] < a[i] for j in w) + 0.5 * sum(a[j] == a[i] for j in w)) / len(w)
            assert _same(got_all["rpct"][i], wp), i
        else:
            assert math.isnan(got_all["rpct"][i]), i
        js = [j for j in range(i + 1) if slot[j] == slot[i] and c[j] <= c[i] - N]       # the state N prints ago
        if enough and js:
            assert _same(got_all["lag"][i], a[js[-1]]), i
            assert _same(got_all["diff"][i], a[i] - a[js[-1]]), i
        else:
            assert math.isnan(got_all["lag"][i]), i
    p = np.exp(np.random.default_rng(1).normal(size=n) * 0.01)
    r = X.apply("ret", [p, two], g, ticks=True)
    blanked = 0
    for i in range(n):
        js = [j for j in range(i + 1) if slot[j] == slot[i] and c[j] <= c[i] - N]
        if c[i] >= N and js and not halt[js[-1]: i + 1].any():
            assert math.isclose(r[i], math.log(p[i] / p[js[-1]]), rel_tol=1e-9, abs_tol=1e-15), i
        else:
            assert math.isnan(r[i]), i
            blanked += bool(c[i] >= N and js and halt[js[-1]: i + 1].any())
    assert blanked > 0                                                  # the halt really blanked some returns


def test_ema_in_ticks_decays_by_prints_not_by_grid_points():
    g, a, c, slot, _ = _tick_grid(seed=8)
    got = X.apply("ema", [a, np.full(a.size, 4.0)], g, ticks=True)
    state, last, want = {}, {}, np.full(a.size, np.nan)
    for i in range(a.size):
        if not math.isfinite(a[i]):
            continue
        sl = slot[i]
        w = 2.0 ** (-(c[i] - last[sl]) / 4.0) if sl in last else 0.0
        state[sl] = a[i] if sl not in last else state[sl] * w + a[i] * (1 - w)
        last[sl], want[i] = c[i], state[sl]
    np.testing.assert_allclose(got, want, rtol=1e-12, equal_nan=True)


def test_the_t_suffix_parses_prints_and_is_refused_anywhere_but_a_window():
    n = X.parse("roll(x, 500t) + rz(y, 2000t) / ema(z, 100t)")
    assert X.canonical(n) == "(roll(x, 500t) + (rz(y, 2000t) / ema(z, 100t)))"
    assert X.canonical(X.parse("roll(x, 500)")) == "roll(x, 500)"
    assert X.canonical(X.parse("x * 2e3")) == "(x * 2000)"
    assert X.parse(X.canonical(n)).args[0].args[1].ticks is True
    assert not n.hindsight()
    for bad, why in (("x + 5t", "second argument"), ("5t", "second argument"), ("fwd(x, 5t)", "second argument"), ("roll(5t, 10)", "second argument"), ("roll(x, 0t)", "at least 1")):
        with pytest.raises(X.ExprError, match=why):
            X.parse(bad)
    assert [r.name for r in X.parse("roll(trades_per_min, 30t)").refs()] == ["trades_per_min"]


def test_a_tick_window_needs_the_print_counts_and_says_so():
    g = X.Grid(5.0, np.zeros(10))
    with pytest.raises(X.ExprError, match="print counts"):
        X.apply("roll", [np.arange(10.0), np.full(10, 3.0)], g, ticks=True)


def test_a_tick_composite_runs_on_real_prints_and_matches_a_brute_force_lattice(comp, src):
    c = _define(comp, "rz(trades_per_min, 150t) + ema(touch_share, 60t) / 100", id="tickmix", step_s=10)
    assert c.windowed
    assert X.canonical(c.node) == "(rz(trades_per_min, 150t) + (ema(touch_share, 60t) / 100))"
    g = np.linspace(1.2 * H, 10.9 * H, 80)
    v = _run("tickmix", src, g)["v"]
    assert np.isfinite(v).sum() > 20
    f = src.feed(None, 0.0)
    lat = f.lattice(10_000.0, for_grid=g)
    k = int(np.searchsorted(lat.u, g.max(), "right"))
    lg = lat.grid[:k]
    tt = np.asarray(f.trades.t)
    grid = X.Grid(10.0, lat.slot[:k], {"halt": ~lat.active[:k]}, np.searchsorted(tt, lat.u[:k], "right") - np.searchsorted(tt, lat.slot[:k], "left"))
    tpm = I.get("trades_per_min").evaluate(f, lg, I.get("trades_per_min").resolve({}))["value"]
    ts = I.get("touch_share").evaluate(f, lg, I.get("touch_share").resolve({}))["value"]
    want = X.apply("rz", [tpm, np.full(k, 150.0)], grid, ticks=True) + X.apply("ema", [ts, np.full(k, 60.0)], grid, ticks=True) / 100
    lat.u, lat.slot = lat.u[:k], lat.slot[:k]
    np.testing.assert_allclose(v, lat.at(want, g), rtol=1e-9, equal_nan=True)
    # the same times on another grid, and a cut at a clock, give the same numbers (save() already ran the look-ahead, zoom, lag and halt self-tests)
    np.testing.assert_allclose(_run("tickmix", src, g[::3])["v"], v[::3], rtol=1e-9, equal_nan=True)
    assert _run("tickmix", src, g, clock=7 * H, verify=True)["peek_free"] is True


# ---------------------------------------------------------------------------------------------------------- the documentation popup's content
def test_every_documented_example_builds_against_the_shipped_indicators(comp):
    d = comp.docs()
    assert len(d["examples"]) >= 6
    for ex in d["examples"]:
        c = comp.build({"name": ex["title"], "expr": ex["expr"]})          # parses, resolves every id / output / parameter, refuses anything hindsight
        assert c.deps or "price" in ex["expr"], ex
    assert any("200t" in ex["expr"] for ex in d["examples"])               # ticks are shown, not only described
    assert any(c.windowed for c in (comp.build({"name": e["title"], "expr": e["expr"]}) for e in d["examples"]))


def test_the_documentation_covers_the_language_the_guide_and_every_indicator(comp):
    d = comp.docs()
    names = {f["name"] for f in d["functions"]}
    assert {"ema", "min", "max", "gt", "lt", "rz", "rpct", "roll", "ret", "fwd"} <= names
    fw = {f["name"]: f for f in d["functions"]}
    assert fw["fwd"]["causal"] is False and fw["rz"]["causal"] is True and fw["rz"]["windowed"] is True and fw["gt"]["windowed"] is False
    assert "ticks" in fw["rz"]["doc"] or "prints" in fw["rz"]["doc"]       # every windowed function says it can be in ticks
    assert all(("prints" in f["doc"] or "Nt" in f["doc"]) for f in d["functions"] if f["windowed"])
    assert {b["name"] for b in d["builtins"]} == set(X.BUILTINS) and all(b["doc"] for b in d["builtins"])
    titles = [g["title"] for g in d["guide"]]
    assert any("ticks" in t for t in titles) and any("causal" in t for t in titles) and any("refused" in t for t in titles)
    assert all(g["paragraphs"] for g in d["guide"])
    ids = {i["id"] for i in d["indicators"]}
    assert {i.id for i in I.all_indicators()} == ids
    ts = next(i for i in d["indicators"] if i["id"] == "touch_share")
    assert ts["category"] == "Book" and ts["unit"] == "%" and "UNSIGNED" in ts["long"] and {p["key"] for p in ts["params"]} == {"half_life_s", "weight", "count"}
    assert next(p for p in ts["params"] if p["key"] == "count")["options"][0][0] == "at"
    # composites appear as building blocks with their expression
    _define(comp, "touch_share / 2", id="half_doc")
    h = next(i for i in comp.docs()["indicators"] if i["id"] == "half_doc")
    assert h["composite"]["expr"] == "touch_share / 2" and h["composite"]["deps"] == ["touch_share"] and h["long"] == ""
    # the guide is valid text for the popup: no empty paragraphs, backticks balanced (they become code spans)
    assert all(p.strip() and p.count("`") % 2 == 0 for g in d["guide"] for p in g["paragraphs"])
