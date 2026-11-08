import sys, os, glob
from zoneinfo import ZoneInfo
from datetime import datetime
sys.path.insert(0, r"E:\Trading Research")
from src.data.db import get_connection
con = get_connection(read_only=True)
ET = ZoneInfo("America/New_York")
def rng(d):
    a = datetime.strptime(d,"%Y-%m-%d").replace(tzinfo=ET)
    return int(a.replace(hour=4).timestamp())*10**9, int(a.replace(hour=20).timestamp())*10**9
for tk,d in (("GME","2021-01-28"),("AMC","2021-06-02")):
    lo,hi = rng(d)
    print("==",tk,d)
    for tab in ("filtered_trades","filtered_quotes"):
        print(tab)
        for r in con.execute(f"select event_date, round(momentum_pct,2) m, count(*) n, min(sip_timestamp), max(sip_timestamp) from {tab} where ticker='{tk}' and sip_timestamp between {lo} and {hi} group by 1,2 order by 1").fetchall(): print("   ",r)
        key = "id, sequence_number, exchange" if tab=="filtered_trades" else "sequence_number, sip_timestamp, bid_price, ask_price"
        print("   distinct rows across folders:", con.execute(f"select count(*) from (select distinct {key}, sip_timestamp from {tab} where ticker='{tk}' and sip_timestamp between {lo} and {hi})").fetchone()[0])
    for f in []:
        if os.path.getsize(os.path.join(f,"trades.parquet"))>1e6: print("   folder",os.path.basename(f), os.listdir(f))
# repair siblings
n=0; ex=[]
root=r"E:\Trading Research\data\filtered"
import itertools
print("sibling-file census (all folders):")
from collections import Counter
c=Counter()
for dname in os.listdir(root):
    if not os.path.isdir(os.path.join(root,dname)): continue
    for fn in os.listdir(os.path.join(root,dname)):
        c[fn.split('.')[0] if 'repair' not in fn else 'REPAIR:'+fn]+=1
print({k:v for k,v in c.items() if not k.startswith('REPAIR')}, "repair files:", sum(v for k,v in c.items() if k.startswith('REPAIR')), list(k for k in c if k.startswith('REPAIR'))[:6])
