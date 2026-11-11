"""The scale-space toolkit (causal half-Gaussian kernel, adaptive-window rate, tie collapse) and its eight plug-ins.

* kernel_rate / kernel_concentration / kernel_neff / kernel_mean against a brute-force reference that bins the rows the same way (exact),
  and against the unbinned kernel at the same bin edge (the quantisation error, bounded);
* causality: a physically cut Source, an as_of cut and the uncut one agree; a session's numbers are bitwise independent of other sessions;
* adaptive_rate and the tie-collapse columns against plain loops;
* the Poisson identity D = 0 on a Poisson tape, and the bound dL/dln s >= -1;
* the trailing quantile against a reference built from kernel_rate itself;
* every scale-space plug-in passes the load-time self-test and runs through the HTTP endpoint on a real day."""
import asyncio
import math

import numpy as np
import pytest

from Terminal.replay_terminal import indicators as I
from Terminal.replay_terminal.indicators import _feed as F
from Terminal.replay_terminal.indicators import _selftest as ST
from Terminal.replay_terminal.indicators._feed import DAY_MS, H, S, Source

IDS = ["scale_rate", "scale_neff", "scale_floor", "adaptive_rate", "scale_concentration", "scale_level", "scale_interval", "scale_divergence"]


def _tape(slot, n, seed, rate=None, hours=12.0, ndec=3):
    r = np.random.default_rng(seed)
    if rate is not None:
        t = np.cumsum(r.exponential(1000.0 / rate, int(rate * hours * 3600 * 1.2)))
        t = t[t < hours * H]
    else:
        t = np.sort(r.uniform(0, hours * H, n))
    return slot + np.round(t, ndec)


def _source(slots=(-DAY_MS, 0.0), n=40000, rate=None, ties=False):
    tt = np.concatenate([_tape(s, n, 7 + int(abs(s) / DAY_MS), rate) for s in slots])
    if ties:
        tt = np.sort(np.concatenate([tt, tt[::7]]))                  # every 7th print is doubled: identical stamps
    z = np.zeros(0)
    tr = {"t": tt, "price": 5.0 + 0 * tt, "size": np.ones(tt.size, np.int64)}
    qu = {"t": z, "bid": z, "ask": z, "bsz": z.astype(np.int64), "asz": z.astype(np.int64)}
    return Source(tr, qu, list(slots)), tt


def _grid(lo=0.3, hi=11.6, n=300, seed=1):
    return np.sort(np.random.default_rng(seed).uniform(lo * H, hi * H, n))


def _binned_ref(rows, grid, lag, scale):
    """Same lattice as the helper: bins of scale/16 from the session's 04:00, the field at the last bin edge at or before u, kernel
    taps at bin midpoints, bins strictly before the edge, four widths of history required."""
    dt = scale / F.HG_SIGMA
    u = np.asarray(grid) - lag
    ss = np.floor(u / DAY_MS) * DAY_MS
    k = np.floor((u - ss) / dt).astype(np.int64)
    out = {"S0": np.zeros(u.size), "S2": np.zeros(u.size), "Sh": np.zeros(u.size), "ok": np.zeros(u.size, bool)}
    for i in range(u.size):
        r = rows[(rows >= ss[i]) & (rows < ss[i] + DAY_MS)]
        j = np.floor((r - ss[i]) / dt).astype(np.int64)
        m = k[i] - 1 - j
        sel = (m >= 0) & (m < F._HG_Z.size)
        out["S0"][i] = F._HG_K0[m[sel]].sum()
        out["S2"][i] = F._HG_K2[m[sel]].sum()
        out["Sh"][i] = F._HG_KH[m[sel]].sum()
        out["ok"][i] = k[i] * dt > F.HG_TRUNC * scale
    return out


def _exact_ref(rows, grid, lag, scale):
    dt = scale / F.HG_SIGMA
    u = np.asarray(grid) - lag
    ss = np.floor(u / DAY_MS) * DAY_MS
    e = ss + np.floor((u - ss) / dt) * dt
    s0, s2, sh = np.zeros(u.size), np.zeros(u.size), np.zeros(u.size)
    for i in range(u.size):
        z = (e[i] - rows[(rows < e[i]) & (rows >= e[i] - F.HG_TRUNC * scale)]) / scale
        w = np.exp(-0.5 * z * z)
        s0[i], s2[i], sh[i] = w.sum(), (w * z * z).sum(), (w * w).sum()
    return s0, s2, sh


