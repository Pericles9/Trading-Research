"""Day-2 (T+1) recovery in previously dormant names. Standalone, tick-level. LONG ONLY.
usage: python run_candidate.py EVENTS.parquet OUT_PREFIX      events need: ticker, date (T0, YYYY-MM-DD), folder
       writes OUT_PREFIX_all.csv (every event, with the reason it did or did not qualify), OUT_PREFIX_C1.csv, OUT_PREFIX_C2.csv (one row per trade) and prints tape.report().
T+1 = first XNYS session after T0. Times ET. C = scheduled close of T+1 (16:00, or 13:00 on half days). Prices and volumes: tape.trades() prints and tape.Quotes() only.
  DV0  = T0 regular-hours dollar volume;  rel = DV0 / (mean of the T-3, T-2, T-1 regular-hours dollar volumes + $1), missing session = 0
  spr  = median of the quoted spread (bp of mid) at the 30 minute ends 09:31..10:00 on T+1
  r    = mid(10:00:00) / last regular T0 print - 1;  gain = last regular T0 print / last regular T-1 print - 1
  quiet= T+1 dollar volume 09:30-10:00 / DV0
COMMON: DV0 >= $30M;  spr < 100 bp;  gain <= +100%;  r > -20%;  quote at entry <= 60 s old; last print at entry <= 300 s old (not halted)
C1 (primary)  : COMMON and rel >= 30 and r <= 0
C2 (variant)  : COMMON and rel >= 10 and quiet <= 2.5%
ENTRY: at 10:00:00 decide, buy at the ASK in force at 10:00:01.   EXIT: BID in force at C - 2 min + 1 s. If that quote is > 60 s old, the first quote after it (halt); none left: the last bid of the day.
One trade per (ticker, T+1 date)."""
import sys,os
HERE=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,HERE)
import numpy as np,pandas as pd,tape,multiprocessing as mp,exchange_calendars as xc
SEC=tape.SEC;MIN=60*SEC
P=dict(dv0=30e6,rel=10.,rel1=30.,spr=100.,cap=1.0,floor=-.20,quiet=.025,entry='10:00',exit_before_close=2,stale=60,halt=300)
_c=None
def cal():
    global _c
    if _c is None:_c=xc.get_calendar('XNYS')
    return _c
def quick_reject(f,op,cl):
    """Speed only: unfiltered dollar volume. Skips the slow clean read when the signal is out of reach by a factor of 2."""
    d=tape._read(f,'trades',['sip_timestamp','price','size']);ts=d.sip_timestamp.to_numpy();v=np.concatenate([[0.],np.cumsum(d.price.to_numpy(float)*d['size'].to_numpy(float))])
    w=[v[j]-v[i] for i,j in (np.searchsorted(ts,[o,e]) for o,e in zip(op[:4],cl[:4]))];return w[3]<P['dv0'] or w[3]/(sum(w[:3])/3+1)<P['rel']/2
