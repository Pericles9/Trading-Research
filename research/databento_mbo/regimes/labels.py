"""Regime labels for the Nasdaq-book re-read (config/regimes.json is the pre-registration of record; definitions as built are in results/databento_mbo/regimes/LABELS.md).

Measurement only: this module computes labels (categories) from the tape, the Terminal's halt logic and the Terminal's market-panel membership. It reads no outcome
(no pull, return, stall, break or reach quantity).

Every time-varying label is a function of a STATE TIME t (an absolute ns timestamp) and of data stamped <= t only:
  R1 clock phase           tape clock of the study's own decision-time variable (no data)
  R2 time since tau        tau (first tick-derived +30% crossing, results/attention_excursion/b1 t2_tau) used only when t >= tau, else 'n/a'
  R3 price bucket          the consolidated mid at t (supplied by the study's own artifact)
  R6 market attention      number of OTHER panel names joined by t (Terminal feed.market membership rule, _market.members); terciles are cut elsewhere
  R8a spread regime        time-weighted consolidated quoted spread over (t-60 s, t], expanding within-name-day tercile
  R8b volatility regime    the resting-orders study's sigma (stdev of 1 s log changes of the consolidated mid over the 300 s ending at the second containing t), same tercile rule
  R9 halt context          halts.detect (certain / probable tiers, the Terminal's `excluded` halts), a halt counts from its known_ns
Static (event-level) axes R4, R5, R7, R10a, R10b are mapped from the ranked sample / canonical flag; they are not causal states (see LABELS.md).

Within-name-day tercile rule (R8a, R8b): the statistic is sampled on a 10 s history grid (04:00:10 .. 16:00:00). For a query at state time t the history is the finite grid
values with grid time STRICTLY < t; the label is blank until that history holds MIN_HIST (= 60) finite values; otherwise the mid-rank p = (#less + 0.5 #equal) / n and
the label is low if p < 1/3, mid if p < 2/3, else high (exact integer comparisons).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from numba import njit

LABEL_VERSION = 1
NS = 10**9
H_S = 3600.0
MIN_HIST = 60
HIST_STEP_S = 10
SPREAD_WINDOW_S = 60.0
SPREAD_MIN_COVER = 0.5            # share of the 60 s window that must be covered by a prevailing valid quote
HALT_AFTER_REOPEN_S = 300.0
NAMES = None                      # filled below

LEVELS = {
    "r1_phase": ("pre", "open", "mid", "late"),
    "r2_since_tau": ("<5m", "5-30m", "30-120m", ">=120m"),
    "r3_price": ("<2", "2-5", "5-10", "10-20", ">=20"),
    "r4_momentum": ("30-50", "50-100", "100+"),
    "r5_year": ("2020", "2021", "2022", "2023"),
    "r6_attention": ("low", "mid", "high"),
    "r7_venue": ("XNAS primary", "other primary"),
    "r8a_spread": ("low", "mid", "high"),
    "r8b_vol": ("low", "mid", "high"),
    "r9_halt": ("no halt known today", "earlier halt, not within 5 min of a reopen", "within 5 min after a reopen", "inside a halt"),
    "r9_halt_dayflag": ("no halt that day", "halt day, not within 5 min of a reopen", "within 5 min after a reopen"),
    "r10a_first_seen": ("first-seen ticker", "repeat ticker"),
    "r10b_eth_dominant": ("not ETH-dominant", "ETH-dominant t0"),
}
TIME_AXES = ("r1_phase", "r2_since_tau", "r3_price", "r6_attention", "r8a_spread", "r8b_vol", "r9_halt", "r9_halt_dayflag")
STATIC_AXES = ("r4_momentum", "r5_year", "r7_venue", "r10a_first_seen", "r10b_eth_dominant")


def _take(levels, code):
    """Object array of level names from int codes (-1 -> None)."""
    arr = np.array(list(levels) + [None], dtype=object)
    code = np.asarray(code)
    return arr[np.where(code < 0, len(levels), code)]


# ------------------------------------------------------------------------------------------------ pure axis maps
def r1_phase(sec_since_0400):
    """Tape clock phase from seconds since 04:00 ET: pre [0, 5.5 h), open [5.5, 6), mid [6, 11), late [11, 12). >= 12 h (16:00 on) and < 0 are blank."""
    s = np.asarray(sec_since_0400, dtype=np.float64)
    code = np.full(s.shape, -1, np.int64)
    code[(s >= 0) & (s < 5.5 * H_S)] = 0
    code[(s >= 5.5 * H_S) & (s < 6.0 * H_S)] = 1
    code[(s >= 6.0 * H_S) & (s < 11.0 * H_S)] = 2
    code[(s >= 11.0 * H_S) & (s < 12.0 * H_S)] = 3
    why = np.where(code >= 0, "", np.where(s < 0, "before_0400", "after_1600"))
    return _take(LEVELS["r1_phase"], code), why


def r2_since_tau(t_ns, tau_ns):
    """Time since tau in minutes: <5, 5-30, 30-120, >=120. Blank (n/a) when there is no stored tau or t < tau (tau is never used before it exists)."""
    t = np.asarray(t_ns, dtype=np.int64)
    if tau_ns is None or (isinstance(tau_ns, float) and not np.isfinite(tau_ns)) or tau_ns is pd.NA:
        return _take(LEVELS["r2_since_tau"], np.full(t.shape, -1)), np.full(t.shape, "no_tau", dtype=object)
    m = (t - np.int64(tau_ns)) / (60.0 * NS)
    code = np.full(t.shape, -1, np.int64)
    code[(m >= 0) & (m < 5)] = 0
    code[(m >= 5) & (m < 30)] = 1
    code[(m >= 30) & (m < 120)] = 2
    code[m >= 120] = 3
    why = np.where(code >= 0, "", "before_tau")
    return _take(LEVELS["r2_since_tau"], code), why.astype(object)


def r3_price(mid):
    """Consolidated mid bucket: <$2, [2,5), [5,10), [10,20), >=$20. Blank when the mid is missing or not positive."""
    m = np.asarray(mid, dtype=np.float64)
    code = np.full(m.shape, -1, np.int64)
    ok = np.isfinite(m) & (m > 0)
    code[ok & (m < 2)] = 0
    code[ok & (m >= 2) & (m < 5)] = 1
    code[ok & (m >= 5) & (m < 10)] = 2
    code[ok & (m >= 10) & (m < 20)] = 3
    code[ok & (m >= 20)] = 4
    return _take(LEVELS["r3_price"], code), np.where(ok, "", "no_mid").astype(object)


def r4_momentum(mom_b):
    s = pd.Series(mom_b, dtype=object)
    return np.where(s.isin(LEVELS["r4_momentum"]), s, None).astype(object)


def r5_year(date):
    y = pd.Series(date, dtype=object).astype(str).str[:4]
    return np.where(y.isin(LEVELS["r5_year"]), y, None).astype(object)


def r7_venue(venue):
    v = pd.Series(venue, dtype=object)
    return np.where(v.isna(), None, np.where(v == "XNAS", "XNAS primary", "other primary")).astype(object)


def r10a_first_seen(first_seen):
    f = pd.Series(first_seen, dtype=object)
    return np.where(f.isna(), None, np.where(f.astype(bool), "first-seen ticker", "repeat ticker")).astype(object)


def r10b_eth(flag):
    f = pd.Series(flag, dtype=object)
    return np.where(f.isna(), None, np.where(f.astype(bool), "ETH-dominant t0", "not ETH-dominant")).astype(object)


def r6_attention(n_names, cuts):
    """Tercile of the number of other panel names: low if n <= c1, mid if n <= c2, else high; cuts = (c1, c2) pooled over the develop events (build_labels.attention_cuts)."""
    n = np.asarray(n_names, dtype=np.float64)
    c1, c2 = cuts
    code = np.full(n.shape, -1, np.int64)
    ok = np.isfinite(n)
    code[ok & (n <= c1)] = 0
    code[ok & (n > c1) & (n <= c2)] = 1
    code[ok & (n > c2)] = 2
    return _take(LEVELS["r6_attention"], code)


# ------------------------------------------------------------------------------------------------ within-name-day expanding terciles
@njit(cache=True)
def expanding_tercile(gt, gv, qt, qv, min_hist):
    """gt sorted ascending history grid times, gv history values, qt query times, qv query values. Returns int8 code per query:
    0 low, 1 mid, 2 high, -1 history < min_hist finite values (before qt), -2 query value not finite. History = grid points with time strictly < qt."""
    out = np.full(qt.size, -1, np.int8)
    for i in range(qt.size):
        x = qv[i]
        if not np.isfinite(x):
            out[i] = -2
            continue
        n = 0
        less = 0
        eq = 0
        for k in range(gt.size):
            if gt[k] >= qt[i]:
                break
            v = gv[k]
            if np.isfinite(v):
                n += 1
                if v < x:
                    less += 1
                elif v == x:
                    eq += 1
        if n >= min_hist:
            r2 = 2 * less + eq                      # 2 * (#less + 0.5 #equal)
            if 3 * r2 < 2 * n:
                out[i] = 0
            elif 3 * r2 < 4 * n:
                out[i] = 1
            else:
                out[i] = 2
    return out


def tw_setup(qsec, spr_bp):
    """Prefix integral of the step function 'spread of the prevailing quote' (qsec seconds, ascending)."""
    dt = np.diff(qsec)
    return np.concatenate(([0.0], np.cumsum(spr_bp[:-1] * dt)))


def tw_spread(qsec, spr_bp, cum, t_sec, window_s=SPREAD_WINDOW_S, min_cover=SPREAD_MIN_COVER):
    """Time-weighted spread (bp) over (t-window, t] of the prevailing valid quote; NaN where less than min_cover of the window is covered (before the first quote)."""
    t = np.asarray(t_sec, dtype=np.float64)

    def I(x):
        i = np.searchsorted(qsec, x, side="right") - 1
        ii = np.maximum(i, 0)
        return np.where(i >= 0, cum[ii] + spr_bp[ii] * (x - qsec[ii]), 0.0)

    def D(x):
        return np.where(x >= qsec[0], x - qsec[0], 0.0)
    num = I(t) - I(t - window_s)
    den = D(t) - D(t - window_s)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(den >= min_cover * window_s, num / np.where(den > 0, den, 1.0), np.nan)


def halt_codes(t_ns, halts, after_s=HALT_AFTER_REOPEN_S):
    """0 no halt known by t, 1 an earlier halt (reopened more than `after_s` ago), 2 within `after_s` after a reopen, 3 inside a halt (a halt counts from its known_ns).
    halts: array (n, 3) of (start_ns, end_ns, known_ns) of the Terminal's excluded halts (certain / probable)."""
    t = np.asarray(t_ns, dtype=np.int64)
    code = np.zeros(t.shape, np.int64)
    a = int(after_s * NS)
    for s, e, k in np.asarray(halts, dtype=np.int64).reshape(-1, 3):
        known = t >= k
        c = np.where(known & (t > s) & (t <= e), 3, np.where(known & (t > e) & (t <= e + a), 2, np.where(known & (t > e + a), 1, 0)))
        code = np.maximum(code, c)                                    # priority: inside a halt (3) > within 5 min after a reopen (2) > earlier halt (1)
    return code