@pytest.mark.parametrize("lag", [0.0, 2500.0])
@pytest.mark.parametrize("scale", [2300.0, 31700.0])
def test_kernel_helpers_match_a_binned_reference_exactly_and_the_unbinned_kernel_closely(lag, scale):
    src, tt = _source(rate=1.0)
    T = src.feed(None, lag).trades
    g = _grid()
    rows = np.unique(tt)
    ref = _binned_ref(rows, g, lag, scale)
    norm = F.HG_NORM * scale
    got = T.kernel_rate(g, scale, where="distinct", min_neff=0)
    np.testing.assert_allclose(got[ref["ok"] & (ref["S0"] > 0)], (ref["S0"] / norm * S)[ref["ok"] & (ref["S0"] > 0)], rtol=1e-9)
    good = ref["ok"] & (ref["S0"] > 0)
    conc = T.kernel_concentration(g, scale, where="distinct", min_neff=0)
    np.testing.assert_allclose(conc[good], (ref["S2"] / ref["S0"] - 1)[good], rtol=1e-9, atol=1e-12)
    neff = T.kernel_neff(g, scale, where="distinct")
    np.testing.assert_allclose(neff[good], (ref["S0"] ** 2 / ref["Sh"])[good], rtol=1e-9)
    assert np.isnan(got[~ref["ok"]]).all()                                 # four widths of history first
    s0, s2, sh = _exact_ref(rows, g, lag, scale)                            # the same value computed without binning
    np.testing.assert_allclose(ref["S0"][good], s0[good], rtol=0.06)       # quantisation of each print's lag to a bin: a few percent at worst
    np.testing.assert_allclose((ref["S2"] / ref["S0"])[good], (s2 / s0)[good], atol=0.12)


def test_interval_channel_matches_a_reference_and_blanking_follows_n_eff():
    src, tt = _source(rate=2.0, ties=True)
    T = src.feed(None, 0.0).trades
    g, scale = _grid(), 8000.0
    m = T.kernel_mean(g, scale, "log_gap", min_neff=0)
    lg = np.asarray(T.col("log_gap"))
    fin = np.isfinite(lg)
    rows, x = np.asarray(T.t)[fin], lg[fin]
    dt = scale / F.HG_SIGMA
    for i in range(0, g.size, 17):
        ss = math.floor(g[i] / DAY_MS) * DAY_MS
        k = int(np.floor((g[i] - ss) / dt))
        j = np.floor((rows - ss) / dt).astype(np.int64)
        mm = k - 1 - j
        sel = (rows >= ss) & (mm >= 0) & (mm < F._HG_Z.size)
        w = F._HG_K0[mm[sel]]
        if k * dt > F.HG_TRUNC * scale and w.sum() > 0:
            assert math.isclose(m[i], (w * x[sel]).sum() / w.sum(), rel_tol=1e-9, abs_tol=1e-12)
    blanked, open_ = T.kernel_rate(g, scale, where="distinct", min_neff=8.0), T.kernel_rate(g, scale, where="distinct", min_neff=0)
    n = T.kernel_neff(g, scale, where="distinct")
    assert np.array_equal(np.isfinite(blanked), np.isfinite(open_) & (n >= 8.0))


def test_a_poisson_tape_gives_zero_divergence_and_the_concentration_bound_holds():
    """For a Poisson process D = m + ln(rate)/ln10 + gamma/ln10 is 0 at every scale (the identity the research tests)."""
    src, _ = _source(slots=(0.0,), rate=3.0, ties=False)
    T = src.feed(None, 0.0).trades
    g = _grid(1.0, 11.5, 600)
    for scale in (10_000.0, 60_000.0):
        m = T.kernel_mean(g, scale, "log_gap")
        lam = T.kernel_rate(g, scale, where="distinct", per_ms=S)
        D = m + np.log(lam) / F.LN10 + F.EULER_GAMMA / F.LN10
        assert abs(np.nanmedian(D)) < 0.06 and np.isfinite(D).sum() > 500
        c = T.kernel_concentration(g, scale, where="distinct", min_neff=0)
        assert np.nanmin(c) >= -1.0 - 1e-12                                   # E[z^2] >= 0: it saturates


