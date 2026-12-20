import sys,json,pickle,numpy as np,pandas as pd;sys.path.insert(0,r"E:\Trading Research")
import Terminal.replay_terminal.models.agent_scalp_take
R=r"E:/Trading Research/Terminal/replay_terminal/user/";cur=json.load(open(R+"models/agent_scalp_take/current.json"))["fit"]
man=json.load(open(R+f"models/agent_scalp_take/{cur}/manifest.json"));X=man["columns"];T="fwd_take_bp_120_t200"
d=pd.read_parquet(R+"datasets/scalp_take_2022/data.parquet",columns=["ticker","date","t_ms","year","first_seen"]+X+[T,"fwd_cross_bp_120","fwd_max_bp_120","fwd_min_bp_120"])
d=d[(d.year>=2021)&(d.x24>=30)&(d.x29>=5.6)&(d.x29<=11.75)&(d.x28>=1)&d[T].notna()];d=d[np.isfinite(d[X].to_numpy(float)).all(1)].copy()
d["pred"]=np.nan
for yr in (2021,2022):
    o=pickle.load(open(R+f"models/agent_scalp_take/{cur}/fold_{yr}.pkl","rb"));m=d.year==yr;d.loc[m,"pred"]=o.predict(d.loc[m,X].to_numpy(float))
hit=d[T]>=199.999;d["fee"]=((2*.0035+.003+.000166)+np.where(hit,0,.003))/d.x28*1e4+0.28;d["net"]=d[T]-d.fee
d["pq"]=d.groupby("year").pred.rank(pct=True)
def show(by,name):
    print(f"\n== by {name} (top 5% of predictions within year) ==")
    t=d[d.pq>=.95].groupby(["year",by],observed=True).agg(n=("net","size"),tk=("ticker","nunique"),gross=(T,"mean"),fee=("fee","mean"),net=("net","mean"),spread=("x0","mean"),hit=(T,lambda s:(s>=199.999).mean()))
    print(t.round(1).to_string())
d["price_b"]=pd.cut(d.x28,[1,2,5,10,20,1e9]);show("price_b","price")
d["spr_b"]=pd.cut(d.x0,[0,10,20,40,80,1e9]);show("spr_b","spread bp")
d["vol_b"]=pd.qcut(d.x3,5);show("vol_b","mid vol quintile")
d["tod_b"]=pd.cut(d.x29,[5.6,6,7,9,11.75]);show("tod_b","time (h after 04:00)")
d["s_over_v"]=d.x0/1e4/(d.x3+1e-9);d["sv_b"]=pd.qcut(d.s_over_v,5);show("sv_b","spread / 1-min vol quintile")
