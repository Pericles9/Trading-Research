"""PLAN2.md.  run2.py SRC_DIR OUT_DIR dev | read"""
import sys, contextlib, io
src = open("research/squeeze_quick/run.py", encoding="utf8").read(); exec(compile(src[:src.index("def fit(mask, y):")], "round1", "exec")); from sklearn.ensemble import HistGradientBoostingRegressor as HGR
FZ = "results/squeeze_quick/frozen2.json"; TR = {"2/4/30": (.02, .04, 30), "3/6/60": (.03, .06, 60), "4/4/60": (.04, .04, 60)}; tk_, y_ = tkr[el], yc[el]; px = P0[el]; YRS = 3 if MODE == "dev" else 2
@nb.njit
def dip(HI, LO, FP, LP, SP, J, M, P, tg, st, hold):
    n = len(J); net = np.full(n, np.nan); why = np.zeros(n, np.int64); xm = np.zeros(n, np.int64)
    for k in range(n):
        i = J[k]; lim = P[k] * .99; e = -1
        for m in range(M[k] + 1, min(M[k] + 11, 715)):
            if np.isfinite(LP[i, m]) and LO[i, m] <= lim * .999: e = m; break
        if e < 0: continue
        ep = min(lim, FP[i, e]); tp, sl = ep * (1 + tg), ep * (1 - st); xp = np.nan; w = 0; x = e; lp = LP[i, e]
        for m in range(e, 716):
            if not np.isfinite(LP[i, m]): continue
            x = m
            if m >= e + hold: xp = FP[i, m]; w = 3; break
            if LO[i, m] <= sl: xp = sl if m == e else min(sl, FP[i, m]); w = 2; break
            if m > e and HI[i, m] >= tp * 1.001: xp = tp; w = 1; break
            lp = LP[i, m]
        if w == 0: xp = lp; w = 3
        s2 = SP[i, x]; s2 = 200. if not np.isfinite(s2) else min(s2, 3000.); xp = xp if w == 1 else xp * (1 - s2 / 2e4)
        net[k] = (xp - ep - .013) / ep * 1e4; why[k] = w; xm[k] = x
    return net, why, xm
def fit(mask, y): k = np.flatnonzero(mask); w = 1 / pd.Series(J[el][k]).groupby(J[el][k]).transform("size").values; return HGR(max_iter=100, learning_rate=.05, max_leaf_nodes=8, min_samples_leaf=150, l2_regularization=5, random_state=0).fit(F[el[k]], y[k], sample_weight=w / w.mean())
R, SC = {}, {}; third = since[el] % 3 == 0; held = list(set(D.ev.ticker[D.ev.d.dt.year >= 2023]))
for en in ("market", "dip"):
    for nm, tr3 in TR.items():
        r = quick(D.HI, D.LO, D.FP, D.LP, D.SP, jt, mt, *tr3) if en == "market" else dip(D.HI, D.LO, D.FP, D.LP, D.SP, jt, mt, px, *tr3); g = np.isfinite(r[0]); f_ = f"{O_}/quick2_{en}_{nm.replace('/', '_')}"; s = np.full(len(el), np.nan)
        if MODE == "read": s = pickle.load(open(f_ + ".pkl", "rb")).predict(F[el])
        elif os.path.exists(f_ + ".npy"): s = np.load(f_ + ".npy")
        else:
            for Y in (2020, 2021, 2022): te = y_ == Y; s[te] = fit(g & third & ~te & ~np.isin(tk_, np.unique(tk_[te])), r[0]).predict(F[el[te]])
            np.save(f_ + ".npy", s); pickle.dump(fit(g & third & ~np.isin(tk_, held), r[0]), open(f_ + ".pkl", "wb"))
        R[en, nm], SC[en, nm] = r, s; q = pd.qcut(s[g], 10, labels=False, duplicates="drop"); hp = g & (px >= 5)
        print(en, nm, f"filled {100 * g.mean():.0f}% | rank corr {pd.Series(s[g]).corr(pd.Series(r[0][g]), method='spearman'):.3f} | mean bp by tenth of score", pd.Series(r[0][g]).groupby(q).mean().round(0).astype(int).tolist(), f"| $5+: all {r[0][hp].mean():.0f}")
