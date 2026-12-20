"""Arrival-intensity numerics shared by the Hawkes-family indicators (kalman_intensity, event_anchor, hawkes_*, hawkes_regime).

Ported from the hawkes-ofi-impact repository (read-only there): core/hawkes/ekf.py (log-state EKF and Snyder filter), core/hawkes/engine.py
(Hawkes intensity, E = lambda / mu, Edot), core/hawkes/forgetting.py (exponential-forgetting MLE, branching-ratio penalty), core/hawkes/regime.py
(four-state machine) and calibration/phase_l3_opportunity_set.py (windowed log-likelihood).

What differs from the research code, and why (every one of these is also in the indicators' tooltips):
  * ONE stream, not buy and sell. The research split prints by side (Lee-Ready); this terminal never builds on trade signing, so the model is the research's
    own `symmetric` univariate case on the total print stream: lambda(t) = mu + alpha * sum_j exp(-beta (t - t_j)), n = alpha / beta.
  * Parameters are refit every `refit_n` prints (the research: 50) on the last `win` prints (weights rho^age), not on a
    10,000-event buffer after a 1,000-event cold start from earlier days. Before the first fit the parameters are the fixed ones (mu = lambda_ref, n = n0).
  * mu's floor is 5% of lambda_ref (the research also floored it at 0.1 per second, which is bigger than the whole baseline of a thin name).
  * lambda_ref is the research's own definition (prints per second over the 16 h day, averaged over up to three EARLIER loaded sessions) unless set by hand.
  * Between prints the value shown is what the research code would compute if the next print arrived at that moment (one more filter step with the elapsed
    time), so it decays through silence instead of freezing at the last print; at a print's own time it is the research value.
  * Time is the ACTIVE clock (halted time removed) in seconds; the research inflated the filter's variance after a halt instead.
Each per-print recursion is forward-only (row i depends on rows <= i), so `Stream.scan` can build it once over the whole loaded day and every cut feed reads its
own prefix; the self-test checks that a feed cut at the clock gives the same values.

Numba, when it is installed and works, compiles the per-print loops; without it the same functions run as plain Python (slower, identical results)."""
from __future__ import annotations

import math

import numpy as np

from ._feed import slot_start
from .base import DAY_MS

DAY_S = 57_600.0                                   # 04:00-20:00, the research's seconds per day for lambda_ref
BETA = 0.1                                          # the research's fixed decay rate (a 7 s half-life)
RHO = 0.99                                          # forgetting per print in the fit
N_PEN, N_PEN2 = 0.85, 0.90                          # the research's branching-ratio penalty knees
A_MAX = 0.90                                        # alpha <= 0.9 beta
LL_WINDOWS = (25, 50, 100, 200)


# ---------------------------------------------------------------------------------------------------------- per-print kernels
def _engine_py(ta, lam_ref, q_scale, c_r, snyder, adaptive, beta, rho_e, mu_in, al_in, o_lam, o_p, o_r, o_e, o_edot):
    """One session's prints (ta: active seconds). Fills, per print: the filtered rate and its variance, R after the print (the Hawkes memory sum), E and Edot
    (as the research computes them at that print: intensity just BEFORE it, over mu)."""
    n = ta.shape[0]
    if n == 0:
        return
    q = (q_scale * lam_ref) ** 2
    lam = lam_ref
    p = (3.0 * lam_ref) ** 2
    r = 0.0
    edot = 0.0
    e_prev = 1.0
    o_lam[0], o_p[0], o_e[0], o_edot[0] = lam, p, 1.0, 0.0
    r = 1.0
    o_r[0] = r
    for i in range(1, n):
        dt = ta[i] - ta[i - 1]
        if dt > 0.0:
            if snyder:
                dec = math.exp(-0.1 * dt)
                lp = lam_ref + (lam - lam_ref) * dec
                pp = p * dec * dec + (q / max(dt, 0.001)) * dt
                rn = max(lp, c_r * lam_ref)
                rn = rn * rn
                k = pp / (pp + rn)
                lam = lp + k * (1.0 / dt - lp)
                p = (1.0 - k) * pp
                if lam < 1e-10:
                    lam = 1e-10
                if p < 1e-30:
                    p = 1e-30
            else:
                pp = p + q
                h = lam
                rn = max(lam, c_r * lam_ref)
                rn = rn * rn
                s = h * pp * h + rn
                k = pp * h / s
                x = math.log(lam) + k * (1.0 / dt - lam)
                x = min(max(x, -20.0), 20.0)
                p = (1.0 - k * h) * pp
                if p < 1e-30:
                    p = 1e-30
                lam = math.exp(x)
        be = beta
        if adaptive:
            be = beta * max(lam / max(lam_ref, 1e-10), 0.1)
        r *= math.exp(-be * dt)
        mu = mu_in[i]
        e = (mu + al_in[i] * r) / mu
        dtc = min(dt, 1.0)
        if dtc < 1e-12:
            dtc = 1e-12
        edot = rho_e * edot + (1.0 - rho_e) * (e - e_prev) / dtc
        o_lam[i], o_p[i], o_e[i], o_edot[i] = lam, p, e, edot
        r += 1.0
        o_r[i] = r
        e_prev = e


