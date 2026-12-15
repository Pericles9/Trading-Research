"""Dev gate (research/vol_scalp_model/PLAN.md): on 2021 and 2022, each predicted by its own walk-forward fold, the take-trade label minus retail fees in the top prediction buckets,
with a ticker-clustered 95% bootstrap interval. Gated rows as the model was trained (rth_gap >= 30, 09:36-15:45, price >= $1)."""
import sys,json,pickle,numpy as np,pandas as pd;sys.path.insert(0,r"E:\Trading Research")
import Terminal.replay_terminal.models.agent_scalp_take
R=r"E:/Trading Research/Terminal/replay_terminal/user/";cur=json.load(open(R+"models/agent_scalp_take/current.json"))["fit"]
man=json.load(open(R+f"models/agent_scalp_take/{cur}/manifest.json"))
X=man["columns"];T="fwd_take_bp_120_t200"
d=pd.read_parquet(R+"datasets/scalp_take_2022/data.parquet",columns=["ticker","date","t_ms","year","first_seen"]+X+[T,"fwd_take_bp_60_t200","fwd_take_bp_120_t100","fwd_take_bp_120_t300","fwd_cross_bp_120","fwd_cross_cents_120"])
d=d[(d.x24>=30)&(d.x29>=5.6)&(d.x29<=11.75)&(d.x28>=1)&d[T].notna()]
d=d[np.isfinite(d[X].to_numpy(float)).all(1)]
rng=np.random.default_rng(0)
def ci(v,t):
    s=pd.DataFrame({"v":v,"t":t}).groupby("t").v.agg(["sum","count"]);S,C=s["sum"].to_numpy(),s["count"].to_numpy();n=len(s)
    b=[S[i].sum()/C[i].sum() for i in (rng.integers(0,n,n) for _ in range(1000))];return np.percentile(b,[2.5,97.5])
for f in man["folds"]:print(f["key"],f["trained"],f.get("n_train"),f.get("n_test"),{k:f.get("oos",{}).get(k) for k in ("n","spearman","pearson")})
out=[]
for yr in (2021,2022):
    g=d[d.year==yr].copy();obj=pickle.load(open(R+f"models/agent_scalp_take/{cur}/fold_{yr}.pkl","rb"));g["pred"]=obj.predict(g[X].to_numpy(float))
    px=g.x28;hit=g[T]>=199.999
    g["fee"]=((2*.0035+.003+.000166)+np.where(hit,0,.003))/px*1e4+0.278  # SEC ~0.28 bp of sale value
    g["fee_est"]=(2*.0035+2*.003+.000166)/px*1e4+0.278                    # what a strategy knows at entry: time-stop fees
    g["net"]=g[T]-g["fee"]
    print(f"\n{yr}: gated rows {len(g):,}, events {g.groupby(['ticker','date']).ngroups}, tickers {g.ticker.nunique()} | spearman(pred,label) {g[['pred',T]].corr('spearman').iloc[0,1]:.3f}")
    for name,sel in [("all",g.pred>-1e9)]+[(f"top {100*(1-q):g}%",g.pred>=g.pred.quantile(q)) for q in (.8,.95,.99,.998)]+[("pred-fee_est>0",g.pred-g.fee_est>0),("pred-fee_est>25",g.pred-g.fee_est>25)]:
        s=g[sel]
        if len(s)<20: print(f"  {name:>15}: n {len(s)}");continue
        lo,hi=ci(s.net.to_numpy(),s.ticker.to_numpy())
        print(f"  {name:>15}: n {len(s):>7,} ev {s.groupby(['ticker','date']).ngroups:>4} tk {s.ticker.nunique():>4} | pred {s.pred.mean():6.1f} | label {s[T].mean():6.1f} fee {s.fee.mean():5.1f} NET {s.net.mean():6.1f} [{lo:6.1f},{hi:6.1f}] | hit {(s[T]>=199.999).mean():5.1%} | price med {s.x28.median():5.2f} | 60s/t200 {s['fwd_take_bp_60_t200'].mean():6.1f} t100 {s['fwd_take_bp_120_t100'].mean():6.1f} t300 {s['fwd_take_bp_120_t300'].mean():6.1f} | first-seen NET {s[s.first_seen].net.mean():6.1f} (n {s.first_seen.sum()})")
