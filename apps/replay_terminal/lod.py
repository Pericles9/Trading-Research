"""Level-of-detail queries over an in-memory ticker-day. Pure numpy; no I/O.

A view [t0, t1] (ns) is answered with raw prints when few enough to draw one dot each, otherwise with one
aggregate per time bin. Bins sit on a FIXED grid anchored at 04:00 ET with a 1-2-5 width, so panning never
re-bins (no shimmer). `clock_ns` clips the data *before* any aggregation, so a replay response contains nothing
after the clock - not in a print, not in a bar's high, not in a bin's max.

Wire format (pack/unpack): [u32 header_len][JSON header][column buffers, each 8-byte aligned].
"""
from __future__ import annotations

import json
import struct

import numpy as np

from .day_store import Day, NS

RAW_BUDGET = 250_000
BAR_SECONDS = (1, 10, 60, 300)
NICE = (1, 2, 5)


# ---------------------------------------------------------------- wire format
def pack(header: dict, arrays: dict[str, np.ndarray]) -> bytes:
    cols, blobs, off = [], [], 0
    for name, a in arrays.items():
        a = np.ascontiguousarray(a)
        pad = (-off) % 8
        if pad:
            blobs.append(b"\0" * pad); off += pad
        cols.append({"name": name, "dtype": a.dtype.str, "length": int(a.size), "offset": off})
        b = a.tobytes(); blobs.append(b); off += len(b)
    header = {**header, "columns": cols}
    hb = json.dumps(header, separators=(",", ":")).encode()
    pad = (-(4 + len(hb))) % 8                         # so the first column starts 8-byte aligned
    hb += b" " * pad
    return struct.pack("<I", len(hb)) + hb + b"".join(blobs)


def unpack(buf: bytes) -> tuple[dict, dict[str, np.ndarray]]:
    (hl,) = struct.unpack_from("<I", buf, 0)
    header = json.loads(buf[4:4 + hl])
    base = 4 + hl
    out = {c["name"]: np.frombuffer(buf, dtype=np.dtype(c["dtype"]), count=c["length"], offset=base + c["offset"])
           for c in header["columns"]}
    return header, out


# ---------------------------------------------------------------- helpers
def nice_width_ns(span_ns: int, nbins: int) -> int:
    """Smallest 1-2-5 x 10^k ns width such that span/width <= nbins."""
    need = max(1.0, span_ns / max(1, nbins))
    k = int(np.floor(np.log10(need)))
    for e in (k, k + 1):
        for m in NICE:
            w = m * 10 ** e
            if w >= need:
                return int(w)
    return int(10 ** (k + 1))


def quote_context(day: Day) -> tuple[np.ndarray, np.ndarray]:
    """Per print: (side, quote_age_ms), cached on the day.

    side: +1 at/above the prevailing ask, -1 at/below the bid, 0 between or no valid quote.
    quote_age_ms: print ts minus the ts of the prevailing quote record (NaN when no quote precedes the print).
    Prevailing quote = last quote with ts <= print ts (same-timestamp ordering is not resolvable; tape colouring only)."""
    c = day.trades.cols
    if "side" in c:
        return c["side"], c["qage"]
    n = day.trades.n
    side = np.zeros(n, dtype=np.int8)
    qage = np.full(n, np.nan, dtype=np.float32)
    q = day.quotes.cols
    if n and day.quotes.n:
        qi = np.searchsorted(q["ts"], c["ts"], side="right") - 1
        has = qi >= 0
        qi = np.where(has, qi, 0)
        qage = np.where(has, (c["ts"] - q["ts"][qi]) / 1e6, np.nan).astype(np.float32)
        bid, ask = q["bid"][qi], q["ask"][qi]
        ok = has & (bid > 0) & (ask > 0) & (ask >= bid)
        p = c["price"]
        side = np.where(ok & (p >= ask), 1, np.where(ok & (p <= bid), -1, 0)).astype(np.int8)
    c["side"], c["qage"] = side, qage
    return side, qage


