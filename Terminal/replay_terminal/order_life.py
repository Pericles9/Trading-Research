"""Every Nasdaq order as a life: when it was placed, at what price and size, how much of it was filled, and how it ended (filled, moved, or pulled).

mbo_store.py sums the orders at a price (the heat map, the L2 ladder). This module keeps them apart. Three tables from one replay of the messages:

  lives     one row per displayed order: side, price, size, t0, t1, shares filled, how it ended, shares ahead of it in the queue when it was placed
  removals  one row per message that took shares off an order: time, order, shares, kind (filled / moved / pulled)
  seconds   one row per second that had messages, stamped at the second's END: the touch, near-touch flows split by kind, near-touch depth and how much
            of it is old. This is `feed.orders` (indicators/_orders.py) and what the leg study reads.

Message semantics (checked on 24 random 2023 files, 1.68M messages): a fill (F) names the resting order and is always followed by the cancel (C) that takes the
shares off, so a C after an F is a FILL. Nasdaq's replace arrives as a C and then an A at the same nanosecond on the same side: that C is a MOVE (30% of the
non-fill cancels), the new order starts a new life at the back of the queue. Any other C is a PULL. There are no M messages in this archive; one would be
treated as a move. A trade (T) with side N met no displayed order: a hidden order, or an auction cross.

NASDAQ ONLY, display and measurement; the side is the exchange's own field against its own book. Nothing here writes to the purchased files.
Causality: the tables of a whole day hold how each order ENDED, which is the future at any earlier clock. Every view below is clipped at `clock` first: an
order still resting at the clock is returned as resting, with only the shares filled by then.
"""
from __future__ import annotations

import os
import threading
from collections import OrderedDict

import numba as nb
import numpy as np

from . import config as C
from . import legs as LG
from .day_store import session_window
from .mbo_store import raw_file

VERSION = 1
CACHE = C.CACHE_DIR / "mbo" / "life"
RESTING, FILLED, MOVED, PULLED = 0, 1, 2, 3
BAND = 0.01                                  # "near the touch": within 1% of the best price on the order's own side
OLD_NS = 60_000_000_000                      # an order is "old" once it has rested this long
SEC_COLS = ("bid", "ask", "add_b", "add_a", "fill_b", "fill_a", "move_b", "move_a", "pull_b", "pull_a", "dep_b", "dep_a", "old_b", "old_a", "big_b", "big_a",
            "n_b", "n_a", "hid", "prt", "msgs")
FLOW = ("add_b", "add_a", "fill_b", "fill_a", "move_b", "move_a", "pull_b", "pull_a", "hid", "prt", "msgs")


