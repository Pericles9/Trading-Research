"""E1 kernel: the Nasdaq price ladder of one event-day at arbitrary query times, and the shortfall of a sell walked down the bid ladder.

Message semantics are those of research/databento_mbo/resting_orders/replay.py (verified there against a brute-force loop): Add / Cancel / Modify / Clear change the
book; Fill and Trade are informational (the size leaves through the Cancel that follows a Fill); messages replay in (ts_recv, sequence) order (the caller passes the
arrays from build.messages); a query stamped q sees every message with ts_recv <= q. replay.py is NOT modified; this file exists because replay.py stores band sums at
its own snapshot grid but not the price ladder, and the fill times of E1 are off that grid.

Outputs per query (columns of Q): 0 Nasdaq best bid price, 1 best ask price, 2 shares at the best bid, 3 shares at the best ask, 4 bid-side shares at the consolidated bid
price index, 5 ask-side shares at the consolidated ask price index, 6 walk shortfall bp of X0 USD, 7 walk shortfall bp of X1 USD.
Walk: sell Q = X / mid shares down the bid ladder from the Nasdaq best bid; levels below FLOOR x mid are not walked; blank (NaN) if the shares above the floor are fewer
than Q; shortfall = (Q mid - proceeds) / (Q mid) x 1e4.
"""
from __future__ import annotations

import numpy as np
from numba import njit, types
from numba.typed import Dict

FLOOR = 0.5
NQ_COLS = 8


@njit(cache=True)
def run(ts, act, side, pidx, size, oid, nidx, tick, qt, qbid, qask, qmid, x0, x1, out):
    n = len(act)
    cap = n + 1
    o_side = np.zeros(cap, np.int8)
    o_idx = np.zeros(cap, np.int64)
    o_rem = np.zeros(cap)
    lv_sh = np.zeros((2, nidx))
    orders = Dict.empty(key_type=types.int64, value_type=types.int64)
    nk = 0
    bb = -1
    ba = nidx
    qi = 0
    nq = len(qt)
    big = np.int64(9223372036854775807)
    for i in range(n + 1):
        tcur = ts[i] if i < n else big
        while qi < nq and qt[qi] < tcur:
            out[qi, :] = np.nan
            if bb >= 0:
                out[qi, 0] = bb * tick
                out[qi, 2] = lv_sh[0, bb]
            if ba < nidx:
                out[qi, 1] = ba * tick
                out[qi, 3] = lv_sh[1, ba]
            if qbid[qi] >= 0 and qbid[qi] < nidx:
                out[qi, 4] = lv_sh[0, qbid[qi]]
            if qask[qi] >= 0 and qask[qi] < nidx:
                out[qi, 5] = lv_sh[1, qask[qi]]
            mid = qmid[qi]
            if bb >= 0 and np.isfinite(mid) and mid > 0.0:
                jmin = int(FLOOR * mid / tick)
                if jmin < 0:
                    jmin = 0
                for w in range(2):
                    xs = x0 if w == 0 else x1
                    need = xs / mid
                    q0 = need
                    proceeds = 0.0
                    j = bb
                    while j >= jmin and need > 1e-12:
                        sh = lv_sh[0, j]
                        if sh > 1e-9:
                            t = sh if sh < need else need
                            proceeds += t * j * tick
                            need -= t
                        j -= 1
                    if need <= 1e-12:
                        out[qi, 6 + w] = (q0 * mid - proceeds) / (q0 * mid) * 1e4
            qi += 1
        if i == n:
            break
        a = act[i]
        sd = side[i]
        if a == 6:
            lv_sh[:, :] = 0.0
            orders = Dict.empty(key_type=types.int64, value_type=types.int64)
            bb = -1
            ba = nidx
        elif a == 1 and sd != 0 and pidx[i] >= 0 and pidx[i] < nidx:
            k = nk
            nk += 1
            s = 0 if sd > 0 else 1
            j = pidx[i]
            o_side[k] = sd
            o_idx[k] = j
            o_rem[k] = size[i]
            orders[oid[i]] = k
            lv_sh[s, j] += size[i]
            if s == 0:
                if j > bb:
                    bb = j
            else:
                if j < ba:
                    ba = j
        elif a == 2:
            if oid[i] in orders:
                k = orders[oid[i]]
                s = 0 if o_side[k] > 0 else 1
                j = o_idx[k]
                amt = min(o_rem[k], size[i])
                lv_sh[s, j] -= amt
                o_rem[k] -= amt
                if o_rem[k] <= 1e-9:
                    del orders[oid[i]]
                if s == 0:
                    while bb >= 0 and lv_sh[0, bb] <= 1e-9:
                        bb -= 1
                else:
                    while ba < nidx and lv_sh[1, ba] <= 1e-9:
                        ba += 1
        elif a == 3:
            if oid[i] in orders:
                k = orders[oid[i]]
                s = 0 if o_side[k] > 0 else 1
                j = o_idx[k]
                lv_sh[s, j] -= o_rem[k]
                del orders[oid[i]]
                if s == 0:
                    while bb >= 0 and lv_sh[0, bb] <= 1e-9:
                        bb -= 1
                else:
                    while ba < nidx and lv_sh[1, ba] <= 1e-9:
                        ba += 1
                if pidx[i] >= 0 and pidx[i] < nidx and size[i] > 0:
                    k2 = nk
                    nk += 1
                    j2 = pidx[i]
                    o_side[k2] = o_side[k]
                    o_idx[k2] = j2
                    o_rem[k2] = size[i]
                    orders[oid[i]] = k2
                    lv_sh[s, j2] += size[i]
                    if s == 0:
                        if j2 > bb:
                            bb = j2
                    else:
                        if j2 < ba:
                            ba = j2
    return nk


def ladder_queries(msg, qt, qbid_px, qask_px, qmid, x0=5000.0, x1=20000.0):
    """msg = build.messages(...) tuple. qt must be sorted ascending (int64 ns). qbid_px / qask_px are consolidated prices (NaN = none). Returns Q (len(qt), 8)."""
    ts, act, side, pidx, size, oid, nidx, tick = msg
    qb = np.where(np.isfinite(qbid_px), np.rint(np.nan_to_num(qbid_px) / tick), -1).astype(np.int64)
    qa = np.where(np.isfinite(qask_px), np.rint(np.nan_to_num(qask_px) / tick), -1).astype(np.int64)
    out = np.full((len(qt), NQ_COLS), np.nan)
    run(ts, act, side, pidx, size, oid, np.int64(nidx), float(tick), qt.astype(np.int64), qb, qa, qmid.astype(np.float64), float(x0), float(x1), out)
    return out