def _rleft_py(ta, beta, out):
    """R at each print BEFORE that print is added: sum over the earlier prints of exp(-beta * age)."""
    n = ta.shape[0]
    if n == 0:
        return
    out[0] = 0.0
    for i in range(1, n):
        out[i] = (out[i - 1] + 1.0) * math.exp(-beta * (ta[i] - ta[i - 1]))


def _regime_py(e, edot, nbase, e_min, n_thresh, e_collapse, theta_slope, out):
    """The research's four-state machine with no position (states 0 baseline, 1 building, 2 supercritical, 3 collapse), one step per print."""
    st = 0
    lock = 0
    since = 50
    for i in range(e.shape[0]):
        if st == 2:
            if nbase[i] < n_thresh:
                st, lock, since = 3, 50, 0
        elif st == 3:
            since += 1
            if lock > 0:
                lock -= 1
            elif e[i] <= e_collapse:
                st = 0
        elif st == 1:
            if nbase[i] >= n_thresh:
                st = 2
        else:
            if edot[i] > theta_slope and e[i] > e_min and (since >= 50 or lock == 0):
                st = 1
        out[i] = st


def _dead_py(t, dead, out):
    """Keep a print only if it is at least `dead` ms after the last KEPT print (the others are fragments of the same moment)."""
    last = -1e300
    for i in range(t.shape[0]):
        if t[i] - last >= dead:
            out[i] = True
            last = t[i]


