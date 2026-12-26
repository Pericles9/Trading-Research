"""Rested breakout on closed one-minute bars, and the frozen squeeze watchlist (research/squeeze_stars, PLAN_watchlist.md).

`rested_breakout`: the minutes the day high (from 04:00) had stood when the last closed one-minute bar closed above it (blank on every other minute), that bar's close against the prior
close, the highest regular-hours price so far against the prior close, the dollars traded so far, and the bar's close. A minute without a trade shows blank.
`squeeze_watchlist`: 1 from the end of the minute the stock joined the watchlist, 0 before and on every stock-day that never joined. The list is a FILE (`_squeeze_watchlist.csv`), scored outside the
Terminal from 25 inputs known at each minute: 2020-22 out of fold, 2023-24 by the model frozen on 2020-22. It cannot score a new day; a stock-day that is not in the study reads 0.
`top` = 40 reads the wider list (`_squeeze_watchlist_wide.csv`, same score, the lower cut frozen at the same time; research/squeeze_wide)."""
import csv
import hashlib
from pathlib import Path

import numpy as np

from .base import RTH_CLOSE, RTH_OPEN, Choice, Int, Output, indicator

MIN = 60_000.0
LIST_FILE = Path(__file__).with_name("_squeeze_watchlist.csv")
LIST_SHA = "282f7f75acac43b8"          # the file is part of this version: a changed list must change this line, and with it the hash of every run that reads it
LIVE_FILE = Path(__file__).with_name("_squeeze_watchlist_live.csv")
LIVE_SHA = "f9f0aa8d396c02af"          # the same frozen model and cut on inputs dated as a live morning has them (live/morning.py, live/squeeze_score.py; research/squeeze_live). 2023-24 only
WIDE_FILE = Path(__file__).with_name("_squeeze_watchlist_wide.csv")
WIDE_SHA = "fc3786cc461c0622"          # the research list with the lower cut (top 40%) frozen at the same time (research/squeeze_wide)
_LISTS: dict = {}


def watchlist(source: str = "research", top: int = 20) -> dict:
    """{(ticker, date): minute after 04:00 whose close put the stock on the list}. A combination without a frozen list is refused, never answered with another list."""
    files = {("research", 20): (LIST_FILE, LIST_SHA), ("live", 20): (LIVE_FILE, LIVE_SHA), ("research", 40): (WIDE_FILE, WIDE_SHA)}
    if (source, top) not in files:
        raise ValueError(f"there is no frozen watchlist for source={source}, top {top}% (there is: research 20, research 40, live 20)")
    key = source if top == 20 else f"{source}{top}"          # plain "research" and "live": research/squeeze_live/strategy_pub.py swaps a list in under that key
    if key not in _LISTS:
        path, want = files[source, top]
        raw = path.read_bytes().replace(b"\r\n", b"\n")
        sha = hashlib.sha256(raw).hexdigest()[:16]
        if sha != want:
            raise ValueError(f"{path.name} is not the frozen list (sha {sha}, expected {want})")
        _LISTS[key] = {(r["ticker"], r["date"]): int(r["join_minute"]) for r in csv.DictReader(raw.decode("utf-8").splitlines())}
    return _LISTS[key]


@indicator(id="rested_breakout", name="Rested breakout (1-minute bars)", pane="sub", unit="min / x / $", color="#7fc8a9", category="Agent",
           outputs=(Output("rest", "minutes the broken high had stood"), Output("gain", "close vs prior close, x"), Output("rth_high", "regular-hours high vs prior close, x"),
                    Output("dollars", "dollars traded so far"), Output("close", "close of the minute")))
def compute(feed, grid, p):
    """State of the last closed one-minute bar, blank unless it closed within the last minute."""
    names = ("rest", "gain", "rth_high", "dollars", "close")
    b = feed.trades.bars(MIN)
    n = len(b)
    rest, rth, dol = np.full(n, np.nan), np.full(n, np.nan), np.full(n, np.nan)
    slot, hh, last, rh, cum = None, -1.0, 0.0, np.nan, 0.0
    for i in range(n):
        if b.session[i] != slot:
            slot, hh, last, rh, cum = b.session[i], -1.0, 0.0, np.nan, 0.0
        m = round((b.t_start[i] - slot) / MIN)
        if b.high[i] > hh:
            if b.close[i] > hh and hh > 0:
                rest[i] = m - last
            hh, last = b.high[i], m
        if RTH_OPEN <= b.t_start[i] - slot < RTH_CLOSE:
            rh = b.high[i] if not np.isfinite(rh) else max(rh, b.high[i])
        cum += (b.high[i] + b.low[i] + b.close[i]) / 3.0 * b.volume[i]
        rth[i], dol[i] = rh, cum
    pc = (feed.context or {}).get("prior_close")
    pc = float(pc) if pc and np.isfinite(pc) and pc > 0 else np.nan
    fresh = b.at(b.t_end, grid) > feed.u(grid) - MIN          # the bar that ended at or less than a minute ago
    v = {"rest": rest, "gain": b.close / pc - 1.0, "rth_high": rth / pc - 1.0, "dollars": dol, "close": np.asarray(b.close, dtype=float)}
    return {k: np.where(fresh, b.at(v[k], grid), np.nan) for k in names}


@indicator(id="squeeze_watchlist", name="Squeeze watchlist (frozen, research file)", pane="sub", unit="0/1", color="#d9a441", category="Agent", outputs=(Output("on", "on the watchlist"),),
           params=(Int("delay_min", "Join this many minutes later", 0, min=0, max=120),
                   Choice("source", "List", "research", [("research", "as the study scored it, 2020-24"), ("live", "inputs dated as on a live morning, 2023-24")]),
                   Int("top", "List: top % of stock-days by score (20 or 40; 40 only as the study scored it)", 20, min=20, max=40)))
def compute_list(feed, grid, p):
    """1 from the end of the minute that put the stock on the list."""
    c = feed.context or {}
    m = watchlist(p["source"], p["top"]).get((c.get("ticker"), c.get("date")))
    u = np.asarray(feed.u(grid), dtype=float)
    return np.zeros(len(u)) if m is None else ((u >= (m + 1 + p["delay_min"]) * MIN)).astype(float)
