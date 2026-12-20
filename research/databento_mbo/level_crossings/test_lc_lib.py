"""Tests for lc_lib against plain-loop references (run: .venv/Scripts/python.exe -m pytest research/databento_mbo/level_crossings/test_lc_lib.py -q).

1. size_at / flows / sweep_state / sweep_band agree with a naive replay of the level log (apply events while the running-max time <= t).
2. The round-price ladder equals indicators/_mbo.py STEPS.
3. first_contact / resolve give the hand-computed class on a synthetic tape (first passage from the contact mid, 1 s lattice, hold, retest).
4. The 2025 and 2024 guards refuse.
"""
import math
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, "E:/Trading Research")
sys.path.insert(0, os.path.dirname(__file__))
import lc_lib as L  # noqa: E402


@pytest.fixture(scope="module")
def day():
    from Terminal.replay_terminal import indicators as I
    from Terminal.replay_terminal.day_store import DayStore, session_window
    from Terminal.replay_terminal.mbo_store import MboStore
    return L.Day("POLA", "2021-01-25", DayStore(), MboStore(), I, session_window)


def naive_state(D, t):
    sz = np.zeros(D.NK, np.int64)
    cn = np.zeros(D.NK, np.int64)
    for i in range(D.ev_ms.size):
        if D.ev_ms[i] > t:
            break
        sz[D.EK[i]] = D.ES[i]
        cn[D.EK[i]] = D.EN[i]
    return sz, cn


