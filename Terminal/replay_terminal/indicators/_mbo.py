"""Nasdaq order book (Databento XNAS.ITCH MBO) as a feed stream: `feed.mbo`.

Source: data/databento_mbo/raw_csv_zst/<TICKER>_<DATE>.mbo.csv.zst (event day only, 1,741 sampled events; config/databento_mbo.json says how they were drawn).
NASDAQ ONLY: this is one venue's book, not the consolidated one. Its best bid / ask can differ from the NBBO the engine trades against.

Book semantics as in mbo_store.py (verified on the pilot, results/databento_mbo/pilot_validation.json): Add / Cancel / Modify / Clear change the book; Fill and
Trade do not (a fill's size leaves through the Cancel that follows it). Fills are still counted as flow, on the side of the resting order they hit.
How a row is made. The messages (add, cancel, modify, fill, trade, clear) are replayed in ts_recv order (when the feed handler received them: what a subscriber
could have known) into a per-order book. Each SECOND that had at least one message gives one row, stamped at the END of that second (t = ceil(ms / 1000) * 1000 on the
chart axis) and holding the book after its last message and the flows within it. A row stamped T therefore holds only messages received at or before T, and the
feed's cut (rows stamped at or before g - lag) is what makes every reader causal, exactly as for trades and quotes. Seconds with no message have no row: book columns
hold their last value (`last`), flow columns sum to zero (`sum`).

Columns (prices in $, depth in $ of resting size, flows in $ of size):
  bid1, ask1          Nasdaq best bid / ask (NaN when that side is empty)
  bq1, aq1            shares at the best bid / ask;  bo1, ao1  orders at them
  db1 da1 db2 da2 db5 da5   bid / ask depth within 1 / 2 / 5 % of the Nasdaq mid
  nb2, na2            orders within 2 % of the mid
  add_b add_a can_b can_a   added / cancelled size in the second, by side (cancels include the size leaving after fills)
  fill_b fill_a       size filled resting on the bid / ask in the second (exchange-reported side: this is SIGNED flow; see the standing note on trade signing)
  msgs                messages in the second
The cache (cache/mbo/, deletable) is rebuilt when VERSION changes."""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np

from .. import config as C

VERSION = 4
STEPS = np.array([0.01, 0.05, 0.10, 0.50, 1.0, 5.0, 10.0, 25.0])      # the round-price ladder (v4); numba reads it as a constant
RAW = C.DATA_ROOT / "databento_mbo" / "raw_csv_zst"
CACHE = C.CACHE_DIR / "mbo" / "feed"          # its own folder: cache/mbo/ itself holds mbo_store.py's chart tracks
# Level columns (v3, appended after the flows so the v2 layout is untouched). Prices in $, sizes in $ of resting size, all of them `last`-type book state:
#   awall_px awall_usd   the ask level holding the most $ within 3% above the best ask;  bwall_px bwall_usd   the same on the bid, within 3% below the best bid
#   ar_px ar_usd ar_path the first round price at or above the best ask (round = a multiple of the smallest STEPS rung that is >= 3% of the ask: $0.05 around $1,
#                        $0.50 around $5-13, $1 around $27, $5 around $94), the $ resting at exactly that
#                        price, and the ask $ that has to be taken to get there (levels strictly below it); NaN when it is more than 5% away
#   br_px br_usd         the last round price at or below the best bid, and the $ resting at exactly that price
LEVEL_COLS = ("awall_px", "awall_usd", "bwall_px", "bwall_usd", "ar_px", "ar_usd", "ar_path", "br_px", "br_usd")
COLS = ("bid1", "ask1", "bq1", "aq1", "bo1", "ao1", "db1", "da1", "db2", "da2", "db5", "da5", "nb2", "na2",
        "add_b", "add_a", "can_b", "can_a", "fill_b", "fill_a", "msgs") + LEVEL_COLS
BOOK_COLS = COLS[:14] + LEVEL_COLS
FLOW_COLS = COLS[14:21]
SEALED_FROM = "2025-01-01"
_PX = 100_000          # fixed-point 1e-9 $ -> 1e-4 $ book index
_ACT = {"A": 1, "C": 2, "M": 3, "F": 4, "T": 5, "R": 6}


def raw_path(ticker: str, date: str) -> Path:
    return RAW / f"{ticker}_{date}.mbo.csv.zst"


