"""Candidate C1: NYSE limit-on-close buy under the 15:49:30 bid, sold in the next opening auction. Works from raw ticks only (shared/tape.py), independent of the cache.
usage: python run_candidate.py EVENTS.parquet OUT.parquet [workers]      (EVENTS: ticker, date, folder)
FROZEN RULE
 universe   event (ticker, T0); entry sessions T0, T+1, T+2. On T0 the regular-hours high up to 15:49:30 must already be >= 1.30 x the T-1 official close.
 listing    the previous session's official closing print (condition 8 or 15) came from exchange 10 (NYSE).
 reference  valid NBBO bid at 15:49:30 ET (12:49:30 on a 13:00 close), at most 60 s old.
 order      limit-on-close BUY, limit L = floor(0.99 x bid to the cent), sent 15:49:30 (NYSE cut-off 15:50).
 fill       only if the closing cross (largest condition-8 print on exchange 10 from close-5 s to close+600 s) is strictly below L and >= $1.00; price = the cross.
 exit       market-on-open next session: the opening cross (largest condition-17 print on exchange 10, 09:29:58-10:00); no cross by 10:00 -> first valid bid (<= 300 s old) at or after 10:00:01.
 cost       tape.fees (retail schedule, taker both sides). One trade per (ticker, date). split = |ln(exit/entry)| >= ln 1.8: flagged, reported with and without."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tape, numpy as np, pandas as pd
from multiprocessing import Pool
S=10**9; HALF={"2020-11-27","2020-12-24","2021-11-26","2022-11-25","2023-07-03","2023-11-24","2024-07-03","2024-11-29","2024-12-24"}
def has(c,k): return c is not None and any(int(x)==k for x in c)
def largest(d,lo,hi,codes,ex=None):
    """largest print in [lo,hi] carrying one of the codes: (price, size, time, exchange)"""
    a,b=np.searchsorted(d.sip_timestamp.values,[lo,hi]); w=d.iloc[a:b]; w=w[w["size"]>0]
    if ex is not None: w=w[w.exchange==ex]
    w=w[[any(has(c,k) for k in codes) for c in w.conditions]]
    if not len(w): return None
    r=w.loc[w["size"].idxmax()]; return float(r.price),float(r["size"]),int(r.sip_timestamp),int(r.exchange)
def one(a):
    tk,date,folder=a; out=[]
    try:
        d=tape._read(folder,"trades",["sip_timestamp","price","size","exchange","conditions"])
        if not len(d): return out
        days=sorted(set(pd.to_datetime(d.sip_timestamp.iloc[::25],utc=True).dt.tz_convert(tape.ET).dt.strftime("%Y-%m-%d")))
        if date not in days: return out
        i0=days.index(date); close=lambda x: tape.ns(x,"13:00" if x in HALF else "16:00"); off=lambda x: largest(d,close(x)-5*S,close(x)+600*S,(8,)) or largest(d,close(x)-5*S,close(x)+600*S,(15,))
        Q=None
        for so in (0,1,2):
            i=i0+so
            if i<1 or i+1>=len(days): continue
            p=off(days[i-1])
            if p is None or p[3]!=10: continue
            day,nxt=days[i],days[i+1]; cl=close(day); t=cl-630*S; op=tape.ns(day,"09:30")
            if so==0:
                a0,b0=np.searchsorted(d.sip_timestamp.values,[op,t]); w=d.iloc[a0:b0]
                w=w[[tape._good(c) for c in w.conditions]]
                if not len(w) or w.price.max()<1.3*p[0]: continue
            x=largest(d,cl-5*S,cl+600*S,(8,),10)
            if x is None: continue
            if Q is None: Q=tape.Quotes(folder)
            b,ak,age=Q.at(t)
            if not b==b or age>60*S: continue
            L=np.floor(.99*b*100+1e-6)/100
            if not(x[0]<L and x[0]>=1): continue
            o9=tape.ns(nxt,"09:30"); e=largest(d,o9-2*S,o9+1800*S,(17,),10)
            if e: xp,xt,how=e[0],e[2],"open cross"
            else:
                k=int(np.searchsorted(Q.t,o9+1801*S,"right"))-1; end=close(nxt); xp=np.nan; how="bid 10:00"
                if k>=0 and o9<Q.t[k] and o9+1801*S-Q.t[k]<=300*S: xp,xt=float(Q.bid[k]),o9+1801*S
                elif k+1<len(Q.t) and Q.t[k+1]<end: xp,xt=float(Q.bid[k+1]),int(Q.t[k+1])
                if xp!=xp: out.append(dict(ticker=tk,date=day,event_date=date,so=so,entry_px=x[0],exit_px=np.nan,how="none",net_bp=np.nan)); continue
            kq=int(np.searchsorted(Q.t,t,"right"))-1; a5,b5=np.searchsorted(d.sip_timestamp.values,[t-300*S,t]); f=lambda n: pd.Timestamp(n,tz="UTC").tz_convert(tape.ET)
            out.append(dict(ticker=tk,date=day,event_date=date,so=so,entry_time=str(f(x[2])),exit_time=str(f(xt)),ref_bid=b,ref_ask=ak,limit=L,entry_px=x[0],exit_px=xp,how=how,net_bp=tape.net_taker(x[0],xp),
                ask_size=float(Q.asz[kq]),usd5=float((d.price.values[a5:b5]*d["size"].values[a5:b5]).sum()),cross_usd=x[0]*x[1],split=abs(np.log(xp/x[0]))>=np.log(1.8)))
    except ValueError as ex:
        if "held-out" in str(ex): raise
        print("skip",folder,repr(ex),flush=True)
    return out
if __name__=="__main__":
    ev=pd.read_parquet(sys.argv[1]); ev=ev[ev.folder.notna()]; rows=list(zip(ev.ticker,ev.date.astype(str).str[:10],ev.folder))
    with Pool(int(sys.argv[3]) if len(sys.argv)>3 else 2) as P: r=[x for y in P.imap_unordered(one,rows,chunksize=20) for x in y]
    d=pd.DataFrame(r).sort_values(["so","ticker","date"]).drop_duplicates(["ticker","date"]).sort_values("date").reset_index(drop=True); d.to_parquet(sys.argv[2],index=False)
    print("rows",len(d),"no exit",d.net_bp.isna().sum()); print("all",tape.report(d)); print("ex split",tape.report(d[d.split!=True]))
