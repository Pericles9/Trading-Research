"""Held-out read of ONE rule, unchanged: earnings 8-K known at C0 - 10 min, bought then, sold C3 - 10 min (T+3). Prices no other event and no other trade.
usage: python held_out.py FEATURES.parquet OUT.csv [EARLIER_OUT.csv ...]     (FILING_YEARS names the year allowed; earlier outputs are pooled in)"""
import sys,os;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import numpy as np,pandas as pd,tape,trades,analyse as A,multiprocessing as mp
def stats(x,nm):
    dt=pd.to_datetime(x.date).dt.isocalendar();w=dt.year.astype(str)+'-'+dt.week.astype(str).str.zfill(2);k,W=pd.factorize(w);r=np.random.default_rng(A.B['seed']);y=x.net_bp.to_numpy();s=np.bincount(k,y);c=np.bincount(k).astype(float)
    n=np.stack([np.bincount(r.integers(0,len(W),len(W)),minlength=len(W)) for _ in range(A.B['reps'])]).astype(float);b=(n@s)/(n@c);t=tape.cci(y,x.ticker.to_numpy(),2000);p=np.sort(y)
    print(nm,'| n',len(x),'tickers',x.ticker.nunique(),'weeks',len(W),'| mean %.1f week CI [%.1f, %.1f] ticker CI [%.1f, %.1f]'%(y.mean(),*np.percentile(b,[2.5,97.5]),*t[1:]),'| median %.1f win %.3f'%(np.median(y),(y>0).mean()),'| without top 1%% of trades %.1f'%p[:len(p)-max(1,len(p)//100)].mean())
if __name__=='__main__':
    f=pd.read_parquet(sys.argv[1]);f=f[A.members(f,'d2').earnings==1].copy();f['d1']=np.nan;f['d3']=np.nan;K=['ticker','date','folder','d1','d2','d3','c0','c3','dvol_d1','dvol_d2','dvol_d3','splits','split_t0']
    with mp.Pool(5) as p:o=pd.DataFrame([r for x in p.imap_unordered(trades.one,f[K].to_dict('records'),chunksize=4) for r in x])
    o=o[o.trade!='same_day'];o=o[o.trade!='next_day'].sort_values(['date','ticker']);print('events with an earnings 8-K',len(f),o.status.value_counts().to_dict());o=o[o.net_bp.notna()];o.to_csv(sys.argv[2],index=False);stats(o,'this year')
    if len(sys.argv)>3:stats(pd.concat([o]+[pd.read_csv(q) for q in sys.argv[3:]],ignore_index=True),'pooled')
