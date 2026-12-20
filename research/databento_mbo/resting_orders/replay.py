"""Per-order replay of one Nasdaq MBO event-day (Databento XNAS.ITCH, data/databento_mbo/raw_csv_zst) for the resting-order study.

WHY THIS LIVES HERE AND NOT IN THE TERMINAL FEED: feed.mbo (indicators/_mbo.py) holds per-second AGGREGATES (touch, depth within 1/2/5 %, flows).
The study needs per-order state (age, position in the queue of its level, how each order leaves). That is an offline measurement over the raw
messages, so it is a research module under research/ with its own cache and VERSION; indicators/_mbo.py and its caches are not touched.
If a strategy later needs these columns causally, extending feed.mbo is the Terminal's SOP and a Cooper decision.

Book semantics are the verified ones (docs/data/databento_mbo.md): Add / Cancel / Modify / Clear change the book; Trade and Fill are informational and the
size leaves through the Cancel that follows a Fill (same order id, same stamp). Here that gives HOW an order leaves: a Cancel while a Fill is pending on the
same order is a fill-removal; any other Cancel is a pulled order. Messages replay in (ts_recv, sequence) order, as in indicators/_mbo.py.
A snapshot stamped u holds only messages with ts_recv <= u.

Outputs of build(): R (rows: one per sampled alive order per snapshot, with the outcome of the NEXT window (u, u + step]),
S (one row per snapshot: market state, touch, band structure of resting dollars per side), O (one row per order entry: lifetime table).
"""
from __future__ import annotations

import numpy as np
from numba import njit, types
from numba.typed import Dict

VERSION = 2

# outcome bits of a row's window
B_FILL, B_CANCEL, B_MOD, B_GONE, B_PARTIAL_CANCEL, B_CLEAR = 1, 2, 4, 8, 16, 32
# exit types of an entry (O column 10)
X_CENSORED, X_FILLED, X_CANCELLED, X_CANCEL_AFTER_PARTIAL_FILL, X_REPLACED, X_CLEARED = 0, 1, 2, 3, 4, 5

R_COLS = ("u", "side", "price", "age", "age0", "size0", "rem_sh", "rem_usd", "dist_bp", "dist_vol", "lvl_n", "lvl_sh", "q_n", "q_sh", "d_touch_ticks",
          "w", "k", "rank_usd", "depth2_usd", "flow60", "sigma_bp", "spread_bp", "mid", "mid30", "snap", "n_cand")
NR = len(R_COLS)
O_COLS = ("side", "price", "size0", "t_add", "t_end", "lvl_n_before", "lvl_sh_before", "mid_at_add", "touch_ticks_at_add", "filled", "exit", "t0", "n_fill_msgs", "touch_ticks_at_fill")
NO = len(O_COLS)
NB = 6                                                    # vol bands: <0.5, <1, <2, <4, <8, >=8
STATS = ("usd", "aged_usd", "age_usd", "n", "max_usd")
S_HEAD = ("u", "mid", "sigma_bp", "flow60", "spread_bp", "mid30", "bid1", "ask1", "bq1", "aq1", "bo1", "ao1", "db1", "da1", "db2", "da2", "n_alive")
S_COLS = S_HEAD + tuple(f"{sd}_b{b}_{st}" for sd in ("bid", "ask") for b in range(NB) for st in STATS)
NS = len(S_COLS)