dj = pd.DatetimeIndex(D.d).values
def take(en, nm, lo, p):
    s = SC[en, nm]; u = px >= lo; b = pd.Series(np.where(u, s, np.nan)).groupby(jt).max().dropna(); dd = dj[b.index.values]; o = np.argsort(dd, kind="stable"); bs, dd = b.values[o], dd[o]; ud = np.unique(dd); cut = {}
    for q in ud: a = np.searchsorted(dd, q); cut[q] = np.quantile(bs[max(0, a - 250):a], 1 - p / 100) if a >= 100 else np.inf
    c = np.array([cut.get(v, np.inf) for v in dj])[jt]; k = np.flatnonzero(u & (s >= c)); k = k[np.unique(jt[k], return_index=True)[1]]; nsig = len(k); k = k[np.isfinite(R[en, nm][0][k])]; r = R[en, nm]
    return pd.DataFrame(dict(k=k, j=jt[k], m=mt[k], ticker=D.tk[jt[k]], d=D.d[jt[k]], added=D.added[jt[k]], net=r[0][k], why=r[1][k], hold=r[2][k] - mt[k])), nsig
def base(en, nm, lo): r = R[en, nm]; k = np.flatnonzero((px >= lo)); k = k[np.unique(jt[k], return_index=True)[1]]; k = k[np.isfinite(r[0][k])]; return pd.DataFrame(dict(ticker=D.tk[jt[k]], d=D.d[jt[k]], net=r[0][k], why=r[1][k], hold=r[2][k] - mt[k]))
i0, i1 = src.index("def st_(t):"), src.index("O, K = [], {}"); exec(src[i0:i1]); i0 = src.index("def ci(x, tk"); exec(src[i0:src.index("\n", i0)]); O, K = [], {}
for lo in (1, 5):
    for en in ("market", "dip"):
        for nm in TR:
            O.append(dict(price=lo, entry=en, trade=nm, cut="all, first minute", filled=np.nan, **st_(base(en, nm, lo))))
            for p in (10, 20): t, ns_ = take(en, nm, lo, p); K[lo, en, nm, p] = t; O.append(dict(price=lo, entry=en, trade=nm, cut=f"top {p}%", filled=100 * len(t) / max(ns_, 1), **st_(t)) if len(t) > 5 else dict(price=lo, entry=en, trade=nm, cut=f"top {p}%", n=len(t)))
O = pd.DataFrame(O); O.to_csv(f"results/squeeze_quick/settings2_{MODE}.csv", index=False); pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30); print(O.drop(columns=["worst"]).round(2).to_string(index=False))
if MODE == "dev":
    q = O[O.cut.str.startswith("top") & (O.n >= 80)]; q6 = q[q.win >= 60]; q = q6 if len(q6) else q; b = q.loc[q.sharpe.idxmax()]; z = dict(pick=[int(b.price), b.entry, b.trade, int(b.cut[4:-1])])
else: z = json.load(open(FZ))
lo, en, nm, p = z["pick"]; t = K[lo, en, nm, p]; rng = np.random.default_rng(0); r0 = R[en, nm][0]; pl = np.flatnonzero((px >= lo) & np.isfinite(r0)); bk = mt[pl] // 15; PL = {q: r0[pl[bk == q]] for q in np.unique(bk)}; cn = (t.m // 15).value_counts()
dr = np.array([[f(np.concatenate([rng.choice(PL[q], c) for q, c in cn.items()])) for f in (np.mean, lambda v: 100 * (v > 0).mean())] for _ in range(1000)])
print("\npick", z["pick"], "| mean", round(t.net.mean()), ci(t.net, t.ticker), f"| win {100 * (t.net > 0).mean():.0f}% n {len(t)} | without added days {t.net[~t.added].mean():.0f} | random: mean {dr[:, 0].mean():.0f}, win {dr[:, 1].mean():.0f}%; draws below: mean {np.mean(dr[:, 0] < t.net.mean()):.3f}, win {np.mean(dr[:, 1] < 100 * (t.net > 0).mean()):.3f}")
print("result quantiles 1/5/25/50/75/95/99, bp", np.percentile(t.net, [1, 5, 25, 50, 75, 95, 99]).round().tolist(), "| by year", t.groupby(pd.to_datetime(t.d).dt.year).net.agg(["size", "mean"]).round().to_dict("index"))
r = el[t.k.values]; V = {"minute of day": M[r], "minutes since start": since[r], "price": P0[r], "spread": D.spread[r], "gain so far": D.gain[r], "dollars last 10 min": X.usd10.values[r], "distance from high": X["dist"].values[r], "above VWAP": X.vwap.values[r], "score": SC[en, nm][t.k.values], "halts before": X.nup.values[r]}
if MODE == "dev": z["med"] = {k: float(np.median(v)) for k, v in V.items()}; json.dump(z, open(FZ, "w"), indent=1)
for k, v in V.items(): h = v > z["med"][k]; print(f"  {k} (split {z['med'][k]:.4g}): " + "; ".join(f"{a} n {q.sum()} mean {t.net[q].mean():.0f} win {100 * (t.net[q] > 0).mean():.0f}%" for a, q in (("low", ~h), ("high", h)) if q.any()))
t.to_csv(f"results/squeeze_quick/trades2_{MODE}.csv", index=False)
