"""Replay the NH20-tight trades of 2023-24 on ticks: buy the ask 1 s after the signal minute ends, 25% trail on prints, sell the bid 1 s after the breach
(a halt therefore exits at the reopen), flat 15:55."""
import sys, os, zoneinfo, datetime as dt
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.getcwd())
import numpy as np, pandas as pd
from Terminal.replay_terminal.day_store import DayStore
D = sys.argv[1]; T = pd.read_parquet(D + "/nh20_tight.parquet"); T = T[T.per == "check"].copy(); ds = DayStore(); ET = zoneinfo.ZoneInfo("America/New_York"); S = 10**9
def one(r):
    d = str(r.d)[:10]
    try:
        day = ds.get(r.ticker, d); tc, qc = day.trades.cols, day.quotes.cols
        o = int(dt.datetime.fromisoformat(d).replace(hour=4, tzinfo=ET).timestamp()) * S; t0 = o + (r.m + 1) * 60 * S + S; end = o + 715 * 60 * S
        bid, ask = np.asarray(qc["bid"], float), np.asarray(qc["ask"], float); g = (bid > 0) & (ask > bid); qt, bid, ask = np.asarray(qc["ts"])[g], bid[g], ask[g]
        q = lambda t: max(np.searchsorted(qt, t, "right") - 1, 0)
        a = ask[q(t0)]; ts, px = np.asarray(tc["ts"]), np.asarray(tc["price"], float); k = (ts > t0) & (ts < end); ts, px = ts[k], px[k]
        pk = np.maximum.accumulate(np.r_[a, px])[1:]; h = np.flatnonzero(px <= .75 * pk)
        if len(h):   # first real quote at least 1 s after the breach
            j = np.searchsorted(qt, ts[h[0]] + S); b = bid[min(j, len(bid) - 1)]; why = "trail"
        else: b = bid[q(end)]; why = "close"
        return (b - a - .013) / a * 1e4, why, (ask[q(t0)] / bid[q(t0)] - 1) * 1e4
    except Exception as x: return np.nan, repr(x)[:60], np.nan
with ThreadPoolExecutor(4) as ex: z = list(ex.map(one, T.itertuples()))
T["tick"], T["why"], T["sp"] = zip(*z); print(T[T.tick.isna()][["ticker", "d", "why"]].to_string()); T = T.dropna(subset=["tick"])
def ci(x, t):
    g = pd.DataFrame(dict(x=x.values, t=t.values)).groupby("t").x.agg(["sum", "count"]).values; j = np.random.default_rng(1).integers(0, len(g), (2000, len(g))); return np.percentile(g[j, 0].sum(1) / g[j, 1].sum(1), [2.5, 97.5]).round()
for nm, u in (("all", T), ("no added days", T[~T.added]), ("2023", T[T.d.dt.year == 2023]), ("2024", T[T.d.dt.year == 2024])):
    s = u.tick.sort_values(); print(f"{nm}: n {len(u)} tickers {u.ticker.nunique()} minute {u.net.mean():.0f} tick {s.mean():.0f} {ci(u.tick, u.ticker)} median {s.median():.0f} win {(s > 0).mean():.2f} worst {s.iloc[0]:.0f} without top5 {s.iloc[:-5].mean():.0f} without top10 {s.iloc[:-10].mean():.0f}")
print("corr", T.tick.corr(T.net), "median entry spread", T.sp.median()); print(T.sort_values("tick", ascending=False).head(10)[["ticker", "d", "m", "ep", "net", "tick", "why", "added"]].to_string())
T.drop(columns=["i"]).to_csv("results/squeeze_long/nh20_tight_tick.csv", index=False)