def _build_fit(jit):
    """The whole rolling-fit loop of one session as one function, built with `jit` (numba's njit, or the identity for the plain-Python fallback). The helpers are
    closed over so the compiled and the plain versions run the same source; the numpy `fit_window` is the reference for the arithmetic."""
    @jit
    def pieces(ta, lo, hi, beta, rho, rl, w):
        # window ta[lo..hi]: R before each print (memory restarts at lo), weights rho^(n-1-i), and the compensator sums C0 (per unit mu) and C1 (per unit alpha)
        n = hi - lo + 1
        rl[0] = 0.0
        w[n - 1] = 1.0
        for i in range(1, n):
            rl[i] = (rl[i - 1] + 1.0) * math.exp(-beta * (ta[lo + i] - ta[lo + i - 1]))
        for i in range(n - 2, -1, -1):
            w[i] = w[i + 1] * rho
        c0 = 0.0
        c1 = 0.0
        for i in range(1, n):
            dt = ta[lo + i] - ta[lo + i - 1]
            bdt = beta * dt
            f = dt - 0.5 * beta * dt * dt if bdt < 1e-8 else -math.expm1(-bdt) / beta
            c0 += w[i] * dt
            c1 += w[i] * (rl[i - 1] + 1.0) * f
        return c0, c1

    @jit
    def pen(al, beta):
        n = al / beta
        pv = 0.0
        d1 = 0.0
        d2 = 0.0
        if n > 0.85:
            pv += 5000.0 * (n - 0.85) ** 2
            d1 += 10000.0 * (n - 0.85)
            d2 += 10000.0
        if n > 0.90:
            pv += 50000.0 * (n - 0.90) ** 2
            d1 += 100000.0 * (n - 0.90)
            d2 += 100000.0
        return pv, d1 / beta, d2 / (beta * beta)

    @jit
    def val(mu, al, rl, w, n, c0, c1, beta):
        tot = 0.0
        for i in range(n):
            sv = mu + al * rl[i]
            if sv < 1e-300:
                sv = 1e-300
            tot += w[i] * math.log(sv)
        return tot - mu * c0 - al * c1 - pen(al, beta)[0]

    @jit
    def fit_slot(tas, lr, mu_fix, al_fix, win, min_n, refit_n, beta, rho, wins, rl, w, mu_o, al_o, n_fit, mu_fit, lls):
        # at every refit_n-th print from the min_n-th: maximise the forgetting-weighted likelihood of (mu, alpha) on the last `win` prints by projected Newton, hold the
        # result, and the log-likelihood of the last wins[k] prints under it, until the next refit
        m = tas.shape[0]
        for i in range(m):
            mu_o[i] = mu_fix
            al_o[i] = al_fix
        lo_mu = max(0.05 * lr, 1e-6)
        hi_mu = 1000.0
        lo_al = 1e-8
        hi_al = 0.9 * beta
        mu = lr
        al = 0.1 * beta
        j = min_n - 1
        while j < m:
            lo = max(0, j - win + 1)
            n = j - lo + 1
            c0, c1 = pieces(tas, lo, j, beta, rho, rl, w)
            mu = min(max(mu, lo_mu), hi_mu)
            al = min(max(al, lo_al), hi_al)
            f = val(mu, al, rl, w, n, c0, c1, beta)
            for _ in range(60):
                g0 = -c0
                g1 = -c1
                h00 = 0.0
                h01 = 0.0
                h11 = 0.0
                for i in range(n):
                    sv = mu + al * rl[i]
                    if sv < 1e-300:
                        sv = 1e-300
                    ws = w[i] / sv
                    g0 += ws
                    g1 += ws * rl[i]
                    ws2 = ws / sv
                    h00 += ws2
                    h01 += ws2 * rl[i]
                    h11 += ws2 * rl[i] * rl[i]
                pv, dp1, dp2 = pen(al, beta)
                g1 -= dp1
                h11 += dp2
                e0 = 1e-9 * (1.0 + mu)
                e1 = 1e-6 * hi_al
                free0 = not ((mu <= lo_mu + e0 and g0 <= 0.0) or (mu >= hi_mu - e0 and g0 >= 0.0))
                free1 = not ((al <= lo_al + e1 and g1 <= 0.0) or (al >= hi_al - e1 and g1 >= 0.0))
                if not free0 and not free1:
                    break
                d0 = 0.0
                d1 = 0.0
                if free0 and free1:
                    a00 = h00 + 1e-12
                    a11 = h11 + 1e-12
                    det = a00 * a11 - h01 * h01
                    if det > 0.0:
                        d0 = (a11 * g0 - h01 * g1) / det
                        d1 = (a00 * g1 - h01 * g0) / det
                    else:
                        d0 = g0 / a00
                        d1 = g1 / a11
                elif free0:
                    d0 = g0 / (h00 + 1e-12)
                else:
                    d1 = g1 / (h11 + 1e-12)
                t = 1.0
                moved = False
                for _ in range(40):
                    mun = min(max(mu + t * d0, lo_mu), hi_mu)
                    aln = min(max(al + t * d1, lo_al), hi_al)
                    fn = val(mun, aln, rl, w, n, c0, c1, beta)
                    if fn >= f - 1e-12:
                        moved = max(abs(mun - mu) / (abs(mu) + 1e-9), abs(aln - al) / (abs(al) + 1e-9)) > 1e-10
                        mu = mun
                        al = aln
                        f = fn
                        break
                    t *= 0.5
                if not moved:
                    break
            nxt = min(j + refit_n, m)
            for i in range(j, nxt):
                mu_o[i] = mu
                al_o[i] = al
                n_fit[i] = al / beta
                mu_fit[i] = mu
            for k in range(wins.shape[0]):
                a = max(0, j - wins[k] + 1)
                nn = j - a + 1
                v = np.nan
                if nn >= 2:
                    q0, q1 = pieces(tas, a, j, beta, rho, rl, w)
                    tot = 0.0
                    for i in range(nn):
                        sv = mu + al * rl[i]
                        if sv < 1e-300:
                            sv = 1e-300
                        tot += w[i] * math.log(sv)
                    v = (tot - mu * q0 - al * q1) / nn
                for i in range(j, nxt):
                    lls[k, i] = v
            j = nxt
    return fit_slot


def _probe_fit(fn):
    """Run a fit kernel once on a tiny session so that a compile failure surfaces in _kernels(), not in a request."""
    n = 12
    z = [np.zeros(n) for _ in range(4)]
    fn(np.arange(n, dtype=np.float64), 1.0, 1.0, 0.015, 8, 4, 4, 0.1, 0.99, np.array([4, 8], np.int64), np.zeros(8), np.zeros(8), *z, np.zeros((2, n)))


