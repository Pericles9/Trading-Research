"""v4 read (PLAN.md v4): agent_scalp_mbo (with the Nasdaq book) against agent_scalp_mbo0 (without), same events, each 2021/2022 half predicted by its own fold."""
import sys,json,pickle,numpy as np,pandas as pd;sys.path.insert(0,r"E:\Trading Research")
import Terminal.replay_terminal.models.agent_scalp_mbo, Terminal.replay_terminal.models.agent_scalp_mbo0
R=r"E:/Trading Research/Terminal/replay_terminal/user/";T="fwd_take_bp_120_t200_retail";G="fwd_take_bp_120_t200"
d=pd.read_parquet(R+"datasets/scalp_mbo_2022/data.parquet");d=d[(d.year>=2021)&(d.x24>=30)&(d.x29>=5.6)&(d.x29<=11.75)&(d.x28>=1)&d[T].notna()]
rng=np.random.default_rng(0)
def ci(v,t):
    s=pd.DataFrame({"v":v,"t":t}).groupby("t").v.agg(["sum","count"]);S,C=s["sum"].to_numpy(),s["count"].to_numpy();n=len(s)
    return np.percentile([S[i].sum()/C[i].sum() for i in (rng.integers(0,n,n) for _ in range(1000))],[2.5,97.5])
for M in ("agent_scalp_mbo0","agent_scalp_mbo"):
    cur=json.load(open(R+f"models/{M}/current.json"))["fit"];man=json.load(open(R+f"models/{M}/{cur}/manifest.json"));X=man["columns"]
    print(f"\n##### {M}: {len(X)} features; fold spearman:",{f["key"]:round(f["oos"]["spearman"],3) for f in man["folds"] if f.get("oos",{}).get("spearman") is not None})
    g0=d[np.isfinite(d[X].to_numpy(float)).all(1)].copy();g0["pred"]=np.nan
    for yr in (2021,2022):
        for h,(a,b) in (("H1",("01-01","06-30")),("H2",("07-01","12-31"))):
            m=(g0.year==yr)&(g0.date>=f"{yr}-{a}")&(g0.date<=f"{yr}-{b}")
            if m.any(): g0.loc[m,"pred"]=pickle.load(open(R+f"models/{M}/{cur}/fold_{yr}{h}.pkl","rb")).predict(g0.loc[m,X].to_numpy(float))
    for yr in (2021,2022):
        g=g0[g0.year==yr]
        print(f" {yr}: rows {len(g):,} ev {g.groupby(['ticker','date']).ngroups} tk {g.ticker.nunique()} spearman {g[['pred',T]].corr('spearman').iloc[0,1]:.3f}")
        for name,sel in [(f"top {100*(1-q):g}%",g.pred>=g.pred.quantile(q)) for q in (.95,.99,.998)]+[("pred>0",g.pred>0),("pred>25",g.pred>25)]:
            s=g[sel]
            if len(s)<20: print(f"   {name:>9}: n {len(s)}");continue
            lo,hi=ci(s[T].to_numpy(),s.ticker.to_numpy())
            print(f"   {name:>9}: n {len(s):>6,} ev {s.groupby(['ticker','date']).ngroups:>4} tk {s.ticker.nunique():>4} | pred {s.pred.mean():6.1f} NET {s[T].mean():6.1f} [{lo:6.1f},{hi:6.1f}] gross {s[G].mean():6.1f} hit {(s[G]>=199.999).mean():4.0%} | first-seen {s[s.first_seen][T].mean():6.1f} (n {s.first_seen.sum()})")
