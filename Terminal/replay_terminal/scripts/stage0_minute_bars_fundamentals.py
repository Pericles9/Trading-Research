import sys, time, os
sys.path.insert(0, r"E:\Trading Research")
import duckdb, pyarrow.parquet as pq
from src.data.db import get_connection
con = get_connection(read_only=True)
def q(s, label=None):
    t=time.perf_counter(); r=con.execute(s).fetchall(); return r, round(time.perf_counter()-t,2)
print("-- event_minute_bars_v2")
print(q("select count(*), count(distinct (ticker, event_date_canonical, momentum_pct)) from event_minute_bars_v2"))
print(q("select segment, count(*), min(session_offset), max(session_offset) from event_minute_bars_v2 group by 1 order by 1"))
print(q("select session_offset, count(*) from event_minute_bars_v2 group by 1 order by 1"))
print(q("select * from event_minute_bars_v2 where ticker='ABOS' and event_date_canonical='2023-05-05' and session_offset=0 order by minute_index limit 3"))
print(q("select min(minute_index), max(minute_index) from event_minute_bars_v2 where session_offset=0"))
print("-- a101_labels")
t = pq.read_table("results/phase_8/artifacts/a101_labels.parquet")
print(t.num_rows, [(f.name,str(f.type)) for f in t.schema])
print(duckdb.sql("select flag_possible_row_cap, count(*) from read_parquet('results/phase_8/artifacts/a101_labels.parquet') group by 1").fetchall())
print("-- fundamentals")
F="read_parquet('E:/Trading Research/data/fundamentals/event_fundamentals.parquet')"
print(q(f"select count(*), count(distinct event_id), sum((shs_shares_outstanding is not null)::int), sum((si_shares_short is not null)::int), sum((flg_last_form is not null)::int), sum(spl_reverse_split_365d::int), sum((fin_revenue is not null)::int) from {F}"))
print(q(f"select t0_source, count(*) from {F} group by 1"))
print(q(f"select substr(event_id, length(event_id)-15) from {F} limit 2"))
print("-- repair sibling event + db row check")
