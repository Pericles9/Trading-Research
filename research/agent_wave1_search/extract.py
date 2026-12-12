import duckdb, os
W=r"C:\Users\cleem\AppData\Local\Temp\claude\s\334208654783\scratchpad\wave1\shared"; D=r"E:\Trading Research\data\filtered"
c=duckdb.connect(r"E:\Trading Research\data\duckdb\main.duckdb",read_only=True); c.execute("set memory_limit='8GB'; set threads=6; set enable_progress_bar=false")
ev=c.execute("""select ticker, cast(event_date_canonical as varchar) date, momentum_pct, coverage_class, trades_ingested, quotes_ingested, quotes_full_window, trades_full_window, flag_window_calendar_bug, flag_eth_dominant_t0
 from momentum_events_canonical where in_scope and cast(event_date_canonical as date) between '2020-01-01' and '2022-12-31'""").fetchdf()
F={}
for f in os.listdir(D):
    p=f.rsplit("_",2)
    if len(p)==3: F[(p[0],p[1])]=f
ev["date"]=ev.date.str[:10]; ev["folder"]=[F.get(k) for k in zip(ev.ticker,ev.date)]
ev.to_parquet(W+r"\events_2020_2022.parquet"); print(len(ev),ev.folder.isna().sum(),ev.ticker.nunique())
c.register("evd",ev)
c.execute(f"""copy (select m.ticker, cast(m.event_date_canonical as varchar) date, m.session_offset so, m.segment, m.minute_index mi, m.n_trades, cast(m.volume as double) volume, m.vwap, m.high, m.low, m.first_price, m.last_price, m.first_trade_ts
 from event_minute_bars_v2 m join evd on m.ticker=evd.ticker and m.event_date_canonical=cast(evd.date as date) order by 1,2,3,5) to '{W}\\bars_2020_2022.parquet' (format parquet, compression zstd)""")
print(c.execute(f"select count(*), count(distinct ticker||date) from '{W}\\bars_2020_2022.parquet'").fetchall())
