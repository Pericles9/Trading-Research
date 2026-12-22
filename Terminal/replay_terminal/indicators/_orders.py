"""Nasdaq orders one by one (order_life.py) as a feed stream: `feed.orders`. One row per second that had messages, stamped at the second's END, messages in the order they were received.

Columns (order_life.SEC_COLS; flows and depth in $, within 1% of the best price on their own side; `_b` bid, `_a` ask):
  bid ask            Nasdaq best bid / ask
  add fill move pull placed / filled / moved to another price / pulled in the second
  dep old big n      resting now / of it older than 60 s / the largest single order / number of orders
  hid prt msgs       trades that met no displayed order / all prints / messages
Built from the purchased file when an indicator first reads it (about 0.2 s a day) and held with the day; nothing is written to disk."""
from __future__ import annotations

import numpy as np

from .. import order_life as OL
from ..day_store import session_window
from . import _mbo as MB

COLS = OL.SEC_COLS


def _empty() -> dict:
    return {"t": np.zeros(0), **{c: np.zeros(0) for c in COLS}}


def build_day(ticker: str, date: str) -> dict | None:
    if not MB.available(ticker, date):
        return None
    d = OL.build(OL.read_raw(MB.raw_path(ticker, date), recv=True), session_window(date)[2])
    k = (d["t"] > 0) & (d["t"] <= 16 * 3_600_000)
    return {"t": d["t"][k], **{c: d[c][k] for c in COLS}}


class Provider:
    """`src.orders`: the rows of the loaded sessions (axis ms), built on first use."""

    def __init__(self, sessions: dict, ticker: str):
        self.sessions = {float(k): v for k, v in sessions.items() if v < MB.SEALED_FROM}
        self.ticker, self._rows, self.touched = ticker, None, False

    def rows(self) -> dict:
        self.touched = True
        if self._rows is None:
            parts = [(off, r) for off, date in sorted(self.sessions.items()) if (r := build_day(self.ticker, date)) is not None]
            self._rows = {"t": np.concatenate([r["t"] + off for off, r in parts]), **{c: np.concatenate([r[c] for _, r in parts]) for c in COLS}} if parts else _empty()
        return self._rows


class SyntheticProvider:
    """The self-test's orders: a drifting book and flows that lean to one side for stretches, so both signs of an imbalance occur."""

    def __init__(self, slots, seed: int = 11):
        parts = []
        for off in sorted(float(s) for s in slots):
            rng = np.random.default_rng([seed, int(abs(off)) % 2**31, int(off < 0)])
            sec = np.sort(rng.choice(np.arange(4 * 3600 + 1, 15 * 3600), size=20000, replace=False)); lean = np.repeat(rng.uniform(-1, 1, sec.size // 40 + 1), 40)[:sec.size]
            mid = 5.0 * np.exp(np.cumsum(rng.normal(0, 0.0015, sec.size))); r = {"t": off + sec * 1000.0, "bid": mid * 0.999, "ask": mid * 1.001}
            for c in COLS[2:]:
                up = 1 if (c[-1] == "b") == (c[:3] in ("add", "dep", "old", "big", "n_b")) else -1
                r[c] = np.abs(rng.normal(1000, 300, sec.size)) * np.clip(1 + up * 1.4 * lean, 0.0, None)
            parts.append(r)
        self._rows = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]} if parts else _empty()
        self.touched = False

    def rows(self) -> dict:
        self.touched = True
        return self._rows
