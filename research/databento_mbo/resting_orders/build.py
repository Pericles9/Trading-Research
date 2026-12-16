"""Build the per-order tables of one event-day (see replay.py) and cache them.

    from research.databento_mbo.resting_orders import build
    t = build.event_tables("ENSC", "2021-07-30")        # {'R': DataFrame, 'S': DataFrame, 'O': DataFrame, 'meta': dict}

Cache: Terminal/replay_terminal/cache/mbo_orders/<TICKER>_<DATE>.v<VERSION>.npz (own folder; deletable; indicators/_mbo.py's cache is not touched).
Consolidated quotes and trades come from the Terminal's own read-only DayStore (disk cache switched off). 2025 is refused (D40).
Causality: every grid array at snapshot time u uses quotes / prints stamped <= u (as-of), sigma from the 300 s of 1 s mid changes ending at the second of u.
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import replay as RP

ROOT = Path("E:/Trading Research")
RAW = ROOT / "data" / "databento_mbo" / "raw_csv_zst"
CACHE = ROOT / "Terminal" / "replay_terminal" / "cache" / "mbo_orders"
SEALED_FROM = "2025-01-01"
CFG = None


def cfg() -> dict:
    global CFG
    if CFG is None:
        import json
        CFG = json.load(open(ROOT / "config" / "resting_orders.json", encoding="utf-8"))["parameters"]
    return CFG


def raw_path(ticker: str, date: str) -> Path:
    return RAW / f"{ticker}_{date}.mbo.csv.zst"


def read_raw(path: Path) -> dict:
    import pyarrow as pa
    import pyarrow.csv as pc
    with pa.OSFile(str(path)) as f, pa.CompressedInputStream(f, "zstd") as s:
        t = pc.read_csv(s, convert_options=pc.ConvertOptions(
            include_columns=["ts_recv", "action", "side", "price", "size", "order_id", "sequence"],
            column_types={"ts_recv": pa.int64(), "price": pa.int64(), "size": pa.float64(), "order_id": pa.uint64(), "sequence": pa.int64()}))
    return {k: t.column(k).to_numpy(zero_copy_only=False) for k in t.column_names}


_ACT = {"A": 1, "C": 2, "M": 3, "F": 4, "T": 5, "R": 6}


def messages(ticker: str, date: str, t04: int):
    """Message arrays in (ts_recv, sequence) order within 04:00-20:00 of the day, prices as integer ticks, plus (nidx, tick)."""
    d = read_raw(raw_path(ticker, date))
    o = np.lexsort((d["sequence"], d["ts_recv"]))
    ts = d["ts_recv"][o]
    keep = (ts > t04) & (ts <= t04 + 16 * 3600 * 10**9)
    o = o[keep]
    ts = ts[keep]
    act = np.array([_ACT.get(a, 0) for a in d["action"][o]], dtype=np.int8)
    side = np.array([1 if s == "B" else (-1 if s == "A" else 0) for s in d["side"][o]], dtype=np.int8)
    price = d["price"][o].astype(np.int64)
    ok = (price > 0) & (price < 10**13)
    adds = price[(act == 1) & ok]
    unit = 10_000_000 if (adds.size and (adds % 10_000_000 == 0).all()) else 100_000          # whole cents when every add sits on one, else $0.0001
    for _ in range(2):
        pidx = np.where(ok, price // unit, -1).astype(np.int64)
        a_ = pidx[(act == 1) & ok]
        if a_.size:
            cap = int(10 * np.median(a_)) + 2
            pidx = np.where(pidx > cap, -1, pidx)
        if pidx.max(initial=0) + 2 <= 20_000_000:
            break
        unit = 10_000_000
    nidx = int(max(pidx.max() + 2 if pidx.size else 2, 2))
    if nidx > 20_000_000:
        raise ValueError(f"{ticker} {date}: price index {nidx} too large")
    size = d["size"][o].astype(np.float64)
    oid = d["order_id"][o].astype(np.int64)
    return ts, act, side, pidx, size, oid, nidx, unit / 1e9


def consolidated(ticker: str, date: str):
    """(t04_ns, quote_ts, quote_mid, quote_spread_bp, trade_ts, trade_cum_usd) of the event day from the Terminal's read-only DayStore."""
    from Terminal.replay_terminal.day_store import DayStore
    day = DayStore(max_days=1, use_disk_cache=False).get(ticker, date)
    q, t = day.quotes.cols, day.trades.cols
    valid = (q["bid"] > 0) & (q["bid"] <= q["ask"])
    qts = q["ts"][valid]
    mid = (q["bid"][valid] + q["ask"][valid]) / 2.0
    spr = (q["ask"][valid] - q["bid"][valid]) / mid * 1e4
    tts = t["ts"]
    cum = np.cumsum(t["price"] * t["size"])
    return day.t0400, qts, mid, spr, tts, cum


