"""E3 (the 09:25 premarket Nasdaq book against the open's range and cost): shared helpers.

Plan of record: results/databento_mbo/book_cost_risk/e3_PLAN.md; pre-registration: config/book_cost_risk.json (E3_premarket_book).
Reads (never writes): data/databento_mbo/raw_csv_zst (MBO), data/filtered (consolidated ticks, one event folder at a time).
Reuses by import, unchanged: research/databento_mbo/resting_orders/{replay,build}.py. 2024 is not read and 2025 is sealed: every loader refuses a date after LAST_DATE.
"""
from __future__ import annotations

import glob
import json
import os
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

ROOT = Path("E:/Trading Research")
OUT = ROOT / "results" / "databento_mbo" / "book_cost_risk"
CACHE_F = OUT / "e3_cache"
CACHE_O = OUT / "e3_cache_outcomes"
ART = OUT / "e3_artifacts"
CHARTS = OUT / "e3_charts"
FILTERED = ROOT / "data" / "filtered"
LAST_DATE = "2023-12-31"                      # 2024 is a seen slice (D43 D-F), 2025 sealed (D40): nothing later is read
U_OFFSET_S = 19500                            # 09:25:00 ET = 04:00 + 5 h 25 min
OPEN_OFFSET_S = 19800                         # 09:30:00 ET
NS = 10**9
NEAR_BANDS = (0, 1)                           # within 1 sigma-minute (replay vol-bands <0.5, <1)


def guard(date: str) -> None:
    if date > LAST_DATE:
        raise PermissionError(f"{date}: after {LAST_DATE} (2024 seen slice / 2025 sealed, D40, D43)")


def session_window(date: str):
    """(t0400_ns, t2000_ns) of an ET calendar date (same convention as Terminal DayStore.session_window)."""
    from zoneinfo import ZoneInfo
    et = ZoneInfo("America/New_York")
    d = datetime.strptime(date, "%Y-%m-%d").replace(tzinfo=et)
    return int(d.replace(hour=4).timestamp()) * NS, int(d.replace(hour=20).timestamp()) * NS


_FI = None


def folder_index():
    global _FI
    if _FI is None:
        from Terminal.replay_terminal.day_store import FolderIndex      # read-only import
        _FI = FolderIndex()
    return _FI


TRADE_COLS = ["sip_timestamp", "sequence_number", "price", "size"]
QUOTE_COLS = ["sip_timestamp", "sequence_number", "bid_price", "ask_price"]


def read_folder_side(folder: str, side: str, cols: list, lo: int, hi: int) -> pd.DataFrame:
    """Main + repair-sibling parquet of one event folder, rows with lo <= sip_timestamp <= hi (union, as the Terminal DayStore does)."""
    frames = []
    for fn in (f"{side}.parquet", f"{side}_repair_1c.parquet"):
        p = FILTERED / folder / fn
        if not p.exists():
            continue
        avail = set(pq.ParquetFile(p).schema_arrow.names)
        if "sip_timestamp" not in avail:
            continue
        use = [c for c in cols if c in avail]
        t = pq.read_table(p, columns=use, filters=[("sip_timestamp", ">=", lo), ("sip_timestamp", "<=", hi)])
        df = t.to_pandas()
        for c in cols:
            if c not in df.columns:
                df[c] = np.nan
        frames.append(df[cols])
    if not frames:
        return pd.DataFrame(columns=cols)
    return pd.concat(frames, ignore_index=True) if len(frames) > 1 else frames[0]


def tape(ticker: str, date: str, side: str, lo: int, hi: int) -> pd.DataFrame:
    """Own-folder (event date) or fullest-candidate folder, ticks in [lo, hi], sorted by (ts, seq)."""
    guard(date)
    folder = folder_index().pick(ticker, date, side)
    if folder is None:
        return pd.DataFrame(columns=TRADE_COLS if side == "trades" else QUOTE_COLS)
    df = read_folder_side(folder, side, TRADE_COLS if side == "trades" else QUOTE_COLS, lo, hi)
    if len(df):
        df = df.sort_values(["sip_timestamp", "sequence_number"], kind="mergesort", ignore_index=True)
    return df


