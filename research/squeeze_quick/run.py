"""PLAN.md.  run.py SRC_DIR OUT_DIR dev | read"""
import sys, io, os, contextlib, json, pickle
S_, O_, MODE = sys.argv[1:4]; a_ = open("research/squeeze_early/run.py", encoding="utf8").read(); b_ = open("research/squeeze_early/run3.py", encoding="utf8").read(); ns = {}
with contextlib.redirect_stdout(io.StringIO()): exec(compile(a_[:a_.index('T["half back"] = hb')], "state", "exec"), ns)
globals().update({k: v for k, v in ns.items() if not k.startswith("__")}); from sklearn.ensemble import HistGradientBoostingClassifier as HGC; from sklearn.metrics import roc_auc_score as auc
xc = np.where(np.isfinite(D.HI), D.HI, -1); xc[:, :330] = -1; START = np.maximum((np.maximum.accumulate(xc, 1) >= 1.3 * D.pc[:, None]).argmax(1), 334); P0 = D.C[J, M]; nr = len(J); since = M - START[J]
i0, i1 = b_.index("dh, C = D.dh, D.C;"), b_.index("yc = pd.DatetimeIndex"); T = {}; exec(compile(b_[i0:i1].replace('list(X.columns[2:-2])', '[c for c in X.columns[2:-2] if c != "sir"]').replace("D.gain - .5]", "since]"), "inputs", "exec"))
FZ = "results/squeeze_quick/frozen.json"; z = json.load(open(FZ)) if MODE == "read" else {"cuts": {}}; yc = pd.DatetimeIndex(D.d[J]).year.values; tkr = D.tk[J]
TR = {"2/4/30": (.02, .04, 30), "3/3/30": (.03, .03, 30), "3/6/60": (.03, .06, 60), "5/5/60": (.05, .05, 60)}
@nb.njit
def quick(HI, LO, FP, LP, SP, J, M, tg, st, hold):
    n = len(J); net = np.full(n, np.nan); why = np.zeros(n, np.int64); xm = np.zeros(n, np.int64)          # why: 1 target, 2 stop, 3 time
    for k in range(n):
        i = J[k]; e = M[k] + 1
        while e < 715 and not np.isfinite(FP[i, e]): e += 1
        if e >= 715: continue
        s1 = SP[i, e]; s1 = 200. if not np.isfinite(s1) else min(s1, 3000.); ep = FP[i, e] * (1 + s1 / 2e4); tp, sl = ep * (1 + tg), ep * (1 - st); xp = np.nan; w = 0; x = e; lp = ep
        for m in range(e, 716):
            if not np.isfinite(LP[i, m]): continue
            x = m
            if m >= e + hold: xp = FP[i, m]; w = 3; break
            if LO[i, m] <= sl: xp = min(sl, FP[i, m]) if m > e else sl; w = 2; break
            if HI[i, m] >= tp * 1.001: xp = tp; w = 1; break
            lp = LP[i, m]
        if w == 0: xp = lp; w = 3
        s2 = SP[i, x]; s2 = 200. if not np.isfinite(s2) else min(s2, 3000.); xp = xp if w == 1 else xp * (1 - s2 / 2e4)
        net[k] = (xp - ep - .013) / ep * 1e4; why[k] = w; xm[k] = x
    return net, why, xm
ok60 = D.ok & (D.spread < 50) & (since >= 0) & (since <= 60); el = np.flatnonzero(ok60); jt, mt = J[el], M[el]
def fit(mask, y):
    k = np.flatnonzero(mask); w = 1 / pd.Series(J[el][k]).groupby(J[el][k]).transform("size").values; return HGC(max_iter=120, learning_rate=.05, max_leaf_nodes=8, min_samples_leaf=150, l2_regularization=5, random_state=0).fit(F[el[k]], y[k], sample_weight=w / w.mean())
R = {}; SC = {}; tk_, y_ = tkr[el], yc[el]
print(MODE, "stock-days", len(np.unique(jt)), "minutes", len(el))
for nm, (tg, st, hd) in TR.items():
    net, why, xm = quick(D.HI, D.LO, D.FP, D.LP, D.SP, jt, mt, tg, st, hd); R[nm] = (net, why, xm); g = np.isfinite(net); y = net > 0; s = np.full(len(el), np.nan); tag = nm.replace("/", "_")
    if MODE == "dev":
        c_ = f"{O_}/quick_{tag}.npy"
        if os.path.exists(c_): s = np.load(c_)
        else:
            for Y in (2020, 2021, 2022): te = y_ == Y; s[te] = fit(g & (since[el] % 3 == 0) & ~te & ~np.isin(tk_, np.unique(tk_[te])), y).predict_proba(F[el[te]])[:, 1]
            np.save(c_, s); held = list(set(D.ev.ticker[D.ev.d.dt.year >= 2023])); pickle.dump(fit(g & (since[el] % 3 == 0) & ~np.isin(tk_, held), y), open(f"{O_}/quick_{tag}.pkl", "wb"))
    else: s = pickle.load(open(f"{O_}/quick_{tag}.pkl", "rb")).predict_proba(F[el])[:, 1]
    SC[nm] = s; q5 = pd.qcut(s[g], 10, labels=False, duplicates="drop"); print(f"{nm}: AUC {auc(y[g], s[g]):.3f} | by tenth of score: win %", (100 * pd.Series(y[g]).groupby(q5).mean()).round(0).astype(int).tolist(), "mean bp", pd.Series(net[g]).groupby(q5).mean().round(0).astype(int).tolist())