@njit(cache=True)
def run(ts, act, side, pidx, size, oid, nidx, tick, t04, gu, gmid, gsig, gflow, gsp, gmid30,
        min_usd, cap_bp, n_top, n_rand, aged_s, edges, seed, emit, R, RF, S, O):
    """One pass. emit=False only counts the rows R would hold (same random draws), so the caller can allocate R exactly. Returns (rows, entries)."""
    n = len(act)
    cap = n + 1
    o_side = np.zeros(cap, np.int8)
    o_idx = np.zeros(cap, np.int64)
    o_rem = np.zeros(cap)
    o_size0 = np.zeros(cap)
    o_tadd = np.zeros(cap, np.int64)
    o_t0 = np.zeros(cap, np.int64)
    o_alive = np.zeros(cap, np.bool_)
    o_row = np.full(cap, -1, np.int64)
    o_fillp = np.zeros(cap)
    o_filled = np.zeros(cap)
    o_nf = np.zeros(cap)
    q_n = np.zeros(cap)
    q_sh = np.zeros(cap)
    al = np.zeros(cap, np.int64)
    n_al = 0
    lv_sh = np.zeros((2, nidx))
    lv_n = np.zeros((2, nidx), np.int32)
    ah_n = np.zeros((2, nidx))
    ah_sh = np.zeros((2, nidx))
    orders = Dict.empty(key_type=types.int64, value_type=types.int64)
    nk = 0
    bb = -1
    ba = nidx
    np.random.seed(seed)
    gi = 0
    ng = len(gu)
    nrow = 0
    big = np.int64(9223372036854775807)
    for i in range(n + 1):
        tcur = ts[i] if i < n else big
        while gi < ng and gu[gi] < tcur:
            # ------------------------------------------------------------------ snapshot gi: state after every message with ts_recv <= gu[gi]
            mid = gmid[gi]
            sg = gsig[gi]
            fl = gflow[gi]
            uc = gu[gi]
            m = 0
            for z in range(n_al):
                k = al[z]
                if o_alive[k]:
                    al[m] = k
                    m += 1
            n_al = m
            for z in range(n_al):
                k = al[z]
                s = 0 if o_side[k] > 0 else 1
                j = o_idx[k]
                q_n[k] = ah_n[s, j]
                q_sh[k] = ah_sh[s, j]
                ah_n[s, j] += 1.0
                ah_sh[s, j] += o_rem[k]
            for z in range(n_al):
                k = al[z]
                s = 0 if o_side[k] > 0 else 1
                j = o_idx[k]
                ah_n[s, j] = 0.0
                ah_sh[s, j] = 0.0
                o_row[k] = -1
            S[gi, :] = np.nan
            S[gi, 0] = (uc - t04) / 1e9
            S[gi, 1] = mid
            S[gi, 2] = sg
            S[gi, 3] = fl
            S[gi, 4] = gsp[gi]
            S[gi, 5] = gmid30[gi]
            if bb >= 0:
                S[gi, 6] = bb * tick
                S[gi, 8] = lv_sh[0, bb]
                S[gi, 10] = lv_n[0, bb]
            if ba < nidx:
                S[gi, 7] = ba * tick
                S[gi, 9] = lv_sh[1, ba]
                S[gi, 11] = lv_n[1, ba]
            S[gi, 16] = n_al
            ok = np.isfinite(mid) and mid > 0.0
            sbv = np.zeros((2, NB, 5))
            c_k = np.empty(n_al + 1, np.int64)
            c_u = np.empty(n_al + 1)
            c_s = np.empty(n_al + 1, np.int8)
            nc = 0
            db1 = 0.0
            da1 = 0.0
            db2 = 0.0
            da2 = 0.0
            if ok:
                lo2 = int(mid * 0.98 / tick)
                hi2 = int(mid * 1.02 / tick) + 1
                mi = int(mid / tick)
                for j in range(max(lo2, 0), min(hi2, nidx)):
                    px = j * tick
                    if j <= mi:
                        v = lv_sh[0, j] * px
                        db2 += v
                        if j >= int(mid * 0.99 / tick):
                            db1 += v
                    if j >= mi:
                        v = lv_sh[1, j] * px
                        da2 += v
                        if j <= int(mid * 1.01 / tick) + 1:
                            da1 += v
                S[gi, 12] = db1
                S[gi, 13] = da1
                S[gi, 14] = db2
                S[gi, 15] = da2
                vscale = sg * np.sqrt(60.0) if (np.isfinite(sg) and sg > 0.0) else np.nan
                for z in range(n_al):
                    k = al[z]
                    s = 0 if o_side[k] > 0 else 1
                    p = o_idx[k] * tick
                    usd = o_rem[k] * p
                    d = (mid - p) / mid * 1e4 if s == 0 else (p - mid) / mid * 1e4
                    age = (uc - o_tadd[k]) / 1e9
                    if np.isfinite(vscale):
                        dv = d / vscale
                        b = 0
                        while b < 5 and dv >= edges[b]:
                            b += 1
                        sbv[s, b, 0] += usd
                        if age > aged_s:
                            sbv[s, b, 1] += usd
                        sbv[s, b, 2] += usd * age
                        sbv[s, b, 3] += 1.0
                        if usd > sbv[s, b, 4]:
                            sbv[s, b, 4] = usd
                    if abs(d) <= cap_bp and usd >= min_usd:
                        c_k[nc] = k
                        c_u[nc] = usd
                        c_s[nc] = s
                        nc += 1
                if np.isfinite(vscale):
                    for s in range(2):
                        for b in range(NB):
                            for st in range(5):
                                S[gi, 17 + (s * NB + b) * 5 + st] = sbv[s, b, st]
                # --- row selection: per side, the n_top largest by remaining $ (w = 1) and a random sample of the rest (w = 1 / inclusion probability)
                for s in range(2):
                    cnt = 0
                    for z in range(nc):
                        if c_s[z] == s:
                            cnt += 1
                    if cnt == 0:
                        continue
                    idxs = np.empty(cnt, np.int64)
                    vals = np.empty(cnt)
                    cc = 0
                    for z in range(nc):
                        if c_s[z] == s:
                            idxs[cc] = c_k[z]
                            vals[cc] = -c_u[z]
                            cc += 1
                    order = np.argsort(vals, kind="mergesort")
                    n_rest = cnt - n_top
                    pr = 1.0
                    if n_rest > n_rand:
                        pr = n_rand / n_rest
                    for rnk in range(cnt):
                        k = idxs[order[rnk]]
                        w = 1.0
                        if rnk >= n_top:
                            if pr < 1.0:
                                if np.random.random() >= pr:
                                    continue
                                w = 1.0 / pr
                        if emit:
                            r = nrow
                            j = o_idx[k]
                            p = j * tick
                            usd = o_rem[k] * p
                            d = (mid - p) / mid * 1e4 if s == 0 else (p - mid) / mid * 1e4
                            R[r, 0] = (uc - t04) / 1e9
                            R[r, 1] = 1.0 if s == 0 else -1.0
                            R[r, 2] = p
                            R[r, 3] = (uc - o_tadd[k]) / 1e9
                            R[r, 4] = (uc - o_t0[k]) / 1e9
                            R[r, 5] = o_size0[k]
                            R[r, 6] = o_rem[k]
                            R[r, 7] = usd
                            R[r, 8] = d
                            R[r, 9] = d / vscale if np.isfinite(vscale) else np.nan
                            R[r, 10] = lv_n[s, j]
                            R[r, 11] = lv_sh[s, j]
                            R[r, 12] = q_n[k]
                            R[r, 13] = q_sh[k]
                            if s == 0:
                                R[r, 14] = (bb - j) if bb >= 0 else np.nan
                            else:
                                R[r, 14] = (j - ba) if ba < nidx else np.nan
                            R[r, 15] = w
                            R[r, 16] = k
                            R[r, 17] = rnk + 1
                            R[r, 18] = db2 if s == 0 else da2
                            R[r, 19] = fl
                            R[r, 20] = sg
                            R[r, 21] = gsp[gi]
                            R[r, 22] = mid
                            R[r, 23] = gmid30[gi]
                            R[r, 24] = gi
                            R[r, 25] = cnt
                            RF[r] = 0
                            o_row[k] = r
                        nrow += 1
            gi += 1
        if i == n:
            break
        # ---------------------------------------------------------------------- message i
        a = act[i]
        sd = side[i]
        if a == 6:
            for z in range(n_al):
                k = al[z]
                if o_alive[k]:
                    o_alive[k] = False
                    O[k, 4] = (ts[i] - t04) / 1e9
                    O[k, 10] = 5
                    O[k, 9] = o_filled[k]
                    r = o_row[k]
                    if r >= 0 and emit:
                        RF[r] = RF[r] | 8 | 32
            lv_sh[:, :] = 0.0
            lv_n[:, :] = 0
            orders = Dict.empty(key_type=types.int64, value_type=types.int64)
            n_al = 0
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
            o_size0[k] = size[i]
            o_tadd[k] = ts[i]
            o_t0[k] = ts[i]
            o_alive[k] = True
            orders[oid[i]] = k
            al[n_al] = k
            n_al += 1
            O[k, 0] = sd
            O[k, 1] = j * tick
            O[k, 2] = size[i]
            O[k, 3] = (ts[i] - t04) / 1e9
            O[k, 4] = np.nan
            O[k, 5] = lv_n[s, j]
            O[k, 6] = lv_sh[s, j]
            O[k, 7] = gmid[gi - 1] if gi > 0 else np.nan
            if s == 0:
                O[k, 8] = (bb - j) if bb >= 0 else np.nan
            else:
                O[k, 8] = (j - ba) if ba < nidx else np.nan
            O[k, 9] = 0.0
            O[k, 10] = 0
            O[k, 11] = (ts[i] - t04) / 1e9
            O[k, 12] = 0.0
            lv_sh[s, j] += size[i]
            lv_n[s, j] += 1
            if s == 0:
                if j > bb:
                    bb = j
            else:
                if j < ba:
                    ba = j
        elif a == 4:
            if oid[i] in orders:
                k = orders[oid[i]]
                if o_nf[k] == 0.0:                          # distance of the order's price from its own side's touch at the moment of its first fill message
                    if o_side[k] > 0:
                        O[k, 13] = (bb - o_idx[k]) if bb >= 0 else np.nan
                    else:
                        O[k, 13] = (o_idx[k] - ba) if ba < nidx else np.nan
                o_fillp[k] += size[i]
                o_nf[k] += 1.0
        elif a == 2:
            if oid[i] in orders:
                k = orders[oid[i]]
                s = 0 if o_side[k] > 0 else 1
                j = o_idx[k]
                amt = min(o_rem[k], size[i])
                isfill = o_fillp[k] > 0.0
                flag = 0
                if isfill:
                    o_fillp[k] = max(0.0, o_fillp[k] - amt)
                    o_filled[k] += amt
                    flag = 1
                else:
                    flag = 2
                lv_sh[s, j] -= amt
                o_rem[k] -= amt
                if o_rem[k] <= 1e-9:
                    lv_n[s, j] -= 1
                    o_alive[k] = False
                    del orders[oid[i]]
                    flag = flag | 8
                    O[k, 4] = (ts[i] - t04) / 1e9
                    O[k, 9] = o_filled[k]
                    O[k, 12] = o_nf[k]
                    if isfill:
                        O[k, 10] = 1
                    elif o_filled[k] > 0.0:
                        O[k, 10] = 3
                    else:
                        O[k, 10] = 2
                elif not isfill:
                    flag = flag | 16
                r = o_row[k]
                if r >= 0 and emit:
                    RF[r] = RF[r] | flag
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
                lv_n[s, j] -= 1
                o_alive[k] = False
                O[k, 4] = (ts[i] - t04) / 1e9
                O[k, 9] = o_filled[k]
                O[k, 12] = o_nf[k]
                O[k, 10] = 4
                r = o_row[k]
                if r >= 0 and emit:
                    RF[r] = RF[r] | 4 | 8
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
                    o_size0[k2] = size[i]
                    o_tadd[k2] = ts[i]
                    o_t0[k2] = o_t0[k]
                    o_alive[k2] = True
                    orders[oid[i]] = k2
                    al[n_al] = k2
                    n_al += 1
                    O[k2, 0] = o_side[k]
                    O[k2, 1] = j2 * tick
                    O[k2, 2] = size[i]
                    O[k2, 3] = (ts[i] - t04) / 1e9
                    O[k2, 4] = np.nan
                    O[k2, 5] = lv_n[s, j2]
                    O[k2, 6] = lv_sh[s, j2]
                    O[k2, 7] = gmid[gi - 1] if gi > 0 else np.nan
                    O[k2, 8] = np.nan
                    O[k2, 9] = 0.0
                    O[k2, 10] = 0
                    O[k2, 11] = (o_t0[k] - t04) / 1e9
                    O[k2, 12] = 0.0
                    lv_sh[s, j2] += size[i]
                    lv_n[s, j2] += 1
                    if s == 0:
                        if j2 > bb:
                            bb = j2
                    else:
                        if j2 < ba:
                            ba = j2
    # entries still alive at the end of the data
    for k in range(nk):
        if o_alive[k]:
            O[k, 9] = o_filled[k]
            O[k, 12] = o_nf[k]
    return nrow, nk