def grid_arrays(t04, qts, mid, spr, tts, cum, step_s, t_hi_s=12 * 3600, first_s=300):
    """Snapshot times and the causal market state at each (as of u): consolidated mid, sigma, traded $ in 60 s, spread, mid 30 s earlier."""
    c = cfg()
    gu = t04 + (np.arange(first_s, t_hi_s + 1, step_s, dtype=np.int64)) * 10**9

    def asof(u):
        i = np.searchsorted(qts, u, side="right") - 1
        return np.where(i >= 0, mid[np.maximum(i, 0)], np.nan), np.where(i >= 0, spr[np.maximum(i, 0)], np.nan)
    gmid, gsp = asof(gu)
    gmid30, _ = asof(gu - 30 * 10**9)
    # 1 s mid series from 04:00 to 20:00 for sigma
    sec = t04 + np.arange(0, 16 * 3600 + 1, dtype=np.int64) * 10**9
    m1, _ = asof(sec)
    r = np.diff(np.log(m1))                                            # r[j] = change from second j to j+1 (finite only when both valid)
    fin = np.isfinite(r)
    r0 = np.where(fin, r, 0.0)
    cs = np.concatenate([[0.0], np.cumsum(r0)])
    cs2 = np.concatenate([[0.0], np.cumsum(r0 * r0)])
    cn = np.concatenate([[0], np.cumsum(fin)])
    j = ((gu - t04) // 10**9).astype(np.int64)                         # u sits in second j: changes up to j are known (the one ending at second j is stamped <= u)
    hi = np.minimum(j, len(r))
    lo = np.maximum(hi - 300, 0)
    n = cn[hi] - cn[lo]
    mean = np.where(n > 0, (cs[hi] - cs[lo]) / np.maximum(n, 1), 0.0)
    var = np.where(n > 1, (cs2[hi] - cs2[lo]) / np.maximum(n, 1) - mean**2, np.nan)
    gsig = np.where(n >= 60, np.sqrt(np.maximum(var, 0.0)) * 1e4, np.nan)
    i1 = np.searchsorted(tts, gu, side="right") - 1
    i0 = np.searchsorted(tts, gu - 60 * 10**9, side="right") - 1
    c1 = np.where(i1 >= 0, cum[np.maximum(i1, 0)], 0.0)
    c0 = np.where(i0 >= 0, cum[np.maximum(i0, 0)], 0.0)
    gflow = c1 - c0
    return gu, gmid, gsig, gflow, gsp, gmid30, m1


def run_day(ticker, date, params=None, keep_all=False):
    c = cfg()
    if date >= SEALED_FROM:
        raise PermissionError(f"{date}: 2025 is sealed (D40)")
    p = dict(min_usd=50.0, cap_bp=500.0, n_top=c["row_sampling_per_side_per_snapshot"]["top_by_dollars"],
             n_rand=c["row_sampling_per_side_per_snapshot"]["random_among_rest_target"], aged_s=float(c["aged_threshold_s"]), seed=20261215)
    if params:
        p.update(params)
    t04, qts, mid, spr, tts, cum = consolidated(ticker, date)
    gu, gmid, gsig, gflow, gsp, gmid30, m1 = grid_arrays(t04, qts, mid, spr, tts, cum, c["snapshot_step_s"])
    ts, act, side, pidx, size, oid, nidx, tick = messages(ticker, date, t04)
    return t04, (gu, gmid, gsig, gflow, gsp, gmid30), (ts, act, side, pidx, size, oid, nidx, tick), p, m1


def execute(t04, grid, msg, p):
    gu, gmid, gsig, gflow, gsp, gmid30 = grid
    ts, act, side, pidx, size, oid, nidx, tick = msg
    edges = np.array(cfg()["vol_bands"], dtype=np.float64)
    ng = len(gu)
    S = np.full((ng, RP.NS), np.nan)
    O = np.full((len(act) + 1, RP.NO), np.nan)
    dummyR = np.zeros((1, RP.NR))
    dummyF = np.zeros(1, np.int64)
    args = (ts, act, side, pidx, size, oid, nidx, tick, np.int64(t04), gu, gmid, gsig, gflow, gsp, gmid30,
            float(p["min_usd"]), float(p["cap_bp"]), int(p["n_top"]), int(p["n_rand"]), float(p["aged_s"]), edges, int(p["seed"]))
    nrow, nk = RP.run(*args, False, dummyR, dummyF, S, O)
    R = np.full((max(nrow, 1), RP.NR), np.nan)
    RF = np.zeros(max(nrow, 1), np.int64)
    nrow2, nk2 = RP.run(*args, True, R, RF, S, O)
    assert nrow2 == nrow and nk2 == nk, (nrow, nrow2, nk, nk2)
    return R[:nrow], RF[:nrow], S, O[:nk]


def event_tables(ticker: str, date: str, force=False) -> dict:
    """The three tables of one event-day (cached). R has the outcome bits in column 'flags' of the window (u, u+step]."""
    CACHE.mkdir(parents=True, exist_ok=True)
    cp = CACHE / f"{ticker}_{date}.v{RP.VERSION}.npz"
    if cp.is_file() and not force:
        z = np.load(cp, allow_pickle=False)
        return {"R": pd.DataFrame(z["R"], columns=list(RP.R_COLS) + ["flags"]), "S": pd.DataFrame(z["S"], columns=RP.S_COLS),
                "O": pd.DataFrame(z["O"], columns=RP.O_COLS), "m1": z["m1"], "meta": dict(zip(["t04", "tick", "n_msgs", "secs"], z["meta"].tolist()))}
    t0 = time.time()
    t04, grid, msg, p, m1 = run_day(ticker, date)
    R, RF, S, O = execute(t04, grid, msg, p)
    Rf = np.column_stack([R, RF.astype(np.float64)])
    meta = np.array([float(t04), float(msg[7]), float(len(msg[0])), time.time() - t0])
    tmp = CACHE / f"{ticker}_{date}.v{RP.VERSION}.{os.getpid()}.tmp.npz"
    np.savez_compressed(tmp, R=Rf.astype(np.float64), S=S, O=O, m1=m1, meta=meta)
    os.replace(tmp, cp)
    return event_tables(ticker, date)