_K = {}


def _kernels():
    """The three kernels, compiled by numba when that works, else the Python originals."""
    if _K:
        return _K
    fns = {"engine": _engine_py, "rleft": _rleft_py, "regime": _regime_py, "dead": _dead_py}
    fit_py = _build_fit(lambda f: f)
    try:                                                       # noqa: SIM105
        import numba as nb
        jit = {k: nb.njit(cache=True)(f) for k, f in fns.items()}
        jit["fitslot"] = _build_fit(nb.njit(cache=True))
        z = np.zeros(3)
        jit["rleft"](np.array([0.0, 1.0, 2.0]), 0.1, z)       # compile now: a failure here falls back, never at a request
        o = [np.zeros(3) for _ in range(5)]
        jit["engine"](np.array([0.0, 1.0, 2.0]), 1.0, 0.01, 0.1, False, False, 0.1, 0.99, np.ones(3), np.ones(3) * 0.01, *o)
        jit["regime"](np.ones(3), np.zeros(3), np.zeros(3), 1.5, 0.9, 1.2, 5.0, np.zeros(3, np.int64))
        jit["dead"](np.array([0.0, 1.0, 2.0]), 1.5, np.zeros(3, np.bool_))
        _probe_fit(jit["fitslot"])
        _K.update(jit)
    except Exception:                                          # noqa: BLE001  (no numba, or one that does not match this numpy)
        _K.update(fns)
        _K["fitslot"] = fit_py
    return _K


# ---------------------------------------------------------------------------------------------------------- one filter step on arrays (display between prints)
def ekf_step(lam, p, dt, q, c_r, lam_ref):
    """The EKF update the research code would make if a print arrived `dt` seconds after the one the state (lam, p) is after. Arrays or scalars;
    where dt <= 0 the state is returned as is."""
    lam, p, dt = np.asarray(lam, float), np.asarray(p, float), np.asarray(dt, float)
    with np.errstate(all="ignore"):
        ok = dt > 0
        pp = p + q
        rn = np.maximum(lam, c_r * lam_ref) ** 2
        k = pp * lam / (lam * pp * lam + rn)
        x = np.clip(np.log(lam) + k * (1.0 / dt - lam), -20.0, 20.0)
        pn = np.maximum((1.0 - k * lam) * pp, 1e-30)
        return np.where(ok, np.exp(x), lam), np.where(ok, pn, p)


def snyder_step(lam, p, dt, q, c_r, lam_ref):
    lam, p, dt = np.asarray(lam, float), np.asarray(p, float), np.asarray(dt, float)
    with np.errstate(all="ignore"):
        ok = dt > 0
        dec = np.exp(-0.1 * dt)
        lp = lam_ref + (lam - lam_ref) * dec
        pp = p * dec * dec + (q / np.maximum(dt, 0.001)) * dt
        rn = np.maximum(lp, c_r * lam_ref) ** 2
        k = pp / (pp + rn)
        ln = np.maximum(lp + k * (1.0 / dt - lp), 1e-10)
        pn = np.maximum((1.0 - k) * pp, 1e-30)
        return np.where(ok, ln, lam), np.where(ok, pn, p)


# ---------------------------------------------------------------------------------------------------------- the exponential-forgetting fit (one stream)
def _pieces(ta, beta, rho):
    """For a window of prints (ta ascending, seconds): R before each print, the weights rho^(N-1-i), and the compensator sums C0 (per unit mu) and C1 (per
    unit alpha) for T = the last print. LL(mu, alpha) = sum w log(mu + alpha R) - mu C0 - alpha C1."""
    n = ta.size
    rl = np.zeros(n)
    _kernels()["rleft"](np.ascontiguousarray(ta), beta, rl)
    w = rho ** np.arange(n - 1, -1, -1.0)
    dt = np.diff(ta)
    f = np.where(beta * dt < 1e-8, dt - 0.5 * beta * dt * dt, -np.expm1(-beta * dt) / beta)
    return rl, w, float(np.sum(w[1:] * dt)), float(np.sum(w[1:] * (rl[:-1] + 1.0) * f))


