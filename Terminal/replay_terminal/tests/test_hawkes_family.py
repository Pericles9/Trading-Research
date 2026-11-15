"""The hawkes-ofi-impact indicators (Hawkes family, setup filter, LULD proximity, inflection metrics, EPG flips, POC distance): ports checked against the research
code where it is importable, against brute force and against known truths where it is not."""
import sys
from pathlib import Path

import numpy as np
import pytest

from Terminal.replay_terminal import indicators as I
from Terminal.replay_terminal.indicators import _hawkes as hk
from Terminal.replay_terminal.indicators import _selftest as ST
from Terminal.replay_terminal.indicators._feed import H

LIB = Path(__file__).resolve().parents[3] / "hawkes-ofi-impact"


def _lib():
    """The research modules (core.hawkes.*), or skip: they live in a separate read-only repo."""
    if not LIB.exists():
        pytest.skip("hawkes-ofi-impact is not on disk")
    sys.path.insert(0, str(LIB))
    try:
        from core.hawkes import ekf, engine, forgetting, regime      # noqa: PLC0415
    except Exception as e:                                           # noqa: BLE001
        pytest.skip(f"the research code does not import here: {e}")
    finally:
        sys.path.remove(str(LIB))
    return ekf, engine, forgetting, regime


def _clustered(seed=3, horizon=1500.0):
    rng = np.random.default_rng(seed)
    t, cur = [], 0.0
    while cur < horizon:
        cur += rng.exponential(2.0)
        t.append(cur)
        t += list(cur + rng.exponential(10.0, rng.poisson(0.5)))
    return np.unique(np.round(np.sort(np.array(t)), 6))


def _hawkes_sim(mu, n, beta=0.1, size=4000, seed=1):
    """Self-exciting arrivals by cluster representation: Poisson(mu) immigrants, each with Poisson(n) children at Exp(beta) delays, recursively."""
    rng = np.random.default_rng(seed)
    horizon = size / (mu / (1 - n))
    gen = list(np.sort(rng.uniform(0, horizon, rng.poisson(mu * horizon))))
    out, frontier = list(gen), gen
    while frontier:
        nxt = []
        for x in frontier:
            nxt += list(x + rng.exponential(1.0 / beta, rng.poisson(n)))
        frontier = [x for x in nxt if x < horizon]
        out += frontier
    return np.unique(np.sort(np.array(out)))


# ---------------------------------------------------------------- the per-print kernels
def test_compiled_and_python_kernels_agree():
    ta = _clustered()
    n = ta.size
    for snyder in (False, True):
        for adaptive in (False, True):
            a = [np.zeros(n) for _ in range(5)]
            b = [np.zeros(n) for _ in range(5)]
            args = (ta, 0.6, 0.01, 0.1, snyder, adaptive, 0.1, 0.99, np.full(n, 0.6), np.full(n, 0.015))
            hk._engine_py(*args, *a)
            hk._kernels()["engine"](*args, *b)
            for x, y in zip(a, b):
                assert np.allclose(x, y, rtol=1e-9, atol=1e-12)
    keep = np.zeros(n, bool)
    k2 = np.zeros(n, bool)
    hk._dead_py(ta * 1000.0, 5000.0, keep)
    hk._kernels()["dead"](ta * 1000.0, 5000.0, k2)
    assert np.array_equal(keep, k2) and keep[0] and np.all(np.diff(ta[keep]) >= 5.0)


