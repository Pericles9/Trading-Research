"""The relationship plots (plotting/): the expression language, the transforms, the estimators against known answers, the dataset, and every view end to end on the synthetic tape."""
import math

import numpy as np
import pytest

from Terminal.replay_terminal import plotting as P
from Terminal.replay_terminal.indicators import _selftest as ST
from Terminal.replay_terminal.plotting import expr as X
from Terminal.replay_terminal.plotting import fits as F


# ---------------------------------------------------------------- the expression language
def test_parser_precedence_functions_params_and_canonical_form():
    n = X.parse("a + b * c - -d")
    assert X.canonical(n) == "((a + (b * c)) - -d)"
    n = X.parse("log( rsi_bars.value{period=7, lag=500} ) / roll(price, 60)")
    assert [(r.name, r.output, r.params) for r in n.refs()] == [("rsi_bars", "value", (("period", 7.0), ("lag", 500.0))), ("price", "", ())]
    assert X.canonical(X.parse(X.canonical(n))) == X.canonical(n)
    assert not X.parse("ret(price, 30)").hindsight() and X.parse("fwd(price, 60) * 2").hindsight() and X.parse("z(rsi_bars)").hindsight()


@pytest.mark.parametrize("bad", ["log(", "fwd(price)", "nope(price, 3)", "a +", "a{b}", "1 2", "rsi_bars{p=}"])
def test_parser_rejects_malformed_text_with_a_message(bad):
    with pytest.raises(X.ExprError):
        X.parse(bad)


def _grid(n=40, slots=None, step=10.0):
    slot = np.zeros(n) if slots is None else np.asarray(slots, float)
    return X.Grid(step, slot)


def _ev(text, series: dict, g: X.Grid):
    return X.evaluate(X.parse(text), lambda r: series[r.name], g)


def test_transforms_match_brute_force_and_never_cross_a_session():
    rng = np.random.default_rng(1)
    p = 5 * np.exp(np.cumsum(rng.normal(0, 0.01, 40)))
    slot = np.concatenate([np.zeros(20), np.ones(20)])
    g = _grid(40, slot)
    lag = _ev("lag(p, 30)", {"p": p}, g)
    assert np.isnan(lag[:3]).all() and lag[3] == p[0] and lag[23] == p[20] and np.isnan(lag[20:23]).all()           # 3 steps; the second session starts blank
    ret = _ev("ret(p, 20)", {"p": p}, g)
    assert ret[5] == pytest.approx(math.log(p[5] / p[3])) and np.isnan(ret[21])
    fwd = _ev("fwd(p, 20)", {"p": p}, g)
    assert fwd[5] == pytest.approx(math.log(p[7] / p[5])) and np.isnan(fwd[19]) and np.isnan(fwd[39]) and np.isfinite(fwd[17])
    assert _ev("diff(p, 10)", {"p": p}, g)[7] == pytest.approx(p[7] - p[6])
    roll = _ev("roll(p, 30)", {"p": p}, g)
    assert roll[10] == pytest.approx(p[8:11].mean()) and np.isnan(roll[0])
    sd = _ev("rollstd(p, 30)", {"p": p}, g)
    assert sd[10] == pytest.approx(p[8:11].std())
    z = _ev("z(p)", {"p": p}, g)
    assert z[:20].mean() == pytest.approx(0, abs=1e-12) and z[20:].std() == pytest.approx(1)
    r = _ev("rank(p)", {"p": p}, g)
    assert r[:20].min() > 0 and r[:20].max() < 1


def test_returns_whose_window_touches_a_halt_are_blank():
    g = _grid(30)
    halt = np.zeros(30, bool)
    halt[12:14] = True
    g.cache["halt"] = halt
    p = np.linspace(5, 6, 30)
    f = _ev("fwd(p, 30)", {"p": p}, g)              # 3 steps ahead
    assert np.isnan(f[9:14]).all() and np.isfinite(f[8]) and np.isfinite(f[14])
    b = _ev("ret(p, 30)", {"p": p}, g)
    assert np.isnan(b[12:17]).all() and np.isfinite(b[17]) and np.isfinite(b[11])


