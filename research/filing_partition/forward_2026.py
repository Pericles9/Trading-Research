"""The frozen earnings rule on 2026, priced from vendor minute bars because the current plan refuses quotes. Rules: PREREG.md, Amendment 2.
usage: python forward_2026.py events            list the events: day's high >= +30% over the prior close, common stock or ADR, 8-K item 2.02 known. Reads no price after T0.
       python forward_2026.py check FEATDIR     run the pricing function on bars built from our own tape for the 1,018 trades already read
       python forward_2026.py price             one read of the 2026 trades"""
import os,sys;os.environ.setdefault("FILING_YEARS","2020,2021,2022,2023,2024");HERE=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,HERE)
import json,glob,gzip,time,requests,numpy as np,pandas as pd,exchange_calendars as xc,multiprocessing as mp
ROOT=os.path.dirname(os.path.dirname(HERE));RAW=os.path.join(ROOT,"data","raw","earnings_2026");EV=os.path.join(HERE,"events_2026.csv");OUT=os.path.join(HERE,"earnings_2026_trades.csv");B="https://api.massive.com"
MIN=60*10**9;COST=95.;ET="America/New_York"
def price(b,c0,c3,split=1.):
    """b: minute bars (t start ns, o, c, v, vw), sorted. Decision c0-10 min, exit c3-10 min."""
    d=c0-10*MIN;x=c3-10*MIN;m0=pd.Timestamp(c0,tz="UTC").tz_convert(ET).normalize().value+4*60*MIN;e=b.t.to_numpy()+MIN;p=np.flatnonzero((b.t.to_numpy()>=m0)&(e<=d))
    if not len(p):return dict(status="no_print")
    dv=float((b.v*b.vw).iloc[p].sum());r=dict(dvol=dv,status="ok")
    if not dv>=1e6:return dict(r,status="thin")
    if d-e[p[-1]]>5*MIN:return dict(r,status="no_print")
    a=float(b.c.iloc[p[-1]]);q=np.flatnonzero(e<=x)[-1];o=float(b.c.iloc[q])
    if x-e[q]>5*MIN:
        n=np.flatnonzero((e>x)&(e<=x+300*MIN))
        if len(n):o=float(b.o.iloc[n[0]]);r["status"]="late_exit"
        else:r["status"]="stale_exit"
    return dict(r,entry=a,exit=o,net_bp=(o*split/a-1)*1e4-COST)
def _tape(r):
    import tape
    f,c0,c3,s=r;g=[]
    for c in(c0,c3):
        day=pd.Timestamp(c,tz="UTC").tz_convert(ET).normalize().value;t=tape.trades(f,day+240*MIN,day+1200*MIN);k=t.sip_timestamp//MIN*MIN;t=t.assign(k=k,pv=t.price*t["size"])
        z=t.groupby("k").agg(o=("price","first"),c=("price","last"),v=("size","sum"),pv=("pv","sum")).reset_index().rename(columns={"k":"t"});z["vw"]=z.pv/z.v;g.append(z)
    return price(pd.concat(g,ignore_index=True),c0,c3,s)
def check(S):
    t=pd.read_csv(os.path.join(HERE,"earnings_drift_trades.csv"));f=pd.concat([pd.read_parquet(p,columns=["ticker","date","folder","c0","c3"]) for p in glob.glob(os.path.join(S,"feat_*.parquet"))])
    for z in(t,f):z["date"]=z.date.astype(str).str[:10]
    m=t.merge(f.drop_duplicates(["ticker","date"]),on=["ticker","date"]).rename(columns={"net_bp":"exact","status":"st0"})
    with mp.Pool(5) as p:o=pd.DataFrame(p.map(_tape,list(zip(m.folder,m.c0.astype("int64"),m.c3.astype("int64"),m.split.fillna(1.))),chunksize=8))
    k=pd.concat([m[["ticker","date","exact"]],o[["status","net_bp"]]],axis=1);print(len(k),k.status.value_counts().to_dict());j=k[k.net_bp.notna()];print("correlation %.4f"%j.exact.corr(j.net_bp));print(j.groupby(j.date.str[:4]).agg(n=("exact","size"),exact=("exact","mean"),bars=("net_bp","mean")).round(1).to_string())
S_=requests.Session()
def get(u,h,**q):
    for w in(0,3,10,20,40,65,65):
        time.sleep(w)
        try:r=S_.get(u,params=q,headers=h,timeout=60)
        except requests.RequestException:continue
        if r.status_code not in(429,500,502,503):return r
    raise RuntimeError("gave up on a request: "+u.split("?")[0])