def test_ports_match_the_research_code_exactly():
    ekf, engine, forgetting, _ = _lib()
    ta = _clustered()
    n = ta.size
    sides = np.ones(n, np.int8)                                     # one side only: the research model with the sell half switched off
    for snyder in (False, True):
        o = [np.zeros(n) for _ in range(5)]
        hk._kernels()["engine"](ta, 0.6, 0.01, 0.1, snyder, False, 0.1, 0.99, np.full(n, 0.6), np.full(n, 0.015), *o)
        ref = (ekf.snyder_replay if snyder else ekf.ekf_replay)(ta, 0.6, 0.01, 0.1)
        assert np.allclose(o[0], ref, rtol=1e-12, atol=1e-12)
    bufs = [np.zeros(n) for _ in range(6)]
    engine.hawkes_replay_fixed_beta(ta, sides, 0.015, 0.0, 0.0, 0.0, 0.6, 1e-12, 0.1, 0.99, bufs[0], bufs[1], bufs[2], bufs[3])
    o = [np.zeros(n) for _ in range(5)]
    hk._kernels()["engine"](ta, 0.6, 0.01, 0.1, False, False, 0.1, 0.99, np.full(n, 0.6), np.full(n, 0.015), *o)
    assert np.allclose(o[3], bufs[2], atol=1e-9) and np.allclose(o[4], bufs[3], atol=1e-9)
    ad = [np.zeros(n) for _ in range(6)]
    engine.hawkes_replay(ta, sides, 0.015, 0.0, 0.0, 0.0, 0.6, 1e-12, 0.1, 0.6, 0.99, 0.01, 0.1, *ad)
    o = [np.zeros(n) for _ in range(5)]
    hk._kernels()["engine"](ta, 0.6, 0.01, 0.1, False, True, 0.1, 0.99, np.full(n, 0.6), np.full(n, 0.015), *o)
    assert np.allclose(o[3], ad[2], atol=1e-9) and np.allclose(o[0], ad[4], rtol=1e-12)
    w = ta[-150:]
    lib_ll = forgetting._weighted_log_likelihood(w, np.ones(w.size, np.int8), 0.012, 0.0, 0.5, 1e-12, 0.1, float(w[-1]), 0.99)
    assert hk.window_ll(w, 0.5, 0.012) * w.size == pytest.approx(lib_ll, abs=1e-8)


def test_regime_machine_matches_the_research_state_machine():
    _, _, _, regime = _lib()
    rng = np.random.default_rng(2)
    n = 600
    e = 1 + np.abs(np.cumsum(rng.normal(0, 0.4, n)))
    ed = rng.normal(2, 6, n)
    nb = np.clip(0.5 + np.cumsum(rng.normal(0, 0.05, n)), 0, 1.2)
    sm = regime.RegimeStateMachine()
    ref = np.array([int(sm.update(e[i], ed[i], nb[i], 1.0).state) for i in range(n)])
    out = np.zeros(n, np.int64)
    hk._kernels()["regime"](e, ed, nb, 1.5, 0.9, 1.2, 5.0, out)
    assert np.array_equal(out, ref) and set(np.unique(ref)) >= {0, 1}


# ---------------------------------------------------------------- the fit
def test_fit_recovers_a_known_hawkes_process_and_a_poisson_stream():
    ta = _hawkes_sim(0.3, 0.5)
    mu, al, ll = hk.fit_window(ta[-500:], 0.3)
    assert 0.3 < al / hk.BETA < 0.7 and 0.15 < mu < 0.5 and np.isfinite(ll)
    pois = np.sort(np.random.default_rng(4).uniform(0, 3000, 1500))
    mu2, al2, _ = hk.fit_window(pois[-500:], 0.5)
    assert al2 / hk.BETA < 0.12 and mu2 == pytest.approx(0.5, rel=0.2)


def test_fit_is_the_maximum_of_its_objective():
    sp = pytest.importorskip("scipy.optimize")
    ta = _clustered()[-400:]
    mu, al, _ = hk.fit_window(ta, 0.6)
    rl, w, c0, c1 = hk._pieces(ta, hk.BETA, hk.RHO)

    def nll(x):
        s = np.maximum(x[0] + x[1] * rl, 1e-300)
        return -(np.sum(w * np.log(s)) - x[0] * c0 - x[1] * c1 - hk._penalty(x[1], hk.BETA)[0])
    r = sp.minimize(nll, [0.6, 0.01], method="L-BFGS-B", bounds=[(0.03, 1000), (1e-8, 0.9 * hk.BETA)])
    assert nll([mu, al]) <= r.fun + 1e-7


