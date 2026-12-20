"""Prices the three declared long trades for every event, whatever its group. Ask in, bid out, retail fees.
usage: python trades.py FEATURES.parquet OUT.parquet
  same_day : decide d1 (first minute of T0 closing >= 1.30 x prior close)  -> sell C0 - 10 min
  drift    : decide d2 (C0 - 10 min)                                       -> sell C3 - 10 min (T+3)
  next_day : decide d3 (10:00 on T+1)                                      -> sell C3 - 10 min (T+3)
Buy at the ask in force 1 s after the decision; skip if that quote is > 60 s old or the last print is > 300 s old (halted or dead). Sell at the bid in force 1 s after the exit time; if it is > 60 s old, the first quote
after it that day; none left, the last bid before it (status 'stale_exit'). Share splits taking effect between entry and exit are applied to the exit value."""
import sys,os,json;HERE=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,HERE)
import numpy as np,pandas as pd,tape,multiprocessing as mp
CFG=json.load(open(os.path.join(HERE,'..','..','config','filing_partition.json')));SEC=10**9;MIN=60*SEC;E=CFG['entry'];XB=CFG['exit_before_close_min']*MIN
def one(e):
    R=[]
    try:
        q=tape.Quotes(e['folder']);t=tape._read(e['folder'],'trades',['sip_timestamp']).sip_timestamp.to_numpy()
    except ValueError:raise
    except Exception as x:return [dict(ticker=e['ticker'],date=e['date'],trade='all',status='read_error '+type(x).__name__)]
    sp=json.loads(e['splits']) if isinstance(e['splits'],str) else []
    for nm,d,x,dv in(('same_day',e['d1'],e['c0']-XB,e['dvol_d1']),('drift',e['d2'],e['c3']-XB,e['dvol_d2']),('next_day',e['d3'],e['c3']-XB,e['dvol_d3'])):
        r=dict(ticker=e['ticker'],date=e['date'],trade=nm,status='ok');R.append(r)
        if d!=d or (nm=='same_day' and e['split_t0'] is True):r['status']='no_signal';continue
        if not dv>=E['min_dollar_volume']:r['status']='thin';continue
        d=int(d);b,a,g=q.at(d+SEC);k=int(np.searchsorted(t,d,'right'))-1
        if a!=a or g>E['max_quote_age_s']*SEC:r['status']='no_quote';continue
        if k<0 or d-t[k]>E['max_print_age_s']*SEC:r['status']='no_print';continue
        tx=int(x)+SEC;j=int(np.searchsorted(q.t,tx,'right'))-1
        if q.t[j]<=d+SEC:r['status']='no_exit_quote';continue
        if tx-q.t[j]>E['max_quote_age_s']*SEC:
            if j+1<len(q.t) and q.t[j+1]-tx<5*3600*SEC:j+=1
            else:r['status']='stale_exit'
        m=1.
        for s,f in sp:
            if d<s<=tx:m*=f
        o=float(q.bid[j])*m;r.update(entry=a,entry_bid=b,ask_size=float(q.asz[np.searchsorted(q.t,d+SEC,'right')-1]),exit=float(q.bid[j]),split=m,exit_age_h=(tx-int(q.t[j]))/SEC/3600,spread_bp=(a-b)/(a+b)*2e4,dvol=dv,net_bp=tape.net_taker(a,o))
    return R
if __name__=='__main__':
    f=pd.read_parquet(sys.argv[1]);K=['ticker','date','folder','d1','d2','d3','c0','c3','dvol_d1','dvol_d2','dvol_d3','splits','split_t0'];out=[]
    with mp.Pool(5) as p:
        for i,x in enumerate(p.imap_unordered(one,f[K].to_dict('records'),chunksize=8)):
            out+=x
            if i%1000==999:print(i+1,flush=True)
    o=pd.DataFrame(out);o.to_parquet(sys.argv[2]);print(o.groupby('trade').status.value_counts().to_string())