@pytest.mark.parametrize("where", [None, "distinct"])
def test_cut_physical_cut_and_other_sessions_change_nothing(where):
    full, tt = _source(rate=1.0, ties=True)
    cut = 6.2 * H
    g = _grid(0.3, 6.0, 250)
    lag = 1500.0
    fns = (lambda T: T.kernel_rate(g, 4000.0, where=where), lambda T: T.kernel_concentration(g, 4000.0, where=where),
           lambda T: T.kernel_neff(g, 4000.0, where=where), lambda T: T.kernel_mean(g, 4000.0, "log_gap"),
           lambda T: T.adaptive_rate(g, 15, where=where), lambda T: T.kernel_rate_quantile(g, 4000.0, 0.9, 120_000.0, where=where))
    whole = [f(full.feed(None, lag).trades) for f in fns]
    as_of = [f(full.feed(cut, lag).trades) for f in fns]
    keep = tt <= cut
    z = np.zeros(0)
    phys = Source({"t": tt[keep], "price": 5 + 0 * tt[keep], "size": np.ones(int(keep.sum()), np.int64)},
                  {"t": z, "bid": z, "ask": z, "bsz": z.astype(np.int64), "asz": z.astype(np.int64)}, [-DAY_MS, 0.0])
    cutp = [f(phys.feed(cut, lag).trades) for f in fns]
    for a, b, c in zip(whole, as_of, cutp):
        assert np.array_equal(a, b, equal_nan=True) and np.array_equal(a, c, equal_nan=True)
    # a session is bitwise the same with or without the one before it (slot 0 only, the same rows)
    k0 = tt >= 0
    one = Source({"t": tt[k0], "price": 5 + 0 * tt[k0], "size": np.ones(int(k0.sum()), np.int64)},
                 {"t": z, "bid": z, "ask": z, "bsz": z.astype(np.int64), "asz": z.astype(np.int64)}, [0.0])
    g0 = _grid(0.3, 11.6, 250)
    for f in (lambda T: T.kernel_rate(g0, 4000.0, where=where), lambda T: T.kernel_concentration(g0, 4000.0, where=where),
              lambda T: T.kernel_mean(g0, 4000.0, "log_gap"), lambda T: T.adaptive_rate(g0, 15, where=where),
              lambda T: T.kernel_rate_quantile(g0, 4000.0, 0.9, 120_000.0, where=where)):
        assert np.array_equal(f(full.feed(None, lag).trades), f(one.feed(None, lag).trades), equal_nan=True)


def test_adaptive_rate_matches_a_loop_and_never_reaches_before_04_00():
    src, tt = _source(rate=0.5, ties=True)
    T = src.feed(None, 2000.0).trades
    g = np.concatenate([_grid(0.0, 11.9, 200), [-DAY_MS + 100.0, 0.0, 1.0, 5.0]])
    got = T.adaptive_rate(g, 10, where="distinct")
    d = np.asarray(T.col("distinct")).astype(bool)
    vt = np.asarray(T.t)[d]
    for gi, v in zip(g, got):
        u = gi - 2000.0
        ss = math.floor(u / DAY_MS) * DAY_MS
        i = np.searchsorted(vt, u, "right")
        if i >= 10 and vt[i - 10] >= ss and u > vt[i - 10]:
            assert math.isclose(v, 10 / (u - vt[i - 10]) * 1000.0, rel_tol=1e-12)
        else:
            assert np.isnan(v)
    plain = T.adaptive_rate(g, 10)                                           # without the collapse: ties count as prints
    assert np.isfinite(plain).sum() >= np.isfinite(got).sum() - 3