@nb.njit(cache=True)
def _live(act, isask, noside, lvl, sz, oid, ts, lvl_px, NO, nsec, t_sec0, band, old_ns):
    n = act.size
    NL = lvl_px.size
    na = 0
    for i in range(n):
        if act[i] == 1:
            na += 1
    L_ask = np.zeros(na, np.int8); L_lvl = np.zeros(na, np.int32); L_sz = np.zeros(na, np.int64); L_t0 = np.zeros(na, np.int64)
    L_t1 = np.full(na, np.iinfo(np.int64).max, np.int64); L_fill = np.zeros(na, np.int64); L_end = np.zeros(na, np.int8); L_ahead = np.zeros(na, np.int64)
    R_t = np.zeros(n, np.int64); R_o = np.zeros(n, np.int32); R_s = np.zeros(n, np.int64); R_k = np.zeros(n, np.int8)
    cur = np.full(NO, -1, np.int32)              # order id -> its live row
    rem = np.zeros(na, np.int64)
    pend = np.zeros(na, np.int64)                # shares named by a fill, waiting for the cancel that removes them
    dep = np.zeros((2, NL), np.int64); old = np.zeros((2, NL), np.int64); cnt = np.zeros((2, NL), np.int32)
    head = np.full((2, NL), -1, np.int32)        # linked list of the live orders of a level (for the largest single order)
    nxt = np.full(na, -1, np.int32); prv = np.full(na, -1, np.int32)
    matured = np.zeros(na, np.int8)
    mp = 0                                       # orders [0, mp) have been looked at for maturity
    bb = -1; ba = NL
    S = np.zeros((nsec, 1 + 21), np.float64)
    fl = np.zeros(11, np.float64)
    k = 0; nr = 0; ns = 0
    i = 0
    while i < n:
        sec = -((t_sec0 - ts[i]) // 1_000_000_000)          # ceil: the row is stamped at the end of its second
        fl[:] = 0.0
        while i < n and -((t_sec0 - ts[i]) // 1_000_000_000) == sec:
            a = act[i]
            fl[10] += 1
            if a == 1:
                sd = isask[i]; p = lvl[i]
                r = k; k += 1
                L_ask[r] = sd; L_lvl[r] = p; L_sz[r] = sz[i]; L_t0[r] = ts[i]; L_ahead[r] = dep[sd, p]
                rem[r] = sz[i]; cur[oid[i]] = r
                dep[sd, p] += sz[i]; cnt[sd, p] += 1
                nxt[r] = head[sd, p]
                if head[sd, p] >= 0:
                    prv[head[sd, p]] = r
                head[sd, p] = r
                if sd == 0:
                    if bb < 0 or lvl_px[p] >= lvl_px[bb] * (1 - band):
                        fl[0] += sz[i] * lvl_px[p]
                    if p > bb:
                        bb = p
                else:
                    if ba >= NL or lvl_px[p] <= lvl_px[ba] * (1 + band):
                        fl[1] += sz[i] * lvl_px[p]
                    if p < ba:
                        ba = p
            elif a == 4:
                r = cur[oid[i]]
                if r >= 0:
                    pend[r] += sz[i]
            elif a == 2 or a == 3:
                r = cur[oid[i]]
                if r >= 0:
                    sd = L_ask[r]; p = L_lvl[r]
                    q = min(sz[i], rem[r]) if a == 2 else rem[r]
                    if a == 2 and pend[r] > 0:
                        kind = 1; pend[r] = max(pend[r] - q, 0); L_fill[r] += q
                    elif a == 3 or (i + 1 < n and act[i + 1] == 1 and ts[i + 1] == ts[i] and isask[i + 1] == sd):
                        kind = 2
                    else:
                        kind = 3
                    near = lvl_px[p] >= lvl_px[bb] * (1 - band) if sd == 0 and bb >= 0 else (lvl_px[p] <= lvl_px[ba] * (1 + band) if ba < NL else False)
                    if near or kind == 1:
                        fl[2 * kind + sd] += q * lvl_px[p]
                    rem[r] -= q; dep[sd, p] -= q
                    if matured[r]:
                        old[sd, p] -= q
                    R_t[nr] = ts[i]; R_o[nr] = r; R_s[nr] = q; R_k[nr] = kind; nr += 1
                    if rem[r] <= 0:
                        L_t1[r] = ts[i]; L_end[r] = kind; cur[oid[i]] = -1; cnt[sd, p] -= 1
                        if prv[r] >= 0:
                            nxt[prv[r]] = nxt[r]
                        else:
                            head[sd, p] = nxt[r]
                        if nxt[r] >= 0:
                            prv[nxt[r]] = prv[r]
                        if sd == 0:
                            while bb >= 0 and dep[0, bb] <= 0:
                                bb -= 1
                        else:
                            while ba < NL and dep[1, ba] <= 0:
                                ba += 1
            elif a == 5:
                v = sz[i] * lvl_px[lvl[i]] if lvl[i] >= 0 else 0.0
                fl[9] += v
                if noside[i]:
                    fl[8] += v
            elif a == 6:                                     # clear: every resting order ends here (kind 3)
                for r in range(k):
                    if L_end[r] == 0:
                        L_t1[r] = ts[i]; L_end[r] = 3; rem[r] = 0
                dep[:] = 0; old[:] = 0; cnt[:] = 0; head[:] = -1; cur[:] = -1; bb = -1; ba = NL
            i += 1
        t_end = t_sec0 + sec * 1_000_000_000
        while mp < k and L_t0[mp] <= t_end - old_ns:
            if L_end[mp] == 0:
                matured[mp] = 1; old[L_ask[mp], L_lvl[mp]] += rem[mp]
            mp += 1
        S[ns, 0] = sec
        S[ns, 1] = lvl_px[bb] if bb >= 0 else np.nan
        S[ns, 2] = lvl_px[ba] if ba < NL else np.nan
        for c in range(8):
            S[ns, 3 + c] = fl[c]
        for sd in range(2):
            d = 0.0; o = 0.0; big = 0; c = 0; bigv = 0.0
            p = bb if sd == 0 else ba
            while (p >= 0 and lvl_px[p] >= lvl_px[bb] * (1 - band)) if sd == 0 else (p < NL and lvl_px[p] <= lvl_px[ba] * (1 + band)):
                if dep[sd, p] > 0:
                    d += dep[sd, p] * lvl_px[p]; o += old[sd, p] * lvl_px[p]; c += cnt[sd, p]
                    r = head[sd, p]
                    while r >= 0:
                        bigv = max(bigv, rem[r] * lvl_px[p]); r = nxt[r]
                p += -1 if sd == 0 else 1
            S[ns, 11 + sd] = d; S[ns, 13 + sd] = o; S[ns, 15 + sd] = bigv; S[ns, 17 + sd] = c
        S[ns, 19] = fl[8]; S[ns, 20] = fl[9]; S[ns, 21] = fl[10]
        ns += 1
    return L_ask[:k], L_lvl[:k], L_sz[:k], L_t0[:k], L_t1[:k], L_fill[:k], L_end[:k], L_ahead[:k], R_t[:nr].copy(), R_o[:nr].copy(), R_s[:nr].copy(), R_k[:nr].copy(), S[:ns].copy()


def build(d: dict, t0400: int) -> dict:
    """The three tables from raw message columns (action, side, price fixed-point 1e-9, size, order_id, ts), already in time order. `t0400`: 04:00 ET, ns."""
    act = np.asarray(d["action"]); side = np.asarray(d["side"]); ts = np.asarray(d["ts"], np.int64)
    code = np.zeros(act.size, np.int8)
    for ch, c in (("A", 1), ("C", 2), ("M", 3), ("F", 4), ("T", 5), ("R", 6)):
        code[act == ch] = c
    px = np.asarray(d["price"], np.int64)
    priced = (px > 0) & (px < 10 ** 14)
    code[(code == 1) & ~priced] = 0
    upx = np.unique(px[priced]) if priced.any() else np.zeros(1, np.int64)
    lvl = np.where(priced, np.searchsorted(upx, np.where(priced, px, upx[0])), -1).astype(np.int32)
    uo, oid = np.unique(np.asarray(d["order_id"]).astype(np.int64), return_inverse=True)
    nsec = int(np.unique(-((np.int64(t0400) - ts) // 1_000_000_000)).size)
    r = _live(code, (side == "A").astype(np.int8), side == "N", lvl, np.asarray(d["size"], np.int64), oid.astype(np.int64), ts, upx / 1e9, uo.size, nsec, np.int64(t0400), BAND, OLD_NS)
    hid = (code == 5) & (side == "N") & priced
    out = {"o_ask": r[0], "o_px": (upx / 1e9)[r[1]], "o_sz": r[2], "o_t0": r[3], "o_t1": r[4], "o_fill": r[5], "o_end": r[6], "o_ahead": r[7],
           "r_t": r[8], "r_o": r[9], "r_s": r[10], "r_k": r[11], "h_t": ts[hid], "h_px": px[hid] / 1e9, "h_s": np.asarray(d["size"], np.int64)[hid]}
    S = r[12]
    out["t"] = S[:, 0] * 1000.0
    for j, c in enumerate(SEC_COLS):
        out[c] = S[:, 1 + j]
    return out


def read_raw(path, recv: bool = False) -> dict:
    """Message columns in time order: the exchange clock for display (`ts_event`, as mbo_store), or the time received (`ts_recv`, as the feed).

    Files that run past midnight UTC (19:00 ET, November to March) carry a snapshot there: a clear and every resting order again, stamped with the time each
    was FIRST placed. The book already holds those orders, so the snapshot rows (flag 32) are dropped. Sorting them in by time would clear the book in the
    morning; checked on 400 days of 2023: 159 have one, and without it no file goes back in time."""
    import pyarrow as pa
    import pyarrow.csv as pc
    key = "ts_recv" if recv else "ts_event"
    with pa.OSFile(str(path)) as f, pa.CompressedInputStream(f, "zstd") as s:
        t = pc.read_csv(s, convert_options=pc.ConvertOptions(include_columns=[key, "action", "side", "price", "size", "order_id", "flags"]))
    keep = (t["flags"].to_numpy() & 32) == 0
    d = {k: t[k].to_numpy(zero_copy_only=False)[keep] for k in ("action", "side", "price", "size", "order_id")}
    d["ts"] = np.maximum.accumulate(t[key].to_numpy()[keep])
    return d


class OrderStore:
    """Per-day order tables for the Terminal's panels, built on first use from the purchased file and cached (cache/mbo/life/, deletable)."""

    def __init__(self, mbo, max_days: int = 3):
        self.mbo = mbo; self._days: OrderedDict = OrderedDict(); self._lock = threading.Lock(); self._max = max_days

    def day(self, ticker: str, date: str) -> dict | None:
        row = self.mbo.inventory().get((ticker, date))
        if row is None:
            return None
        key = (ticker, date, row["sha256"][:12])
        with self._lock:
            if key in self._days:
                self._days.move_to_end(key)
                return self._days[key]
            CACHE.mkdir(parents=True, exist_ok=True)
            f = CACHE / f"{ticker}_{date}_{key[2]}_v{VERSION}.npz"
            d = None
            if f.is_file():
                try:
                    with np.load(f) as z:
                        d = {k: z[k] for k in z.files}
                except Exception:                            # half-written or damaged: rebuild
                    d = None
            t0400 = session_window(date)[2]
            if d is None:
                d = build(read_raw(raw_file(row)), t0400)
                tmp = f.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp.npz")
                np.savez_compressed(tmp, **d)
                os.replace(tmp, f)
            d["t0400"] = t0400
            self._days[key] = d
            while len(self._days) > self._max:
                self._days.popitem(last=False)
            return d

    # ------------------------------------------------------------ the order map
    def orders(self, ticker, date, t0, t1, p0, p1, clock, budget=20000, min_sz=0, min_life_ms=0.0, show="all"):
        """Orders that rested at some moment of [t0, t1] ms and inside [p0, p1], as of `clock`. Above `budget` the ones with the most shares x time in view are
        sent (header: n of n_match). `show` = all | filled | pulled | moved | resting, judged as of the clock."""
        d = self.day(ticker, date)
        if d is None:
            return {"has": False, "n": 0}, {}
        base = d["t0400"]; ns = lambda ms: base + int(round(ms * 1e6))
        hi = t1 if clock is None else min(t1, clock)
        a, b = ns(t0), ns(hi)
        cut = np.iinfo(np.int64).max - 1 if clock is None else ns(clock)
        k = int(np.searchsorted(d["o_t0"], b, side="right"))
        end = d["o_t1"][:k]; dead = end <= cut
        m = (end >= a) & (d["o_px"][:k] >= p0 - 1e-9) & (d["o_px"][:k] <= p1 + 1e-9) & (d["o_sz"][:k] >= min_sz)
        state = np.where(dead, d["o_end"][:k], RESTING)
        if min_life_ms > 0:
            m &= np.where(dead, end, min(cut, b)) - d["o_t0"][:k] >= min_life_ms * 1e6
        # partial fills count as filled: the order did trade
        i0, i1 = 0, int(np.searchsorted(d["r_t"], cut, side="right"))
        fills = d["o_fill"][:k] if clock is None else np.bincount(d["r_o"][i0:i1][d["r_k"][i0:i1] == FILLED], weights=d["r_s"][i0:i1][d["r_k"][i0:i1] == FILLED], minlength=d["o_t0"].size)[:k].astype(np.int64)
        if show != "all":
            m &= {"filled": fills > 0, "pulled": state == PULLED, "moved": state == MOVED, "resting": state == RESTING}[show]
        idx = np.flatnonzero(m)
        n_match = idx.size
        if n_match > budget:
            vis = (np.minimum(end[idx], b) - np.maximum(d["o_t0"][idx], a)).astype(np.float64) + (b - a) / 2000.0     # a flash still counts as about a pixel
            w = vis * d["o_sz"][idx]
            idx = np.sort(idx[np.argpartition(-w, budget)[:budget]])
        ms = lambda v: (v - base) / 1e6
        t_end = np.where(dead[idx], np.minimum(end[idx], cut), min(cut, b) if clock is not None else b)
        arr = {"id": idx.astype(np.int32), "ask": d["o_ask"][idx], "px": d["o_px"][idx], "sz": np.minimum(d["o_sz"][idx], 2**31 - 1).astype(np.int32), "t0": ms(d["o_t0"][idx]), "t1": ms(t_end),
               "fill": np.minimum(fills[idx], 2**31 - 1).astype(np.int32), "end": state[idx].astype(np.int8), "ahead": np.minimum(d["o_ahead"][idx], 2**31 - 1).astype(np.int32)}
        s0, s1 = np.searchsorted(d["h_t"], [a, b + 1])
        hk = np.arange(s0, s1); hk = hk[(d["h_px"][hk] >= p0) & (d["h_px"][hk] <= p1)]
        if hk.size > 4000:
            hk = np.sort(hk[np.argpartition(-d["h_s"][hk], 4000)[:4000]])
        arr.update(ht=ms(d["h_t"][hk]), hpx=d["h_px"][hk], hs=np.minimum(d["h_s"][hk], 2**31 - 1).astype(np.int32))
        return {"has": True, "n": int(idx.size), "n_match": int(n_match), "n_hidden": int(hk.size), "t0_ms": float(t0), "t1_ms": float(hi), "clock_ms": clock}, arr

    # ------------------------------------------------------------ the flow panes
    def flow(self, ticker, date, t0, t1, clock, bins=400):
        """The per-second rows of [t0, t1] summed into whole-second bins (1-2-5 ladder); depth and touch columns take the bin's last value."""
        d = self.day(ticker, date)
        if d is None:
            return {"has": False, "n": 0}, {}
        hi = t1 if clock is None else min(t1, clock)
        i0, i1 = np.searchsorted(d["t"], [t0, hi], side="right")
        w = 1000.0
        for q in (1, 2, 5, 10, 20, 30, 60, 120, 300, 600, 1200, 3600):
            w = q * 1000.0
            if (t1 - t0) / w <= bins:
                break
        t = d["t"][i0:i1]
        if not t.size:
            return {"has": True, "n": 0, "bin_ms": w}, {c: np.zeros(0) for c in ("t",) + SEC_COLS}
        b = np.ceil(t / w).astype(np.int64)
        st = np.flatnonzero(np.r_[True, b[1:] != b[:-1]]); last = np.r_[st[1:], t.size] - 1
        arr = {"t": b[st] * w}
        for c in SEC_COLS:
            v = d[c][i0:i1]
            arr[c] = np.add.reduceat(v, st) if c in FLOW else v[last]
        return {"has": True, "n": int(st.size), "bin_ms": w, "clock_ms": clock}, arr

    # ------------------------------------------------------------ the queue at one instant
    def queue(self, ticker, date, t, depth, clock, recent_ms=5000.0):
        """The orders resting at `t` ms (clipped to `clock`), best `depth` levels a side, front of the queue first: price, shares left, placed at, plus what
        was added / filled / moved / pulled at each of those prices in the last `recent_ms`."""
        d = self.day(ticker, date)
        if d is None:
            return {"has": False, "n": 0}, {}
        te = float(t) if clock is None else min(float(t), float(clock))
        cut = d["t0400"] + int(round(te * 1e6))
        k = int(np.searchsorted(d["o_t0"], cut, side="right"))
        live = np.flatnonzero(d["o_t1"][:k] > cut)
        i1 = int(np.searchsorted(d["r_t"], cut, side="right"))
        gone = np.bincount(d["r_o"][:i1], weights=d["r_s"][:i1], minlength=max(k, 1))
        lev, sel = [], []
        i0 = int(np.searchsorted(d["r_t"], cut - int(recent_ms * 1e6), side="right")); a0 = int(np.searchsorted(d["o_t0"], cut - int(recent_ms * 1e6), side="right"))
        ro, rs, rk = d["r_o"][i0:i1], d["r_s"][i0:i1], d["r_k"][i0:i1]
        for sd in (0, 1):
            L = live[d["o_ask"][live] == sd]
            ps = np.unique(d["o_px"][L]); ps = ps[::-1][:depth] if sd == 0 else ps[:depth]
            for p in ps:
                q = L[d["o_px"][L] == p]                       # rows are in arrival order, which is queue order
                hit = (d["o_px"][ro] == p) & (d["o_ask"][ro] == sd)
                ad = np.arange(a0, k); ad = ad[(d["o_px"][ad] == p) & (d["o_ask"][ad] == sd)]
                lev.append((sd, p, sum(map(len, sel)), q.size, d["o_sz"][ad].sum(), rs[hit & (rk == 1)].sum(), rs[hit & (rk == 2)].sum(), rs[hit & (rk == 3)].sum()))
                sel.append(q)
        idx = np.concatenate(sel) if sel else np.zeros(0, np.int64)
        V = np.array(lev, np.float64).reshape(-1, 8)
        arr = {"ask": V[:, 0].astype(np.int8), "px": V[:, 1], "off": V[:, 2].astype(np.int32), "cnt": V[:, 3].astype(np.int32), "add": V[:, 4], "fil": V[:, 5], "mov": V[:, 6], "pul": V[:, 7],
               "o_id": idx.astype(np.int32), "o_left": np.minimum(d["o_sz"][idx] - gone[idx], 2**31 - 1).astype(np.int32), "o_t0": (d["o_t0"][idx] - d["t0400"]) / 1e6}
        return {"has": True, "n": int(idx.size), "t_ms": te, "clock_ms": clock, "recent_ms": recent_ms}, arr

    # ------------------------------------------------------------ leg / pause / pullback, as known at the clock
    def legs(self, ticker, date, clock, **params):
        d = self.day(ticker, date)
        if d is None:
            return {"has": False, "segments": []}
        k = d["t"].size if clock is None else int(np.searchsorted(d["t"], clock, side="right"))
        segs, pauses = LG.label(d["t"][:k], d["bid"][:k], d["ask"][:k], end_s=None if clock is None else int(clock // 1000), **params)
        return {"has": True, "clock_ms": clock, "segments": segs, "pauses": pauses, "params": {**LG.PARAMS, **params}}