def r9_labels(t_ns, halts):
    c = halt_codes(t_ns, halts)
    causal = _take(LEVELS["r9_halt"], c)
    has_day = np.asarray(halts).reshape(-1, 3).shape[0] > 0
    day = np.where(c == 2, 2, 1 if has_day else 0)
    return causal, _take(LEVELS["r9_halt_dayflag"], day)


# ------------------------------------------------------------------------------------------------ one event-day
class DayCtx:
    """Everything a label at a state time needs, built from one event-day's consolidated quotes and trades (arrays as day_store gives them) plus the event's tau,
    the market-panel membership and the Terminal's halts. Nothing here reads an outcome."""

    def __init__(self, ticker, date, t04_ns, q_ts, q_bid, q_ask, tr_ts, tr_price, tr_size, halts, tau_ns, join_ms, join_tickers):
        from research.databento_mbo.resting_orders import build as B
        self.ticker, self.date, self.t04 = ticker, date, int(t04_ns)
        self.halts = np.asarray(halts, dtype=np.int64).reshape(-1, 3)
        self.tau_ns = None if tau_ns is None or not np.isfinite(float(tau_ns)) else int(tau_ns)
        keep = np.array([t != ticker for t in join_tickers], dtype=bool) if len(join_tickers) else np.zeros(0, bool)
        self.join_ms = np.sort(np.asarray(join_ms, dtype=np.float64)[keep]) if len(join_ms) else np.zeros(0)
        valid = (q_bid > 0) & (q_bid <= q_ask) if len(q_ts) else np.zeros(0, bool)
        self.has_quotes = bool(valid.sum() >= 2)
        # 10 s history grid, seconds after 04:00 (04:00:10 .. 16:00:00)
        self.gs = np.arange(HIST_STEP_S, 12 * 3600 + 1, HIST_STEP_S, dtype=np.float64)
        n = len(self.gs)
        self.hist_sig = np.full(n, np.nan)
        self.hist_spr = np.full(n, np.nan)
        self.sig1 = np.full(57600, np.nan)
        if self.has_quotes:
            qts = q_ts[valid]
            mid = (q_bid[valid] + q_ask[valid]) / 2.0
            spr = (q_ask[valid] - q_bid[valid]) / mid * 1e4
            if len(tr_ts):                                             # trades only feed grid_arrays' (unused here) traded-dollar output
                tts, cum_tr = np.asarray(tr_ts, dtype=np.int64), np.cumsum(tr_price * tr_size)
            else:
                tts, cum_tr = np.array([self.t04], dtype=np.int64), np.array([0.0])
            # the resting-orders study's own function (build.grid_arrays): sigma on every second; step 1 s, from second 1 (the study's grid starts at 300 s, sigma needs >= 60 changes anyway)
            _, _, gsig, _, _, _, _ = B.grid_arrays(self.t04, qts, mid, spr, tts, cum_tr, 1, t_hi_s=16 * 3600, first_s=1)
            self.sig1 = gsig                                           # index j-1 = second j after 04:00 (j = 1 .. 57600)
            self.qsec = (qts - self.t04) / 1e9
            self.spr = spr
            self.cum = tw_setup(self.qsec, spr)
            self.hist_sig = self.sig1[(self.gs.astype(np.int64) - 1)]
            self.hist_spr = tw_spread(self.qsec, self.spr, self.cum, self.gs)

    # -- state-time functions (t_ns arrays)
    def sec(self, t_ns):
        return (np.asarray(t_ns, dtype=np.int64) - self.t04) / 1e9

    def sigma_at(self, t_ns):
        j = np.floor(self.sec(t_ns)).astype(np.int64)
        ok = (j >= 1) & (j <= len(self.sig1))
        return np.where(ok, self.sig1[np.clip(j - 1, 0, len(self.sig1) - 1)], np.nan)

    def spread_at(self, t_ns):
        if not self.has_quotes:
            return np.full(np.asarray(t_ns).shape, np.nan)
        return tw_spread(self.qsec, self.spr, self.cum, self.sec(t_ns))

    def n_names(self, t_ns):
        u_ms = (np.asarray(t_ns, dtype=np.int64) - self.t04) / 1e6
        return np.searchsorted(self.join_ms, u_ms, side="right").astype(np.float64)

    def labels(self, t_ns, mid, clock_ns=None):
        """DataFrame of the time-varying labels at state times t_ns (data <= t only). `mid`: consolidated mid at t (the study's own column). `clock_ns`: the time whose
        tape clock R1 reads (the study's own time variable; default t)."""
        t = np.asarray(t_ns, dtype=np.int64)
        mid = np.asarray(mid, dtype=np.float64)
        ck = t if clock_ns is None else np.asarray(clock_ns, dtype=np.int64)
        ut, inv = np.unique(t, return_inverse=True)
        out = {}
        r1, w1 = r1_phase(self.sec(ck))
        out["r1_phase"], out["why_r1"] = r1, w1
        out["r2_since_tau"], out["why_r2"] = r2_since_tau(t, self.tau_ns)
        out["r3_price"], out["why_r3"] = r3_price(mid)
        out["attn_n"] = self.n_names(t)
        sg_u, sp_u = self.sigma_at(ut), self.spread_at(ut)
        us = ut.astype(np.int64)
        qt = self.sec(us)
        for name, hist, val in (("r8a_spread", self.hist_spr, sp_u), ("r8b_vol", self.hist_sig, sg_u)):
            c = expanding_tercile(self.gs, hist, qt, val, MIN_HIST)[inv]
            out[name] = _take(LEVELS[name], c)
            out["why_" + name[:3]] = np.where(c >= 0, "", np.where(c == -1, "short_history", ("no_quotes" if not self.has_quotes else "no_value"))).astype(object)
        out["sigma_bp"], out["tw_spread_bp"] = sg_u[inv], sp_u[inv]       # raw statistics (state variables, no outcome), kept for audit
        c9, c9d = r9_labels(t, self.halts)
        out["r9_halt"], out["r9_halt_dayflag"] = c9, c9d
        return pd.DataFrame(out)