def available(ticker: str, date: str) -> bool:
    return date < SEALED_FROM and raw_path(ticker, date).is_file()


def _read_raw(path: Path):
    import pyarrow as pa
    import pyarrow.csv as pc
    with pa.OSFile(str(path)) as f, pa.CompressedInputStream(f, "zstd") as s:
        t = pc.read_csv(s, convert_options=pc.ConvertOptions(include_columns=["ts_recv", "action", "side", "price", "size", "order_id", "sequence"],
                                                             column_types={"ts_recv": pa.int64(), "price": pa.int64(), "size": pa.float64(),
                                                                           "order_id": pa.uint64(), "sequence": pa.int64()}))
    return {k: t.column(k).to_numpy(zero_copy_only=False) for k in t.column_names}


def _kernel():
    from numba import njit
    from numba import types
    from numba.typed import Dict

    @njit(cache=True)
    def run(sec, act, side, pidx, px, size, oid, nidx, tick, out):
        """Replay messages (already in receive order) into a per-order book; write one row per second that had messages. Returns rows written."""
        db = np.zeros(nidx, np.float64)
        da = np.zeros(nidx, np.float64)
        cb = np.zeros(nidx, np.int64)
        ca = np.zeros(nidx, np.int64)
        orders = Dict.empty(key_type=types.int64, value_type=types.int64)
        o_side = np.zeros(len(act) + 1, np.int8)
        o_idx = np.zeros(len(act) + 1, np.int64)
        o_sz = np.zeros(len(act) + 1, np.float64)
        n_o = 0
        bb = -1
        ba = nidx
        r = 0
        fl = np.zeros(7, np.float64)
        i = 0
        n = len(act)
        while i < n:
            s = sec[i]
            fl[:] = 0.0
            while i < n and sec[i] == s:
                a = act[i]
                sd = side[i]
                if a == 6:                                   # clear
                    db[:] = 0.0; da[:] = 0.0; cb[:] = 0; ca[:] = 0
                    orders = Dict.empty(key_type=types.int64, value_type=types.int64); bb = -1; ba = nidx
                elif a == 1 and sd != 0 and 0 <= pidx[i] < nidx:   # add
                    k = n_o; n_o += 1
                    orders[oid[i]] = k
                    o_side[k] = sd; o_idx[k] = pidx[i]; o_sz[k] = size[i]
                    if sd > 0:
                        db[pidx[i]] += size[i]; cb[pidx[i]] += 1
                        if pidx[i] > bb: bb = pidx[i]
                        fl[0] += size[i] * px[i]
                    else:
                        da[pidx[i]] += size[i]; ca[pidx[i]] += 1
                        if pidx[i] < ba: ba = pidx[i]
                        fl[1] += size[i] * px[i]
                elif a == 4 and oid[i] in orders:               # fill: informational, the size leaves the book through the cancel that follows it
                    k = orders[oid[i]]
                    v = min(o_sz[k], float(size[i])) * o_idx[k] * tick
                    if o_side[k] > 0: fl[4] += v
                    else: fl[5] += v
                elif (a == 2 or a == 3) and oid[i] in orders:
                    k = orders[oid[i]]
                    j = o_idx[k]
                    pj = j * tick
                    if a == 3:                               # modify: remove all, re-add at the new price / size
                        rem = o_sz[k]
                    else:
                        rem = min(o_sz[k], float(size[i]))
                    if o_side[k] > 0:
                        db[j] -= rem
                        if a == 2: fl[2] += rem * pj
                    else:
                        da[j] -= rem
                        if a == 2: fl[3] += rem * pj
                    o_sz[k] -= rem
                    if o_sz[k] <= 0.0 or a == 3:
                        if o_side[k] > 0: cb[j] -= 1
                        else: ca[j] -= 1
                        if a == 3 and 0 <= pidx[i] < nidx and size[i] > 0:
                            o_idx[k] = pidx[i]; o_sz[k] = size[i]
                            if o_side[k] > 0:
                                db[pidx[i]] += size[i]; cb[pidx[i]] += 1
                                if pidx[i] > bb: bb = pidx[i]
                            else:
                                da[pidx[i]] += size[i]; ca[pidx[i]] += 1
                                if pidx[i] < ba: ba = pidx[i]
                        else:
                            del orders[oid[i]]
                    while bb >= 0 and db[bb] <= 1e-9: bb -= 1
                    while ba < nidx and da[ba] <= 1e-9: ba += 1
                fl[6] += 1.0
                i += 1
            # the row for second s: the book after its last message, and its flows
            while bb >= 0 and db[bb] <= 1e-9: bb -= 1
            while ba < nidx and da[ba] <= 1e-9: ba += 1
            out[r, 0] = s
            out[r, 1] = bb * tick if bb >= 0 else np.nan
            out[r, 2] = ba * tick if ba < nidx else np.nan
            out[r, 3] = db[bb] if bb >= 0 else 0.0
            out[r, 4] = da[ba] if ba < nidx else 0.0
            out[r, 5] = cb[bb] if bb >= 0 else 0
            out[r, 6] = ca[ba] if ba < nidx else 0
            for c in range(7, 15):
                out[r, c] = np.nan
            if bb >= 0 and ba < nidx and ba > bb:
                mid = 0.5 * (bb + ba)
                d1 = 0.0; d2 = 0.0; d5 = 0.0; n2 = 0
                j = bb
                lo5 = mid * 0.95
                while j >= 0 and j >= lo5:
                    if db[j] > 0:
                        v = db[j] * j * tick
                        d5 += v
                        if j >= mid * 0.98:
                            d2 += v; n2 += cb[j]
                            if j >= mid * 0.99: d1 += v
                    j -= 1
                out[r, 7] = d1; out[r, 9] = d2; out[r, 11] = d5; out[r, 13] = n2
                d1 = 0.0; d2 = 0.0; d5 = 0.0; n2 = 0
                j = ba
                hi5 = mid * 1.05
                while j < nidx and j <= hi5:
                    if da[j] > 0:
                        v = da[j] * j * tick
                        d5 += v
                        if j <= mid * 1.02:
                            d2 += v; n2 += ca[j]
                            if j <= mid * 1.01: d1 += v
                    j += 1
                out[r, 8] = d1; out[r, 10] = d2; out[r, 12] = d5; out[r, 14] = n2
            for c in range(7):
                out[r, 15 + c] = fl[c]
            for c in range(22, 31):
                out[r, c] = np.nan
            if bb >= 0 and ba < nidx and ba > bb:
                # the largest resting $ level within 3% of the touch, each side
                best = 0.0; bj = -1
                j = ba; hi3 = int(ba * 1.03)
                while j < nidx and j <= hi3:
                    v = da[j] * j * tick
                    if v > best: best = v; bj = j
                    j += 1
                if bj >= 0:
                    out[r, 22] = bj * tick; out[r, 23] = best
                best = 0.0; bj = -1
                j = bb; lo3 = int(bb * 0.97)
                while j >= 0 and j >= lo3:
                    v = db[j] * j * tick
                    if v > best: best = v; bj = j
                    j -= 1
                if bj >= 0:
                    out[r, 24] = bj * tick; out[r, 25] = best
                # the nearest round price above the ask / below the bid, what rests on it, and what lies in the way
                pa = ba * tick
                step = 25.0                                  # the first rung of the ladder that is at least 3% of the price
                for q in range(7):
                    if STEPS[q] >= 0.03 * pa:
                        step = STEPS[q]
                        break
                sidx = step / tick
                ku = np.ceil(ba / sidx - 1e-9)
                lu = int(np.round(ku * sidx))
                if lu < nidx and lu <= ba * 1.05:
                    out[r, 26] = lu * tick
                    out[r, 27] = da[lu] * lu * tick
                    path = 0.0
                    j = ba
                    while j < lu:
                        path += da[j] * j * tick
                        j += 1
                    out[r, 28] = path
                kd = np.floor(bb / sidx + 1e-9)
                ld = int(np.round(kd * sidx))
                if ld > 0 and ld >= bb * 0.95:
                    out[r, 29] = ld * tick
                    out[r, 30] = db[ld] * ld * tick
            r += 1
        return r
    return run