def window_ll(ta, mu, alpha, beta=BETA, rho=RHO):
    """The research's normalised windowed log-likelihood (phase_l3_opportunity_set._hawkes_ll_window): the weighted LL of these prints under (mu, alpha)
    with the memory restarted at the window's first print, divided by the number of prints. NaN for fewer than 2 prints."""
    ta = np.asarray(ta, float)
    if ta.size < 2 or not (mu > 0):
        return float("nan")
    rl, w, c0, c1 = _pieces(ta, beta, rho)
    ll = float(np.sum(w * np.log(np.maximum(mu + alpha * rl, 1e-300))) - mu * c0 - alpha * c1)
    return ll / ta.size if math.isfinite(ll) else float("nan")


def _penalty(alpha, beta):
    n = alpha / beta
    pen = d1 = d2 = 0.0
    for knee, c in ((N_PEN, 5000.0), (N_PEN2, 50000.0)):
        if n > knee:
            pen += c * (n - knee) ** 2
            d1 += 2.0 * c * (n - knee)
            d2 += 2.0 * c
    return pen, d1 / beta, d2 / (beta * beta)


def fit_window(ta, lam_ref, x0=None, beta=BETA, rho=RHO):
    """Maximum likelihood (mu, alpha) on these prints with the research's forgetting weights, bounds (mu in [0.05 lam_ref, 1000], alpha in [1e-8, 0.9 beta]) and
    branching penalty. The objective is concave in (mu, alpha), so a projected Newton iteration converges to the optimum; returns (mu, alpha, ll_per_print)."""
    ta = np.asarray(ta, float)
    rl, w, c0, c1 = _pieces(ta, beta, rho)
    lo = np.array([max(0.05 * lam_ref, 1e-6), 1e-8])
    hi = np.array([1000.0, A_MAX * beta])
    x = np.clip(np.array([lam_ref, 0.1 * beta] if x0 is None else x0, float), lo, hi)

    def val(v):
        s = np.maximum(v[0] + v[1] * rl, 1e-300)
        return float(np.sum(w * np.log(s)) - v[0] * c0 - v[1] * c1 - _penalty(v[1], beta)[0])
    f = val(x)
    for _ in range(60):
        s = np.maximum(x[0] + x[1] * rl, 1e-300)
        ws = w / s
        pen, d1, d2 = _penalty(x[1], beta)
        g = np.array([ws.sum() - c0, (ws * rl).sum() - c1 - d1])
        ws2 = ws / s
        h = -np.array([[ws2.sum(), (ws2 * rl).sum()], [(ws2 * rl).sum(), (ws2 * rl * rl).sum() + d2]])
        eps = np.array([1e-9 * (1.0 + x[0]), 1e-6 * hi[1]])            # a variable this close to a bound that the gradient pushes outward is ON the bound
        free = ~(((x <= lo + eps) & (g <= 0)) | ((x >= hi - eps) & (g >= 0)))
        if not free.any():
            break
        d = np.zeros(2)
        hf = h[np.ix_(free, free)] - 1e-12 * np.eye(int(free.sum()))
        try:
            d[free] = -np.linalg.solve(hf, g[free])
        except np.linalg.LinAlgError:
            d[free] = g[free] / (np.abs(np.diag(hf)) + 1e-12)
        t, moved = 1.0, False
        for _ in range(40):
            xn = np.clip(x + t * d, lo, hi)
            fn = val(xn)
            if fn >= f - 1e-12:
                moved = np.max(np.abs(xn - x) / (np.abs(x) + 1e-9)) > 1e-10
                x, f = xn, fn
                break
            t *= 0.5
        if not moved:
            break
    return float(x[0]), float(x[1]), window_ll(ta, x[0], x[1], beta, rho)


# ---------------------------------------------------------------------------------------------------------- the whole-day pipeline
def lam_refs(t, slots, override=0.0):
    """Per session: prints per second over a 16 h day averaged over up to three EARLIER loaded sessions that have prints (the research's compute_lambda_ref_per_event),
    or `override` when set; NaN when there is no earlier session."""
    slots = np.sort(np.asarray(slots, float))
    cnt = np.diff(np.searchsorted(t, np.append(slots, slots[-1] + DAY_MS))) if slots.size else np.zeros(0)
    out = {}
    for k, s in enumerate(slots):
        if override > 0:
            out[float(s)] = float(override)
            continue
        prev = [c for c in cnt[:k][::-1] if c > 0][:3]
        out[float(s)] = float(sum(prev) / (len(prev) * DAY_S)) if prev else float("nan")
    return out


