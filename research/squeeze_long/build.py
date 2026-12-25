"""Minute arrays (04:00-20:00) for common-stock events 2020-24, plus the 2023-24 days in_scope drops, rebuilt from their ticks."""
import sys, os, zoneinfo, datetime as dt, time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.getcwd())
import duckdb, numpy as np, pandas as pd
np.seterr(invalid="ignore", divide="ignore")
OUT = sys.argv[1]; t0 = time.time()
DB = r"E:/Trading Research/data/duckdb/main.duckdb"; ROOT = r"E:/Trading Research/data/filtered"
c = duckdb.connect(DB, read_only=True); c.execute("set threads=8")
ev = c.execute("""select ticker, cast(event_date_canonical as date) d, momentum_pct mom, in_scope from momentum_events_canonical
  where instrument_class in ('common','common_adr') and cast(event_date_canonical as date) < date '2025-01-01'
  and (in_scope or cast(event_date_canonical as date) >= date '2023-01-01')""").df()
ev["d"] = pd.to_datetime(ev.d); ev = ev.drop_duplicates(["ticker", "d"]).sort_values(["d", "ticker"]).reset_index(drop=True)
ev["i"] = np.arange(len(ev)); N = len(ev); c.register("ev", ev)
A = {k: np.full((N, 960), np.nan, np.float32) for k in ("HI", "LO", "FP", "LP", "VO", "SP")}
b = c.execute("""select ev.i, minute_index m, high, low, first_price f, last_price l, volume::double v from event_minute_bars_v2 b
  join ev on b.ticker=ev.ticker and cast(b.event_date_canonical as date)=cast(ev.d as date) where session_offset=0 and ev.in_scope""").df()
for k, col in zip(("HI", "LO", "FP", "LP", "VO"), ("high", "low", "f", "l", "v")): A[k][b.i, b.m] = b[col]
q = c.execute("""select ev.i, minute_index m, tw_spread_bp s from event_quote_metrics_v1 q join ev on q.ticker=ev.ticker
  and cast(q.event_date as date)=cast(ev.d as date) where minute_index between 0 and 959""").df()
A["SP"][q.i, q.m] = q.s
pc = c.execute("""select ev.i, arg_max(last_price, minute_index) pc from event_minute_bars_v2 b join ev on b.ticker=ev.ticker
  and cast(b.event_date_canonical as date)=cast(ev.d as date) where session_offset=-1 and minute_index between 330 and 719 group by 1""").df()
ev["pc"] = np.nan; ev.loc[pc.i, "pc"] = pc.pc.values
print("bars", round(time.time() - t0), "s", N)
from Terminal.replay_terminal.day_store import DayStore
from Terminal.replay_terminal.meta import Catalog, prior_close_for
ds, cat = DayStore(), Catalog(); ET = zoneinfo.ZoneInfo("America/New_York")
def one(r):
    d = str(r.d)[:10]
    try:
        day = ds.get(r.ticker, d); tc, qc = day.trades.cols, day.quotes.cols
        o = int(dt.datetime.fromisoformat(d).replace(hour=4, tzinfo=ET).timestamp() * 1e9)
        t = pd.DataFrame(dict(m=(tc["ts"] - o) // 60_000_000_000, p=tc["price"].astype(float), v=tc[[k for k in ("size", "sz", "volume") if k in tc][0]].astype(float)))
        g = t[(t.m >= 0) & (t.m < 960)].groupby("m").agg(h=("p", "max"), l=("p", "min"), f=("p", "first"), e=("p", "last"), v=("v", "sum"))
        if "bid" not in qc: return r.i, prior_close_for(cat, ds, r.ticker, d).get("price"), g, pd.Series(dtype=float)   # trades only on disk
        bid, ask = np.asarray(qc["bid"], float), np.asarray(qc["ask"], float); ok = (bid > 0) & (ask > bid)
        s = pd.DataFrame(dict(m=((qc["ts"] - o) // 60_000_000_000)[ok], s=((ask - bid) / (ask + bid) * 2e4)[ok])).groupby("m").s.median()
        return r.i, prior_close_for(cat, ds, r.ticker, d).get("price"), g, s[(s.index >= 0) & (s.index < 960)]
    except Exception as x: return r.i, repr(x)[:120], None, None
with ThreadPoolExecutor(4) as ex: res = list(ex.map(one, ev[~ev.in_scope].itertuples()))
for i, p, g, s in res:
    if g is None: print("failed", ev.ticker[i], str(ev.d[i])[:10], p); continue
    ev.loc[i, "pc"] = p if p else np.nan
    for k, col in zip(("HI", "LO", "FP", "LP", "VO"), "hlfev"): A[k][i, g.index] = g[col]
    A["SP"][i, s.index.astype(int)] = s
f = c.execute("select ticker, event_id, shs_shares_outstanding so, si_shares_short si from read_parquet('E:/Trading Research/data/fundamentals/event_fundamentals.parquet')").df()
f["d"] = pd.to_datetime(f.event_id.str.extract(r"_(\d{4}-\d{2}-\d{2})_")[0]); ev = ev.merge(f.drop(columns="event_id").drop_duplicates(["ticker", "d"]), on=["ticker", "d"], how="left")
x = pd.read_parquet("C:/MomDB/Trading Research/results/phase_9/artifacts/t1_cross_session_flags.parquet"); x = x[x.session_pair == "tm1_t0"]
x["d"] = pd.to_datetime(x.event_date_canonical); ev = ev.merge(x[["ticker", "d", "flag_cross_session_extreme"]].drop_duplicates(["ticker", "d"]), on=["ticker", "d"], how="left")
os.makedirs(OUT, exist_ok=True); ev.to_parquet(OUT + "/ev.parquet"); np.savez(OUT + "/bars.npz", **A)
print("done", round(time.time() - t0), "s; prior close missing", int(ev.pc.isna().sum()), "dropped days added", int((~ev.in_scope).sum()), "si known", int(ev.si.notna().sum()), "so known", int(ev.so.notna().sum()))
print(ev[~ev.in_scope][["ticker", "d", "mom", "pc"]].assign(open=[np.nan if np.isnan(A["FP"][i, 330:]).all() else A["FP"][i, 330:][~np.isnan(A["FP"][i, 330:])][0] for i in ev[~ev.in_scope].i], hi=np.nanmax(np.nan_to_num(A["HI"][ev[~ev.in_scope].i][:, 330:720]), axis=1)).to_string())