# ---------------------------------------------------------------- estimators against known answers
def test_ols_matches_polyfit_and_hac_is_wider_than_iid_for_autocorrelated_noise():
    rng = np.random.default_rng(2)
    n = 3000
    x = np.cumsum(rng.normal(size=n)) * 0.1                          # a persistent regressor
    e = np.zeros(n)
    for i in range(1, n):
        e[i] = 0.9 * e[i - 1] + rng.normal()                           # persistent noise
    y = 2.0 + 0.5 * x + e
    f = F.ols(x, y)
    assert f.slope == pytest.approx(np.polyfit(x, y, 1)[0], rel=1e-9) and f.intercept == pytest.approx(np.polyfit(x, y, 1)[1], rel=1e-9)
    res = y - f.predict(x)
    iid_se = math.sqrt(res.var() / (n * x.var()))
    assert f.slope_se > 1.5 * iid_se and f.n_eff < n / 5


def test_n_eff_follows_the_ar1_formula():
    rng = np.random.default_rng(3)
    x = np.zeros(20000)
    for i in range(1, x.size):
        x[i] = 0.8 * x[i - 1] + rng.normal()
    assert F.n_eff(x) == pytest.approx(x.size * (1 - 0.8) / (1 + 0.8), rel=0.1)
    assert F.n_eff(rng.normal(size=5000)) > 4000


def test_robust_fits_resist_outliers_that_move_ols():
    rng = np.random.default_rng(4)
    x = rng.normal(size=600)
    y = 1.0 * x + rng.normal(0, 0.3, 600)
    y[np.argsort(x)[-12:]] -= 80.0                                      # a few absurd prints at the high-x end (leverage)
    assert abs(F.ols(x, y).slope - 1.0) > 0.4
    for m in ("theilsen", "huber", "q50"):
        assert F.fit(m, x, y).slope == pytest.approx(1.0, abs=0.12), m


def test_quantile_lines_split_the_cloud_at_their_quantile():
    rng = np.random.default_rng(5)
    x = rng.uniform(0, 4, 4000)
    y = x + rng.normal(0, 1, 4000) * (0.4 + 0.3 * x)                  # a fan: variance grows with x
    for q in (10, 50, 90):
        f = F.quantile_fit(x, y, q / 100)
        assert (y < f.predict(x)).mean() == pytest.approx(q / 100, abs=0.03)
    assert F.quantile_fit(x, y, 0.9).slope > F.quantile_fit(x, y, 0.1).slope


def test_polynomial_fit_recovers_a_curve_and_poly_methods_dispatch():
    x = np.linspace(-2, 2, 400)
    y = 1 + 2 * x - 3 * x ** 2
    f = F.fit("poly2", x, y)
    assert np.allclose(f.predict(x), y, atol=1e-8) and f.r2 == pytest.approx(1.0)
    with pytest.raises(ValueError):
        F.fit("nonsense", x, y)


def test_bootstrap_interval_covers_the_true_slope_and_uses_events_when_there_are_many():
    rng = np.random.default_rng(6)
    n = 2000
    x = rng.normal(size=n)
    y = 0.7 * x + rng.normal(size=n)
    b = F.bootstrap_slope(x, y, None, B=200, seed=1)
    assert b["scheme"] == "blocks" and b["lo"] < 0.7 < b["hi"]
    grp = np.repeat(np.arange(10), 200)
    assert F.bootstrap_slope(x, y, grp, B=200, seed=1)["scheme"] == "events"
    assert F.bootstrap_slope(x, y, None, B=200, seed=1) == b                     # seeded: same answer twice


