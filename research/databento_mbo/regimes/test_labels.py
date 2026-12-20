"""Quick tests of the regime labels: boundary behaviour of each axis and causality (a label at time t is identical when data after t is removed).
    PYTHONPATH=E:/Trading Research .venv/Scripts/python.exe -m pytest research/databento_mbo/regimes/test_labels.py -q
"""
import numpy as np
import pandas as pd
import pytest

from research.databento_mbo.regimes import labels as LB

NS = 10**9
H = 3600.0
T04 = 1_600_000_000 * NS


def _L(fn, x):
    out = fn(np.asarray(x, dtype=float))
    return list(out[0] if isinstance(out, tuple) else out)


# ------------------------------------------------------------------------------------------------ boundaries
def test_r1_boundaries():
    s = [-1, 0, 5.5 * H - 1e-6, 5.5 * H, 6 * H - 1e-6, 6 * H, 11 * H - 1e-6, 11 * H, 12 * H - 1e-6, 12 * H]
    assert _L(LB.r1_phase, s) == [None, "pre", "pre", "open", "open", "mid", "mid", "late", "late", None]


def test_r2_boundaries_and_tau_never_used_early():
    tau = T04 + 1000 * NS
    t = np.array([tau - 1, tau, tau + 5 * 60 * NS - 1, tau + 5 * 60 * NS, tau + 30 * 60 * NS, tau + 120 * 60 * NS - 1, tau + 120 * 60 * NS], dtype=np.int64)
    lab, why = LB.r2_since_tau(t, tau)
    assert list(lab) == [None, "<5m", "<5m", "5-30m", "30-120m", "30-120m", ">=120m"]
    assert why[0] == "before_tau" and why[1] == ""
    lab2, why2 = LB.r2_since_tau(t, None)
    assert all(x is None for x in lab2) and set(why2) == {"no_tau"}


def test_r3_boundaries():
    m = [np.nan, 0, 0.5, 1.999, 2, 4.999, 5, 9.99, 10, 19.99, 20, 400]
    assert _L(LB.r3_price, m) == [None, None, "<2", "<2", "2-5", "2-5", "5-10", "5-10", "10-20", "10-20", ">=20", ">=20"]


def test_static_axes():
    assert list(LB.r4_momentum(["30-50", "50-100", "100+", "x"])) == ["30-50", "50-100", "100+", None]
    assert list(LB.r5_year(["2020-05-01", "2023-12-31", "2024-01-02"])) == ["2020", "2023", None]
    assert list(LB.r7_venue(["XNAS", "other", None])) == ["XNAS primary", "other primary", None]
    assert list(LB.r10a_first_seen([True, False, None])) == ["first-seen ticker", "repeat ticker", None]
    assert list(LB.r10b_eth([True, False, None])) == ["ETH-dominant t0", "not ETH-dominant", None]


def test_r6_cut_boundaries():
    assert list(LB.r6_attention([np.nan, 0, 5, 6, 10, 11], (5.0, 10.0))) == [None, "low", "low", "mid", "mid", "high"]


def test_expanding_tercile_boundaries_and_min_history():
    gt = np.arange(1, 91, dtype=float)                      # history times 1..90, values 1..90
    gv = gt.copy()
    q = np.array([91.0])
    f = lambda x: int(LB.expanding_tercile(gt, gv, q, np.array([x]), 60)[0])
    assert f(29.5) == 0                                     # less = 29 -> p = 29/90 < 1/3
    assert f(30.5) == 1                                     # less = 30 -> p = 1/3 exactly -> mid
    assert f(60.5) == 2                                     # less = 60 -> p = 2/3 exactly -> high
    assert f(59.5) == 1
    assert f(np.nan) == -2
    # mid-rank with ties: all equal -> p = 0.5 -> mid
    assert int(LB.expanding_tercile(gt, np.ones(90), q, np.array([1.0]), 60)[0]) == 1
    # history strictly before the query time, and a minimum of 60 finite values
    assert int(LB.expanding_tercile(gt, gv, np.array([60.0]), np.array([5.0]), 60)[0]) == -1       # only 59 points are < 60
    assert int(LB.expanding_tercile(gt, gv, np.array([61.0]), np.array([5.0]), 60)[0]) == 0         # 60 points: allowed
    gvn = gv.copy(); gvn[:40] = np.nan
    assert int(LB.expanding_tercile(gt, gvn, np.array([91.0]), np.array([5.0]), 60)[0]) == -1       # NaN history does not count


