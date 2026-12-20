"""How many 2026 events and earnings trades exist? Random sessions, 5 a month. Keeps counts only: no price after the event day is requested, none is saved."""
import requests,time,re,json,numpy as np,pandas as pd,exchange_calendars as xc
R=r"E:\Trading Research";KEY=open(R+r"\.secrets\polygon_api_key.txt").read().strip();B="https://api.massive.com";S=requests.Session();OUT=__file__.replace("count_2026.py","count_2026.csv")
def get(u,h,**q):
    for w in (0,5,20,40,65,65):
        time.sleep(w)
        try:r=S.get(u,params=q,headers=h,timeout=60)
        except requests.RequestException:continue
        if r.status_code not in(429,500,502,503):return r
    raise RuntimeError("gave up "+u)
V={"Authorization":"Bearer "+KEY};E={"User-Agent":"research-script/1.0"}
cal=xc.get_calendar("XNYS",start="2025-12-01",end="2026-12-31");ses=[s for s in cal.sessions if "2026-01-07"<=str(s.date())<="2026-12-08"];r=np.random.default_rng(42)
m=pd.Series(ses).groupby([s.month for s in ses]);pick=sorted(x for _,g in m for x in r.choice(g.to_numpy(),min(5,len(g)),replace=False));print("sessions eligible",len(ses),"sampled",len(pick),flush=True)
def bars(d):
    j=get(f"{B}/v2/aggs/grouped/locale/us/market/stocks/{d}",V,adjusted="true").json();return {x["T"]:x for x in j.get("results") or []}
sub={};rows=[]
def filings(cik):
    if cik not in sub:
        time.sleep(.2);q=get(f"https://data.sec.gov/submissions/CIK{cik}.json",E);sub[cik]=q.json()["filings"]["recent"] if q.ok else None
    return sub[cik]
for d in pick:
    d=pd.Timestamp(d);p=cal.previous_session(d);a,b=bars(p.date()),bars(d.date());c0=cal.session_close(d);c1=cal.session_close(p);n=0
    for t,x in b.items():
        if t not in a or a[t]["c"]<=0:continue
        mom=(x["h"]/a[t]["c"]-1)*100
        if mom<30 or x["v"]<10**(2.126137+.584556*np.log10(mom)):continue
        q=get(f"{B}/v3/reference/tickers/{t}",V,date=str(d.date()));z=q.json().get("results",{}) if q.ok else {}
        if z.get("type") not in("CS","ADRC"):continue
        n+=1;e=None;cik=z.get("cik")
        if cik:
            f=filings(cik)
            if f:e=any(k=="8-K" and "2.02" in i and c1<=pd.Timestamp(w)<c0-pd.Timedelta(minutes=15) for k,i,w in zip(f["form"],f["items"],f["acceptanceDateTime"]))
        rows.append(dict(date=str(d.date()),ticker=t,earnings=e,big=x["v"]*x.get("vw",x["c"])>=1e6,day_trades=x.get("n")))
    print(d.date(),"events",n,"earnings",sum(1 for k in rows if k["date"]==str(d.date()) and k["earnings"]),flush=True)
o=pd.DataFrame(rows);o.to_csv(OUT,index=False);N=len(ses);k=len(pick);per=o.groupby("date").agg(ev=("ticker","size"),el=("earnings",lambda v:0)).ev
o["el"]=(o.earnings==True)&o.big;D=[str(pd.Timestamp(x).date()) for x in pick];A=o.groupby("date").agg(ev=("ticker","size"),el=("el","sum")).reindex(D,fill_value=0)
w=pd.Series(pd.to_datetime(D).month,index=D);Nh=pd.Series([s.month for s in ses]).value_counts()
def tot(c):return sum(Nh[h]*A[c][w==h].mean() for h in Nh.index),sum(Nh[h]**2*A[c][w==h].var()/(w==h).sum()*(1-(w==h).sum()/Nh[h]) for h in Nh.index)**.5
for c in("ev","el"):print(c,"sample",A[c].sum(),"2026 estimate %.0f +/- %.0f (1 s.e.)"%tot(c))
print("no filing history",o.earnings.isna().sum(),"of",len(o));print("day trades, earnings >= $1M",o[o.el].day_trades.describe().round().to_dict());print("day trades, all",o.day_trades.describe().round().to_dict())