def test_the_pipeline_without_numba_gives_the_same_arrays():
    tk = np.sort(np.random.default_rng(8).uniform(0, 5e6, 3000)) + 5.76e7
    tk = np.concatenate([tk - 5.76e7, tk])
    fc = {k: dict(hk.config({"params": "fitted"}))[k] for k in hk.FIT_KEYS}
    cfg = dict(hk.config({"params": "fitted"}))
    saved = dict(hk._K)
    try:
        fast = hk.engine_stage(tk, tk, hk.fit_stage(tk, tk, [0.0, 5.76e7], fc), cfg)
        hk._K.clear()
        hk._K.update({"engine": hk._engine_py, "rleft": hk._rleft_py, "regime": hk._regime_py, "dead": hk._dead_py, "fitslot": hk._build_fit(lambda f: f)})
        slow = hk.engine_stage(tk, tk, hk.fit_stage(tk, tk, [0.0, 5.76e7], fc), cfg)
    finally:
        hk._K.clear()
        hk._K.update(saved)
    for k in fast:
        assert np.allclose(fast[k], slow[k], rtol=1e-9, atol=1e-12, equal_nan=True), k


def test_the_compiled_rolling_fit_equals_the_numpy_reference():
    ta = _hawkes_sim(0.3, 0.5, size=3000)
    ta = np.concatenate([ta, ta[-1] + 400.0 + np.sort(np.random.default_rng(6).uniform(0, 600, 400))])         # a clustered stretch, then a Poisson one
    fc = dict(hk.config({"params": "fitted", "refit_n": 40}))
    m = ta.size
    ref = hk.fit_slot_numpy(ta, 0.3, fc)
    mu_o, al_o, nf, mf = np.empty(m), np.empty(m), np.full(m, np.nan), np.full(m, np.nan)
    lls = np.full((4, m), np.nan)
    hk._kernels()["fitslot"](ta, 0.3, 0.3, fc["n0"] * hk.BETA, fc["win"], fc["min_n"], fc["refit_n"], hk.BETA, hk.RHO, np.array(hk.LL_WINDOWS, np.int64),
                             np.empty(fc["win"] + 1), np.empty(fc["win"] + 1), mu_o, al_o, nf, mf, lls)
    assert np.allclose(mu_o, ref[0], rtol=1e-8, atol=1e-10) and np.allclose(al_o, ref[1], atol=1e-9) and np.allclose(nf, ref[2], atol=1e-8, equal_nan=True)
    for k, w in enumerate(hk.LL_WINDOWS):
        assert np.allclose(lls[k], ref[4][w], atol=1e-8, equal_nan=True)


def test_dead_time_merge_and_expansion():
    t = np.array([0.0, 1.0, 5.0, 12.0, 13.0, 40.0])
    keep = hk.keep_mask(t, 10.0)
    assert keep.tolist() == [True, False, False, True, False, True]
    assert hk.keep_mask(t, 0.0).all()
    out = hk.expand({"x": np.array([10.0, 20.0, 30.0])}, keep, np.array([0.0, 12.0, 40.0]))
    assert out["x"].tolist() == [10, 10, 10, 20, 20, 30] and out["tk"].tolist() == [0, 0, 0, 12, 12, 40]


def test_a_baseline_comes_only_from_earlier_sessions():
    t = np.concatenate([np.linspace(0, 5.7e7, 100), 5.76e7 + np.linspace(0, 5.7e7, 300)])
    r = hk.lam_refs(t, [0.0, 5.76e7])
    assert np.isnan(r[0.0]) and r[5.76e7] == pytest.approx(100 / 57_600)
    assert hk.lam_refs(t, [0.0, 5.76e7], override=2.5) == {0.0: 2.5, 5.76e7: 2.5}