def prev_session(date: str) -> str:
    import exchange_calendars as xc
    cal = _cal()
    return cal.previous_session(pd.Timestamp(date)).strftime("%Y-%m-%d")


_CAL = None


def _cal():
    global _CAL
    if _CAL is None:
        import exchange_calendars as xc
        _CAL = xc.get_calendar("XNYS")
    return _CAL


def prev_day_dollars(ticker: str, date: str):
    """Dollar volume of the previous XNYS session, all trades stamped 04:00-20:00 ET of that date. Several event folders carry overlapping copies of one session
    (DATA_NOTES); the candidate within 5 days of that date with the most rows in the window is used (copies are subsets of the fullest)."""
    prev = prev_session(date)
    guard(prev)
    lo, hi = session_window(prev)
    from datetime import datetime as _dt
    d0 = _dt.strptime(prev, "%Y-%m-%d")
    fi = folder_index()
    cands = [name for ed, name in fi.by_ticker.get(ticker, []) if abs((_dt.strptime(ed, "%Y-%m-%d") - d0).days) <= 5]
    best = (0, 0.0, None, False)
    for name in cands:
        if not (FILTERED / name / "trades.parquet").exists():
            continue
        df = read_folder_side(name, "trades", TRADE_COLS, lo, hi)
        n = len(df)
        if n > best[0]:
            usd = float((df["price"].to_numpy(np.float64) * df["size"].to_numpy(np.float64)).sum())
            best = (n, usd, name, bool(n >= 100_000 and (n % 50_000 == 0 or (n + 1) % 50_000 == 0)))
    return prev, best[0], best[1], best[2], best[3]


# ------------------------------------------------------------------------------------------------ event lists
def event_lists() -> pd.DataFrame:
    """Primary = the resting-order study's own stage2 / stage3 lists; enlarged = the next 300 positions of the same pool, 2020-22 and 2023 (plan D-E3-1)."""
    L = json.load(open(ROOT / "results/databento_mbo/resting_orders/artifacts/event_list.json"))
    rows, seen = [], set()
    for st, sl in (("stage2", "dev"), ("stage3", "chk")):
        for e in L[st]:
            k = (e["ticker"], e["date"])
            if k in seen:
                continue
            seen.add(k)
            rows.append(dict(ticker=e["ticker"], date=e["date"], year=int(e["year"]), first_seen=bool(e["first_seen"]), slice=sl, sample="primary", dev_v3=bool(e["dev_v3"])))
    s = pd.read_parquet(ROOT / "results/databento_mbo/artifacts/sample_ranked_351c968555.parquet")
    s["date"] = s["date"].astype(str).str[:10]
    files = {os.path.basename(f).replace(".mbo.csv.zst", "") for f in glob.glob(str(ROOT / "data/databento_mbo/raw_csv_zst/*.zst"))}
    s["has"] = (s.ticker + "_" + s.date).isin(files)
    pool = s[(s.year <= 2023) & s.has & ~s.over_ticker_cap.astype(bool) & ~s.heavy_tail.astype(bool)].sort_values(["key", "rank"])
    for years, sl in (([2020, 2021, 2022], "dev"), ([2023], "chk")):
        d = pool[pool.year.isin(years)]
        d = d[[(t, dt) not in seen for t, dt in zip(d.ticker, d.date)]].head(300)
        for r in d.itertuples():
            seen.add((r.ticker, r.date))
            rows.append(dict(ticker=r.ticker, date=r.date, year=int(r.year), first_seen=bool(r.first_seen), slice=sl, sample="enlarged", dev_v3=bool(r.dev_v3)))
    df = pd.DataFrame(rows)
    assert (df["date"] <= LAST_DATE).all()
    return df


def load_json(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def save_json_atomic(p, obj):
    tmp = str(p) + f".{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f)
    os.replace(tmp, p)


def asof(qts, vals, t):
    i = np.searchsorted(qts, t, side="right") - 1
    return np.where(i >= 0, vals[np.maximum(i, 0)], np.nan)