def key():return {"Authorization":"Bearer "+open(os.path.join(ROOT,".secrets","polygon_api_key.txt")).read().strip()}
UA={"User-Agent":"research-script/1.0"}
def filings(cik,since):
    q=get(f"https://data.sec.gov/submissions/CIK{cik}.json",UA)
    if not q.ok:return None
    j=q.json()["filings"];f=[pd.DataFrame(j["recent"])]
    for x in j.get("files") or []:
        if x["filingTo"]>=since:time.sleep(.15);f.append(pd.DataFrame(get("https://data.sec.gov/submissions/"+x["name"],UA).json()))
    return pd.concat(f,ignore_index=True)
def events():
    V=key();cal=xc.get_calendar("XNYS",start="2025-12-01",end="2026-12-31");s=[x for x in cal.sessions if "2026-01-02"<=str(x.date())<="2026-12-11"];R=[];C={};prev=None;n=dict(high=0,common=0,no_cik=0,no_filings=0)
    def bars(d):
        q=get(f"{B}/v2/aggs/grouped/locale/us/market/stocks/{d}",V,adjusted="true");assert q.ok,(d,q.status_code);return {x["T"]:x for x in q.json().get("results") or []}
    for i,d in enumerate(s[:-3]):
        b=bars(d.date());assert len(b)>5000,d
        if i:
            c0,c1,c3=cal.closes[d].value,cal.closes[s[i-1]].value,cal.closes[s[i+3]].value
            for t,x in b.items():
                pc=prev[t]["c"] if t in prev else 0
                if pc<.01:continue
                mom=(x["h"]/pc-1)*100
                if mom<30 or mom>=10000 or x["v"]<10**(2.126137+.584556*np.log10(mom)):continue
                n["high"]+=1;q=get(f"{B}/v3/reference/tickers/{t}",V,date=str(d.date()));z=q.json().get("results",{}) if q.ok else {}
                if z.get("type") not in("CS","ADRC"):continue
                n["common"]+=1;k=z.get("cik")
                if not k:n["no_cik"]+=1;continue
                if k not in C:time.sleep(.15);C[k]=filings(k,"2026-01-01")
                f=C[k]
                if f is None:n["no_filings"]+=1;continue
                a=pd.to_datetime(f.acceptanceDateTime,utc=True).astype("datetime64[ns, UTC]").astype("int64");w=f.form.isin(["8-K","6-K"])&f["items"].fillna("").str.contains("2.02",regex=False)&(a>=c1)&(a<c0-15*MIN)
                if w.any():R.append(dict(ticker=t,date=str(d.date()),cik=k,accepted_ns=int(a[w].min()),c0=c0,c3=c3,exit_date=str(s[i+3].date())))
        prev=b
        if i%20==0:print(d.date(),n,len(R),flush=True)
    pd.DataFrame(R).to_csv(EV,index=False);print("sessions",len(s)-4,n,"earnings events",len(R))
def price_all():
    V=key();os.makedirs(RAW,exist_ok=True);e=pd.read_csv(EV,dtype={"cik":str},keep_default_na=False);R=[]
    for z in e.itertuples():
        p=os.path.join(RAW,f"{z.ticker}_{z.date}.json.gz")
        if not os.path.exists(p):
            q=get(f"{B}/v2/aggs/ticker/{z.ticker}/range/1/minute/{z.date}/{z.exit_date}",V,adjusted="true",limit=50000,sort="asc");assert q.ok,(z.ticker,q.status_code);j=q.json();assert not j.get("next_url"),z.ticker
            with gzip.open(p,"wt") as h:json.dump(j,h)
        x=json.load(gzip.open(p,"rt")).get("results") or [];r=dict(ticker=z.ticker,date=z.date)
        if not x:R.append(dict(r,status="no_bars"));continue
        b=pd.DataFrame(x);b["t"]=b.t.astype("int64")*10**6;R.append(dict(r,**price(b.sort_values("t",ignore_index=True),int(z.c0),int(z.c3))))
    o=pd.DataFrame(R).sort_values(["date","ticker"]);print("events",len(o),o.status.value_counts().to_dict());o=o[o.net_bp.notna()];o.to_csv(OUT,index=False)
    import held_out as H
    H.stats(o,"2026");print("PASS LINE +50 bp:","cleared" if o.net_bp.mean()>=50 else "not cleared");x=o[np.log(o.exit/o.entry).abs()<.5878];print("without moves beyond 1.8x: n",len(x),"mean %.1f"%x.net_bp.mean())
    g=o.assign(q=pd.to_datetime(o.date).dt.quarter).groupby("q").net_bp.agg(["size","mean","median"]).round(1);print(g.to_string())
    w=pd.to_datetime(o.date).dt.isocalendar().week;k=o.groupby(w.values).net_bp.sum().nlargest(5).index;print("without the best 5 weeks %.1f"%o[~w.isin(k).values].net_bp.mean(),"| worst 5%% of trades lose at least %.0f bp"%-o.net_bp.quantile(.05))
if __name__=="__main__":{"events":events,"check":lambda:check(sys.argv[2]),"price":price_all}[sys.argv[1]]()
