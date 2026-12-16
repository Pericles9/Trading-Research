import sys,pickle,numpy as np,pandas as pd;sys.path.insert(0,r"E:\Trading Research")
import Terminal.replay_terminal.models.hf_cross60
P=r"E:/Trading Research/Terminal/replay_terminal/user/";d=pd.read_parquet(P+"datasets/hf_micro_2022/data.parquet");X=[f"x{i}" for i in range(38)]
d=d[(d.year==2022)&(d.x24>=30)&(d.x29>=5.6)&(d.x29<=11.75)&d.fwd_cross_bp_60.notna()&d.fwd_max_bp_60.notna()].copy()
m=pickle.load(open(P+"models/hf_cross60/4c6d014d3a54/fold_2022.pkl","rb"));m=getattr(m,"model",m);ok=np.isfinite(d[X].to_numpy(float)).all(1);d=d[ok];d["pred"]=m.predict(d[X].to_numpy(float))
d["ask"]=d.fwd_cross_cents_60/100/(d.fwd_cross_bp_60/1e4);d=d[(d.ask>=1)&np.isfinite(d.ask)]
hv=d[d.x3>=d.x3.quantile(.85)];print("2022 high-vol (top 15% mid vol) rows",len(hv),"events",hv.groupby(['ticker','date']).ngroups)
fee=lambda g:(2*.0035+.006+.000166)/g.ask*1e4
for sp in (1e9,60,30):
  for q in (0,.9,.99):
    g=hv[hv.x0<=sp];g=g[g.pred>=g.pred.quantile(q)];ev=g.groupby(['ticker','date'])
    need=((1+g.x0/2e4)*1.03-1)*1e4;hit=g.fwd_max_bp_60>=need
    print(f"spread<={sp:>5}bp model top {100*(1-q):>3.0f}%: n {len(g):>6} ev {ev.ngroups:>3} | mid60 {g.fwd_mid_bp_60.mean():6.1f} mid180 {g.fwd_mid_bp_180.mean():6.1f} | spread {g.x0.mean():4.0f} fee {fee(g).mean():3.0f} | P(+3% in 60s) {hit.mean():.1%} | plain cross 60 net {(g.fwd_cross_bp_60-fee(g)).mean():5.0f}, event-wtd {(g.fwd_cross_bp_60-fee(g)).groupby([g.ticker,g.date]).mean().mean():5.0f}")
