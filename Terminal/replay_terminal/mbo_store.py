"""Nasdaq MBO (Databento XNAS.ITCH, bought into data/databento_mbo/) as a chart layer: inventory, book rebuild, LOD view.

Read-only on the purchased files; derived tracks are cached under cache/mbo/ (deletable). Nothing here touches the trade tape.
Book semantics (verified on the pilot, results/databento_mbo/artifacts/pilot_validation.json: 0 unknown order ids, 0 negative sizes
on 20 event-days): Add / Cancel / Modify / Clear change the book; Trade and Fill are informational (the size leaves via the Cancel).
Display only: the layer is Nasdaq's own displayed book, not the consolidated market. `ts_event` is the exchange clock; in Replay a row is
shown once its ts_event is at or before the clock (the SIP tape trails it by a few tens of microseconds at the median, DATA_NOTES).
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
from collections import OrderedDict

import numba as nb
import numpy as np

from . import config as C
from . import lod
from .day_store import session_window

MBO_DIR = C.DATA_ROOT / "databento_mbo"
MANIFEST = MBO_DIR / "manifest.jsonl"
CACHE = C.CACHE_DIR / "mbo"
TRACK_VERSION = 4
ROUND_LOT = 100
UNDEF_PRICE = 9223372036854775807
NO_ASK = 1 << 62


def build_track_py(act, side, px, sz, oid, ts) -> dict:
    """Pure-Python reference of build_track (slow; kept for tests and as the readable definition). Replay MBO messages into top-of-book change rows. Inputs are equal-length sequences; prices are fixed-point ints (1e-9).

    A row is emitted whenever the best bid / best ask (any size), the best round-lot bid / ask (price level with >= 100 shares, which is
    what the consolidated NBBO is built from) or the displayed size at the best bid / ask changes. Plain dicts, no look-ahead: row i
    depends only on messages <= i."""
    bids: dict[int, int] = {}
    asks: dict[int, int] = {}
    orders: dict[int, list] = {}                 # id -> [is_ask, price, size]
    bb, ba, rb, ra = 0, NO_ASK, 0, NO_ASK
    last = None
    T, BB, BA, RB, RA, BS, AS = ([] for _ in range(7))
    unknown = 0

    def fix_after(isask, p):
        """Update best / best round-lot for one side after the level at price p changed."""
        nonlocal bb, ba, rb, ra
        book = asks if isask else bids
        s = book.get(p, 0)
        if s <= 0 and p in book:
            del book[p]
            s = 0
        if isask:
            if s > 0 and p < ba: ba = p
            elif p == ba and s <= 0: ba = min(book) if book else NO_ASK
            if s >= ROUND_LOT and p < ra: ra = p
            elif p == ra and s < ROUND_LOT: ra = min((q for q, v in book.items() if v >= ROUND_LOT), default=NO_ASK)
        else:
            if s > 0 and p > bb: bb = p
            elif p == bb and s <= 0: bb = max(book) if book else 0
            if s >= ROUND_LOT and p > rb: rb = p
            elif p == rb and s < ROUND_LOT: rb = max((q for q, v in book.items() if v >= ROUND_LOT), default=0)

    for a, sd, p, s, o, t in zip(act, side, px, sz, oid, ts):
        if a == "A":
            k = sd == "A"
            orders[o] = [k, p, s]
            book = asks if k else bids
            book[p] = book.get(p, 0) + s
            fix_after(k, p)
        elif a == "C":
            r = orders.get(o)
            if r is None:
                unknown += 1; continue
            book = asks if r[0] else bids
            book[r[1]] -= s; r[2] -= s
            if r[2] <= 0: del orders[o]
            fix_after(r[0], r[1])
        elif a == "M":
            r = orders.get(o)
            if r is None:
                unknown += 1
                k = sd == "A"; r = orders[o] = [k, p, 0]
            book = asks if r[0] else bids
            book[r[1]] -= r[2]; old = r[1]
            fix_after(r[0], old)
            r[1], r[2] = p, s
            book[p] = book.get(p, 0) + s
            fix_after(r[0], p)
        elif a == "R":
            orders.clear(); bids.clear(); asks.clear(); bb, ba, rb, ra = 0, NO_ASK, 0, NO_ASK
        else:
            continue                              # T, F, N: no book change
        cur = (bb, ba, rb, ra, bids.get(bb, 0) if bb else 0, asks.get(ba, 0) if ba != NO_ASK else 0)
        if cur != last:
            last = cur
            T.append(t); BB.append(bb); BA.append(ba); RB.append(rb); RA.append(ra); BS.append(cur[4]); AS.append(cur[5])
    f = lambda L, none: np.where(np.asarray(L, dtype=np.int64) == none, np.nan, np.asarray(L, dtype=np.float64) / 1e9)
    return {"t_ns": np.asarray(T, dtype=np.int64), "bid": f(BB, 0), "ask": f(BA, NO_ASK), "rbid": f(RB, 0), "rask": f(RA, NO_ASK),
            "bsz": np.asarray(BS, dtype=np.int64), "asz": np.asarray(AS, dtype=np.int64), "unknown_ids": np.int64(unknown)}


# ---------------------------------------------------------------- numba rebuild (production path) + heatmap raster
@nb.njit(cache=True)
def _fix(isask, p, bsz, asz, st, NL, rl):
    """Update best / best round-lot (st = [bid, ask, rbid, rask] level indices; -1 / NL = none) after the level at index p changed."""
    if isask:
        s = asz[p]
        if s > 0 and p < st[1]:
            st[1] = p
        elif p == st[1] and s <= 0:
            q = p + 1
            while q < NL and asz[q] <= 0:
                q += 1
            st[1] = q
        if s >= rl and p < st[3]:
            st[3] = p
        elif p == st[3] and s < rl:
            q = p + 1
            while q < NL and asz[q] < rl:
                q += 1
            st[3] = q
    else:
        s = bsz[p]
        if s > 0 and p > st[0]:
            st[0] = p
        elif p == st[0] and s <= 0:
            q = p - 1
            while q >= 0 and bsz[q] <= 0:
                q -= 1
            st[0] = q
        if s >= rl and p > st[2]:
            st[2] = p
        elif p == st[2] and s < rl:
            q = p - 1
            while q >= 0 and bsz[q] < rl:
                q -= 1
            st[2] = q


@nb.njit(cache=True)
def _replay_nb(act, isask, lvl, sz, oid, ts, NL, NO, rl, ev_cap):
    n = act.size
    o_ask = np.zeros(NO, np.int8)
    o_lvl = np.full(NO, -1, np.int32)
    o_sz = np.zeros(NO, np.int64)
    bsz = np.zeros(NL, np.int64)
    asz = np.zeros(NL, np.int64)
    bn = np.zeros(NL, np.int32)                  # resting orders per (level, side)
    an = np.zeros(NL, np.int32)
    st = np.empty(4, np.int64)
    st[0] = -1; st[1] = NL; st[2] = -1; st[3] = NL
    T = np.empty(n, np.int64); R = np.empty((n, 4), np.int32); S = np.empty((n, 2), np.int64)
    ET = np.empty(ev_cap, np.int64); EK = np.empty(ev_cap, np.int32); ES = np.empty(ev_cap, np.int32); EN = np.empty(ev_cap, np.int32)
    nt = 0; ne = 0; unknown = 0
    have = False
    l0 = l1 = l2 = l3 = -9; l4 = l5 = -9
    for i in range(n):
        a = act[i]
        if a == 1:
            o = oid[i]; k = isask[i]; p = lvl[i]
            o_ask[o] = k; o_lvl[o] = p; o_sz[o] = sz[i]
            if k == 1:
                asz[p] += sz[i]; an[p] += 1
                ET[ne] = ts[i]; EK[ne] = 2 * p + 1; ES[ne] = min(asz[p], 2147483647); EN[ne] = an[p]; ne += 1
            else:
                bsz[p] += sz[i]; bn[p] += 1
                ET[ne] = ts[i]; EK[ne] = 2 * p; ES[ne] = min(bsz[p], 2147483647); EN[ne] = bn[p]; ne += 1
            _fix(k == 1, p, bsz, asz, st, NL, rl)
        elif a == 2:
            o = oid[i]
            if o_lvl[o] < 0:
                unknown += 1
                continue
            p = o_lvl[o]; k = o_ask[o]
            o_sz[o] -= sz[i]
            gone = o_sz[o] <= 0
            if gone:
                o_lvl[o] = -1
            if k == 1:
                asz[p] -= sz[i]
                if gone:
                    an[p] -= 1
                ET[ne] = ts[i]; EK[ne] = 2 * p + 1; ES[ne] = min(asz[p], 2147483647); EN[ne] = an[p]; ne += 1
            else:
                bsz[p] -= sz[i]
                if gone:
                    bn[p] -= 1
                ET[ne] = ts[i]; EK[ne] = 2 * p; ES[ne] = min(bsz[p], 2147483647); EN[ne] = bn[p]; ne += 1
            _fix(k == 1, p, bsz, asz, st, NL, rl)
        elif a == 3:
            o = oid[i]
            known = o_lvl[o] >= 0
            if not known:
                unknown += 1
                o_ask[o] = isask[i]; o_lvl[o] = lvl[i]; o_sz[o] = 0
            po = o_lvl[o]; k = o_ask[o]
            if k == 1:
                asz[po] -= o_sz[o]
                if known:
                    an[po] -= 1
                ET[ne] = ts[i]; EK[ne] = 2 * po + 1; ES[ne] = min(asz[po], 2147483647); EN[ne] = an[po]; ne += 1
            else:
                bsz[po] -= o_sz[o]
                if known:
                    bn[po] -= 1
                ET[ne] = ts[i]; EK[ne] = 2 * po; ES[ne] = min(bsz[po], 2147483647); EN[ne] = bn[po]; ne += 1
            _fix(k == 1, po, bsz, asz, st, NL, rl)
            p = lvl[i]; o_lvl[o] = p; o_sz[o] = sz[i]
            if k == 1:
                asz[p] += sz[i]; an[p] += 1
                ET[ne] = ts[i]; EK[ne] = 2 * p + 1; ES[ne] = min(asz[p], 2147483647); EN[ne] = an[p]; ne += 1
            else:
                bsz[p] += sz[i]; bn[p] += 1
                ET[ne] = ts[i]; EK[ne] = 2 * p; ES[ne] = min(bsz[p], 2147483647); EN[ne] = bn[p]; ne += 1
            _fix(k == 1, p, bsz, asz, st, NL, rl)
        elif a == 4:
            for l in range(NL):
                if bsz[l] != 0 or bn[l] != 0:
                    ET[ne] = ts[i]; EK[ne] = 2 * l; ES[ne] = 0; EN[ne] = 0; ne += 1
                if asz[l] != 0 or an[l] != 0:
                    ET[ne] = ts[i]; EK[ne] = 2 * l + 1; ES[ne] = 0; EN[ne] = 0; ne += 1
            bsz[:] = 0; asz[:] = 0; bn[:] = 0; an[:] = 0; o_lvl[:] = -1
            st[0] = -1; st[1] = NL; st[2] = -1; st[3] = NL
        else:
            continue
        bs = bsz[st[0]] if st[0] >= 0 else 0
        as_ = asz[st[1]] if st[1] < NL else 0
        if (not have) or st[0] != l0 or st[1] != l1 or st[2] != l2 or st[3] != l3 or bs != l4 or as_ != l5:
            have = True
            l0 = st[0]; l1 = st[1]; l2 = st[2]; l3 = st[3]; l4 = bs; l5 = as_
            T[nt] = ts[i]; R[nt, 0] = st[0]; R[nt, 1] = st[1]; R[nt, 2] = st[2]; R[nt, 3] = st[3]; S[nt, 0] = bs; S[nt, 1] = as_
            nt += 1
    return T[:nt], R[:nt], S[:nt], ET[:ne], EK[:ne], ES[:ne], EN[:ne], unknown


def build_track(act, side, px, sz, oid, ts) -> dict:
    """Top-of-book change rows (same definition as build_track_py), the per-(level, side) size-change events the heatmap is built from
    (ev_t, ev_key = 2 * level + (1 if ask), ev_sz = that side's total size at that level AFTER the event, ev_n = its order count) and the
    Nasdaq trades (action T: tr_t, tr_px, tr_sz, tr_side = +1 buyer was the aggressor, -1 seller, 0 none; the exchange's own field).
    Inputs: equal-length sequences (act/side as 1-char strings, px as fixed-point ints, 1e-9). Row i depends only on messages <= i."""
    act = np.asarray(act); side = np.asarray(side)
    px = np.asarray(px, dtype=np.int64); sz = np.asarray(sz, dtype=np.int64); oid = np.asarray(oid, dtype=np.int64); ts = np.asarray(ts, dtype=np.int64)
    n = act.size
    codes = np.zeros(n, np.int8)
    for ch, c in (("A", 1), ("C", 2), ("M", 3), ("R", 4)):
        codes[act == ch] = c
    priced = (codes == 1) | (codes == 3)
    upx = np.unique(px[priced]) if priced.any() else np.zeros(0, np.int64)
    lvl = np.full(n, -1, np.int32)
    lvl[priced] = np.searchsorted(upx, px[priced])
    uo, oidx = np.unique(oid, return_inverse=True)
    NL, NO = int(upx.size), int(uo.size)
    cap = 2 * n + 8 + int((codes == 4).sum()) * max(NL, 1) * 2
    T, R, S, ET, EK, ES, EN, unknown = _replay_nb(codes, (side == "A").astype(np.int8), lvl, sz, oidx.astype(np.int32), ts, NL, NO, ROUND_LOT, cap)
    pf = upx.astype(np.float64) / 1e9
    price = lambda idx, none: np.where(idx == none, np.nan, pf[np.clip(idx, 0, max(NL - 1, 0))] if NL else np.nan)
    tm = act == "T"
    return {"t_ns": T, "bid": price(R[:, 0], -1), "ask": price(R[:, 1], NL), "rbid": price(R[:, 2], -1), "rask": price(R[:, 3], NL),
            "bsz": S[:, 0].copy(), "asz": S[:, 1].copy(), "unknown_ids": np.int64(unknown),
            "lvl_px": pf, "ev_t": ET, "ev_key": EK, "ev_sz": ES, "ev_n": EN,
            "tr_t": ts[tm].astype(np.int64), "tr_px": np.where(px[tm] == 0, np.nan, px[tm] / 1e9), "tr_sz": sz[tm].astype(np.int64),
            "tr_side": np.where(side[tm] == "B", 1, np.where(side[tm] == "A", -1, 0)).astype(np.int8)}


QMAX = 127                                   # heat cell byte = 2 * q + side (side 1 = ask); q = 1 + floor(126 ln(1 + size) / SMAX_LOG), 0 = nothing
SMAX_LOG = float(np.log1p(1e6))              # sizes of a million shares and over share the top q


def q_of(size: float) -> int:
    return int(min(max(1 + int(126.0 * np.log1p(size) / SMAX_LOG), 1), QMAX))


@nb.njit(cache=True)
def _raster_nb(ev_t, ev_key, ev_sz, lvl_px, t_lo, bin_ns, nx, end_ns, p0, h, ny, smax_log, peak):
    """Heat raster out[row, col] (row 0 = the lowest price row p0, col 0 = the bin starting at t_lo). Per (level, side) key and bin the value is the
    time-weighted MEAN resting size (peak = False) or the PEAK size held for a positive time inside the bin (peak = True); a cell takes the
    largest value over the keys that fall in its price row, and records the side (low bit) of the key that gave it. Events at or after
    end_ns are never read (the Replay clock), so every column is a function of the messages before it only."""
    NK = lvl_px.size * 2
    state = np.zeros(NK, np.int64)
    out = np.zeros((ny, nx), np.uint8)
    k_lo = 2 * np.searchsorted(lvl_px, p0 - 1e-9)
    k_hi = 2 * np.searchsorted(lvl_px, p0 + ny * h - 1e-9)
    n = ev_t.size
    i = 0
    while i < n and ev_t[i] < t_lo:
        state[ev_key[i]] = ev_sz[i]
        i += 1
    acc = np.zeros(NK, np.float64)
    last = np.zeros(NK, np.int64)
    mx = np.zeros(NK, np.int64)
    nvalid = 0
    for col in range(nx):
        bs = t_lo + col * bin_ns
        if bs >= end_ns:
            break
        be = min(bs + bin_ns, end_ns)
        dt = float(be - bs)
        for k in range(k_lo, k_hi):
            acc[k] = 0.0; last[k] = bs; mx[k] = 0
        while i < n and ev_t[i] < be:
            k = ev_key[i]; t = ev_t[i]
            if k >= k_lo and k < k_hi:
                acc[k] += state[k] * float(t - last[k])
                if t > last[k] and state[k] > mx[k]:
                    mx[k] = state[k]
                last[k] = t
            state[k] = ev_sz[i]
            i += 1
        for k in range(k_lo, k_hi):
            if peak:
                v = float(max(mx[k], state[k]))
            else:
                v = (acc[k] + state[k] * float(be - last[k])) / dt
            if v > 0.0:
                row = int((lvl_px[k >> 1] - p0) / h + 1e-6)
                if row >= 0 and row < ny:
                    q = 1 + int(126.0 * np.log1p(v) / smax_log)
                    q = min(max(q, 1), 127)
                    e = 2 * q + (k & 1)
                    if e > out[row, col]:
                        out[row, col] = e
        nvalid += 1
    return out, nvalid


@nb.njit(cache=True)
def _snap_nb(ev_t, ev_key, ev_sz, ev_n, t_incl, NK):
    """The book at time t_incl (every event with ev_t <= t_incl applied): size and order count per (level, side) key."""
    sz = np.zeros(NK, np.int64); cn = np.zeros(NK, np.int32)
    for i in range(ev_t.size):
        if ev_t[i] > t_incl:
            break
        sz[ev_key[i]] = ev_sz[i]; cn[ev_key[i]] = ev_n[i]
    return sz, cn


@nb.njit(cache=True)
def _snap_advance(ev_t, ev_key, ev_sz, ev_n, i0, i1, sz, cn):
    """Apply events [i0, i1) to a running snapshot (sz / cn per (level, side) key), in place. The incremental form of _snap_nb."""
    for i in range(i0, i1):
        sz[ev_key[i]] = ev_sz[i]; cn[ev_key[i]] = ev_n[i]


class _Snap:
    """A running book snapshot for one track: playback moves the clock forward by small steps, so the next snapshot costs only the events between
    the two clocks; a step back (a seek) restarts from the empty book. Guarded by its own lock (the server answers on a thread pool)."""
    def __init__(self, nk: int):
        self.lock = threading.Lock()
        self.sz = np.zeros(nk, np.int64); self.cn = np.zeros(nk, np.int32); self.i = 0

    def at(self, tr: dict, t_incl_ns: int, read):
        """read(sz, cn, n_events_applied) -> value, called under the lock on the snapshot with every event of ts <= t_incl_ns applied."""
        j = int(np.searchsorted(tr["ev_t"], t_incl_ns, side="right"))
        with self.lock:
            if j < self.i:
                self.sz[:] = 0; self.cn[:] = 0; self.i = 0
            _snap_advance(tr["ev_t"], tr["ev_key"], tr["ev_sz"], tr["ev_n"], self.i, j, self.sz, self.cn)
            self.i = j
            return read(self.sz, self.cn, j)


def nice_floor_ns(x: float) -> int:
    """Largest 1-2-5 x 10^k ns width that is <= x (at least 1)."""
    if x < 1.0:
        return 1
    k = int(np.floor(np.log10(x)))
    for e in (k, k - 1):
        for m in (5, 2, 1):
            w = m * 10 ** e
            if w <= x:
                return int(w)
    return 1


def read_mbo_csv(path) -> dict:
    import pyarrow as pa
    import pyarrow.csv as pc
    t = pc.read_csv(pa.CompressedInputStream(pa.OSFile(str(path)), "zstd"),
                    convert_options=pc.ConvertOptions(include_columns=["ts_event", "action", "side", "price", "size", "order_id"]))
    return {k: t[k].to_numpy(zero_copy_only=False) for k in ("ts_event", "action", "side", "price", "size", "order_id")}


def raw_file(row: dict):
    """The purchased file of a manifest row, under the data root (in a git worktree the checkout itself has no data folder)."""
    return MBO_DIR / "raw_csv_zst" / str(row["file"]).replace("\\", "/").rsplit("/", 1)[-1]


class MboStore:
    def __init__(self, max_tracks: int = 4):
        self._inv: dict = {}
        self._inv_mtime = None
        self._lock = threading.Lock()
        self._build_lock = threading.Lock()
        self._tracks: OrderedDict = OrderedDict()
        self._max = max_tracks

    # ------------------------------------------------------------ inventory
    def inventory(self) -> dict:
        """{(ticker, date): manifest row} for every purchased event-day whose file is on disk; reloaded when the manifest changes."""
        try:
            m = MANIFEST.stat().st_mtime_ns
        except OSError:
            return {}
        with self._lock:
            if m != self._inv_mtime:
                inv = {}
                for line in MANIFEST.read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    r = json.loads(line)
                    if r.get("status") == "bought" and raw_file(r).exists():
                        inv[(r["ticker"], r["date"])] = r
                self._inv, self._inv_mtime = inv, m
            return self._inv

    def has(self, ticker: str, date: str) -> bool:
        return (ticker, date) in self.inventory()

    def info(self, ticker: str, date: str) -> dict:
        r = self.inventory().get((ticker, date))
        if r is None:
            return {"available": False}
        return {"available": True, "records": r["records"], "dataset": r["dataset"], "schema": r["schema"], "start_utc": r["start_utc"], "end_utc": r["end_utc"]}

    def n_by_date(self) -> dict:
        out: dict = {}
        for (_, d) in self.inventory():
            out[d] = out.get(d, 0) + 1
        return out

    # ------------------------------------------------------------ track
    def track(self, ticker: str, date: str) -> dict | None:
        r = self.inventory().get((ticker, date))
        if r is None:
            return None
        key = (ticker, date, r["sha256"][:12])
        with self._lock:
            hit = self._tracks.get(key)
            if hit is not None:
                self._tracks.move_to_end(key)
                return hit
        with self._build_lock:                                   # one build at a time: the chart asks for heat, prints, book and lines together on a cold day
            with self._lock:
                hit = self._tracks.get(key)
            if hit is not None:
                return hit
            CACHE.mkdir(parents=True, exist_ok=True)
            f = CACHE / f"{ticker}_{date}_{r['sha256'][:12]}_v{TRACK_VERSION}.npz"
            tr = None
            if f.exists():
                try:
                    z = np.load(f)
                    tr = {k: z[k] for k in z.files}
                except Exception:                                # a half-written or damaged cache file: rebuild it
                    tr = None
            if tr is None:
                d = read_mbo_csv(raw_file(r))
                px = np.where(d["price"] == UNDEF_PRICE, 0, d["price"])
                tr = build_track(d["action"], d["side"], px, d["size"], d["order_id"], d["ts_event"])
                tmp = f.with_suffix(f".{threading.get_ident()}.tmp.npz")
                np.savez(tmp, **tr)
                os.replace(tmp, f)                               # atomic: a reader never sees a partial file
            t0400 = session_window(date)[2]
            tr["t_ms"] = (tr["t_ns"] - t0400) / 1e6              # ms since 04:00 ET of the event day = the chart axis
            with self._lock:
                self._tracks[key] = tr
                while len(self._tracks) > self._max:
                    self._tracks.popitem(last=False)
        return tr

    # ------------------------------------------------------------ view
    def view(self, ticker: str, date: str, t0: float, t1: float, clock: float | None, nbins: int = 2048, budget: int = 120_000):
        """Rows of the track in [t0, t1] ms (one row before t0 so a step line starts on the left edge), clipped at `clock` BEFORE
        anything else. Over `budget` rows: the last row of each 1-2-5 ms bin on a fixed grid (so panning never re-bins)."""
        tr = self.track(ticker, date)
        if tr is None:
            return {"mode": "none", "n": 0, "has": False}, {}
        t = tr["t_ms"]
        hi_clip = t1 if clock is None else min(t1, clock)
        i1 = int(np.searchsorted(t, hi_clip, side="right"))
        i0 = max(0, int(np.searchsorted(t, t0, side="left")) - 1)
        n_win = max(0, i1 - i0)
        mode, bin_ms = "raw", None
        idx = np.arange(i0, i1)
        if n_win > budget:
            bin_ms = lod.nice_width_ns(int(max(hi_clip - t0, 1.0) * 1e6), nbins) / 1e6
            b = np.floor(t[i0:i1] / bin_ms).astype(np.int64)
            last = np.r_[b[1:] != b[:-1], True]
            idx = idx[last]; mode = "sampled"
        h = {"mode": mode, "has": True, "n": int(idx.size), "n_window": int(n_win), "n_total": int(t.size), "bin_ms": bin_ms,
             "t0_ms": float(t0), "t1_ms": float(hi_clip), "clock_ms": clock}
        a = {"t": t[idx], "bid": tr["bid"][idx], "ask": tr["ask"][idx], "rbid": tr["rbid"][idx], "rask": tr["rask"][idx],
             "bsz": tr["bsz"][idx].astype(np.float64), "asz": tr["asz"][idx].astype(np.float64)}
        return h, a

    # ------------------------------------------------------------ heatmap (Bookmap-style resting liquidity)
    def heat(self, ticker: str, date: str, t0: float, t1: float, p0: float, p1: float, clock: float | None, px_ms: float | None = None,
             rows_px: int | None = None, bin_ns: int | None = None, h: float | None = None, ny: int | None = None, agg: str = "peak",
             max_cols: int = 14000, max_rows: int = 2400):
        """Resting size by (time bin, price row) for [t0, t1] ms x [p0, p1] price, as out[row, col] bytes 2 * q + side (see _raster_nb).

        Full resolution: time bins sit on the fixed 1-2-5 ladder (so panning never re-bins) at the largest width that is <= `px_ms` (the
        milliseconds one device pixel spans, i.e. a column is never wider than a pixel); price rows are one tick, or the smallest whole number of ticks
        that fits `rows_px` device rows. A client extending a picture it already holds passes the grid it holds (`bin_ns`, `h`, aligned `p0`, `ny`) and
        gets exactly that grid back. `agg` = 'peak' (largest size held for a positive time in the bin: a flash shows) or 'mean' (time-weighted).
        In Replay only messages at or before `clock` are read, before any aggregation; the last column is then partial (header n_cols_done < nx)."""
        tr = self.track(ticker, date)
        if tr is None or not tr["lvl_px"].size:
            return {"mode": "none", "has": False, "n": 0}, {}
        t0400 = session_window(date)[2]
        if bin_ns is None:
            bin_ns = nice_floor_ns(max(float(px_ms or 1.0), 1e-6) * 1e6)
        bin_ns = int(bin_ns)
        lo_rel = max(float(t0), 0.0) * 1e6
        hi_rel = max(float(t1), 0.0) * 1e6
        if clock is not None:
            hi_rel = min(hi_rel, float(clock) * 1e6)
        c0 = int(np.floor(lo_rel / bin_ns))
        nx = max(int(np.ceil(hi_rel / bin_ns)) - c0, 0)
        while nx > max_cols and bin_ns < 10 ** 12:                            # absurdly many columns for the bin ladder: step up
            bin_ns = nice_floor_ns(bin_ns * 2.51); c0 = int(np.floor(lo_rel / bin_ns)); nx = max(int(np.ceil(hi_rel / bin_ns)) - c0, 0)
        if h is None:
            tick = 0.01 if p0 >= 1.0 else 0.0001
            ticks = max((p1 - p0) / tick, 1.0)
            k = max(1, int(np.ceil(ticks / max(int(rows_px or 400), 8))))
            while True:
                h_ = round(k * tick, 6); p0a = np.floor(p0 / h_ + 1e-9) * h_; ny_ = int(max(np.ceil((p1 - p0a) / h_ - 1e-9), 1))
                if ny_ <= max_rows:
                    break
                k += 1
            h, p0a, ny = h_, float(p0a), ny_
        else:
            h, p0a, ny = float(h), float(p0), int(ny)
        end_abs = t0400 + (c0 + nx) * bin_ns
        if clock is not None:
            end_abs = min(end_abs, t0400 + int(round(float(clock) * 1e6)) + 1)               # ts <= clock is shown, so the clip is exclusive at clock + 1 ns
        t_lo = t0400 + c0 * bin_ns
        out, nvalid = _raster_nb(tr["ev_t"], tr["ev_key"], tr["ev_sz"], tr["lvl_px"], np.int64(t_lo), np.int64(bin_ns), nx, np.int64(end_abs),
                                 p0a, float(h), ny, SMAX_LOG, agg != "mean")
        done = nvalid - 1 if (nvalid and end_abs < t_lo + nvalid * bin_ns) else nvalid          # complete columns (the last one is partial under a clock)
        hd = {"mode": "heat", "has": True, "n": int(out.size), "nx": int(nx), "ny": int(ny), "n_valid": int(nvalid), "n_cols_done": int(done),
              "col0": c0, "t_lo_ms": c0 * bin_ns / 1e6, "bin_ms": bin_ns / 1e6, "bin_ns": bin_ns, "p0": p0a, "h": float(h), "agg": "mean" if agg == "mean" else "peak",
              "clock_ms": clock, "t0_ms": float(t0), "t1_ms": float(t1), "smax_log": SMAX_LOG, "qmax": QMAX}
        return hd, {"c": out.reshape(-1)}

    # ------------------------------------------------------------ Nasdaq trades (action T), aggressor side from the exchange's own field
    def trades(self, ticker: str, date: str, t0: float, t1: float, clock: float | None, budget: int = 4000, bin_ns: int | None = None, row_h: float | None = None):
        """Nasdaq prints in [t0, t1] ms clipped at `clock` BEFORE anything else. At most `budget` prints are sent raw; above that they are summed per
        (time bin on the 1-2-5 grid, price row of `row_h`, side) so a bubble stands for several prints (size = shares, n = prints)."""
        tr = self.track(ticker, date)
        if tr is None:
            return {"mode": "none", "has": False, "n": 0}, {}
        t0400 = session_window(date)[2]
        tt = tr["tr_t"]
        hi = t1 if clock is None else min(t1, clock)
        i0 = int(np.searchsorted(tt, t0400 + int(round(max(t0, 0.0) * 1e6)), side="left"))
        i1 = int(np.searchsorted(tt, t0400 + int(round(max(hi, 0.0) * 1e6)), side="right"))      # ts <= hi (ns)
        n_win = max(0, i1 - i0)
        sl = slice(i0, i1)
        hd = {"has": True, "n_window": int(n_win), "n_total": int(tt.size), "t0_ms": float(t0), "t1_ms": float(hi), "clock_ms": clock}
        ok = np.isfinite(tr["tr_px"][sl])
        if n_win <= budget or not bin_ns or not row_h:
            idx = np.arange(i0, i1)[ok]
            a = {"t": (tt[idx] - t0400) / 1e6, "price": tr["tr_px"][idx], "size": tr["tr_sz"][idx].astype(np.int32), "side": tr["tr_side"][idx],
                 "n": np.ones(idx.size, np.int32)}
            return {**hd, "mode": "raw", "n": int(idx.size)}, a
        bin_ns = int(bin_ns); idx = np.arange(i0, i1)[ok]
        col = ((tt[idx] - t0400) // bin_ns).astype(np.int64)
        row = np.round(tr["tr_px"][idx] / row_h).astype(np.int64)
        sd = tr["tr_side"][idx].astype(np.int64) + 1
        key = (col * 1_000_003 + row) * 3 + sd
        order = np.argsort(key, kind="stable"); ks = key[order]
        first = np.r_[True, ks[1:] != ks[:-1]]
        starts = np.flatnonzero(first)
        szs = np.add.reduceat(tr["tr_sz"][idx][order], starts)
        cnt = np.diff(np.r_[starts, ks.size]).astype(np.int32)
        kk = ks[starts]; side = (kk % 3 - 1).astype(np.int8); cr = kk // 3; cc = cr // 1_000_003; rr = cr % 1_000_003
        a = {"t": (cc + 0.5) * bin_ns / 1e6, "price": rr * row_h, "size": np.minimum(szs, 2**31 - 1).astype(np.int32), "side": side, "n": cnt}
        o2 = np.argsort(a["t"], kind="stable")
        return {**hd, "mode": "agg", "n": int(cc.size), "bin_ms": bin_ns / 1e6, "row_h": float(row_h)}, {k: v[o2] for k, v in a.items()}

    # ------------------------------------------------------------ the book at one instant (hover readout and the depth profile)
    def book(self, ticker: str, date: str, t: float, p0: float, p1: float, clock: float | None):
        """Resting size and order count per level in [p0, p1] at time t ms (clipped to `clock`; every message with ts <= t applied), both sides."""
        tr = self.track(ticker, date)
        if tr is None or not tr["lvl_px"].size:
            return {"has": False, "n": 0}, {}
        t0400 = session_window(date)[2]
        te = t if clock is None else min(t, clock)
        sz, cn = _snap_nb(tr["ev_t"], tr["ev_key"], tr["ev_sz"], tr["ev_n"], np.int64(t0400 + int(round(te * 1e6))), tr["lvl_px"].size * 2)
        px = tr["lvl_px"]; bs, as_, bc, ac = sz[0::2], sz[1::2], cn[0::2], cn[1::2]
        bb = float(px[np.flatnonzero(bs > 0)[-1]]) if (bs > 0).any() else None
        ba = float(px[np.flatnonzero(as_ > 0)[0]]) if (as_ > 0).any() else None
        sel = np.flatnonzero((px >= p0 - 1e-9) & (px <= p1 + 1e-9) & ((bs > 0) | (as_ > 0)))
        return ({"has": True, "n": int(sel.size), "t_ms": float(te), "clock_ms": clock, "best_bid": bb, "best_ask": ba},
                {"px": px[sel], "bsz": np.minimum(bs[sel], 2**31 - 1).astype(np.int32), "asz": np.minimum(as_[sel], 2**31 - 1).astype(np.int32), "bn": bc[sel], "an": ac[sel]})

    # ------------------------------------------------------------ L2 from L3: the order book summed per price level (the L2 panel)
    def ladder(self, ticker: str, date: str, t: float, depth: int, clock: float | None):
        """The L2 view of the L3 book at time `t` ms (clipped to `clock` BEFORE anything else): the `depth` best price levels of each side, nearest the touch first,
        each as resting size (shares, summed over its orders) and order count, plus whole-book totals, the best round-lot prices (levels with >= 100 shares,
        which is what the consolidated NBBO is built from) and the last Nasdaq print at or before the instant. Every message with ts <= t is applied; none after.
        Playback is incremental (a running snapshot per track advances by the events since the previous call; a seek back restarts it).
        `t` may be negative: the purchased files start at midnight ET, so a book rests before the 04:00 axis origin."""
        tr = self.track(ticker, date)
        if tr is None:
            return {"has": False, "n": 0}, {}
        depth = int(min(max(depth, 1), 400))
        t0400 = session_window(date)[2]
        te = float(t) if clock is None else min(float(t), float(clock))
        first_ms = float(tr["t_ms"][0]) if tr["t_ms"].size else None
        e0 = np.zeros(0, np.float64); e1 = np.zeros(0, np.int32)
        empty = {"bpx": e0, "bsz": e1, "bn": e1, "apx": e0, "asz": e1, "an": e1}
        hd = {"has": True, "t_ms": te, "clock_ms": clock, "first_ms": first_ms, "depth": depth, "n_events": 0, "n_bid_levels": 0, "n_ask_levels": 0,
              "bid_total": 0, "ask_total": 0, "bid_orders": 0, "ask_orders": 0, "best_bid": None, "best_ask": None, "rbid": None, "rask": None, "last": None}
        px = tr["lvl_px"]
        if not px.size:
            return {**hd, "n": 0}, empty
        with self._lock:
            snap = tr.get("_snap")
            if snap is None:
                snap = tr["_snap"] = _Snap(px.size * 2)

        def read(sz, cn, j):
            bs, as_, bc, ac = sz[0::2], sz[1::2], cn[0::2], cn[1::2]
            bi, ai = np.flatnonzero(bs > 0), np.flatnonzero(as_ > 0)
            rb, ra = np.flatnonzero(bs >= ROUND_LOT), np.flatnonzero(as_ >= ROUND_LOT)
            bsel, asel = bi[::-1][:depth], ai[:depth]
            i32 = lambda v: np.minimum(v, 2**31 - 1).astype(np.int32)
            hd.update(n_events=int(j), n_bid_levels=int(bi.size), n_ask_levels=int(ai.size), bid_total=int(bs[bi].sum()), ask_total=int(as_[ai].sum()),
                      bid_orders=int(bc[bi].sum()), ask_orders=int(ac[ai].sum()),
                      best_bid=float(px[bi[-1]]) if bi.size else None, best_ask=float(px[ai[0]]) if ai.size else None,
                      rbid=float(px[rb[-1]]) if rb.size else None, rask=float(px[ra[0]]) if ra.size else None)
            return {"bpx": px[bsel].copy(), "bsz": i32(bs[bsel]), "bn": bc[bsel].copy(), "apx": px[asel].copy(), "asz": i32(as_[asel]), "an": ac[asel].copy()}

        t_ns = t0400 + int(round(te * 1e6))
        arrays = snap.at(tr, t_ns, read)
        tt = tr["tr_t"]; k = int(np.searchsorted(tt, t_ns, side="right"))
        for i in range(k - 1, max(k - 12, -1), -1):                # the last print with a defined price (a few steps back at most)
            if np.isfinite(tr["tr_px"][i]):
                hd["last"] = {"t_ms": float((tt[i] - t0400) / 1e6), "px": float(tr["tr_px"][i]), "sz": int(tr["tr_sz"][i]), "side": int(tr["tr_side"][i])}
                break
        return {**hd, "n": int(arrays["bpx"].size + arrays["apx"].size)}, arrays

    # ------------------------------------------------------------ the list of purchased event-days
    def rows(self) -> list[dict]:
        """One row per purchased event-day from the manifest (no catalog columns; the server joins those)."""
        return [{"ticker": t, "date": d, "records": r["records"], "file_bytes": r.get("file_bytes"), "cost_usd": r.get("usd"),
                 "bought_utc": r.get("bought_utc"), "sample_rank": r.get("sample_rank")} for (t, d), r in sorted(self.inventory().items(), key=lambda kv: (kv[0][1], kv[0][0]))]
