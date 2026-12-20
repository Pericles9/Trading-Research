import sys, time, os
from zoneinfo import ZoneInfo
from datetime import datetime
sys.path.insert(0, r"E:\Trading Research")
import pyarrow.parquet as pq, pyarrow.compute as pc
from src.data.db import get_connection
con = get_connection(read_only=True)
ET = ZoneInfo("America/New_York")
def day_range(d):
    a = datetime.strptime(d,"%Y-%m-%d").replace(tzinfo=ET)
    lo = int(a.replace(hour=4).timestamp())*10**9
    hi = int(a.replace(hour=20).timestamp())*10**9
    return lo, hi
cases = [("small","CYCN","2024-07-17","32.88"),("typical","ABOS","2023-05-05","31.85"),
         ("large","GME","2021-01-28","38.99"),("huge","AMC","2021-06-02","126.65")]
def tm(f):
    t=time.perf_counter(); r=f(); return r, time.perf_counter()-t
for name,tk,d,m in cases:
    lo,hi = day_range(d)
    print(f"=== {name}: {tk} {d}")
    for tab,extra in (("filtered_trades","price,size,exchange"),("filtered_quotes","bid_price,ask_price,bid_size,ask_size")):
        sql = f"select sip_timestamp,{extra} from {tab} where ticker='{tk}' and sip_timestamp between {lo} and {hi} order by sip_timestamp"
        for run in ("cold","warm"):
            r,t = tm(lambda: con.execute(sql).arrow().read_all() if hasattr(con.execute(sql).arrow(),'read_all') else con.execute(sql).arrow())
            print(f"  duckdb {tab:16s} {run}: {r.num_rows:>10,} rows  {t:7.2f}s")
        sql2 = f"select count(*), count(distinct event_date) from {tab} where ticker='{tk}' and sip_timestamp between {lo} and {hi}"
        print("   rows, distinct event_date folders carrying this ticker-day:", con.execute(sql2).fetchone())
    folder = fr"E:\Trading Research\data\filtered\{tk}_{d}_{m}"
    for f,cols in (("trades.parquet",["sip_timestamp","price","size","exchange","conditions"]),("quotes.parquet",["sip_timestamp","bid_price","ask_price","bid_size","ask_size","indicators"])):
        p = os.path.join(folder,f)
        if not os.path.exists(p):
            print('  parquet',f,'MISSING (trades-only event)'); continue
        for run in ("cold","warm"):
            def rd():
                avail=set(pq.ParquetFile(p).schema_arrow.names); t = pq.read_table(p, columns=[c for c in cols if c in avail])
                m_ = pc.and_(pc.greater_equal(t["sip_timestamp"],lo), pc.less_equal(t["sip_timestamp"],hi))
                return t.filter(m_)
            r,t = tm(rd)
            print(f"  parquet {f:15s} {run}: {r.num_rows:>10,} rows  {t:7.2f}s  (file {os.path.getsize(p)/1e6:.1f} MB)")
