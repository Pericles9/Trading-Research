import numpy as np,pandas as pd
P=r"E:/Trading Research/Terminal/replay_terminal/user/datasets/hf_micro_2022/data.parquet"
d=pd.read_parquet(P);print(d.shape, sorted(d.year.unique()))
d=d[(d.year<=2022)&(d.x24>=30)&(d.x29>=5.6)&(d.x29<=11.75)&d.fwd_cross_bp_60.notna()&d.fwd_max_bp_60.notna()].copy()
d["ask"]=d.fwd_cross_cents_60/100/(d.fwd_cross_bp_60/1e4);d=d[(d.ask>=1)&np.isfinite(d.ask)]
fee_rt=lambda a,hit:(2*.0035+.003+.000166+np.where(hit,0,.003))/a*1e4
# volatility proxy: agent_mid_vol (x3); also 60 s realised range proxy |ret 30|
d["vq"]=pd.qcut(d.x3.rank(method="first"),20,labels=False)
print("rows",len(d),"events",d.groupby(["ticker","date"]).ngroups)
print(f"{'vol ventile':>11} {'n':>7} {'ev':>4} {'midvol':>7} {'mid60':>6} {'mid180':>6} {'hspr':>5} {'fee':>5} {'p(max60>=200)':>13} {'p(>=300)':>8} {'p(>=500)':>8} | net@200 net@300 net@500 plain60 plain180")
for q in [0,5,10,14,16,17,18,19]:
    g=d[d.vq==q];res=[]
    for tp in (200,300,500):
        need=((1+g.x0/2e4)*(1+tp/1e4)-1)*1e4;hit=g.fwd_max_bp_60>=need
        r=np.where(hit,tp,g.fwd_cross_bp_60)-fee_rt(g.ask,hit);e=pd.Series(r,index=g.index).groupby([g.ticker,g.date]).mean();res.append(f"{r.mean():6.0f}/{e.mean():.0f}")
    pf=(2*.0035+.006+.000166)/g.ask*1e4
    print(f"{q:>11} {len(g):>7} {g.groupby(['ticker','date']).ngroups:>4} {g.x3.median():7.4f} {g.fwd_mid_bp_60.mean():6.1f} {g.fwd_mid_bp_180.mean():6.1f} {g.x0.mean()/2:5.0f} {pf.mean():5.0f} {(g.fwd_max_bp_60>=200).mean():13.2%} {(g.fwd_max_bp_60>=300).mean():8.2%} {(g.fwd_max_bp_60>=500).mean():8.2%} | {' '.join(res)} {(g.fwd_cross_bp_60-pf).mean():6.0f} {(g.fwd_cross_bp_180-pf).mean():6.0f}")
