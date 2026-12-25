"""Screen of the rules in PLAN.md. Writes trades.parquet and prints every cell."""
import sys, time
import numpy as np, pandas as pd, numba as nb
np.seterr(all="ignore")
D = sys.argv[1]; ev = pd.read_parquet(D + "/ev.parquet"); Z = np.load(D + "/bars.npz")
HI, LO, FP, LP, VO, SP = (Z[k] for k in ("HI", "LO", "FP", "LP", "VO", "SP")); N = len(ev); E0, E1, FLAT = 334, 660, 715
ff = lambda a: pd.DataFrame(a).ffill(axis=1).values
C = ff(LP); SPf = ff(SP); TR = np.isfinite(LP)
usd = np.nancumsum(np.where(TR, VO * (HI + LO + LP) / 3, 0), 1); vol = np.nancumsum(np.where(TR, VO, 0), 1)
R = HI.copy(); R[:, :330] = np.nan; RH = np.fmax.accumulate(R, 1); DH = np.fmax.accumulate(HI, 1)
ev["so"], ev["si"] = ev.so.astype(float), ev.si.astype(float)
# added days with no earlier session on disk: recover the prior close from the event row's own ratio (high / (1 + momentum)); marked pc_est
ev["pc_est"] = ev.pc.isna() & ~ev.in_scope; rth_hi = np.nanmax(np.where(np.isfinite(HI[:, 330:720]), HI[:, 330:720], 0), 1)
ev.loc[ev.pc_est, "pc"] = (rth_hi / (1 + ev.mom / 100))[ev.pc_est]; print("prior close estimated for", int(ev.pc_est.sum()), "added days; still missing", int(ev.pc.isna().sum()))
pc = ev.pc.values[:, None]; op = np.array([r[np.isfinite(r)][0] if np.isfinite(r).any() else np.nan for r in FP[:, 330:720]])[:, None]
gain = C / pc - 1; gopen = C / op - 1
ok = TR & (C >= 1) & (usd >= 2e6) & (RH / pc - 1 >= 0.30); ok[:, :E0] = False; ok[:, E1 + 1:] = False
# new day high after >= 20 min without one
NHf = np.zeros_like(ok); HUf = np.zeros_like(ok); halts = np.zeros(ok.shape, np.int16)
for i in range(N):
    last = -1; h = -1.0; prev = -1; k = 0
    for m in range(960):
        if TR[i, m]:
            if m >= 330 and prev >= 339 and 5 <= m - prev - 1 <= 15 and m < 720 and TR[i, prev - 9:prev + 1].sum() >= 8 and C[i, prev] > C[i, prev - 5]:
                HUf[i, m] = True; k += 1
            if HI[i, m] > h:
                if last >= 0 and m - last >= 20 and C[i, m] > h: NHf[i, m] = True
                h = HI[i, m]; last = m
            prev = m
        halts[i, m] = k
sig = {"L50": gain >= .5, "L100": gain >= 1, "L200": gain >= 2, "O30": gopen >= .3, "O50": gopen >= .5, "O100": gopen >= 1, "NH": NHf & (gain >= .5), "HU": HUf}
rng = np.random.default_rng(0)
def sim(ev_i, m0, trail, worst_first=False): return _sim(HI, LO, FP, LP, SPf, ev_i, m0, trail, worst_first)
@nb.njit
def _sim(HI, LO, FP, LP, SPf, I, M, trail, wf):
    n = len(I); net = np.full(n, np.nan); mfe = net.copy(); ent = net.copy(); xm = np.full(n, -1)
    for k in range(n):
        i = I[k]; e = M[k] + 1
        while e < 715 and not np.isfinite(FP[i, e]): e += 1
        if e >= 715: continue
        ep = FP[i, e]; pk = ep; xp = np.nan; x = e; lastp = ep; best = ep
        for m in range(e, 716):
            if not np.isfinite(LP[i, m]): continue
            x = m
            if trail > 0:
                if wf: pk = max(pk, HI[i, m])
                lv = pk * (1 - trail)
                if LO[i, m] <= lv: xp = min(lv, FP[i, m]) if not wf else min(lv, max(LO[i, m], FP[i, m])); break
            pk = max(pk, HI[i, m]); best = pk; lastp = LP[i, m]
        if not np.isfinite(xp):
            xp = lastp
        s1 = SPf[i, max(e, 0)]; s2 = SPf[i, x]
        s1 = 200. if not np.isfinite(s1) else min(s1, 3000.); s2 = 200. if not np.isfinite(s2) else min(s2, 3000.)
        net[k] = (xp * (1 - s2 / 2e4) - ep * (1 + s1 / 2e4) - 0.013) / ep * 1e4; mfe[k] = best / ep - 1; ent[k] = ep; xm[k] = x
    return net, mfe, ent, xm