def test_expanding_tercile_is_causal():
    rng = np.random.default_rng(1)
    gt = np.arange(1, 501, dtype=float); gv = rng.normal(size=500)
    qt = np.array([200.5, 350.0]); qv = np.array([0.3, -0.2])
    full = LB.expanding_tercile(gt, gv, qt, qv, 60)
    gv2 = gv.copy(); gv2[gt >= 350.0] = 1e6                  # change every history value at or after the latest query
    assert list(LB.expanding_tercile(gt, gv2, qt, qv, 60)) == list(full)


def test_halt_codes_boundaries_and_known_time():
    s, e, k = 1000 * NS, 1300 * NS, 1010 * NS
    h = np.array([[s, e, k]], dtype=np.int64)
    t = np.array([k - 1, k, s, s + 1, e, e + 1, e + 300 * NS, e + 300 * NS + 1], dtype=np.int64)
    # a halt counts from its known time k (inside also needs t > s: the Terminal's Warp.inside rule); within 5 min after: e < t <= e + 300 s; then 'earlier halt'.
    # t = s and t = s + 1 ns sit before k, so the halt is not yet knowable there.
    assert list(LB.halt_codes(t, h)) == [0, 3, 0, 0, 3, 2, 2, 1]
    c, d = LB.r9_labels(t, h)
    assert d[1] == "halt day, not within 5 min of a reopen" and d[5] == "within 5 min after a reopen"
    c2, d2 = LB.r9_labels(t, np.zeros((0, 3), np.int64))
    assert set(d2) == {"no halt that day"} and set(c2) == {"no halt known today"}
    # a later halt (known after t) does not change the label at t
    h2 = np.vstack([h, [3000 * NS, 3300 * NS, 3010 * NS]]).astype(np.int64)
    assert list(LB.halt_codes(t, h2)) == list(LB.halt_codes(t, h))


def test_time_weighted_spread():
    qsec = np.array([0.0, 30.0, 200.0])
    spr = np.array([10.0, 20.0, 99.0])
    cum = LB.tw_setup(qsec, spr)
    v = LB.tw_spread(qsec, spr, cum, np.array([60.0, 100.0, 15.0, 5.0]))
    assert v[0] == pytest.approx(15.0)                      # 30 s at 10 bp then 30 s at 20 bp
    assert v[1] == pytest.approx(20.0)                      # window (40, 100] all 20
    assert np.isnan(v[3])                                   # only 5 s of the window covered (< 50%)
    spr2 = spr.copy(); spr2[2] = 1e6                        # a quote after the query times changes nothing
    assert LB.tw_spread(qsec, spr2, LB.tw_setup(qsec, spr2), np.array([60.0, 100.0]))[0] == pytest.approx(15.0)


# ------------------------------------------------------------------------------------------------ a synthetic day: labels at t are identical with the data after t removed
def _day(seed=7, step_s=2.0, hours=12):
    rng = np.random.default_rng(seed)
    n = int(hours * H / step_s)
    qs = np.arange(1, n + 1) * step_s
    qts = T04 + (qs * NS).astype(np.int64)
    mid = 10.0 * np.exp(np.cumsum(rng.normal(0, 0.0005, n)))
    sp = rng.choice([0.01, 0.02, 0.05], n) * (1 + (qs > 6 * H))
    bid, ask = mid - sp / 2, mid + sp / 2
    trs = np.sort(rng.uniform(1, hours * H, 3000))
    return qts, bid, ask, T04 + (trs * NS).astype(np.int64), np.full(trs.size, 10.0), np.full(trs.size, 100.0)