_RUN = None


def build_day(ticker: str, date: str) -> dict | None:
    """The per-second rows of one event day ({'t': session-local axis ms, column: array}), from the cache or built from the raw file; None if there is no MBO."""
    if not available(ticker, date):
        return None
    cp = CACHE / f"{ticker}_{date}.v{VERSION}.npz"
    if cp.is_file():
        z = np.load(cp)
        return {k: z[k] for k in z.files}
    import pandas as pd
    global _RUN
    if _RUN is None:
        _RUN = _kernel()
    d = _read_raw(raw_path(ticker, date))
    t0 = pd.Timestamp(f"{date} 04:00", tz=C.ET_NAME).value                    # 04:00 ET of the event day, ns UTC
    o = np.lexsort((d["sequence"], d["ts_recv"]))
    ms = (d["ts_recv"][o] - t0) / 1e6
    keep = (ms > 0) & (ms <= 16 * 3_600_000)
    o = o[keep]
    ms = ms[keep]
    act = np.array([_ACT.get(a, 0) for a in d["action"][o]], dtype=np.int8)
    side = np.array([1 if s == "B" else (-1 if s == "A" else 0) for s in d["side"][o]], dtype=np.int8)
    price = d["price"][o].astype(np.int64)
    ok = (price > 0) & (price < 10**13)                                        # 9223372036854775807 = no price (clear)
    unit = _PX                                                                 # book levels of $0.0001; whole cents when that grid would not fit (high-priced names)
    for _ in range(2):
        pidx = np.where(ok, price // unit, -1).astype(np.int64)
        adds = pidx[(act == 1) & ok]
        if adds.size:                                                          # stray far-off orders ($8,888 placeholders): never within 5% of the mid; left out
            cap = int(10 * np.median(adds)) + 2
            pidx = np.where(pidx > cap, -1, pidx)
        if pidx.max(initial=0) + 2 <= 20_000_000:
            break
        unit = 10_000_000
    px = np.where(ok, price / 1e9, 0.0)
    nidx = int(max(pidx.max() + 2 if pidx.size else 2, 2))           # orders with pidx -1 (no price, or stray) are skipped, and so are their later messages
    if nidx > 20_000_000:
        raise ValueError(f"{ticker} {date}: price index {nidx} too large for the dense book")
    sec = np.ceil(ms / 1000.0).astype(np.int64)
    out = np.zeros((max(int(np.unique(sec).size), 1), 1 + len(COLS)), np.float64)
    r = _RUN(sec, act, side, pidx, px, d["size"][o].astype(np.float64), d["order_id"][o].astype(np.int64), nidx, unit / 1e9, out)
    out = out[:r]
    rows = {"t": out[:, 0] * 1000.0, **{c: out[:, 1 + j] for j, c in enumerate(COLS)}}
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = CACHE / f"{ticker}_{date}.v{VERSION}.{os.getpid()}.tmp.npz"
    np.savez(tmp, **rows)
    os.replace(tmp, cp)
    return rows


class Provider:
    """`src.mbo`: the MBO rows of the loaded sessions (axis ms), built on first use. Only dates before 2025 (D40), only days the archive bought."""

    def __init__(self, sessions: dict, ticker: str):
        self.sessions = {float(k): v for k, v in sessions.items() if v < SEALED_FROM}
        self.ticker = ticker
        self._rows = None
        self.touched = False

    def rows(self) -> dict:
        self.touched = True
        if self._rows is None:
            parts = []
            for off, date in sorted(self.sessions.items()):
                r = build_day(self.ticker, date)
                if r is not None and len(r["t"]):
                    parts.append({**r, "t": r["t"] + off})
            self._rows = ({k: np.concatenate([p[k] for p in parts]) for k in parts[0]} if parts
                          else {"t": np.zeros(0), **{c: np.zeros(0) for c in COLS}})
        return self._rows


class SyntheticProvider:
    """The self-test's MBO: per-second rows for each synthetic session, with book columns that drift and flows that vary, so a reader that looks ahead differs."""

    def __init__(self, slots, seed: int = 7):
        parts = []
        for off in sorted(float(s) for s in slots):
            rng = np.random.default_rng([seed, int(abs(off)) % 2**31, int(off < 0)])   # per session: a session's rows do not depend on which others are loaded
            sec = np.sort(rng.choice(np.arange(5 * 3600 + 1, 16 * 3600), size=3000, replace=False))
            mid = 5.0 * np.exp(np.cumsum(rng.normal(0, 0.002, sec.size)))
            r = {"t": off + sec * 1000.0, "bid1": mid * 0.999, "ask1": mid * 1.001}
            for c in COLS[2:]:
                r[c] = np.abs(rng.normal(1000, 400, sec.size))
            parts.append(r)
        self._rows = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
        self.touched = False

    def rows(self) -> dict:
        self.touched = True
        return self._rows
