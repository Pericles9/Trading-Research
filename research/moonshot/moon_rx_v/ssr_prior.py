"""moon_rx_v: was SSR (Rule 201) in force on the event day because of a >=10% fall on T-1 vs T-2's close? Minute-bar approximation (trade lows, regular hours)."""
import duckdb, pandas as pd, numpy as np, sys
t = pd.read_parquet("research/moonshot/moon_rx_v/trades_3d5e75671723.parquet")
ev = t[["ticker", "date"]].drop_duplicates()
con = duckdb.connect("E:/Trading Research/data/duckdb/main.duckdb", read_only=True)
con.register("ev", ev.assign(d=pd.to_datetime(ev.date).dt.date))
print(con.sql("select distinct segment from event_minute_bars_v2").fetchall())
q = """
with b as (select m.ticker, m.event_date_canonical::date d, session_offset, segment, minute_index, low, last_price
           from event_minute_bars_v2 m join ev on m.ticker = ev.ticker and m.event_date_canonical::date = ev.d
           where session_offset in (-2, -1) and segment = 'rth')
select ticker, d,
  arg_max(last_price, minute_index) filter (where session_offset = -2) c2,
  min(low) filter (where session_offset = -1) l1
from b group by 1, 2"""
x = con.sql(q).df(); x["date"] = x.d.astype(str)
t = t.merge(x[["ticker", "date", "c2", "l1"]], on=["ticker", "date"], how="left")
t["ssr_from_t1"] = t.l1 < 0.9 * t.c2
print("covered", t.c2.notna().sum(), t.l1.notna().sum(), "of", len(t))
for k, d in [("SSR carried from T-1", t[t.ssr_from_t1 == True]), ("no SSR from T-1", t[t.ssr_from_t1 == False]), ("unknown", t[t.c2.isna() | t.l1.isna()])]:
    print(f"{k:24s} n={len(d)} tick={d.ticker.nunique()} mean={d.net_bp.mean():.1f} pnl={d.pnl_usd.sum():.0f} share={d.pnl_usd.sum()/t.pnl_usd.sum():.2f}")
t.to_parquet("research/moonshot/moon_rx_v/trades_3d5e75671723_ssr.parquet")