# ---------------------------------------------------------------- golden values: the research's _compute_setup_signals on 40 bars
GOLD_O = [4.995, 4.9152, 4.8213, 4.9105, 4.926, 4.9656, 4.9383, 4.8381, 4.9281, 5.0092, 5.0594, 4.9334, 4.9431, 4.968, 5.0011, 4.8993, 4.9638, 4.8792, 4.9036, 4.8255, 4.796, 4.8235, 4.7769, 4.7635, 4.8266, 4.8157, 4.7511, 4.732, 4.7019, 4.664, 4.6059, 4.6188, 4.6127, 4.5684, 4.5689, 4.4832, 4.4316, 4.3614, 4.4401, 4.3448]
GOLD_H = [5.0339, 4.9606, 4.8981, 4.9526, 5.01, 4.9901, 4.9861, 4.9106, 4.9354, 5.0347, 5.0615, 5.0224, 4.9638, 5.0513, 5.0846, 4.9327, 4.9778, 4.8898, 4.9222, 4.8447, 4.8248, 4.8443, 4.8015, 4.7809, 4.8307, 4.9037, 4.7703, 4.7957, 4.7712, 4.6889, 4.6481, 4.6551, 4.6134, 4.619, 4.5942, 4.5619, 4.4695, 4.4426, 4.4531, 4.3725]
GOLD_L = [4.8849, 4.8451, 4.811, 4.89, 4.8837, 4.9235, 4.9363, 4.8207, 4.9069, 5.007, 5.0016, 4.9215, 4.8862, 4.9495, 4.9816, 4.8262, 4.8954, 4.857, 4.8023, 4.7695, 4.7571, 4.7665, 4.7517, 4.7016, 4.7857, 4.7572, 4.6676, 4.6883, 4.6412, 4.609, 4.6046, 4.5389, 4.5928, 4.5481, 4.4784, 4.4515, 4.4214, 4.3503, 4.3959, 4.3082]
GOLD_C = [4.9599, 4.8937, 4.8813, 4.9023, 4.9591, 4.9646, 4.9369, 4.8977, 4.9351, 5.0169, 5.0305, 4.9689, 4.9209, 5.0009, 5.0111, 4.9245, 4.9203, 4.8621, 4.8307, 4.8063, 4.7706, 4.7983, 4.7951, 4.7656, 4.7861, 4.8276, 4.7455, 4.7326, 4.6836, 4.6749, 4.6105, 4.6115, 4.6096, 4.5944, 4.542, 4.5222, 4.4676, 4.3999, 4.4111, 4.3556]
GOLD_V = [16964, 892, 12613, 11359, 7926, 10067, 17692, 12160, 10040, 14726, 14019, 10732, 16658, 11479, 12558, 10089, 12023, 12496, 18041, 5338, 7606, 11275, 7089, 13611, 16585, 4226, 1613, 19812, 10437, 15055, 15326, 19128, 1112, 6231, 19682, 9148, 8233, 5598, 886, 1410]
GOLD_DV = [84131.26, 4373.34, 61230.44, 55901.05, 39208.73, 49900.11, 87773.55, 59166.3, 49408.35, 73937.04, 70537.3, 53358.97, 82040.65, 57399.59, 63205.67, 49228.77, 59352.74, 60898.01, 87719.85, 25660.3, 36439.97, 54180.88, 33861.32, 64533.15, 79744.0, 20413.48, 7611.67, 93948.5, 49118.61, 69989.94, 70903.44, 87931.42, 5118.65, 28560.1, 89283.46, 41227.29, 36599.39, 24611.33, 3920.11, 6119.89]
GOLD_RANGE = [1.0, 1.0, 0.99921094, 0.72124772, 1.0, 0.76551549, 0.58133251, 1.0, 0.33870579, 0.32779226, 0.71307901, 1.0, 0.95438005, 1.0, 1.0, 1.0, 1.0, 0.4198465, 1.0, 0.98092793, 0.89596973, 1.0, 0.66555558, 1.0, 0.61164939, 1.0, 1.0, 1.0, 1.0, 1.0, 0.6227763, 1.0, 0.29867783, 1.0, 1.0, 1.0, 0.72976168, 1.0, 0.88715483, 1.0]
GOLD_VOL = [1.0, 0.17779989, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 0.92876511, 0.35931203, 1.0, 1.0, 1.0, 1.0, 1.0, 0.24998389, 1.0, 1.0, 1.0, 1.0, 1.0, 0.2071974, 0.33425639]
GOLD_THIN = [0.6, 0.0, 0.73789155, 0.78931463, 0.39555612, 0.74764315, 0.89143609, 0.71362583, 0.88883493, 0.92542389, 0.82912189, 0.6236619, 0.81202585, 0.64158186, 0.66766179, 0.57271886, 0.72130597, 0.89207585, 0.72543609, 0.42194372, 0.6342959, 0.71525112, 0.70890139, 0.75713257, 0.88566458, 0.0, 0.0, 0.79540034, 0.5311258, 0.79870741, 0.8911547, 0.76556918, 0.29345137, 0.56657364, 0.77439945, 0.53833912, 0.77501621, 0.37060465, 0.0, 0.0]
GOLD_BODY = [1.0, 1.0, 1.0, 1.0, 1.0, 0.15843178, 0.30060415, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 0.98826274, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 0.25489869, 1.0, 0.76196534, 0.51767381, 0.0538281, 1.0, 1.0, 1.0, 0.62634448, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0]
GOLD_QTILDE = [0.53801117, 0.48421006, 0.52845335, 0.56247078, 0.58552897, 0.58185083, 0.58649002, 0.61975205, 0.63185001, 0.64287884, 0.66627873, 0.6885172, 0.71349139, 0.73164019, 0.74860365, 0.7607365, 0.77682018, 0.77736811, 0.79192027, 0.79293721, 0.80046879, 0.81238523, 0.81402533, 0.79890316, 0.80480409, 0.72432368, 0.65189131, 0.63219038, 0.65434017, 0.68344209, 0.70140991, 0.71448349, 0.68150874, 0.70011678, 0.7239134, 0.73717928, 0.75018209, 0.75318779, 0.67786901, 0.61008211]