def test_lagged_correlation_finds_a_known_lead_and_does_not_pair_across_sessions():
    rng = np.random.default_rng(7)
    n = 3000
    x = rng.normal(size=n)
    y = np.roll(x, 5) + rng.normal(0, 0.3, n)                           # y(t) = x(t - 5): x leads by 5 steps
    lags, c, ns = F.lagged_corr(x, y, np.arange(n), 1.0, 12)
    assert lags[int(np.nanargmax(c))] == 5 and c[lags == 5][0] > 0.8 and (ns > 2900).all()
    sess = np.repeat([0, 1], n // 2)
    _, c2, ns2 = F.lagged_corr(x, y, np.arange(n), 1.0, 12, session=sess)
    assert ns2[lags == 5][0] == n - 5 - 5                                # each session loses its edge only


def test_acf_and_rank_statistics():
    rng = np.random.default_rng(8)
    x = rng.normal(size=4000)
    assert abs(F.acf(x, 5)[1]) < 0.06 and F.acf(x, 5)[0] == pytest.approx(1.0)
    assert F.spearman(x, np.exp(x)) == pytest.approx(1.0) and F.spearman(x, -x) == pytest.approx(-1.0)
    assert F.quantile_bins(x, 4)[0].max() == 3 and np.bincount(F.quantile_bins(x, 4)[0]).min() >= 999


# ---------------------------------------------------------------- the dataset
SRC, CTX = ST.synthetic(), ST.CONTEXT


def _ds(**kw):
    return P.Dataset({"syn A": (SRC, CTX), "syn B": (ST.synthetic(seed=12), CTX)}, step_s=60.0, **kw)


def test_dataset_table_is_complete_pooled_and_reports_what_it_dropped():
    ds = _ds()
    t = ds.table("price", "fwd(price, 300)", "spread_bps")
    assert len(t) > 100 and t.n_events() == 2 and t.n_grid == 2 * len(ds.grid("x"))
    for k, v in t.cols.items():
        assert np.isfinite(v).all(), k
    assert t.hindsight == ["fwd(price, 300)"] and t.dropped["not finite"] > 0
    rth = ds.table("price", session="rth")
    assert set(rth.phase) == {"rth"} and rth.dropped["outside session"] > 0
    cut = float(np.median(ds.table("price")["price"]))
    lo = ds.table("price", ranges={"price": (None, cut)})
    assert 0 < len(lo) < len(ds.table("price")) and lo["price"].max() <= cut and lo.dropped["outside range"] > 0
    gapped = ds.table("fwd(price, 300)", dropna=False)
    assert np.isnan(gapped["fwd(price, 300)"]).any() and len(gapped) > len(ds.table("fwd(price, 300)"))


def test_a_time_crop_keeps_only_rows_inside_it_and_indicators_still_see_what_came_before():
    ds = _ds()
    full = ds.table("trades_per_min", "price")
    H = 3_600_000.0
    lo, hi = 6.0 * H, 9.0 * H
    c = ds.table("trades_per_min", "price", crop=(lo, hi))
    assert 0 < len(c) < len(full) and c.t_ms.min() >= lo and c.t_ms.max() <= hi and c.dropped["outside crop"] > 0 and c.meta["crop"] == [lo, hi]
    # the same grid points carry the same values: the crop selects rows, it does not recompute from the crop's start
    ref = dict(zip(full.event * 1e12 + full.t_ms, full["trades_per_min"]))
    assert all(ref[k] == v for k, v in zip(c.event * 1e12 + c.t_ms, c["trades_per_min"]))
    only_lo = ds.table("price", crop=(lo, None))
    assert only_lo.t_ms.min() >= lo and only_lo.meta["crop"] == [lo, None]
    assert len(ds.table("price", crop=None)) == len(ds.table("price"))
    # a forward return near the end of the crop may read past it; with the dataset cut at the crop's end it cannot
    cut = P.Dataset({"syn A": (SRC, CTX)}, step_s=60.0, until_ms=hi)
    f = cut.table("fwd(price, 3600)", crop=(lo, hi))
    assert len(f) < len(ds.table("fwd(price, 3600)", crop=(lo, hi), events=["syn A"]))


def test_an_indicator_in_the_dataset_equals_the_indicator_engine():
    from Terminal.replay_terminal import indicators as I
    ds = P.Dataset({"syn": (SRC, CTX)}, step_s=120.0)
    t = ds.table("trades_per_min", session="all")
    g = ds.grid("syn")
    ref = I.run(I.get("trades_per_min"), SRC, g, {}, context=CTX)["lines"]["value"]
    m = np.isfinite(ref)
    assert np.allclose(t["trades_per_min"], ref[m])
    with pytest.raises(X.ExprError):
        ds.table("not_an_indicator")


# ---------------------------------------------------------------- every view, end to end
REQS = [
    dict(view="regplot", x="trades_per_min", y="fwd(price, 300)", fits=("ols", "theilsen"), fan=True, color="time"),
    dict(view="regplot", x="log(trades_per_min)", y="ret(price, 120)", facet="phase"),
    dict(view="regplot", x="trades_per_min", y="price", facet="terc:spread_bps", marginals=False),
    dict(view="binned", x="trades_per_min", y="fwd(price, 300)", bins=5),
    dict(view="resid", x="trades_per_min", y="price"),
    dict(view="qq", x="trades_per_min", y="price"),
    dict(view="acf", x="trades_per_min", y="price", max_lag=10),
    dict(view="leadlag", x="trades_per_min", y="price", max_lag_s=600),
    dict(view="matrix", vars=["trades_per_min", "price", "spread_bps"]),
    dict(view="rolling", x="trades_per_min", y="price", window_s=7200, step_s=1800, min_n=20),
    dict(view="forest", y="price", xs=["trades_per_min", "spread_bps"]),
    dict(view="dist", x="spread_bps"),
]


@pytest.fixture(scope="module")
def charts(tmp_path_factory):
    out = tmp_path_factory.mktemp("charts")
    return out, P.plot_many(REQS, dataset=_ds(), out_dir=out)


def test_every_view_renders_offline_with_its_caption_and_an_index(charts):
    out, cs = charts
    assert len(cs) == len(REQS) and (out / "index.html").exists() and (out / "plotly.min.js").exists()
    assert {c.view for c in cs} == set(P.VIEWS)
    for c in cs:
        s = c.path.read_text(encoding="utf-8")
        assert "cdn.plot.ly" not in s and "<script src=\"plotly.min.js\"" in s.replace("'", '"') or "plotly.min.js" in s
        assert f"n = {c.n:,}" in s and c.config_hash in s and "Looks like this if the hypothesis is wrong" in s and "Question:" in s
        assert c.n > 20


def test_no_chart_uses_a_second_y_axis(charts):
    for c in charts[1]:
        res = P.plot(c.view, dataset=_ds(), return_fig=True, write=False, session=c.request["session"], **c.request["opts"])
        for k, ax in res.fig.layout.to_plotly_json().items():
            if k.startswith("yaxis"):
                assert not ax.get("overlaying") and ax.get("side") != "right", (c.view, k)


def test_hindsight_is_flagged_and_same_request_gives_same_file_and_numbers(charts):
    out, cs = charts
    fwd = [c for c in cs if "fwd(" in str(c.request["opts"])]
    assert fwd and all("Hindsight" in c.caption for c in fwd)
    assert all("Hindsight" not in c.caption for c in cs if "fwd(" not in str(c.request["opts"]) and c.view != "forest")
    again = P.plot("binned", dataset=_ds(), out_dir=out, x="trades_per_min", y="fwd(price, 300)", bins=5)
    ref = [c for c in cs if c.view == "binned"][0]
    assert again.config_hash == ref.config_hash and again.path == ref.path and again.stats["bin_n"] == ref.stats["bin_n"]
    other = P.plot("binned", dataset=_ds(), out_dir=out, x="trades_per_min", y="fwd(price, 300)", bins=6)
    assert other.config_hash != ref.config_hash


def test_view_stats_are_the_estimators_applied_to_the_table(charts):
    cs = {(c.view, i): c for i, c in enumerate(charts[1])}
    reg = charts[1][0]
    t = _ds().table("trades_per_min", "fwd(price, 300)")
    f = F.ols(t["trades_per_min"], t["fwd(price, 300)"])
    s = reg.stats["facets"][0]["fit"]
    assert s["slope"] == pytest.approx(f.slope) and s["n"] == len(t) == reg.n
    fo = [c for c in charts[1] if c.view == "forest"][0]
    assert {r["name"] for r in fo.stats["rows"]} == {"trades_per_min", "spread_bps"} and all(r["n"] > 20 for r in fo.stats["rows"])
    ll = [c for c in charts[1] if c.view == "leadlag"][0]
    assert ll.stats["n_min"] > 0 and ll.stats["n_max"] >= ll.stats["n_min"]


def test_bad_requests_say_what_is_wrong():
    ds = _ds()
    with pytest.raises(ValueError, match="unknown view"):
        P.plot("nope", dataset=ds, x="price", y="price")
    with pytest.raises(ValueError, match="unknown option"):
        P.plot("regplot", dataset=ds, x="price", y="price", colour="time")
    with pytest.raises(ValueError, match="needs y"):
        P.plot("regplot", dataset=ds, x="price")
    with pytest.raises(ValueError, match="no complete rows"):
        P.plot("regplot", dataset=ds, x="price", y="price", ranges={"price": (1e9, None)})


def test_a_user_defined_view_plugs_in():
    import plotly.graph_objects as go

    @P.view("count", "How many rows are there?", "A tiny bar.", dict(x=None), keys=("x",))
    def count(tbl, **o):
        return P.Result(go.Figure(go.Bar(x=["rows"], y=[len(tbl)])), {"n": len(tbl)}, len(tbl), [], "one bar", "n is the bar")
    try:
        c = P.plot("count", dataset=_ds(), x="price", write=False)
        assert c.stats["n"] == c.n > 0
    finally:
        P.VIEWS.pop("count", None)