def _slots_of(t):
    sl = slot_start(t)
    cut = np.flatnonzero(np.diff(sl)) + 1
    return sl, list(zip(np.concatenate(([0], cut)), np.concatenate((cut, [t.size]))))


FIT_KEYS = ("lam_ref", "n0", "mu0", "win", "min_n", "refit_n", "beta", "fitted", "dead_ms")


def keep_mask(t, dead_ms):
    """Which prints the filters see: all of them (dead_ms = 0, as the research did), or those at least dead_ms after the last kept print. The research fed every
    print, and on this tape half the gaps are under 1 ms (order fragments, D26), which drives a rate estimator from 1/gap to millions per second."""
    if not (dead_ms > 0) or not t.size:
        return np.ones(t.size, bool)
    out = np.zeros(t.size, bool)
    _kernels()["dead"](np.ascontiguousarray(t), float(dead_ms), out)
    return out


def expand(d, keep, tak):
    """Per-kept-print arrays -> one entry per row: the state after the last kept print at or before the row (NaN before the first), plus `tk`, that print's active time."""
    idx = np.cumsum(keep) - 1
    ok = idx >= 0
    j = np.maximum(idx, 0)
    out = {k: (np.where(ok, v[j], np.nan) if v.size else np.full(keep.size, np.nan)) for k, v in d.items()}
    out["tk"] = np.where(ok, tak[j], np.nan) if tak.size else np.full(keep.size, np.nan)
    return out


def fit_stage(t, ta, slots, fc):
    """The baseline and the rolling fit, per print, over every loaded session. fc: lam_ref (0 = auto), n0, mu0 (0 = lambda_ref), win, min_n, refit_n, beta, fitted.
    Returns, per print: lam_ref; mu, alpha (in force AFTER the print: the fixed ones until the first fit); n_fit, mu_fit (NaN until the first fit); ll25..ll200 (held from
    the last refit)."""
    n = t.size
    out = {k: np.full(n, np.nan) for k in ("lam_ref", "mu", "alpha", "n_fit", "mu_fit") + tuple(f"ll{w}" for w in LL_WINDOWS)}
    if not n:
        return out
    refs = lam_refs(t, slots, fc["lam_ref"])
    sl, segs = _slots_of(t)
    for a, b in segs:
        lr = refs.get(float(sl[a]), float("nan"))
        if not (lr > 0):
            continue
        tas = np.ascontiguousarray((ta[a:b] - sl[a]) / 1000.0)
        m = b - a
        mu_o, al_o = np.full(m, fc["mu0"] if fc["mu0"] > 0 else lr), np.full(m, fc["n0"] * fc["beta"])
        al_fix = fc["n0"] * fc["beta"]
        mu_o, al_o = np.empty(m), np.empty(m)
        n_fit, mu_fit = np.full(m, np.nan), np.full(m, np.nan)
        lls = np.full((len(LL_WINDOWS), m), np.nan)
        if fc["fitted"] and m >= fc["min_n"]:
            nb = max(int(fc["win"]), max(LL_WINDOWS)) + 1
            _kernels()["fitslot"](tas, float(lr), float(fc["mu0"] if fc["mu0"] > 0 else lr), float(al_fix), int(fc["win"]), int(fc["min_n"]), int(fc["refit_n"]),
                                  float(fc["beta"]), RHO, np.array(LL_WINDOWS, np.int64), np.empty(nb), np.empty(nb), mu_o, al_o, n_fit, mu_fit, lls)
        else:
            mu_o[:], al_o[:] = (fc["mu0"] if fc["mu0"] > 0 else lr), al_fix
        sel = slice(a, b)
        out["lam_ref"][sel], out["mu"][sel], out["alpha"][sel], out["n_fit"][sel], out["mu_fit"][sel] = lr, mu_o, al_o, n_fit, mu_fit
        for k, w in enumerate(LL_WINDOWS):
            out[f"ll{w}"][sel] = lls[k]
    return out