def filter_trades(day: Day, codes) -> Day:
    """A Day whose trades exclude every print carrying ANY of the condition `codes` (a view, the source is untouched).

    Side and quote age are computed on the full day first (they depend only on the print and the quotes), then every column is
    masked together, so a hidden print never changes the colour or age of a shown one. Quotes are shared with `day`. Codes >= 64
    live in the spill table and are honoured too."""
    codes = sorted({int(c) for c in codes})
    side, qage = quote_context(day)                                   # fills c["side"], c["qage"]
    c, n = day.trades.cols, day.trades.n
    low = 0
    for k in codes:
        if 0 <= k < 64:
            low |= 1 << k
    keep = np.ones(n, dtype=bool)
    if low:
        keep &= (c["cond"] & np.uint64(low)) == 0
    drop_hi = [i for i, cs in day.trades.spill.items() if any(x in codes for x in cs)]
    if drop_hi:
        keep[np.array(drop_hi, dtype=np.int64)] = False
    if keep.all():
        return day
    new_index = np.cumsum(keep) - 1
    cols = {k: v[keep] for k, v in c.items() if isinstance(v, np.ndarray) and v.shape[:1] == (n,)}
    spill = {int(new_index[i]): cs for i, cs in day.trades.spill.items() if keep[i]}
    side_obj = type(day.trades)(cols, spill, day.trades.source, day.trades.n_outside_window)
    return Day(day.ticker, day.date, day.t0400, day.t2000, side_obj, day.quotes, {**day.meta, "print_filter": codes})


def classify_side(day: Day) -> np.ndarray:
    return quote_context(day)[0]


_NO_TS = np.zeros(0, dtype=np.int64)


def _clip(day_t0400: int, t0: int, t1: int, clock_ns: int | None) -> tuple[int, int]:
    if clock_ns is not None:
        t1 = min(t1, clock_ns)
    return t0, t1


def _t_ms(day: Day, ts: np.ndarray) -> np.ndarray:
    """ns -> float64 ms since 04:00 ET. f64 resolves ~0.01 ns at the 5.76e7 ms day length, so ns is recoverable."""
    return (ts - day.t0400) / 1e6