rows = []; EX = {"t15": .15, "t25": .25, "t40": .40, "close": 0.}
def feats(i, m):
    r10 = C[i, m] / C[i, np.maximum(m - 10, 0)] - 1
    return dict(min_open=m - 330, price=C[i, m], gain=gain[i, m], gopen=gopen[i, m], usd=usd[i, m], shs=ev.so.values[i], turn=vol[i, m] / ev.so.values[i],
                si=ev.si.values[i] / ev.so.values[i], halts=halts[i, m], run10=r10, spread=SPf[i, m])
def add(name, i, m):
    t = pd.DataFrame(dict(entry=name, i=i, m=m, **feats(i, m)))
    for x, tr in EX.items():
        t[x], mf, t["ep"], t["xm_" + x] = sim(i, m, tr); t["mfe"] = mf if x == "close" else t.get("mfe")
    t["t25_wf"] = sim(i, m, .25, True)[0]; rows.append(t)
for n, s in sig.items():
    g = s & ok; i = np.flatnonzero(g.any(1)); add(n, i, g[i].argmax(1))
i = np.flatnonzero(ok.any(1)); 
for r in range(5): add("RAND", i, np.array([rng.choice(np.flatnonzero(ok[j])) for j in i]))
T = pd.concat(rows, ignore_index=True).dropna(subset=["close"]); e = ev.iloc[T.i.values]
T["ticker"], T["d"], T["added"], T["xs"] = e.ticker.values, e.d.values, ~e.in_scope.values, e.flag_cross_session_extreme.fillna(False).astype(bool).values
T["per"] = np.where(T.d.dt.year <= 2022, "disc", "check"); T.to_parquet(D + "/trades.parquet")
def ci(x, t, reps=600):
    g = pd.DataFrame(dict(x=np.asarray(x), t=np.asarray(t))).groupby("t").x.agg(["sum", "count"]).values
    if len(g) < 5: return np.nan, np.nan
    j = np.random.default_rng(1).integers(0, len(g), (reps, len(g))); return tuple(np.percentile(g[j, 0].sum(1) / g[j, 1].sum(1), [2.5, 97.5]))
if __name__ == "__main__":
    out = []
    for n in list(sig) + ["RAND"]:
        for per, q in (("disc", T.per == "disc"), ("check", T.per == "check"), ("check_inscope", (T.per == "check") & ~T.added)):
            u = T[(T.entry == n) & q]
            for x in EX:
                v = u[x]; lo, hi = ci(v, u.ticker); s = v.sort_values()
                out.append(dict(entry=n, per=per, exit=x, n=len(v), tick=u.ticker.nunique(), mean=v.mean(), lo=lo, hi=hi, med=v.median(), win=(v > 0).mean(), p99=v.quantile(.99), ex_top5=s.iloc[:-5].mean(), wf=u.t25_wf.mean() if x == "t25" else np.nan))
    o = pd.DataFrame(out); o.to_csv(D + "/base.csv", index=False)
    pd.set_option("display.width", 220); print(o[o.exit.isin(["t25","close"])].drop(columns=["tick"]).round(2).to_string(float_format=lambda v: f"{v:.2f}" if abs(v) < 1.01 else f"{v:.0f}"))
    c = []
    for n in sig:
        for f in ("min_open", "price", "gain", "gopen", "usd", "shs", "turn", "si", "halts", "run10", "spread"):
            u = T[T.entry == n]; dd = u[u.per == "disc"][f].replace([np.inf, -np.inf], np.nan).dropna(); a, b = dd.quantile([1 / 3, 2 / 3]) if f != "halts" else (0, 2)
            bn = np.where(u[f].isna(), "na", np.where(u[f] <= a, "lo", np.where(u[f] <= b, "mid", "hi")))
            for z in ("lo", "mid", "hi"):
                w = u[bn == z]; r = dict(entry=n, cond=f, bin=z, a=a, b=b)
                for per, q in (("d", w.per == "disc"), ("c", w.per == "check"), ("ci", (w.per == "check") & ~w.added)):
                    y = w[q]; r["n_" + per] = len(y); r["m_" + per] = y.t25.mean()
                    if per != "ci": r["lo_" + per], r["hi_" + per] = ci(y.t25, y.ticker, 300)
                c.append(r)
    c = pd.DataFrame(c); c.to_csv(D + "/cond.csv", index=False)
    print("condition cells", len(c), "positive disc", (c.m_d > 0).sum(), "positive check", (c.m_c > 0).sum(), "both", ((c.m_d > 0) & (c.m_c > 0)).sum(), "corr of cell means", c[(c.n_d > 50) & (c.n_c > 50)][["m_d", "m_c"]].corr(method="spearman").iloc[0, 1])
    print(c.sort_values("m_d", ascending=False).head(30).round(2).to_string(float_format=lambda v: f"{v:.2f}" if abs(v) < 5 else f"{v:.0f}"))