def fit_slot_numpy(tas, lr, fc):
    """The rolling fit of one session with the numpy `fit_window` (slow; the reference the compiled kernel is tested against). Returns mu, alpha, n_fit, mu_fit, lls."""
    m = tas.size
    mu_o, al_o = np.full(m, fc["mu0"] if fc["mu0"] > 0 else lr), np.full(m, fc["n0"] * fc["beta"])
    lls = {w: np.full(m, np.nan) for w in LL_WINDOWS}
    n_fit, mu_fit = np.full(m, np.nan), np.full(m, np.nan)
    j, x0 = fc["min_n"] - 1, None
    while j < m:
        mu_f, al_f, _ = fit_window(tas[max(0, j - fc["win"] + 1):j + 1], lr, x0, fc["beta"], RHO)
        x0 = (mu_f, al_f)
        nxt = j + int(fc["refit_n"])
        mu_o[j:nxt], al_o[j:nxt] = mu_f, al_f
        n_fit[j:nxt], mu_fit[j:nxt] = al_f / fc["beta"], mu_f
        for w in LL_WINDOWS:
            lls[w][j:nxt] = window_ll(tas[max(0, j - w + 1):j + 1], mu_f, al_f, fc["beta"], RHO)
        j = nxt
    return mu_o, al_o, n_fit, mu_fit, lls


def engine_stage(t, ta, F, cfg):
    """The per-print filter, Hawkes intensity and regime machine, given the fit stage's arrays F. cfg: snyder, adaptive, beta, rho_e, q_scale, c_r, e_min, n_thresh,
    e_collapse, theta_slope. Returns lam_hat, lam_p, r_post, e, edot, n_hat (= alpha / beta in force after the print), regime."""
    n = t.size
    out = {k: np.full(n, np.nan) for k in ("lam_hat", "lam_p", "r_post", "e", "edot", "n_hat", "regime")}
    if not n:
        return out
    K = _kernels()
    sl, segs = _slots_of(t)
    for a, b in segs:
        lr = F["lam_ref"][a]
        if not (lr > 0):
            continue
        tas = np.ascontiguousarray((ta[a:b] - sl[a]) / 1000.0)
        m = b - a
        mu_o, al_o = F["mu"][a:b], F["alpha"][a:b]
        mu_in, al_in = np.empty(m), np.empty(m)
        mu_in[0], al_in[0] = mu_o[0], al_o[0]
        mu_in[1:], al_in[1:] = mu_o[:-1], al_o[:-1]
        o = [np.zeros(m) for _ in range(5)]
        K["engine"](tas, float(lr), cfg["q_scale"], cfg["c_r"], bool(cfg["snyder"]), bool(cfg["adaptive"]), cfg["beta"], cfg["rho_e"], mu_in, al_in, *o)
        nb_ = al_o / cfg["beta"]
        reg = np.zeros(m, np.int64)
        K["regime"](o[3], o[4], nb_, cfg["e_min"], cfg["n_thresh"], cfg["e_collapse"], cfg["theta_slope"], reg)
        sel = slice(a, b)
        for key, arr in zip(("lam_hat", "lam_p", "r_post", "e", "edot"), o):
            out[key][sel] = arr
        out["n_hat"][sel], out["regime"][sel] = nb_, reg
    return out


DEFAULTS = dict(dead_ms=10.0, snyder=False, adaptive=False, fitted=True, beta=BETA, rho_e=0.99, q_scale=0.01, c_r=0.1, lam_ref=0.0, n0=0.154, mu0=0.0, win=500, min_n=100,
                refit_n=50, e_min=1.5, n_thresh=0.9, e_collapse=1.2, theta_slope=5.0)


def config(p) -> tuple:
    """The pipeline's cfg as a hashable memo key, from an indicator's resolved params: Choices `filter` (ekf | snyder), `memory` (fixed | adaptive) and `params`
    (fixed | fitted), numbers under their cfg names; whatever an indicator does not declare takes the default, and the rolling fit is switched off unless the
    indicator asks for `params` = fitted (so an indicator that never reads the fit does not pay for it)."""
    d = dict(DEFAULTS)
    d["fitted"] = p.get("params") == "fitted"
    d["snyder"] = p.get("filter") == "snyder"
    d["adaptive"] = p.get("memory") == "adaptive"
    for k in d:
        if k in p and k not in ("fitted", "snyder", "adaptive"):
            d[k] = float(p[k]) if k == "dead_ms" else p[k]
    return tuple(sorted(d.items()))


def run(feed, p) -> dict:
    """The per-print arrays of the feed's rows up to the cut (a prefix of the whole-day build), plus the rows' times. Two memoised stages (the fit, shared by every
    indicator that uses the same fit settings, and the engine on top of it)."""
    cfg = dict(config(p))
    fc = {k: cfg[k] for k in FIT_KEYS}
    fkey = ("hawkes-fit", tuple(sorted(fc.items())))

    def build(t, ta, px, sz, slots, sub):
        keep = sub(("hawkes-keep", cfg["dead_ms"]), lambda: {"keep": keep_mask(t, cfg["dead_ms"])})["keep"].astype(bool)
        tk, tak = t[keep], ta[keep]
        F = sub(fkey, lambda: fit_stage(tk, tak, slots, fc))
        return expand({**F, **engine_stage(tk, tak, F, cfg)}, keep, tak)
    s = feed.trades.scan(("hawkes", config(p)), build)
    s["_t"], s["_ta"] = feed.trades.t, feed.trades.ta
    return s