def one(a):
    tk,date,f=a;c=cal();k=c.sessions.get_loc(pd.Timestamp(date));S=[c.sessions[k+j] for j in range(-3,2)];cl=[c.closes[s].value for s in S]
    op=[tape.ns(s.date(),'09:30') for s in S];r=dict(ticker=tk,event_date=date,date=str(S[4].date()),status='',C1=False,C2=False)
    try:
        if quick_reject(f,op,cl):r['status']='no_volume_signal';return r
        t=tape.trades(f,op[0],cl[4])
    except ValueError:raise
    except Exception as x:r['status']='read_error '+type(x).__name__;return r
    ts,px,sz,ex=t.sip_timestamp.to_numpy(),t.price.to_numpy(float),t['size'].to_numpy(float),t.exchange.to_numpy();dv=[];last=[]
    for o,e in zip(op,cl):
        i,j=np.searchsorted(ts,[o,e]);dv.append(float((px[i:j]*sz[i:j]).sum()));last.append(px[j-1] if j>i else np.nan)
    c0,cm=last[3],last[2];gain=c0/cm-1;rel=dv[3]/(sum(dv[:3])/3+1);d=tape.ns(S[4].date(),P['entry']);i,j=np.searchsorted(ts,[op[4],d])
    r.update(dv0=dv[3],rel=rel,t0_close=c0,t0_gain=gain,quiet=float((px[i:j]*sz[i:j]).sum())/max(dv[3],1))
    if not(dv[3]>=P['dv0'] and rel>=P['rel']):r['status']='no_volume_signal';return r
    q=tape.Quotes(f,tape.ns(S[4].date(),'04:00'),tape.ns(S[4].date(),'20:00'))
    if len(q.t)==0:r['status']='no_T+1_quotes';return r
    if j==i:r['status']='no_T+1_prints_before_10';return r
    sp=[]
    for m in range(1,31):
        b,a_,g=q.at(op[4]+m*MIN);sp.append((a_-b)/(a_+b)*2e4 if b==b else np.nan)
    sp=float(np.nanmedian(sp)) if np.isfinite(sp).any() else np.nan;b,a_,g=q.at(d);ret=((a_+b)/2)/c0-1;r.update(spread30=sp,r_T0c=ret)
    te=d+SEC;k=int(np.searchsorted(q.t,te,'right'))-1
    if k<0:r['status']='no_quote_at_entry';return r
    r['quote_age']=(te-q.t[k])/SEC;r['print_age']=(d-ts[j-1])/SEC
    common=sp<P['spr'] and gain<=P['cap'] and ret>P['floor'] and r['quote_age']<=P['stale'] and r['print_age']<=P['halt']
    r['C1']=bool(common and rel>=P['rel1'] and ret<=0);r['C2']=bool(common and r['quiet']<=P['quiet'])
    r.update(entry_time=str(pd.Timestamp(te,tz=tape.ET)),entry_px=float(q.ask[k]),entry_bid=float(q.bid[k]),ask_size=float(q.asz[k]))
    i5,j5=np.searchsorted(ts,[d-5*MIN,d]);r['dv5']=float((px[i5:j5]*sz[i5:j5]).sum())
    tx0=tx=cl[4]-P['exit_before_close']*MIN+SEC;kx=int(np.searchsorted(q.t,tx,'right'))-1;r['stale_exit']=bool((tx-q.t[kx])/SEC>P['stale'])
    if r['stale_exit'] and kx+1<len(q.t):kx+=1;tx=int(q.t[kx])
    jx=int(np.searchsorted(ts,tx0));r['exit_print_age']=(tx0-ts[jx-1])/SEC;i5=int(np.searchsorted(ts,tx0-5*MIN));r['dv5_exit']=float((px[i5:jx]*sz[i5:jx]).sum())
    r.update(exit_time=str(pd.Timestamp(tx,tz=tape.ET)),exit_px=float(q.bid[kx]),bid_size=float(q.bsz[kx]));r['net_bp']=tape.net_taker(r['entry_px'],r['exit_px'])
    # patient variants (diagnostic): buy limit at bid / mid from 10:00:02, filled only by an exchange (not TRF) print strictly below the limit before 11:00, else cross at 11:00:01
    for nm,L in(('bid',r['entry_bid']),('mid',round((r['entry_bid']+r['entry_px'])/2,4))):
        a1,b1=np.searchsorted(ts,[d+2*SEC,d+3600*SEC]);h=np.flatnonzero((ex[a1:b1]!=4)&(px[a1:b1]<L-1e-9));fill=len(h)>0
        e2=L if fill else q.at(d+3601*SEC)[1];r['fill_'+nm]=fill;r['net_patient_'+nm]=(r['exit_px']-e2-tape.fees(r['exit_px'],maker_entry=fill))/e2*1e4
    r['status']='ok' if r['C1'] or r['C2'] else 'filters';return r
if __name__=='__main__':
    e=pd.read_parquet(sys.argv[1]);e=e[e.folder.notna()];c=cal()
    if e.date.max()<'2023':  # exploration archive: never touch a 2023 session (late-December 2022 events)
        nx=[str(c.sessions[c.sessions.get_loc(pd.Timestamp(d))+1].date()) for d in e.date];e=e[np.array(nx)<'2023']
    R=[]
    with mp.Pool(2) as p:
        for x in p.imap_unordered(one,list(zip(e.ticker,e.date,e.folder)),chunksize=8):
            R.append(x)
            if len(R)%250==0:print(len(R),'events done',flush=True)
    R=pd.DataFrame(R).sort_values(['date','ticker','event_date']);R.to_csv(sys.argv[2]+'_all.csv',index=False);print(R.status.value_counts().to_dict())
    for v in('C1','C2'):
        T=R[R[v]].drop_duplicates(['ticker','date'],keep='last');T.to_csv(f'{sys.argv[2]}_{v}.csv',index=False);print('==',v)
        for a,b in tape.report(T).items():print('  ',a,b)
