"""Can minute bars stand in for quotes on the earnings trade? Reprices the 1,018 trades already read (2020-24) from the last regular print before each decision, as a minute bar's close would show, and compares with the exact ask-in / bid-out result.
Also: stake needed and worst run of losses at a fixed stake per trade, 2023-24. No new event is priced."""
import os;os.environ["FILING_YEARS"]="2020,2021,2022,2023,2024"
import sys,glob,numpy as np,pandas as pd,tape,multiprocessing as mp
MIN=60*10**9;HERE=os.path.dirname(os.path.abspath(__file__))
def one(r):
    f,c0,c3,s=r;o=[]
    for c in(c0,c3):
        x=c-10*MIN;t=tape.trades(f,x-60*MIN,x);o.append(float(t.price.iloc[-1]) if len(t) else np.nan)
    return (o[1]*s/o[0]-1)*1e4
if __name__=="__main__":
    t=pd.read_csv(os.path.join(HERE,"earnings_drift_trades.csv"));t["date"]=t.date.astype(str).str[:10];f=pd.concat([pd.read_parquet(p,columns=["ticker","date","folder","c0","c3"]) for p in glob.glob(os.path.join(sys.argv[1],"feat_*.parquet"))]);f["date"]=f.date.astype(str).str[:10]
    m=t.merge(f.drop_duplicates(["ticker","date"]),on=["ticker","date"]);m["split"]=m.split.fillna(1.)
    with mp.Pool(5) as p:m["bar"]=p.map(one,list(zip(m.folder,m.c0.astype("int64"),m.c3.astype("int64"),m.split)),chunksize=8)
    k=m[m.bar.notna()].copy();k["gap"]=k.bar-k.net_bp;y=k.date.str[:4];print("trades",len(t),"priced from prints",len(k),"correlation %.4f"%k.bar.corr(k.net_bp))
    print("print return minus exact net, bp: mean %.1f median %.1f 5th %.1f 95th %.1f"%(k.gap.mean(),k.gap.median(),*k.gap.quantile([.05,.95])));print(k.groupby(y).agg(n=("gap","size"),exact=("net_bp","mean"),bars=("bar","mean"),gap=("gap","mean"),gap_median=("gap","median")).round(1).to_string())
    z=m[m.date>="2023"].sort_values("date");a=z.c0.to_numpy("int64");b=z.c3.to_numpy("int64");op=[int(((a<=v)&(b>v)).sum()) for v in a];d=z.groupby(z.c3).net_bp.sum().sort_index()/1e4;e=d.cumsum();dd=(e.cummax().clip(lower=0)-e).max()
    print("2023-24 positions open at once: median %.0f 95th %.0f max %d"%(np.median(op),np.percentile(op,95),max(op)),"| worst run of losses %.2f stakes, total gain %.2f stakes over 2 years"%(dd,e.iloc[-1]))
    for q in(.25,.5,.75):print("ask size in dollars, quantile",q,round(float((z.ask_size*z.entry).quantile(q))))