def at(feed, grid, S, key, hold=True):
    """Per-print array `key` of the run S read at each grid time: the last print at or before u = g - lag in u's own session. Returns (values, index, elapsed active
    seconds since that print); index -1 where there is none."""
    t = S["_t"]
    u = feed.u(grid)
    if not t.size:
        nan = np.full(u.size, np.nan)
        return nan, np.full(u.size, -1), nan
    j = np.searchsorted(t, u, "right") - 1
    jj = np.maximum(j, 0)
    ok = (j >= 0) & (slot_start(t[jj]) == slot_start(u))
    j = np.where(ok, j, -1)
    el = np.where(ok, (feed.active(u) - S["tk"][jj]) / 1000.0, np.nan)
    return np.where(ok, S[key][jj], np.nan), j, el


def live(feed, grid, p, S=None):
    """The state at each grid time AS IF a print arrived then (one more filter step and Hawkes decay with the elapsed time): lam (the filtered rate), E, and the
    elapsed seconds; Edot is the last print's (an EMA over prints, held). At a print's own time lam and E are the research's values at that print's successor."""
    S = S or run(feed, p)
    cfg = dict(config(p))
    g = lambda k: at(feed, grid, S, k)[0]                                    # noqa: E731
    _, j, el = at(feed, grid, S, "lam_hat")
    lam, pv, lr, r, mu, al, ed = (g(k) for k in ("lam_hat", "lam_p", "lam_ref", "r_post", "mu", "alpha", "edot"))
    q = (cfg["q_scale"] * lr) ** 2
    step = snyder_step if cfg["snyder"] else ekf_step
    with np.errstate(all="ignore"):
        lam2, _ = step(lam, pv, el, q, cfg["c_r"], lr)
        be = cfg["beta"] * (np.maximum(lam2 / np.maximum(lr, 1e-10), 0.1) if cfg["adaptive"] else 1.0)
        e = (mu + al * r * np.exp(-be * np.maximum(el, 0.0))) / mu
    return {"lam": lam2, "lam_ref": lr, "e": e, "edot": ed, "elapsed": el, "j": j}


# ---------------------------------------------------------------------------------------------------------- the anchor and the peak
def t_events(S, k):
    """{session start: index of the print that is its T_event}: the first print whose filtered rate exceeds k x lambda_ref (EventAnchor; fires once per session)."""
    lam, lr, t = S["lam_hat"], S["lam_ref"], S["_t"]
    with np.errstate(invalid="ignore"):
        hit = np.flatnonzero(lam > k * lr)
    if not hit.size:
        return {}
    sl = slot_start(t[hit])
    u, first = np.unique(sl, return_index=True)
    return {float(a): int(hit[b]) for a, b in zip(u, first)}


def anchor_state(feed, grid, S, te):
    """At each grid time: 1 once u's session has had its T_event (else 0; NaN where the session has no baseline), and the active seconds since it (NaN before)."""
    t, ta = S["_t"], S["_ta"]
    u = feed.u(grid)
    ss = slot_start(u)
    lr, _, _ = at(feed, grid, S, "lam_ref")
    done = np.zeros(u.size)
    age = np.full(u.size, np.nan)
    for s, i in te.items():
        m = (ss == s) & (u >= t[i])
        done[m] = 1.0
        age[m] = (feed.active(u[m]) - ta[i]) / 1000.0
    ok = np.isfinite(lr) | (done > 0)
    return np.where(ok, done, np.nan), age


def e_peak(S, te):
    """Per print: the highest E since its session's T_event (NaN before it) -- e_peak_since_tevent."""
    e, t = S["e"], S["_t"]
    out = np.full(e.size, np.nan)
    if not e.size:
        return out
    sl = slot_start(t)
    for s, i in te.items():
        j = int(np.searchsorted(sl, s, "right"))
        out[i:j] = np.maximum.accumulate(np.nan_to_num(e[i:j], nan=-np.inf))
    return out
