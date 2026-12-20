"""Tape access and ask-in / bid-out pricing for the NYSE closing-auction study. Only event years named in DAY2_YEARS (default 2020,2021,2022) can be read; 2025 never (D40). Read-only on market data."""
import sys; sys.path.insert(0, r"E:\Trading Research")
import glob, os, numpy as np, pandas as pd, pyarrow.parquet as pq
from Terminal.replay_terminal.indicators._feed import FILL_ALLOWED_CODES, FILL_TRF_EXCHANGE
W=os.path.dirname(os.path.abspath(__file__)); D=r"E:\Trading Research\data\filtered"; ET="America/New_York"; SEC=10**9
OK=frozenset(int(x) for x in FILL_ALLOWED_CODES)
def events(): return pd.read_parquet(os.path.join(W,"events_2020_2022.parquet"))
def ns(date, hhmm): return pd.Timestamp(f"{date} {hhmm}", tz=ET).value
def _read(folder, kind, cols):
    y=folder.rsplit("_",2)[1][:4]
    if y >= "2025" or y not in os.environ.get("DAY2_YEARS","2020,2021,2022").split(","): raise ValueError("held-out year: "+folder)
    out=[]
    for f in sorted(glob.glob(os.path.join(D,folder,kind+"*.parquet"))):
        p=pq.ParquetFile(f); have=[c for c in cols if c in p.schema_arrow.names]; d=p.read(columns=have).to_pandas()
        for c in cols:
            if c not in d: d[c]=None if c=="conditions" else 0
        out.append(d[cols])
    return pd.concat(out,ignore_index=True).sort_values("sip_timestamp",kind="stable",ignore_index=True) if out else pd.DataFrame(columns=cols)
def _good(c):
    if c is None: return True
    s=[int(x) for x in c]; return all(x in OK for x in s) and not (41 in s and 14 not in s)
def trades(folder, t0=None, t1=None):
    """Timely, regular prints (late and irregular ones dropped): sip_timestamp, price, size, exchange, participant_timestamp."""
    d=_read(folder,"trades",["sip_timestamp","participant_timestamp","price","size","exchange","conditions"])
    if t0 is not None: d=d[d.sip_timestamp>=t0]
    if t1 is not None: d=d[d.sip_timestamp<t1]
    p=d.participant_timestamp.fillna(0).astype("int64"); d=d[(p<=0)|((d.sip_timestamp-p).abs()<=10*SEC)]
    return d[[_good(c) for c in d.conditions]].drop(columns="conditions").reset_index(drop=True) if len(d) else d.drop(columns="conditions")
class Quotes:
    """Valid quotes (0 < bid < ask). at(t): last quote at or before t as (bid, ask, age_ns), NaNs if none."""
    def __init__(s, folder, t0=None, t1=None):
        d=_read(folder,"quotes",["sip_timestamp","bid_price","ask_price","bid_size","ask_size"]); d=d[(d.bid_price>0)&(d.ask_price>d.bid_price)]
        if t0 is not None: d=d[d.sip_timestamp>=t0]
        if t1 is not None: d=d[d.sip_timestamp<t1]
        s.t,s.bid,s.ask,s.bsz,s.asz=(d[k].to_numpy() for k in ("sip_timestamp","bid_price","ask_price","bid_size","ask_size"))
    def at(s,t):
        k=int(np.searchsorted(s.t,t,"right"))-1
        return (np.nan,np.nan,np.nan) if k<0 else (float(s.bid[k]),float(s.ask[k]),float(t-s.t[k]))
def fees(exit_px, maker_entry=False, maker_exit=False):
    """Retail fees per share, round trip (the Terminal's 'retail' schedule)."""
    return 2*.0035+(0 if maker_entry else .003)+(0 if maker_exit else .003)+.0000278*exit_px+.000166
def net_taker(entry_ask, exit_bid): return (exit_bid-entry_ask-fees(exit_bid))/entry_ask*1e4
def cci(x, ticker, reps=1000):
    """Mean and 95% interval of the mean, resampling whole tickers."""
    s=pd.DataFrame({"x":np.asarray(x,float),"t":np.asarray(ticker)}).dropna().groupby("t").x.agg(["sum","size"]); r=np.random.default_rng(0); a,b=s["sum"].values,s["size"].values
    v=[a[k].sum()/b[k].sum() for k in (r.integers(0,len(s),len(s)) for _ in range(reps))]; return a.sum()/b.sum(),*np.percentile(v,[2.5,97.5])
def report(df, net="net_bp"):
    """The table every candidate must come with. df: ticker, date (YYYY-MM-DD), net_bp per trade."""
    d=df.dropna(subset=[net]); m,lo,hi=cci(d[net],d.ticker); by=d.groupby("ticker")[net].sum().sort_values(ascending=False); keep=~d.ticker.isin(by.index[:5])
    top=d[net].nlargest(max(1,len(d)//100)).index
    return dict(n=len(d),tickers=d.ticker.nunique(),days=d.date.nunique(),mean=round(m,1),ci=(round(lo,1),round(hi,1)),median=round(d[net].median(),1),win=round((d[net]>0).mean(),3),
      mean_ex_top5_tickers=round(d[keep][net].mean(),1),mean_ex_top1pct_trades=round(d.drop(top)[net].mean(),1),worst5pct=round(d[net][d[net]<=d[net].quantile(.05)].mean(),1),
      by_year={k:(len(g),round(g[net].mean(),1),round(g[net].median(),1)) for k,g in d.groupby(d.date.str[:4])})