def _lohi(mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    return (mask & np.uint64(0xFFFFFFFF)).astype(np.uint32), (mask >> np.uint64(32)).astype(np.uint32)


# ---------------------------------------------------------------- trades
def _extend(day: Day, ts: np.ndarray, t0: int, t1: int, margin: float, clock_ns: int | None,
            budget: int, mode: str) -> tuple[int, int]:
    """Prefetch margin: widen [t0, t1] by `margin` x span each side (never past the day or the clock). A raw response
    keeps its margin only while the widened slice stays within 2x the raw budget."""
    if margin <= 0:
        return t0, t1
    m = int((t1 - t0) * margin)
    e0, e1 = max(day.t0400, t0 - m), min(day.t2000, t1 + m)
    if clock_ns is not None:
        e1 = min(e1, clock_ns)
    if mode == "raw" and int(np.searchsorted(ts, e1, "right") - np.searchsorted(ts, e0, "left")) > 2 * budget:
        return t0, t1
    return e0, e1


def trades_view(day: Day, t0: int, t1: int, nbins: int = 2048, raw_budget: int = RAW_BUDGET,
                clock_ns: int | None = None, force: str | None = None, margin: float = 0.0,
                bin_ns: int | None = None) -> tuple[dict, dict[str, np.ndarray]]:
    t0, t1 = _clip(day.t0400, t0, t1, clock_ns)
    c = day.trades.cols
    ts = c.get("ts", _NO_TS)                       # a day with no trades has no columns at all
    hdr = {"kind": "trades", "ticker": day.ticker, "date": day.date, "t0400_ns": day.t0400,
           "t0400_ns_s": str(day.t0400), "clock_ns": clock_ns, "clock_ms": None if clock_ns is None else (clock_ns - day.t0400) / 1e6}
    if day.trades.n == 0 or t1 < t0:
        return {**hdr, "t0": t0, "t1": t1, "mode": "raw", "n": 0, "n_in_view": 0}, {}
    n_in = int(np.searchsorted(ts, t1, "right") - np.searchsorted(ts, t0, "left"))   # the visible (core) count decides the mode
    mode = force or ("raw" if n_in <= raw_budget else "agg")
    t0, t1 = _extend(day, ts, t0, t1, margin, clock_ns, raw_budget, mode)
    hdr.update({"t0": t0, "t1": t1, "t0_ms": (t0 - day.t0400) / 1e6, "t1_ms": (t1 - day.t0400) / 1e6})
    i0, i1 = int(np.searchsorted(ts, t0, "left")), int(np.searchsorted(ts, t1, "right"))
    if mode == "raw":
        sl = slice(i0, i1)
        lo, hi = _lohi(c["cond"][sl])
        arr = {"t": _t_ms(day, ts[sl]), "price": c["price"][sl], "size": c["size"][sl].astype(np.uint32),
               "exch": c["exch"][sl].astype(np.uint8), "side": classify_side(day)[sl], "qage": quote_context(day)[1][sl],
               "cond_lo": lo, "cond_hi": hi}
        return {**hdr, "mode": "raw", "n": i1 - i0, "n_in_view": n_in, "i0": i0}, arr

    w = bin_ns or nice_width_ns(t1 - t0, nbins)            # bin_ns: a width chosen by the multi-session merger
    b0 = (t0 - day.t0400) // w
    b1 = (t1 - day.t0400) // w
    edges = day.t0400 + np.arange(b0, b1 + 2, dtype=np.int64) * w          # b1 - b0 + 2 edges -> b1 - b0 + 1 bins
    idx = np.searchsorted(ts, edges, "left")
    idx[0], idx[-1] = max(idx[0], i0), min(idx[-1], i1)                      # clip to [t0, t1] exactly
    idx = np.clip(idx, i0, i1)
    starts, ends = idx[:-1], idx[1:]
    cnt = ends - starts
    ne = cnt > 0
    base = int(idx[0]); top = int(idx[-1])
    seg = slice(base, top)
    rel = (starts - base)[ne]
    price, size = c["price"][seg], c["size"][seg].astype(np.float64)
    side = classify_side(day)[seg]
    first = price[rel]
    last = price[(ends - base)[ne] - 1]
    pmin = np.minimum.reduceat(price, rel)
    pmax = np.maximum.reduceat(price, rel)
    vol = np.add.reduceat(size, rel)
    vbuy = np.add.reduceat(np.where(side > 0, size, 0.0), rel)
    vsell = np.add.reduceat(np.where(side < 0, size, 0.0), rel)
    # reduceat over a non-empty-only start list spans empty bins correctly because empty bins hold no rows
    binno = (np.arange(b0, b1 + 1, dtype=np.int64)[ne]).astype(np.uint32)
    arr = {"bin": binno, "first": first, "last": last, "lo": pmin, "hi": pmax, "n": cnt[ne].astype(np.uint32),
           "vol": vol, "vbuy": vbuy, "vsell": vsell}
    return {**hdr, "mode": "agg", "n": int(ne.sum()), "n_in_view": n_in, "bin_ns": int(w),
            "bin_ms": w / 1e6, "bin0": int(b0)}, arr


def bars_view(day: Day, t0: int, t1: int, seconds: int, max_bars: int = 8000,
              clock_ns: int | None = None, eff: int | None = None) -> tuple[dict, dict[str, np.ndarray]]:
    """OHLCV bars aligned to ET 04:00. The interval is coarsened (never refused) if the view would exceed max_bars."""
    t0, t1 = _clip(day.t0400, t0, t1, clock_ns)
    if eff is None:                                          # eff: an interval chosen by the multi-session merger
        eff = seconds
        while (t1 - t0) / (eff * NS) > max_bars and eff < 3600:
            eff = next((s for s in (10, 60, 300, 900, 1800, 3600) if s > eff), 3600)
    hdr = {"kind": "bars", "ticker": day.ticker, "date": day.date, "t0400_ns": day.t0400, "t0": t0, "t1": t1,
           "t0400_ns_s": str(day.t0400), "t0_ms": (t0 - day.t0400) / 1e6, "t1_ms": (t1 - day.t0400) / 1e6,
           "seconds": seconds, "effective_seconds": eff, "clock_ns": clock_ns, "clock_ms": None if clock_ns is None else (clock_ns - day.t0400) / 1e6}
    c = day.trades.cols
    if day.trades.n == 0 or t1 < t0:
        return {**hdr, "n": 0}, {}
    ts = c.get("ts", _NO_TS)                       # a day with no trades has no columns at all
    w = eff * NS
    b0, b1 = (t0 - day.t0400) // w, (t1 - day.t0400) // w
    edges = day.t0400 + np.arange(b0, b1 + 2, dtype=np.int64) * w
    i0, i1 = int(np.searchsorted(ts, t0, "left")), int(np.searchsorted(ts, t1, "right"))
    idx = np.clip(np.searchsorted(ts, edges, "left"), i0, i1)
    idx[0], idx[-1] = i0, i1
    starts, ends = idx[:-1], idx[1:]
    ne = ends > starts
    if not ne.any():
        return {**hdr, "n": 0}, {}
    base = int(idx[0]); seg = slice(base, int(idx[-1]))
    rel = (starts - base)[ne]
    price, size = c["price"][seg], c["size"][seg].astype(np.float64)
    arr = {"bar": np.arange(b0, b1 + 1, dtype=np.int64)[ne].astype(np.uint32), "o": price[rel],
           "h": np.maximum.reduceat(price, rel), "l": np.minimum.reduceat(price, rel),
           "c": price[(ends - base)[ne] - 1], "v": np.add.reduceat(size, rel),
           "n": (ends - starts)[ne].astype(np.uint32)}
    return {**hdr, "n": int(ne.sum()), "bar_ms": w / 1e6, "bar0": int(b0)}, arr


# ---------------------------------------------------------------- quotes
def quote_age_bins(ts: np.ndarray, edges: np.ndarray, idx: np.ndarray, ne: np.ndarray, base: int, t1: int) -> np.ndarray:
    """Dense per-bin MAX quote age in ms over every bin in [edges[0], edges[-1]), empty bins included.

    Age at time t = t - ts[last quote <= t]. Within a bin its maximum is either just before a quote resets it (the gap
    since the previous quote, attributed to the bin that holds the new quote) or at the end of the bin (end - ts[prevailing]).
    Empty bins matter most: they are where the age is largest. `t1` (view end / replay clock) caps the last bin's end,
    so nothing after the clock enters."""
    nb = len(edges) - 1
    out = np.full(nb, np.nan)
    top = int(idx[-1])
    if top > base:
        gi = np.arange(base, top)
        gap = np.where(gi >= 1, (ts[gi] - ts[np.maximum(gi - 1, 0)]) / 1e6, np.nan)
        rel = (idx[:-1] - base)[ne]
        out[ne] = np.fmax.reduceat(gap, rel)
    bin_end = np.minimum(edges[1:], t1)
    p = np.searchsorted(ts, bin_end, "right") - 1
    end_age = np.where(p >= 0, (bin_end - ts[np.maximum(p, 0)]) / 1e6, np.nan)
    return np.fmax(out, end_age)


def quotes_view(day: Day, t0: int, t1: int, nbins: int = 2048, raw_budget: int = RAW_BUDGET,
                clock_ns: int | None = None, margin: float = 0.0, bin_ns: int | None = None) -> tuple[dict, dict[str, np.ndarray]]:
    """Raw quote changes when few, else per-bin last/min/max of bid and ask. Always includes the quote in force at t0."""
    t0, t1 = _clip(day.t0400, t0, t1, clock_ns)
    q = day.quotes.cols
    hdr = {"kind": "quotes", "ticker": day.ticker, "date": day.date, "t0400_ns": day.t0400,
           "t0400_ns_s": str(day.t0400), "clock_ns": clock_ns, "clock_ms": None if clock_ns is None else (clock_ns - day.t0400) / 1e6}
    if day.quotes.n == 0 or t1 < t0:
        return {**hdr, "t0": t0, "t1": t1, "mode": "raw", "n": 0}, {}
    ts = q.get("ts", _NO_TS)
    n_in = int(np.searchsorted(ts, t1, "right") - np.searchsorted(ts, t0, "left"))
    t0, t1 = _extend(day, ts, t0, t1, margin, clock_ns, raw_budget, "raw" if n_in <= raw_budget else "agg")
    hdr.update({"t0": t0, "t1": t1, "t0_ms": (t0 - day.t0400) / 1e6, "t1_ms": (t1 - day.t0400) / 1e6})
    i0, i1 = int(np.searchsorted(ts, t0, "left")), int(np.searchsorted(ts, t1, "right"))
    carry = max(i0 - 1, 0) if i0 > 0 else None            # quote already in force at t0
    if n_in <= raw_budget:                         # mode decided on the visible count; margin was bounded in _extend
        a = carry if carry is not None else i0
        sl = slice(a, i1)
        lo, hi = _lohi(q["cond"][sl])
        arr = {"t": _t_ms(day, ts[sl]), "bid": q["bid"][sl], "ask": q["ask"][sl], "bsz": q["bsz"][sl].astype(np.uint32),
               "asz": q["asz"][sl].astype(np.uint32), "bex": q["bex"][sl].astype(np.uint8),
               "aex": q["aex"][sl].astype(np.uint8)}
        return {**hdr, "mode": "raw", "n": i1 - a, "n_in_view": n_in}, arr
    w = bin_ns or nice_width_ns(t1 - t0, nbins)
    b0, b1 = (t0 - day.t0400) // w, (t1 - day.t0400) // w
    edges = day.t0400 + np.arange(b0, b1 + 2, dtype=np.int64) * w
    idx = np.clip(np.searchsorted(ts, edges, "left"), i0, i1)
    idx[0], idx[-1] = i0, i1
    starts, ends = idx[:-1], idx[1:]
    ne = ends > starts
    base = int(idx[0]); seg = slice(base, int(idx[-1]))
    rel = (starts - base)[ne]
    bid, ask = q["bid"][seg], q["ask"][seg]
    valid = (bid > 0) & (ask > 0) & (ask >= bid)
    bidn = np.where(valid, bid, np.nan); askn = np.where(valid, ask, np.nan)
    last = (ends - base)[ne] - 1
    arr = {"bin": np.arange(b0, b1 + 1, dtype=np.int64)[ne].astype(np.uint32),
           "bid_last": bid[last], "ask_last": ask[last],
           "bid_lo": np.fmin.reduceat(bidn, rel), "bid_hi": np.fmax.reduceat(bidn, rel),
           "ask_lo": np.fmin.reduceat(askn, rel), "ask_hi": np.fmax.reduceat(askn, rel),
           "spr_lo": np.fmin.reduceat(askn - bidn, rel), "spr_hi": np.fmax.reduceat(askn - bidn, rel),
           "mid_last": (bid[last] + ask[last]) / 2,
           "n": (ends - starts)[ne].astype(np.uint32),
           "age_max": quote_age_bins(ts, edges, idx, ne, base, t1).astype(np.float32)}      # dense: bin b0 + j
    carry_q = None
    if carry is not None:
        carry_q = {"bid": float(q["bid"][carry]), "ask": float(q["ask"][carry])}
    return {**hdr, "mode": "agg", "n": int(ne.sum()), "n_in_view": n_in, "bin_ns": int(w), "bin_ms": w / 1e6,
            "bin0": int(b0), "carry": carry_q}, arr


# ---------------------------------------------------------------- point lookups (hover when aggregated)
def nearest_prints(day: Day, t_ns: int, k: int = 5, clock_ns: int | None = None) -> list[dict]:
    from .day_store import decode_mask
    c = day.trades.cols
    if day.trades.n == 0:
        return []
    limit = day.trades.n if clock_ns is None else int(np.searchsorted(c["ts"], clock_ns, "right"))
    if limit == 0:
        return []
    j = int(np.clip(np.searchsorted(c["ts"][:limit], t_ns), 0, limit - 1))
    lo, hi = max(0, j - k), min(limit, j + k + 1)
    order = sorted(range(lo, hi), key=lambda i: abs(int(c["ts"][i]) - t_ns))[:k]
    side, qage = quote_context(day)
    out = []
    for i in sorted(order):
        codes = decode_mask(int(c["cond"][i])) + day.trades.spill.get(i, [])
        out.append({"i": i, "ts_ns": int(c["ts"][i]), "price": float(c["price"][i]), "size": int(c["size"][i]),
                    "exchange": int(c["exch"][i]), "tape": int(c["tape"][i]), "seq": int(c["seq"][i]),
                    "conditions": codes, "side": int(side[i]),
                    "qage_ms": None if np.isnan(qage[i]) else float(qage[i])})
    return out