def test_tie_collapse_columns_match_a_loop():
    src, tt = _source(rate=40.0, ties=True, slots=(0.0, DAY_MS))
    T = src.feed(None, 0.0).trades
    t = np.asarray(T.t)
    d0 = np.asarray(T.col("distinct")).astype(bool)
    assert d0[0] and np.array_equal(d0[1:], t[1:] != t[:-1])
    for sfx, tol in (("_1ms", 1.0), ("_10ms", 10.0), ("_100ms", 100.0)):
        kept, last, slot = [], None, None
        for i in np.flatnonzero(d0):
            s = math.floor(t[i] / DAY_MS)
            if last is None or s != slot or t[i] - last >= tol:
                kept.append(i)
                last, slot = t[i], s
        assert np.array_equal(np.flatnonzero(np.asarray(T.col("distinct" + sfx)).astype(bool)), kept), sfx
    lg = np.asarray(T.col("log_gap_10ms"))
    k = np.flatnonzero(np.asarray(T.col("distinct_10ms")).astype(bool))
    same = np.floor(t[k][1:] / DAY_MS) == np.floor(t[k][:-1] / DAY_MS)
    np.testing.assert_allclose(lg[k[1:][same]], np.log10(np.diff(t[k])[same] / 1000.0))
    assert np.isnan(lg[k[0]]) and np.isnan(lg[~np.isin(np.arange(t.size), k)]).all()
    assert np.isnan(lg[k[1:][~same]]).all()                                  # no gap across the session boundary


def test_trailing_quantile_matches_a_reference_built_from_kernel_rate():
    src, _ = _source(slots=(0.0,), rate=2.0)
    T = src.feed(None, 0.0).trades
    scale, look, q = 5000.0, 300_000.0, 0.9
    dt = scale / F.HG_SIGMA
    step = max(1, int(round(look / dt / 60.0)))
    w = max(2, int(math.ceil(look / (step * dt))))
    g = _grid(1.0, 11.0, 80)
    got = T.kernel_rate_quantile(g, scale, q, look, where="distinct")
    for gi, v in zip(g, got):
        k = int(np.floor(gi / dt))
        jh = max((k - 1) // step, 0)
        js = np.arange(max(jh - w + 1, 0), jh + 1)
        series = T.kernel_rate(js * step * dt + dt / 2, scale, where="distinct")       # the field at lattice edge j * step
        series = series[np.isfinite(series)]
        want = np.quantile(series, q) if series.size >= 30 else np.nan
        assert (np.isnan(v) and np.isnan(want)) or math.isclose(v, want, rel_tol=1e-9), (gi, v, want)
    assert np.isfinite(got).sum() > 40


def test_bad_arguments_are_refused():
    T = _source(slots=(0.0,), rate=1.0)[0].feed(None, 0.0).trades
    g = _grid(1, 2, 5)
    for bad in (100.0, 10 * 3600 * 1000.0):
        with pytest.raises(ValueError):
            T.kernel_rate(g, bad)
    with pytest.raises(ValueError):
        T.adaptive_rate(g, 1)
    with pytest.raises(ValueError):
        T.kernel_rate_quantile(g, 5000.0, q=1.0)
    with pytest.raises(KeyError):
        T.kernel_mean(g, 5000.0, "not_a_column")


def test_the_scale_space_plugins_pass_their_self_test():
    inds = {i.id: i for i in I.all_indicators()}
    assert not I.errors(), I.errors()
    for k in IDS:
        assert k in inds and inds[k].category == "Scale-space", k
        fails, _ = ST.check(inds[k])
        assert not fails, (k, fails)


def test_http_runs_every_scale_space_plugin_over_two_sessions():
    from aiohttp.test_utils import TestClient, TestServer
    from Terminal.replay_terminal.server import make_app
    TK, DATE = "ABOS", "2023-05-05"

    async def body():
        async with TestClient(TestServer(make_app())) as cl:
            for k in IDS:
                r = await (await cl.get(f"/api/indicator?id={k}&ticker={TK}&date={DATE}&t0={-4 * H}&t1={DAY_MS}&n=300&verify=1")).json()
                assert "error" not in r, (k, r)
                assert r["peek_free"] is True and len(r["sessions"]) == 2 and r["lines"], k
    asyncio.run(body())
