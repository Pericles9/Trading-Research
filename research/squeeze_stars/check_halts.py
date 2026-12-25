"""The minute-bar pause rule against the Terminal's tick-level halt detector, on 60 events of 2023-24 (seed 0)."""
import sys, os, zoneinfo, datetime as dt
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.getcwd())
import numpy as np, pandas as pd
from Terminal.replay_terminal.day_store import DayStore
from Terminal.replay_terminal.halts import detect
D = sys.argv[1]; ev = pd.read_parquet(D + "/ev2.parquet"); p = pd.read_parquet(D + "/pauses.parquet"); e = ev[(ev.d >= "2023-01-01") & (ev.mom >= 60) & ev.in_scope].sample(60, random_state=0); ds = DayStore(); ET = zoneinfo.ZoneInfo("America/New_York"); S = 10**9
def one(r):
    o = int(dt.datetime.combine(r.d.date(), dt.time(4), ET).timestamp()) * S; day = ds.get(r.ticker, str(r.d)[:10]); hs = detect(day.trades.cols, day.quotes.cols, (o + 330 * 60 * S, o + 720 * 60 * S))
    return r.i, [((h.start_ns - o) / 6e10, (h.end_ns - o) / 6e10) for h in hs if h.tier in ("certain", "probable") and h.end_ns is not None and h.end_ns < o + 720 * 60 * S]
with ThreadPoolExecutor(4) as ex: z = dict(ex.map(one, e.itertuples()))
T = [(i, b) for i, h in z.items() for a, b in h]; mine = [(r.i, r.z) for r in p[p.i.isin(e.i)].itertuples()]
hit = sum(any(i == j and abs(int(b) - m) <= 1 for j, m in mine) for i, b in T); good = sum(any(i == j and abs(int(b) - m) <= 1 for i, b in T) for j, m in mine); print("detector pauses", len(T), "found by the bar rule", hit, "| bar-rule pauses", len(mine), "confirmed", good)