# ---------------------------------------------------------------- the indicators on the synthetic tape
SRC = ST.synthetic()
G = np.linspace(5.6 * H, 11 * H, 80)


def _run(i, **p):
    return I.run(I.get(i), SRC, G, p, context=ST.CONTEXT)["lines"]


def test_hawkes_family_is_registered_and_shaped():
    ids = {"kalman_intensity", "event_anchor", "burst_age", "hawkes_excitation", "hawkes_edot", "hawkes_gates", "hawkes_branching", "hawkes_baseline",
           "hawkes_loglik", "hawkes_regime", "setup_filter", "luld_proximity", "arrival_delta", "rv_ratio", "epg_flips", "poc_distance"}
    assert ids <= {i.id for i in I.all_indicators()} and not I.errors()
    k = _run("kalman_intensity")
    assert np.all(k["lam"][np.isfinite(k["lam"])] > 0) and np.isfinite(k["lam"]).sum() > 40
    ref = k["ref"][np.isfinite(k["ref"])]
    assert np.allclose(ref, ref[0])
    e = _run("hawkes_excitation")["e"]
    assert np.nanmin(e) >= 1.0 - 1e-12
    st = _run("hawkes_regime")["state"]
    assert set(np.unique(st[np.isfinite(st)])) <= {0.0, 1.0, 2.0, 3.0}


def test_filter_overshoot_is_capped_for_display_only():
    raw = _run("kalman_intensity", overshoot=True)["lam"]
    cap = _run("kalman_intensity", overshoot=False, dead_ms="10")["lam"]
    assert np.nanmax(cap) <= 100.0 + 1e-9 and np.nanmax(raw) >= np.nanmax(cap)