def test_size_at_and_sweeps_match_naive(day):
    D = day
    rng = np.random.default_rng(1)
    ts = np.sort(rng.uniform(3.0 * L.H, 11.0 * L.H, 6))
    occ_levels = np.unique(D.EK[(D.ES > 0)] // 2)
    lev = rng.choice(occ_levels, 6)
    for side in (0, 1):
        sa, na = D.size_at(lev, np.full(6, side), ts)
        for i in range(6):
            sz, cn = naive_state(D, ts[i])
            assert sa[i] == sz[2 * lev[i] + side] and na[i] == cn[2 * lev[i] + side]
    # sweep_state aggregates for an ask level
    P = D.px[lev]
    m = np.full(6, float(np.median(D.px[occ_levels])))
    out = np.zeros((6, 13))
    L.sweep_state(D.ev_ms, D.EK, D.ES, D.EN, D.NK, D.px, ts, P, lev.astype(np.int64), np.ones(6, np.int64), m, np.full(6, 0.01), np.full(6, 1e9), np.full(6, 0.01), out)
    for i in range(6):
        sz, cn = naive_state(D, ts[i])
        assert out[i, 0] == sz[2 * lev[i] + 1] and out[i, 1] == cn[2 * lev[i] + 1]
        sel = (D.px >= m[i] - 1e-9) & (D.px <= m[i] * 1.02 + 1e-9)
        assert abs(out[i, 3] - float((sz[2 * np.flatnonzero(sel) + 1] * D.px[sel]).sum())) < 1e-6 * (1 + out[i, 3])
        sel1 = (D.px >= m[i] - 1e-9) & (D.px <= m[i] * 1.01 + 1e-9)
        assert abs(out[i, 2] - float((sz[2 * np.flatnonzero(sel1) + 1] * D.px[sel1]).sum())) < 1e-6 * (1 + out[i, 2])
        opp = (D.px >= m[i] * 0.99 - 1e-9) & (D.px <= m[i] + 1e-9)
        assert abs(out[i, 9] - float((sz[2 * np.flatnonzero(opp)] * D.px[opp]).sum())) < 1e-6 * (1 + out[i, 9])
    # sweep_band: the top level by $ in a range
    lo, hi = np.searchsorted(D.px, 20.0), np.searchsorted(D.px, 30.0, side="right")
    o_idx = np.full((6, 2), -1, np.int64)
    o_usd = np.zeros((6, 2))
    L.sweep_band(D.ev_ms, D.EK, D.ES, D.NK, D.px, ts, np.full(6, lo, np.int64), np.full(6, hi, np.int64), np.ones(6, np.int64), np.full(6, 0.01), o_idx, o_usd)
    for i in range(6):
        sz, _ = naive_state(D, ts[i])
        v = sz[2 * np.arange(lo, hi) + 1] * D.px[lo:hi]
        assert abs(o_usd[i, 0] - v.max()) < 1e-6 * (1 + v.max())
        if o_idx[i, 1] >= 0:
            assert abs(D.px[o_idx[i, 1]] - D.px[o_idx[i, 0]]) >= 0.0299


def test_flows_match_naive(day):
    D = day
    rng = np.random.default_rng(2)
    occ = np.unique(D.EK[D.ES > 0])
    keys = rng.choice(occ, 8)
    t0 = rng.uniform(3.0 * L.H, 10.0 * L.H, 8)
    t1 = t0 + rng.uniform(1000, 60000, 8)
    us = lambda t: np.round(t * 1e3).astype(np.int64) + L.OFF_US
    fo = L.flows(D.comp, D.ES_s, D.EK_s, keys.astype(np.int64), us(t0), us(t1))
    for i in range(8):
        prev = 0.0
        dec = inc = 0.0
        mn = None
        # naive over the key's events in log order
        idx = np.flatnonzero(D.EK == keys[i])
        started = False
        for j in idx:
            t = round(D.ev_ms[j] * 1e3) / 1e3
            if t <= round(t0[i] * 1e3) / 1e3:
                prev = float(D.ES[j])
            elif t <= round(t1[i] * 1e3) / 1e3:
                if not started:
                    mn = prev
                    started = True
                s = float(D.ES[j])
                if s < prev:
                    dec += prev - s
                else:
                    inc += s - prev
                mn = min(mn, s)
                prev = s
        assert abs(fo[i, 0] - dec) < 1e-9 and abs(fo[i, 1] - inc) < 1e-9


def test_round_ladder_equals_mbo_steps():
    from Terminal.replay_terminal.indicators import _mbo as MB
    assert np.array_equal(L.STEPS, MB.STEPS)
    assert L.is_round(np.array([5.5, 5.25, 95.0, 94.0, 27.0, 0.05, 0.075])).tolist() == [True, False, True, False, True, True, False]


def _tape(mids, asks, bids):
    n = len(mids)
    return (np.arange(n, dtype=np.float64) * 1000.0, np.array(bids, float), np.array(asks, float), np.array(mids, float))


def test_contact_and_first_passage_synthetic():
    # 100 s of 1 Hz quotes; spread 0.02; mid drifts 100.00 -> 100.50 linearly for 50 s, then falls back
    t = np.arange(0, 120) * 1000.0
    mid = np.where(t <= 50_000, 100.0 + 0.01 * (t / 1000.0), 100.5 - 0.01 * ((t - 50_000) / 1000.0))
    bid, ask = mid - 0.01, mid + 0.01
    # ask level at 100.20: first lattice second with ask >= 100.20 is k = 19 (mid 100.19, ask 100.20)
    k = L.first_contact(t, bid, ask, 0.0, 100, 100.20, 1)
    assert k == 19
    out = np.zeros(14)
    u = 0.001                                   # 0.1% ; break at +0.5u = +0.05%: mid >= ~100.19*1.0005
    L.resolve(t, mid, bid, ask, 19_000.0, 100.20, u, 1, 0.5, 0.5, 100, 10, 0.25, np.array([10.0, 60.0, 300.0]), out)
    assert out[0] == 0                          # break, held
    assert abs(out[1] - 6000.0) < 1.0           # break level 100.19*exp(0.0005) = 100.2401; the mid rises 0.01/s: first lattice second above it is k = 6
    # a falling tape from the contact: reject
    mid2 = np.where(t <= 19_000, 100.0 + 0.01 * (t / 1000.0), 100.19 - 0.01 * ((t - 19_000) / 1000.0))
    out2 = np.zeros(14)
    L.resolve(t, mid2, mid2 - 0.01, mid2 + 0.01, 19_000.0, 100.20, u, 1, 0.5, 0.5, 100, 10, 0.25, np.array([10.0, 60.0, 300.0]), out2)
    assert out2[0] == 2
    # flat tape after contact: stall (needs data beyond the window)
    t3 = np.arange(0, 500) * 1000.0
    mid3 = np.where(t3 <= 19_000, 100.0 + 0.01 * (t3 / 1000.0), 100.19)
    out3 = np.zeros(14)
    L.resolve(t3, mid3, mid3 - 0.01, mid3 + 0.01, 19_000.0, 100.20, u, 1, 0.5, 0.5, 300, 10, 0.25, np.array([10.0, 60.0, 300.0]), out3)
    assert out3[0] == 3
    # bid side mirror: price falls to a bid level 99.80: contact when bid <= 99.80
    midd = 100.0 - 0.01 * (t / 1000.0)
    kb = L.first_contact(t, midd - 0.01, midd + 0.01, 0.0, 100, 99.80, 0)
    assert kb == 19


def test_sweep_path_matches_naive(day):
    D = day
    rng = np.random.default_rng(3)
    ts = np.sort(rng.uniform(3.0 * L.H, 11.0 * L.H, 5))
    out = np.zeros(5)
    qa, qb = np.full(5, 20.0), np.full(5, 26.0)
    L.sweep_path(D.ev_ms, D.EK, D.ES, D.NK, D.px, ts, qa, qb, np.ones(5, np.int64), out)
    for i in range(5):
        sz, _ = naive_state(D, ts[i])
        sel = (D.px >= 20.0 - 1e-9) & (D.px <= 26.0 + 1e-9)
        assert abs(out[i] - float((sz[2 * np.flatnonzero(sel) + 1] * D.px[sel]).sum())) < 1e-6 * (1 + out[i])


def test_guards():
    D = None
    with pytest.raises(PermissionError):
        L.event_rows("X", "2025-03-03", None, None, None, None)
    os.environ.pop("LC_ALLOW_2024", None)
    with pytest.raises(PermissionError):
        L.event_rows("X", "2024-03-03", None, None, None, None)
