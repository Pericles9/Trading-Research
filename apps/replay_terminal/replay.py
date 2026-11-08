"""Replay-clock queries: the state of one ticker-day at a clock instant. Everything is clipped at the clock BEFORE it is
computed (searchsorted limits), so no value here can depend on a print or quote after the clock.

Quote age = clock (or print time) minus the timestamp of the prevailing quote record, i.e. how long the displayed
bid/ask has been standing. It says nothing about whether the quote is correct, only how fresh it is; a long age on a
thin name is normal, a long age on a busy name usually means the quote feed for the day is sparse.
"""
from __future__ import annotations

import numpy as np

from .day_store import Day, decode_mask
from .lod import quote_context

NS = 10**9


def quote_at(day: Day, t_ns: int) -> dict | None:
    """Prevailing quote at t_ns (last quote with ts <= t_ns) and its age in ms."""
    q = day.quotes.cols
    if day.quotes.n == 0:
        return None
    i = int(np.searchsorted(q["ts"], t_ns, "right")) - 1
    if i < 0:
        return None
    bid, ask = float(q["bid"][i]), float(q["ask"][i])
    valid = bid > 0 and ask > 0 and ask >= bid
    return {"i": i, "ts_ms": (int(q["ts"][i]) - day.t0400) / 1e6, "age_ms": (t_ns - int(q["ts"][i])) / 1e6,
            "bid": bid, "ask": ask, "bsz": int(q["bsz"][i]), "asz": int(q["asz"][i]), "bex": int(q["bex"][i]),
            "aex": int(q["aex"][i]), "valid": bool(valid),
            "spread": (ask - bid) if valid else None,
            "spread_bps": ((ask - bid) / ((ask + bid) / 2) * 1e4) if valid else None,
            "crossed": bool(bid > 0 and ask > 0 and ask < bid), "locked": bool(bid > 0 and ask > 0 and ask == bid)}


def state_at(day: Day, clock_ns: int, n_tape: int = 40) -> dict:
    """Last price, quote (with age) and the last n_tape prints at or before the clock."""
    c = day.trades.cols
    side, qage = quote_context(day)
    k = int(np.searchsorted(c["ts"], clock_ns, "right")) if day.trades.n else 0
    tape = []
    for i in range(max(0, k - n_tape), k)[::-1]:            # newest first
        codes = decode_mask(int(c["cond"][i])) + day.trades.spill.get(i, [])
        tape.append({"i": i, "t_ms": (int(c["ts"][i]) - day.t0400) / 1e6, "price": float(c["price"][i]), "size": int(c["size"][i]),
                     "exch": int(c["exch"][i]), "side": int(side[i]), "cond": codes,
                     "qage_ms": None if np.isnan(qage[i]) else float(qage[i])})
    last = tape[0] if tape else None
    vol = int(c["size"][:k].sum()) if k else 0              # O(k); fine at 10 Hz for the sizes here, cached prefix sums later if needed
    return {"clock_ms": (clock_ns - day.t0400) / 1e6, "n_prints": k, "volume": vol, "last": last, "tape": tape,
            "quote": quote_at(day, clock_ns)}


def step_print(day: Day, from_ns: int, direction: int, clock_ns: int | None = None) -> float | None:
    """ms (since 04:00) of the next print after / previous print before `from_ns`; never past the clock in replay."""
    ts = day.trades.cols["ts"]
    if day.trades.n == 0:
        return None
    if direction > 0:
        i = int(np.searchsorted(ts, from_ns, "right"))
        if i >= day.trades.n:
            return None
    else:
        i = int(np.searchsorted(ts, from_ns, "left")) - 1
        if i < 0:
            return None
    return (int(ts[i]) - day.t0400) / 1e6