def test_live_value_between_prints_equals_the_research_value_at_the_next_print():
    feed = SRC.feed(None, 0.0, context=ST.CONTEXT)
    p = I.get("hawkes_excitation").resolve({"dead_ms": "0"})
    S = hk.run(feed, p)
    tr = S["_t"]
    sl = np.floor(tr / 57_600_000.0)
    i = int(np.flatnonzero((sl[1:] == sl[:-1]) & (np.arange(tr.size - 1) > 600) & np.isfinite(S["lam_ref"][1:]))[0]) + 1       # a print with a predecessor in its session and a baseline
    gap_ms = tr[i] - tr[i - 1]
    assert gap_ms > 0
    L = hk.live(feed, np.array([tr[i] - 1e-6]), p, S)
    assert L["e"][0] == pytest.approx(S["e"][i], rel=1e-6)
    cfg = dict(hk.config(p))
    lam_next, _ = hk.ekf_step(S["lam_hat"][i - 1], S["lam_p"][i - 1], gap_ms / 1000.0, (cfg["q_scale"] * S["lam_ref"][i]) ** 2, cfg["c_r"], S["lam_ref"][i])
    assert float(lam_next) == pytest.approx(S["lam_hat"][i], rel=1e-9)


def test_event_anchor_fires_once_and_burst_age_counts_from_it():
    a = _run("event_anchor", k=1.2)
    done = a["anchored"][np.isfinite(a["anchored"])]
    assert done.size and np.all(np.diff(done) >= 0)                  # 0 ... 0 1 ... 1: it never un-fires
    ag = _run("burst_age", k=1.2)["age"]
    v = ag[np.isfinite(ag)]
    assert (v.size == 0 and done.max() == 0) or (np.all(np.diff(v) >= -1e-9) and v.min() >= 0)


def test_gates_are_bounded():
    g = _run("hawkes_gates", k=1.2)
    assert np.nanmax(g["margin"]) <= 1.0 + 1e-12
    pk = g["peak"][np.isfinite(g["peak"])]
    assert pk.size == 0 or (pk.max() <= 1.0 + 1e-12 and pk.min() > 0)


def test_fitted_outputs_are_bounded_and_blank_until_the_first_fit():
    n = _run("hawkes_branching")["n"]
    assert np.all(n[np.isfinite(n)] >= 0) and np.all(n[np.isfinite(n)] <= 0.9 + 1e-9)
    for w in ("25", "200"):
        assert np.isfinite(_run("hawkes_loglik", window=w)["ll"]).any()
    mu = _run("hawkes_baseline")["mu"]
    assert mu[np.isfinite(mu)].min() > 0


# ---------------------------------------------------------------- the setup filter, against the research function
def test_setup_filter_matches_the_research_scores():
    from Terminal.replay_terminal.indicators.setup_filter import scores
    o, h, l, c = (np.array(x) for x in (GOLD_O, GOLD_H, GOLD_L, GOLD_C))
    rs, vs, ts, bs, _, qt = scores(o, h, l, c, np.array(GOLD_V, float), np.array(GOLD_DV))
    for got, want in ((rs, GOLD_RANGE), (vs, GOLD_VOL), (ts, GOLD_THIN), (bs, GOLD_BODY), (qt, GOLD_QTILDE)):
        assert np.allclose(got, want, atol=1e-7)


def test_setup_filter_indicator_uses_closed_bars_and_qualifies_causally():
    r = I.run(I.get("setup_filter"), SRC, G, {}, context=ST.CONTEXT, verify=True)
    assert r["peek_free"] is True
    q = r["lines"]["q"]
    q = q[np.isfinite(q)]
    assert q.size and np.all((q >= 0) & (q <= 1))
    easy = _run("setup_filter", threshold=0.3, sustain=1)["qualified"]
    hard = _run("setup_filter", threshold=0.95, sustain=60)["qualified"]
    assert np.nansum(easy) >= np.nansum(hard)


