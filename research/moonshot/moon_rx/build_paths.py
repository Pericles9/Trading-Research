"""Event-day minute paths (04:00..20:00, 960 minutes) for every in-scope event 2020-2024 (2025 sealed, filtered in SQL).
Arrays hi/lo/lp ffilled (hi/lo NaN where no trade) + spread per minute. Saved as npz keyed by row order of screen.parquet."""
import duckdb, numpy as np, pandas as pd
scr = pd.read_parquet("research/moonshot/moon_rx/screen.parquet")[["ticker", "d"]]
scr["d"] = pd.to_datetime(scr.d)
c = duckdb.connect(r"E:/Trading Research/data/duckdb/main.duckdb", read_only=True)
b = c.execute("""
  with e as (select ticker, cast(event_date_canonical as date) d from momentum_events_canonical
             where in_scope and cast(event_date_canonical as date) < date '2025-01-01')
  select b.ticker, cast(b.event_date_canonical as date) d, b.minute_index m, b.high, b.low, b.last_price lp
  from event_minute_bars_v2 b join e on b.ticker=e.ticker and cast(b.event_date_canonical as date)=e.d
  where b.session_offset = 0 and b.minute_index < 960
""").fetchdf()
q = c.execute("select ticker, event_date d, minute_index m, tw_spread_bp sp from event_quote_metrics_v1 where event_date < date '2025-01-01' and minute_index < 960").fetchdf()
b["d"] = pd.to_datetime(b.d); q["d"] = pd.to_datetime(q.d)
key = {(t, d): i for i, (t, d) in enumerate(zip(scr.ticker, scr.d))}
N = len(scr)
HI = np.full((N, 960), np.nan, np.float32); LO = HI.copy(); LP = HI.copy(); SP = HI.copy()
bi = np.array([key.get((t, d), -1) for t, d in zip(b.ticker, b.d)])
ok = bi >= 0
HI[bi[ok], b.m.values[ok]] = b.high.values[ok]; LO[bi[ok], b.m.values[ok]] = b.low.values[ok]; LP[bi[ok], b.m.values[ok]] = b.lp.values[ok]
qi = np.array([key.get((t, d), -1) for t, d in zip(q.ticker, q.d)]); ok = qi >= 0
SP[qi[ok], q.m.values[ok]] = q.sp.values[ok]
LPf = pd.DataFrame(LP).ffill(axis=1).values.astype(np.float32)
SPf = pd.DataFrame(SP).ffill(axis=1).values.astype(np.float32)
np.savez_compressed("research/moonshot/moon_rx/paths.npz", HI=HI, LO=LO, LP=LPf, SP=SPf)
print("saved", N)
