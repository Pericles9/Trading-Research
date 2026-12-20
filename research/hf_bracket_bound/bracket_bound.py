"""Generous ceiling for buy-at-ask + resting take-profit + 60 s time stop on the hf_cross60 model's 2022 predictions (fold trained 2020-21, other tickers).
Win if the mid's 60 s high reaches the limit (no queue, no trade-through needed); otherwise sell at the 60 s bid. Retail fees, maker on a win."""
import sys,pickle,numpy as np,pandas as pd;sys.path.insert(0,r"E:\Trading Research")
import Terminal.replay_terminal.models.hf_cross60
P=r"E:/Trading Research/Terminal/replay_terminal/user/";d=pd.read_parquet(P+"datasets/hf_micro_2022/data.parquet");X=[f"x{i}" for i in range(38)]
d=d[(d.year==2022)&(d.x24>=30)&(d.x29>=5.6)&(d.x29<=11.75)&d.fwd_cross_bp_60.notna()&d.fwd_max_bp_60.notna()].copy()
m=pickle.load(open(P+"models/hf_cross60/4c6d014d3a54/fold_2022.pkl","rb"));m=getattr(m,"model",m);ok=np.isfinite(d[X].to_numpy(float)).all(1);d=d[ok];d["pred"]=m.predict(d[X].to_numpy(float))
d["ask"]=d.fwd_cross_cents_60/100/(d.fwd_cross_bp_60/1e4);d=d[(d.ask>=1)&np.isfinite(d.ask)];s=d.x0
print("2022 gated rows",len(d),"events",d.groupby(["ticker","date"]).ngroups,"median spread %.0f bp"%s.median())
for q in(0,.8,.95,.99):
    g=d[d.pred>=d.pred.quantile(q)];print(f"top {100*(1-q):.0f}%: 60 s mid move {g.fwd_mid_bp_60.mean():.1f} bp, ask-to-bid with no fees {g.fwd_cross_bp_60.mean():.1f}, half spread {g.x0.mean()/2:.1f}, fees {((2*.0035+.006+.000166)/g.ask*1e4).mean():.1f}");continue
    g=d[d.pred>=d.pred.quantile(q)];c=g.fwd_cross_bp_60-(2*.0035+.006+.000166)/g.ask*1e4;ev=g.groupby(["ticker","date"]).size()
    print(f"\ntop {100*(1-q):.0f}% n {len(g)} events {len(ev)} pred>={g.pred.min():.0f} | plain cross after fees {c.mean():.0f} median {c.median():.0f}")
    for tp in(5,10,20,40,80):
        need=((1+g.x0/2e4)*(1+tp/1e4)-1)*1e4;hit=g.fwd_max_bp_60>=need;fee=(2*.0035+.003+.000166+np.where(hit,0,.003))/g.ask*1e4
        r=np.where(hit,tp,g.fwd_cross_bp_60)-fee;e=pd.Series(r,index=g.index).groupby([g.ticker,g.date]).mean()
        print(f"  take +{tp:>2} bp: win {hit.mean():.0%} | mean {r.mean():6.1f} bp, event-weighted {e.mean():6.1f}, events positive {(e>0).mean():.0%} | avg win {tp-fee[hit].mean():.0f} avg loss {r[~hit].mean():.0f}")
