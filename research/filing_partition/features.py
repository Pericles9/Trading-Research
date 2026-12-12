"""Filing groups for each event at three decision times. Reads NO return: T-1 close, T0 bars up to the decision, SEC filings, share counts, splits, short interest.
usage: python features.py EVENTS.parquet OUT.parquet     EVENTS needs ticker, date (T0), folder
Decision times (ET; C0 = scheduled close of T0):
  d1  end of the first regular-hours minute of T0 whose last print is >= 1.30 x the last regular print of T-1
  d2  C0 - 10 min          d3  10:00 on T+1
Every filing counts only if accepted at least LAG (5 min) before the decision (D28 plus latency). Company = CIK as of t0 (D30). Share counts are as filed, split-corrected here (D31). Short interest = latest settlement whose
assumed publication (10 XNYS sessions later) is before T0. Splits come from the raw vendor split files: the summary column cannot tell "no split" from "unknown"."""
import sys,os,glob,json
import numpy as np,pandas as pd,duckdb,exchange_calendars as xc
ROOT=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))));sys.path.insert(0,os.path.join(ROOT,'research','shape_classifier_s2'))
import t1_group_a as G
CFG=json.load(open(os.path.join(ROOT,'config','filing_partition.json')));MIN=60*10**9;LAG=CFG['filing_latency_min']*MIN
SPL=os.path.join(ROOT,'data','raw','fundamentals','massive','2026-09-12','splits');ET='America/New_York'
ns=lambda d,h:pd.Timestamp(f'{d} {h}',tz=ET).value
def build(ev):
    cal=xc.get_calendar('XNYS');ev=ev[ev.folder.notna()].drop_duplicates(['ticker','date']).reset_index(drop=True).copy()
    S=[[cal.sessions[cal.sessions.get_loc(pd.Timestamp(d))+j] for j in (-1,0,1,3)] for d in ev.date]
    ev['c_m1']=[cal.closes[s[0]].value for s in S];ev['c0']=[cal.closes[s[1]].value for s in S];ev['s1']=[str(s[2].date()) for s in S];ev['s3']=[str(s[3].date()) for s in S];ev['c3']=[cal.closes[s[3]].value for s in S]
    c=duckdb.connect(os.path.join(ROOT,'data','duckdb','main.duckdb'),read_only=True);c.execute("set memory_limit='8GB';set threads=4;set enable_progress_bar=false");c.register('ev',ev[['ticker','date']])
    b=c.execute("""select m.ticker,cast(m.event_date_canonical as varchar)[:10] date,m.session_offset so,m.segment,m.minute_index mi,cast(m.volume as double) v,m.last_price px,m.vwap vw from event_minute_bars_v2 m
       join ev on m.ticker=ev.ticker and m.event_date_canonical=cast(ev.date as date) where m.session_offset=0 or (m.session_offset=-1 and m.segment='rth') order by 1,2,3,5""").fetchdf();c.close()
    out={}
    for k,g in b.groupby(['ticker','date'],sort=False):
        p=g[g.so==-1];z=g[g.so==0]
        if len(p) and len(z):out[k]=(p.px.iloc[-1],z.mi.to_numpy(np.int64),z.v.to_numpy(),z.px.to_numpy(),(z.segment=='rth').to_numpy(),z.vw.to_numpy())
    R=[]
    for e in ev.itertuples():
        r={};o=out.get((e.ticker,e.date));m0=ns(e.date,'04:00')
        if o:
            pc,mi,v,px,rth,vw=o;h=np.flatnonzero(rth&(px>=1.3*pc));r['prior_close']=pc
            md2=(e.c0-10*MIN-m0)//MIN;r['vol_d2']=v[mi<md2].sum();r['dvol_d2']=(v*vw)[mi<md2].sum();r['vol_d3']=v.sum();r['dvol_d3']=(v*vw).sum()
            if len(h) and mi[h[0]]+1<=md2-5:
                i=h[0];r['d1']=int(m0+(mi[i]+1)*MIN);r['vol_d1']=v[:i+1].sum();r['dvol_d1']=(v*vw)[:i+1].sum();r['px_d1']=px[i]
            k=np.flatnonzero(mi<md2)
            if len(k):r['px_d2']=px[k[-1]]
            r['px_d3']=px[-1]
        R.append(r)
    ev=pd.concat([ev,pd.DataFrame(R)],axis=1);ev['d2']=ev.c0-10*MIN;ev['d3']=[ns(d,'10:00') for d in ev.s1]
    f=pd.read_parquet(os.path.join(ROOT,'data','fundamentals','event_fundamentals.parquet'),columns=['event_id','ticker','cik']);f['date']=f.event_id.str.split('_').str[-2]
    ev=ev.merge(f.drop_duplicates(['ticker','date']),on=['ticker','date'],how='left')
    si=G.short_interest_tau(pd.DataFrame({'event_id':ev.event_id,'event_date_canonical':ev.date}).loc[ev.cik.notna()],ev.cik[ev.cik.notna()],10)
    ev=ev.merge(si[['event_id','si_tau_shares']],on='event_id',how='left')
    dil=tuple(CFG['dilution_forms']);news=set(CFG['news_forms']);look=CFG['dilution_lookback_days']*86400*10**9;res={}
    for cik,g in ev[ev.cik.notna()].groupby('cik'):
        fl=G.cik_filings(cik).sort_values('accepted_ns').reset_index(drop=True);ob=G.cik_shares(cik).merge(fl[['accession','accepted_ns']],on='accession').sort_values('accepted_ns',kind='mergesort')
        p=os.path.join(SPL,cik+'.json');sp=[(ns(x['execution_date'],'04:00'),x['split_to']/x['split_from']) for x in (json.load(open(p)) if os.path.exists(p) else [])]
        a=fl.accepted_ns.to_numpy(np.int64);it=fl['items'].fillna('').astype(str);isd=(fl.form.isin(dil)|((fl.form=='8-K')&it.str.contains('3.02',regex=False))).to_numpy(bool)
        isn=fl.form.isin(news).to_numpy(bool);ise=(isn&it.str.contains('2.02',regex=False).to_numpy(bool));asof=pd.to_datetime(ob.asof_date,utc=True).astype('int64').to_numpy() if len(ob) else np.array([]);oa=ob.accepted_ns.to_numpy(np.int64);sh=ob.shares.to_numpy(float)
        for e in g.itertuples():
            r={}
            for d in ('d1','d2','d3'):
                t=getattr(e,d)
                if t!=t:continue
                t=int(t);tf=t-LAG;w=(a<tf)&(a>=e.c_m1);y=(a<tf)&(a>=t-look);r['news_'+d]=bool((isn&w).any());r['earn_'+d]=bool((ise&w).any());r['dil_'+d]=bool((isd&y).any());r['nf_'+d]=int((a<tf).sum())
                k=np.flatnonzero((oa<tf)&(sh>=1e5))
                if len(k):
                    k=k[-1];x=sh[k]
                    for q,rt in sp:
                        if asof[k]<q<=t:x*=rt
                    r['shs_'+d]=x;r['shs_age_'+d]=(t-oa[k])/86400e9
            # short interest is on its settlement-date share basis: the ratio is left blank when a split falls within 60 days of T0
            r['split_t0']=any(q==ns(e.date,'04:00') for q,_ in sp);r['split_recent']=any(ns(e.date,'04:00')-60*86400*10**9<q<=e.c3 for q,_ in sp);r['splits']=json.dumps([(int(q),rt) for q,rt in sp if e.d2<q<=e.c3]);res[e.event_id]=r
    ev=ev.merge(pd.DataFrame.from_dict(res,orient='index').rename_axis('event_id').reset_index(),on='event_id',how='left')
    for d in ('d1','d2','d3'):ev['turn_'+d]=ev['vol_'+d]/ev['shs_'+d]
    ev['si_share']=ev.si_tau_shares/ev.shs_d2.where(~ev.split_recent.fillna(True).astype(bool));return ev
if __name__=='__main__':
    e=build(pd.read_parquet(sys.argv[1])[['ticker','date','folder']]);e.to_parquet(sys.argv[2]);print(len(e),'events',e.cik.notna().sum(),'with a company id')
