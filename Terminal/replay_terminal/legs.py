"""Leg up / pause / pullback labels from a one-second price, causal: the state at second s is decided from prices up to s only.

  leg       the mid is at least `leg_pct` above the lowest mid of the last `low_lookback_s`; it runs from that low and is extended by every new high
  pause     no new high for `stall_s`, and the mid never gave back `fail_retrace` of the leg. It STARTS at the high but is only KNOWN `stall_s` later
            (`t_known`): that is the decision time of config/leg_orders.json
  pullback  the mid gave back `fail_retrace` of the leg, from a pause or straight from the leg; it runs to its low
A pause ends 'up' (mid >= high + break_ext x height), 'down' (mid <= high - fail_retrace x height), 'timeout', or 'open' (still going at the last second read).
The height is the leg's, floored at leg_pct of its low, so a short push out of a pause cannot make the exits collapse onto the price.

The study (research/databento_mbo/leg_orders), the order map's phase strip and the indicator `agent_leg_phase` all call this one definition."""
from __future__ import annotations

import numba as nb
import numpy as np

PARAMS = {"leg_pct": 0.05, "low_lookback_s": 600, "stall_s": 60, "fail_retrace": 0.5, "break_ext": 0.1, "pause_timeout_s": 1800, "pull_timeout_s": 600, "max_spread": 0.05}
START_S, END_S = 4 * 3600, 12 * 3600                       # 08:00 to 16:00 ET, in seconds after 04:00
NONE, LEG, PAUSE, PULL = 0, 1, 2, 3
NAMES = {LEG: "leg", PAUSE: "pause", PULL: "pullback"}
EXIT = {0: "open", 1: "up", 2: "down", 3: "timeout"}


