"""FROZEN candidate "fresh-shock afternoon" (b_panel). Standalone, tick data only (no minute bars, no spine columns).
usage: run_candidate.py EVENTS.parquet OUT.parquet [workers]     events parquet needs ticker, date (T0, YYYY-MM-DD), folder
Rule, per event, traded on the first session after T0 (T+1):
  freshness = log10( (RTH $ volume of T0 + 1) / (largest RTH $ volume of the three sessions before T0 + 1) ), 09:30-16:00 ET, tape.trades prints
  decide 12:00:00 ET on T+1. BUY at the ask in force at 12:00:01 if: freshness >= 2.5 (T0 traded at least ~316x its busiest prior session); quote age <= 60 s; (ask/bid - 1) <= 100 bp;
     $ volume in the prior 30 min >= $100,000; at least one print in the prior 3 min (not halted)
  SELL at the bid in force at 15:59:00 ET the same day (quote age <= 60 s and a print in the prior 5 min; else the first later second that qualifies up to 16:00, else first such second from 09:31 on T+2). No stop, no target.
  fees = tape.fees (retail). net_bp = tape.net_taker.
Extra columns (not part of the rule): cnt20 = events per session over the 20 sessions before T+1; net_d5 / net_d30 = entry delayed to 12:00:05 / 12:00:30; net_vwap = buy 12:00-12:05 VWAP + half spread, sell 15:54-15:59 VWAP - half spread."""
import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); import tape,numpy as np,pandas as pd
from concurrent.futures import ProcessPoolExecutor
S=10**9; FRESH,ENTRY,EXIT,MAXSPR,MINDV=2.5,'12:00','15:59',100,1e5
def one(a):
    tk,date,folder,keep=a
    try:
        t=tape.trades(folder)
        if not len(t): return None
        ts=t.sip_timestamp.to_numpy(); px=t.price.to_numpy(float); dol=px*t['size'].to_numpy(float)
        days=sorted(set(pd.to_datetime(pd.Series(np.unique(ts//(3600*S))*3600*S),utc=True).dt.tz_convert(tape.ET).dt.strftime('%Y-%m-%d')))
        if date not in days: return None
        i=days.index(date); pre=days[max(0,i-3):i]
        if not pre or i+1>=len(days): return None
        def vol(d): a,b=np.searchsorted(ts,[tape.ns(d,'09:30'),tape.ns(d,'16:00')]); return dol[a:b].sum()
        fresh=np.log10((vol(date)+1)/(max(vol(d) for d in pre)+1))
        if fresh<keep: return None
        d1=days[i+1]; E0=tape.ns(d1,ENTRY); r=dict(ticker=tk,t0=date,date=d1,freshness=fresh,n_prior=len(pre),vol_t0=vol(date))
        a30,a5,a3,b0=np.searchsorted(ts,[E0-1800*S,E0-300*S,E0-180*S,E0]); r.update(dv30=dol[a30:b0].sum(),dv5=dol[a5:b0].sum(),prints3=int(b0-a3))
        q=tape.Quotes(folder,tape.ns(d1,'04:00'))
        if not len(q.t): return None
        bid,ask,age=q.at(E0+S); k=np.searchsorted(q.t,E0+S,'right')-1
        r.update(entry_t=E0+S,entry_bid=bid,entry_px=ask,q_age=age/S,spread_bp=(ask/bid-1)*1e4,ask_size=float(q.asz[k]) if k>=0 else np.nan)
        r['ok']=bool(age<=60*S and r['spread_bp']<=MAXSPR and r['dv30']>=MINDV and r['prints3']>0)
        grid=list(range(tape.ns(d1,EXIT),tape.ns(d1,'16:00'),S)); 
        if i+2<len(days): grid+=list(range(tape.ns(days[i+2],'09:31'),tape.ns(days[i+2],'16:00'),S))
        for g in grid:
            b,_,ag=q.at(g)
            if ag<=60*S and np.searchsorted(ts,g)-np.searchsorted(ts,g-300*S)>0: r.update(exit_t=g,exit_px=b); break
        else: return r
        r['net_bp']=tape.net_taker(ask,b); r['exit_late']=r['exit_t']!=grid[0]
        for dl in(5,30): _,a2,_=q.at(E0+dl*S); r[f'net_d{dl}']=tape.net_taker(a2,b)
        def vw(x,y): l,h=np.searchsorted(ts,[x,y]); w=t['size'].to_numpy(float)[l:h].sum(); return dol[l:h].sum()/w if w>0 else np.nan
        bx,ax,_=q.at(grid[0]); v0,v1=vw(E0+S,E0+300*S),vw(grid[0]-300*S,grid[0]); p0=v0+(ask-bid)/2; p1=v1-(ax-bx)/2; r['net_vwap']=(p1-p0-tape.fees(p1))/p0*1e4
        s0,s1=np.searchsorted(ts,[E0,r['exit_t']]); seg=px[s0:s1]; r['mae_bp']=(seg.min()/ask-1)*1e4 if len(seg) else np.nan; r['maxgap_s']=float(np.diff(np.r_[E0,ts[s0:s1],r['exit_t']]).max()/S)
        return r
    except Exception as x: return dict(ticker=tk,t0=date,err=repr(x))
if __name__=='__main__':
    ev=pd.read_parquet(sys.argv[1]); w=int(sys.argv[3]) if len(sys.argv)>3 else 2; keep=float(os.environ.get('KEEP',FRESH))   # KEEP<2.5 only writes extra rows for sensitivity checks
    with ProcessPoolExecutor(w) as p: R=pd.DataFrame([x for x in p.map(one,[(a,b,c,keep) for a,b,c in zip(ev.ticker,ev.date,ev.folder)],chunksize=20) if x])
    if 'err' in R: print('errors',R.err.notna().sum(),R.err.dropna().unique()[:5]); R=R[R.err.isna()].drop(columns='err')
    ev=pd.read_parquet(os.environ.get('CNT',sys.argv[1]))   # event list used for cnt20 (default: the same file)
    import exchange_calendars as xc
    ses=[str(x)[:10] for x in xc.get_calendar('XNYS').sessions_in_range(str(pd.Timestamp(ev.date.min())-pd.Timedelta(days=60))[:10],str(pd.Timestamp(ev.date.max())+pd.Timedelta(days=10))[:10])]
    ix={d:i for i,d in enumerate(ses)}; c=np.bincount(ev.date.map(ix),minlength=len(ses)); f=ix[ev.date.min()]
    R['cnt20']=[c[ix[d]-20:ix[d]].mean() if d in ix and ix[d]-20>=f else np.nan for d in R.date]
    R=R.sort_values(['date','ticker']).drop_duplicates(['ticker','date']).reset_index(drop=True); R.to_parquet(sys.argv[2])
    T=R[R.ok.astype(bool)&(R.freshness>=FRESH)&R.net_bp.notna()]; print(len(ev),'events; rows',len(R),'trades',len(T)); print(tape.report(T))