def take(nm, win, c):
    k = np.flatnonzero((since[el] <= win) & np.isfinite(R[nm][0]) & (SC[nm] >= c)); k = k[np.unique(jt[k], return_index=True)[1]]; return pd.DataFrame(dict(k=k, j=jt[k], m=mt[k], ticker=D.tk[jt[k]], d=D.d[jt[k]], added=D.added[jt[k]], net=R[nm][0][k], why=R[nm][1][k], hold=R[nm][2][k] - mt[k]))
YRS = 3 if MODE == "dev" else 2
def st_(t):
    x = np.sort(t.net.values); d = t.groupby("d").net.mean(); nd = 252 * YRS; s1, s2 = d.sum() / nd, (d ** 2).sum() / nd        # daily result = equal split over the day's trades
    return dict(n=len(t), tickers=t.ticker.nunique(), win=100 * (x > 0).mean(), mean=x.mean(), median=np.median(x), avg_win=x[x > 0].mean(), avg_loss=x[x <= 0].mean(), worst=x[0], wo_best5pct=x[:-max(1, len(x) // 20)].mean(), skew=pd.Series(x).skew(), sharpe=s1 / np.sqrt(s2 - s1 ** 2) * np.sqrt(252), target=100 * (t.why == 1).mean(), hold=t.hold.median())
O, K = [], {}
for nm in TR:
    for win in (30, 60):
        if MODE == "dev": mxs = pd.Series(np.where(since[el] <= win, SC[nm], np.nan)).groupby(jt).max().dropna(); z["cuts"][f"{nm}|{win}"] = {str(p): float(mxs.quantile(1 - p / 100)) for p in (5, 10, 20)}
        t = take(nm, win, -1); O.append(dict(trade=nm, window=win, cut="all, first minute", **st_(t)))
        for p in ("5", "10", "20"): t = take(nm, win, z["cuts"][f"{nm}|{win}"][p]); K[nm, win, p] = t; O.append(dict(trade=nm, window=win, cut=f"top {p}%", **st_(t)))
O = pd.DataFrame(O); O.to_csv(f"results/squeeze_quick/settings_{MODE}.csv", index=False); pd.set_option("display.width", 240); pd.set_option("display.max_columns", 30); print(O.round(2).to_string(index=False))
if MODE == "dev":
    q = O[O.cut.str.startswith("top") & (O.n >= 100)]; q6 = q[q.win >= 60]; q = q6 if len(q6) else q; b = q.loc[q.sharpe.idxmax()]; z["pick"] = [b.trade, int(b.window), b.cut[4:-1]]
nm, win, p = z["pick"]; t = K[nm, win, p]; rng = np.random.default_rng(0)
def ci(x, tk, reps=5000): g = pd.DataFrame(dict(x=np.asarray(x, float), n=1., t=np.asarray(tk))).groupby("t").sum().values; q = g[np.random.default_rng(1).integers(0, len(g), (reps, len(g)))].sum(1); return np.percentile(q[:, 0] / q[:, 1], [2.5, 97.5]).round(0).tolist()
pl = np.flatnonzero((since[el] <= win) & np.isfinite(R[nm][0])); bk = mt[pl] // 15; PL = {q: R[nm][0][pl[bk == q]] for q in np.unique(bk)}; cn = (t.m // 15).value_counts(); dr = np.array([[f(np.concatenate([rng.choice(PL[q], c) for q, c in cn.items()])) for f in (np.mean, lambda v: 100 * (v > 0).mean())] for _ in range(1000)])
print("\npick", z["pick"], "| mean", round(t.net.mean()), ci(t.net, t.ticker), f"| win {100 * (t.net > 0).mean():.0f}% | without added days {t.net[~t.added].mean():.0f} | random allowed minutes: mean {dr[:, 0].mean():.0f}, win {dr[:, 1].mean():.0f}%; draws below: mean {np.mean(dr[:, 0] < t.net.mean()):.3f}, win {np.mean(dr[:, 1] < 100 * (t.net > 0).mean()):.3f}")
print("result quantiles 1/5/25/50/75/95/99, bp", np.percentile(t.net, [1, 5, 25, 50, 75, 95, 99]).round().tolist(), "| by year", t.groupby(pd.to_datetime(t.d).dt.year).net.agg(["size", "mean"]).round().to_dict("index"))
r = el[t.k.values]; V = {"minute of day": M[r], "minutes since start": since[r], "price": P0[r], "spread": D.spread[r], "gain so far": D.gain[r], "dollars last 10 min": X.usd10.values[r], "distance from high": X["dist"].values[r], "above VWAP": X.vwap.values[r], "score": SC[nm][t.k.values], "halts before": X.nup.values[r]}
if MODE == "dev": z["med"] = {k: float(np.median(v)) for k, v in V.items()}; json.dump(z, open(FZ, "w"), indent=1)
for k, v in V.items(): h = v > z["med"][k]; print(f"  {k} (split {z['med'][k]:.4g}): " + "; ".join(f"{a} n {q.sum()} mean {t.net[q].mean():.0f} win {100 * (t.net[q] > 0).mean():.0f}%" for a, q in (("low", ~h), ("high", h)) if q.any()))
t.to_csv(f"results/squeeze_quick/trades_{MODE}.csv", index=False)