def grid_mid(t_ms, bid, ask, s0: int, s1: int, max_spread: float):
    """Mid at the end of each second s0..s1, held from the last second whose book had two sides and a spread within `max_spread`; NaN before the first."""
    ok = np.isfinite(bid) & np.isfinite(ask)
    mid = np.where(ok, (bid + ask) / 2, np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        ok &= (ask > bid) & ((ask - bid) / mid <= max_spread)
    t = np.asarray(t_ms)[ok]; mid = mid[ok]
    g = np.arange(s0, s1 + 1)
    j = np.searchsorted(t, g * 1000.0, side="right") - 1
    return g, np.where(j >= 0, mid[np.clip(j, 0, None)] if mid.size else np.nan, np.nan)


@nb.njit(cache=True)
def _run(m, leg_pct, lookback, stall, retr, ext, pause_to, pull_to):
    n = m.size
    state = np.zeros(n, np.int8)                           # the state as known at each second
    seg = np.zeros((n + 4, 5), np.int64)                   # kind, start, end, known, -
    pz = np.zeros((n + 4, 9), np.float64)                  # low i, high i, known i, end i, exit, low, high, height, pause low
    ns = 0; nz = 0
    st = 0; il = 0; ih = 0; lo = np.nan; hi = np.nan; ht = 0.0; ik = 0; ipl = 0
    base = 0                                               # lows before this second are not reused (they belong to an earlier leg)
    for i in range(n):
        x = m[i]
        if np.isnan(x):
            continue
        if st == 1 or st == 2:
            if st == 2 and x < m[ipl]:
                ipl = i
            dn = hi - retr * ht
            if x <= dn:                                    # gave back half: a pullback from the high
                if st == 2:
                    pz[nz - 1, 3] = i; pz[nz - 1, 4] = 2; pz[nz - 1, 8] = m[ipl]
                    seg[ns - 1, 2] = i
                else:
                    seg[ns - 1, 2] = ih
                seg[ns, 0] = 3; seg[ns, 1] = i if st == 2 else ih; seg[ns, 2] = i; seg[ns, 3] = i; ns += 1
                st = 3; il = i; base = i
            elif st == 1:
                if x > hi:
                    hi = x; ih = i; ht = max(hi - lo, leg_pct * lo); seg[ns - 1, 2] = i
                elif i - ih >= stall:                      # no new high for `stall`: the pause began at the high and is known now
                    st = 2; ik = i; seg[ns - 1, 2] = ih
                    seg[ns, 0] = 2; seg[ns, 1] = ih; seg[ns, 2] = i; seg[ns, 3] = i; ns += 1
                    ipl = ih
                    for q in range(ih, i + 1):
                        if m[q] < m[ipl]:
                            ipl = q
                    pz[nz, 0] = il; pz[nz, 1] = ih; pz[nz, 2] = i; pz[nz, 3] = i; pz[nz, 4] = 0; pz[nz, 5] = lo; pz[nz, 6] = hi; pz[nz, 7] = ht; pz[nz, 8] = m[ipl]; nz += 1
            elif x >= hi + ext * ht:                       # out of the top: the next leg, measured from the pause's low
                pz[nz - 1, 3] = i; pz[nz - 1, 4] = 1; pz[nz - 1, 8] = m[ipl]; seg[ns - 1, 2] = i
                st = 1; il = ipl; lo = m[ipl]; hi = x; ih = i; ht = max(hi - lo, leg_pct * lo)
                seg[ns, 0] = 1; seg[ns, 1] = i; seg[ns, 2] = i; seg[ns, 3] = i; ns += 1
            elif i - ik >= pause_to:
                pz[nz - 1, 3] = i; pz[nz - 1, 4] = 3; pz[nz - 1, 8] = m[ipl]; seg[ns - 1, 2] = i; st = 0; base = i
            else:
                seg[ns - 1, 2] = i; pz[nz - 1, 3] = i; pz[nz - 1, 8] = m[ipl]
        if st == 0 or st == 3:
            if st == 3:
                if x < m[il]:
                    il = i; seg[ns - 1, 2] = i
                elif i - il >= pull_to:
                    st = 0
            a = max(i - lookback, base); j = a
            for q in range(a, i + 1):
                if m[q] <= m[j] or np.isnan(m[j]):
                    j = q
            if x >= m[j] * (1 + leg_pct):
                st = 1; il = j; lo = m[j]; hi = x; ih = i; ht = hi - lo
                if ns > 0 and seg[ns - 1, 0] == 3 and seg[ns - 1, 2] > j:
                    seg[ns - 1, 2] = j
                seg[ns, 0] = 1; seg[ns, 1] = j; seg[ns, 2] = i; seg[ns, 3] = i; ns += 1
        state[i] = st
    return state, seg[:ns], pz[:nz]


def run(mid: np.ndarray, **params):
    p = {**PARAMS, **params}
    return _run(np.asarray(mid, np.float64), p["leg_pct"], p["low_lookback_s"], p["stall_s"], p["fail_retrace"], p["break_ext"], p["pause_timeout_s"], p["pull_timeout_s"])


def label(t_ms, bid, ask, end_s: int | None = None, **params):
    """(segments, pauses) as plain dicts, times in ms after 04:00. Rows after `end_s` must already be cut off by the caller."""
    p = {**PARAMS, **params}
    g, m = grid_mid(t_ms, bid, ask, START_S, max(min(END_S, END_S if end_s is None else end_s), START_S), p["max_spread"])
    _, seg, pz = run(m, **params)
    ms = lambda i: float(g[int(i)]) * 1000.0
    segs = [{"kind": NAMES[int(s[0])], "t0": ms(s[1]), "t1": ms(s[2]), "known": ms(s[3]), "p0": float(m[s[1]]), "p1": float(m[s[2]])} for s in seg]
    ps = [{"t_low": ms(z[0]), "t_high": ms(z[1]), "t_known": ms(z[2]), "t_end": ms(z[3]), "exit": EXIT[int(z[4])], "low": z[5], "high": z[6], "height": z[7], "pause_low": z[8]} for z in pz]
    return segs, ps