def _ctx(cut_ns=None, halts=((5000 * NS, 5300 * NS, 5010 * NS),), tau=None, join=(0.0, 3.0 * H * 1e3, 8.0 * H * 1e3)):
    qts, bid, ask, tts, tp, ts_ = _day()
    if cut_ns is not None:
        k, kt = qts <= cut_ns, tts <= cut_ns
        qts, bid, ask, tts, tp, ts_ = qts[k], bid[k], ask[k], tts[kt], tp[kt], ts_[kt]
        join = [j for j in join if T04 + j * 1e6 <= cut_ns]
        halts = [h for h in halts if h[2] <= cut_ns]
    tau = T04 + int(5.0 * H * NS) if tau is None else tau
    return LB.DayCtx("TST", "2022-03-01", T04, qts, bid, ask, tts, tp, ts_, np.array(halts, dtype=np.int64).reshape(-1, 3), tau, list(join), ["A"] * len(join))


def test_dayctx_labels_causal_when_data_after_t_removed():
    full = _ctx()
    tq = np.array([T04 + int(x * NS) for x in (3000.0, 6000.5, 19000.0, 27000.25, 36000.0)], dtype=np.int64)
    mid = np.full(tq.size, 10.0)
    L = full.labels(tq, mid)
    for i, t in enumerate(tq):
        cut = _ctx(cut_ns=int(t))
        Li = cut.labels(tq[i:i + 1], mid[i:i + 1])
        for c in L.columns:
            a, b = L[c].iloc[i], Li[c].iloc[0]
            same = (a == b) or (isinstance(a, float) and np.isnan(a) and np.isnan(b))
            assert same or (isinstance(a, float) and a == pytest.approx(b, rel=1e-9)), (c, a, b, t)


def test_dayctx_values_and_other_name_count():
    c = _ctx()
    t = np.array([T04 + int(x * NS) for x in (2.0 * H, 3.0 * H, 3.0 * H + 1, 9.0 * H)], dtype=np.int64)
    assert list(c.n_names(t)) == [1.0, 2.0, 2.0, 3.0]       # names joined by t (own ticker excluded upstream); join at exactly t counts (Market: uu >= join_ms)
    L = c.labels(t, np.full(4, 10.0))
    assert list(L["r2_since_tau"]) == [None, None, None, ">=120m"]       # tau = 05:00 + 04:00 = 09:00; t = 13:00 is 240 min after it
    assert L["r1_phase"].iloc[3] == "mid"


def test_own_ticker_excluded_from_names():
    c = LB.DayCtx("SELF", "2022-03-01", T04, *_day()[:3], *_day()[3:], np.zeros((0, 3), np.int64), None, [0.0, 0.0], ["SELF", "OTHER"])
    assert list(c.n_names(np.array([T04 + NS], dtype=np.int64))) == [1.0]
    L = c.labels(np.array([T04 + NS], dtype=np.int64), np.array([5.0]))
    assert L["r2_since_tau"].iloc[0] is None and L["why_r2"].iloc[0] == "no_tau"


def test_sigma_equals_resting_orders_estimator():
    """The label's sigma is the resting-orders study's own build.grid_arrays output (same function, 300 s, >= 60 changes)."""
    from research.databento_mbo.resting_orders import build as B
    qts, bid, ask, tts, tp, ts_ = _day()
    c = _ctx()
    mid = (bid + ask) / 2
    spr = (ask - bid) / mid * 1e4
    gu, _, gsig, _, _, _, _ = B.grid_arrays(T04, qts, mid, spr, tts, np.cumsum(tp * ts_), 10, 12 * 3600, 300)
    got = c.sigma_at(gu)
    ok = np.isfinite(gsig)
    assert ok.sum() > 100 and np.allclose(got[ok], gsig[ok]) and np.isfinite(got[ok]).all()
