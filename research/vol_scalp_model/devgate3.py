"""Dev gate for v3 (PLAN.md v3): 2021 and 2022, each half-year predicted by its own walk-forward fold; the label is already net of retail fees."""
import sys,json,pickle,numpy as np,pandas as pd;sys.path.insert(0,r"E:\Trading Research")
import Terminal.replay_terminal.models.agent_scalp_all
R=r"E:/Trading Research/Terminal/replay_terminal/user/";M="agent_scalp_all";cur=json.load(open(R+f"models/{M}/current.json"))["fit"]
man=json.load(open(R+f"models/{M}/{cur}/manifest.json"));X=man["columns"];T="fwd_take_bp_120_t200_retail";G="fwd_take_bp_120_t200"
L=[T,G,"fwd_take_bp_60_t200_retail","fwd_take_bp_120_t100_retail","fwd_take_bp_120_t300_retail"]
d=pd.read_parquet(R+"datasets/scalp_all_2022/data.parquet",columns=["ticker","date","year","first_seen"]+X+L)
d=d[(d.year>=2021)&(d.x24>=30)&(d.x29>=5.6)&(d.x29<=11.75)&(d.x28>=1)&d[T].notna()];d=d[np.isfinite(d[X].to_numpy(float)).all(1)]
rng=np.random.default_rng(0)
def ci(v,t):
    s=pd.DataFrame({"v":v,"t":t}).groupby("t").v.agg(["sum","count"]);S,C=s["sum"].to_numpy(),s["count"].to_numpy();n=len(s)
    return np.percentile([S[i].sum()/C[i].sum() for i in (rng.integers(0,n,n) for _ in range(1000))],[2.5,97.5])
for f in man["folds"]:print(f["key"],f["trained"],f.get("n_train"),f.get("n_test"),{k:round(v,3) for k,v in (f.get("oos") or {}).items() if k in("spearman","pearson")})
for yr in (2021,2022):
    g=d[d.year==yr].copy();g["pred"]=np.nan
    for h,(lo_,hi_) in (("H1",("01-01","06-30")),("H2",("07-01","12-31"))):
        m=(g.date>=f"{yr}-{lo_}")&(g.date<=f"{yr}-{hi_}");g.loc[m,"pred"]=pickle.load(open(R+f"models/{M}/{cur}/fold_{yr}{h}.pkl","rb")).predict(g.loc[m,X].to_numpy(float))
    print(f"\n{yr}: rows {len(g):,} ev {g.groupby(['ticker','date']).ngroups} tk {g.ticker.nunique()} spearman {g[['pred',T]].corr('spearman').iloc[0,1]:.3f}")
    for name,sel in [("all",g.pred>-1e9)]+[(f"top {100*(1-q):g}%",g.pred>=g.pred.quantile(q)) for q in (.8,.95,.99,.998)]+[("pred>0",g.pred>0),("pred>25",g.pred>25)]:
        s=g[sel]
        if len(s)<20: print(f"  {name:>9}: n {len(s)}");continue
        lo,hi=ci(s[T].to_numpy(),s.ticker.to_numpy())
        print(f"  {name:>9}: n {len(s):>7,} ev {s.groupby(['ticker','date']).ngroups:>4} tk {s.ticker.nunique():>4} | pred {s.pred.mean():6.1f} NET {s[T].mean():6.1f} [{lo:6.1f},{hi:6.1f}] gross {s[G].mean():6.1f} hit {(s[G]>=199.999).mean():4.0%} px {s.x28.median():5.2f} | 60s {s[L[2]].mean():6.1f} t100 {s[L[3]].mean():6.1f} t300 {s[L[4]].mean():6.1f} | first-seen {s[s.first_seen][T].mean():6.1f} (n {s.first_seen.sum()})")