# ---------------------------------------------------------------- brute-force checks of the small ones
def test_luld_proximity_is_the_distance_to_the_bands():
    from Terminal.replay_terminal.indicators.luld_bands import bands_at
    g = np.linspace(9.7 * H, 13 * H, 40)
    r = I.run(I.get("luld_proximity"), SRC, g, {}, context=ST.CONTEXT)["lines"]
    feed = SRC.feed(None, 0.0, context=ST.CONTEXT)
    b = bands_at(feed, g, "2")
    px = feed.trades.last("price", g)
    m = np.isfinite(b["lower"]) & np.isfinite(px)
    assert m.any()
    assert np.allclose(r["down"][m], ((px - b["lower"]) / px * 100)[m]) and np.allclose(r["up"][m], ((b["upper"] - px) / px * 100)[m])
    assert np.all(r["down"][m] > 0)


def test_arrival_delta_and_rv_ratio_match_brute_force():
    feed = SRC.feed(None, 0.0, context=ST.CONTEXT)
    g = np.array([7.0 * H, 8.2 * H, 9.5 * H])
    w = 30
    ad = I.run(I.get("arrival_delta"), SRC, g, {"window_s": w}, context=ST.CONTEXT)["lines"]["delta"]
    t = np.asarray(feed.trades.t)
    for k, u in enumerate(g):
        now = ((t > u - w * 1000) & (t <= u)).sum()
        before = ((t > u - 2 * w * 1000) & (t <= u - w * 1000)).sum()
        want = (now - before) / w if min(now, before) >= 5 else np.nan
        assert (np.isnan(want) and np.isnan(ad[k])) or ad[k] == pytest.approx(want)
    rv = I.run(I.get("rv_ratio"), SRC, g, {"window_s": 60}, context=ST.CONTEXT)["lines"]["ratio"]
    qt, mid = np.asarray(feed.quotes.t), np.asarray(feed.quotes.col("mid"), float)
    ret = np.diff(np.log(mid))
    rt = qt[1:]
    for k, u in enumerate(g):
        a = ret[(rt > u - 60_000) & (rt <= u) & np.isfinite(ret)]
        b = ret[(rt > u - 120_000) & (rt <= u - 60_000) & np.isfinite(ret)]
        if a.size >= 5 and b.size >= 5 and np.var(b) > 0:
            assert rv[k] == pytest.approx(np.var(a) / np.var(b), rel=1e-6)
        else:
            assert np.isnan(rv[k])


def test_epg_flips_counts_the_gate_changes_and_poc_distance_is_the_profile_lines():
    from Terminal.replay_terminal.indicators import epg_gate, volume_profile
    g = np.linspace(5.6 * H, 11.5 * H, 200)
    fl = I.run(I.get("epg_flips"), SRC, g, {"warmup_s": 0}, context=ST.CONTEXT)["lines"]
    feed = SRC.feed(None, 0.0, context=ST.CONTEXT)
    lat, _, gate = epg_gate.gate_lattice(feed, I.get("epg_gate").resolve({"warmup_s": 0}))
    ok = np.isfinite(gate)
    want = np.full(len(lat), np.nan)
    want[ok] = np.concatenate(([0.0], np.cumsum(np.abs(np.diff(gate[ok])))))
    assert np.allclose(np.nan_to_num(fl["flips"], nan=-1), np.nan_to_num(lat.at(want, g), nan=-1))
    assert np.all(np.diff(fl["flips"][np.isfinite(fl["flips"])]) >= 0)
    pd_ = I.run(I.get("poc_distance"), SRC, g, {}, context=ST.CONTEXT)["lines"]["value"]
    lat2, poc, _, last = volume_profile._profile(feed, g, I.get("poc_distance").resolve({}))
    assert np.allclose(np.nan_to_num(pd_, nan=-9), np.nan_to_num(lat2.at((last - poc) / last * 100, g), nan=-9))
