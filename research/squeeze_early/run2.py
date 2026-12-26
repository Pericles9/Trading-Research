"""PLAN2.md.  run2.py SRC_DIR OUT_DIR dev | read"""
import sys, io, contextlib, json, os, pickle
S_, O_, MODE = sys.argv[1:4]; src = open("research/squeeze_early/run.py", encoding="utf8").read(); ns = {}
with contextlib.redirect_stdout(io.StringIO()): exec(compile(src[:src.index('O = [row("today"')], "head", "exec"), ns)
globals().update({k: v for k, v in ns.items() if not k.startswith("__")}); from sklearn.ensemble import HistGradientBoostingRegressor as HGB
FZ = "results/squeeze_early/frozen2.json"; z = json.load(open(FZ)) if MODE == "read" else {}
@nb.njit
def stopsim(HI, LO, FP, LP, SP, J, M, LV, trail):
    n = len(J); net = np.full(n, np.nan); mfe = net.copy(); mae = net.copy(); ent = net.copy(); xm = np.full(n, 716)
    for k in range(n):
        i, e = J[k], M[k]; ep = max(LV[k] + .01, FP[i, e]); pk = ep; xp = np.nan; x = e; lp = LP[i, e]; lw = ep
        if LO[i, e] <= ep * (1 - trail): xp = ep * (1 - trail)
        else:
            pk = max(ep, HI[i, e])
            for m in range(e + 1, 716):
                if not np.isfinite(LP[i, m]): continue
                x = m; s = pk * (1 - trail); lw = min(lw, LO[i, m])
                if LO[i, m] <= s: xp = min(s, FP[i, m]); break
                pk = max(pk, HI[i, m]); lp = LP[i, m]
        if not np.isfinite(xp): xp = lp
        s1, s2 = SP[i, e - 1], SP[i, x]; s1 = 200. if not np.isfinite(s1) else min(s1, 3000.); s2 = 200. if not np.isfinite(s2) else min(s2, 3000.)
        net[k] = (xp * (1 - s2 / 2e4) - ep * (1 + s1 / 2e4) - .013) / ep * 1e4; mfe[k] = pk / ep - 1; mae[k] = lw / ep - 1; ent[k] = ep; xm[k] = x
    return net, mfe, mae, ent, xm
armf = np.full((N, 960), np.nan); armf[J, M] = D.arm; armf = pd.DataFrame(armf).ffill(axis=1).fillna(0).values; elig = np.zeros((N, 960), bool); elig[J, M] = True
hin = D.halt & np.concatenate([np.zeros((N, 1), bool), D.halt[:, :-1]], 1)     # inside a halt or its reopening minute; the last minute before it is not
def buystop(rest, g):
    lv = np.nan_to_num(D.before, nan=np.inf); p1 = lambda a: np.concatenate([np.zeros((N, 1), a.dtype), a[:, :-1]], 1)
    f = tr & (H > lv) & (agep + 1 >= rest) & (lv >= (1 + g) * D.pc[:, None]) & p1(armf >= CUT) & p1(np.nan_to_num(D.SP, nan=9e9) < 50) & ~hin & ~p1(hin); f[:, :336] = False; f[:, 662:] = False   # order placed after an eligible minute
    rth = p1(np.maximum.accumulate(xc, 1)) >= 1.3 * D.pc[:, None]; f &= rth; j, m = np.nonzero(f); r = stopsim(D.HI, D.LO, D.FP, D.LP, D.SP, j, m, lv[j, m], .25); keep, busy = [], {}
    for a in range(len(j)):
        if m[a] > busy.get(j[a], -1): keep.append(a); busy[j[a]] = r[4][a]
    a = np.array(keep); return pd.DataFrame(dict(row=a, j=j[a], m=m[a], ticker=D.tk[j[a]], d=D.d[j[a]], added=D.added[j[a]], net=r[0][a], mfe=r[1][a], mae=r[2][a], ep=r[3][a], xm=r[4][a], gain=r[3][a] / D.pc[j[a]] - 1))
A = {f"buystop rest{r} up{int(g * 100)}": buystop(r, g) for r in (20, 15) for g in (.5, .3)}
# --- B
nm_ = [k for k in T if k != "today" and k not in FIRST]; fl = np.vstack([T[k] for k in nm_]).T; cand = np.flatnonzero(fl.any(1) & D.ok & tight & (D.arm >= CUT) & (D.gain >= .3)); FE = list(X.columns[2:-2])
F = np.column_stack([X[FE].values[cand], M[cand], D.score[cand], D.arm[cand], fl[cand], age[J[cand], M[cand]], (D.C[J[cand], M[cand]] / D.dh[J[cand], M[cand]] - 1)]).astype(np.float32); n_ = len(cand)
y0 = sim(D.HI, D.LO, D.FP, D.LP, D.SP, J[cand], M[cand], np.full(n_, .25), np.zeros(n_))[0]; g_ = np.isfinite(y0); wt = 1 / pd.Series(J[cand]).groupby(J[cand]).transform("size").values
def fit(mask, cap): q = mask & g_; return HGB(max_iter=150, learning_rate=.05, max_leaf_nodes=8, min_samples_leaf=100, l2_regularization=5, random_state=0).fit(F[q], np.minimum(y0[q], cap), sample_weight=wt[q] / wt[q].mean())
P, tkc = {}, D.tk[J[cand]]; yc = pd.DatetimeIndex(D.d[J[cand]]).year.values
for cap in (5000, 30000):
    if MODE == "dev":
        s = np.full(n_, np.nan)
        for Y in (2020, 2021, 2022): te = yc == Y; s[te] = fit(~te & ~np.isin(tkc, np.unique(tkc[te])), cap).predict(F[te])
        e_ = D.ev; held = set(e_.ticker[(e_.d.dt.year >= 2023)]); pickle.dump(fit(~np.isin(tkc, list(held)), cap), open(f"{O_}/early_{cap}.pkl", "wb")); z.setdefault("cuts", {})[str(cap)] = {str(p): float(pd.Series(s).groupby(J[cand]).max().quantile(1 - p / 100)) for p in (5, 10, 20)}
    else: s = pickle.load(open(f"{O_}/early_{cap}.pkl", "rb")).predict(F)
    P[cap] = s; print("cap", cap, "candidates", n_, "stock-days", len(np.unique(J[cand])), "| rank correlation of prediction and result", round(pd.Series(s[g_]).corr(pd.Series(y0[g_]), method="spearman"), 3), "| result by fifth of prediction, bp", pd.Series(y0[g_]).groupby(pd.qcut(s[g_], 5, labels=False, duplicates="drop")).mean().round(0).tolist())
def learned(cap, p): f = np.zeros(len(J), bool); f[cand[P[cap] >= z["cuts"][str(cap)][str(p)]]] = True; return trades(D, f)
B = {f"learned cap{cap} top{p}": learned(cap, p) for cap in P for p in (5, 10, 20)}; K = {**A, **B}; O = [row("today", "", 50, "", BASE)] + [row(k, "", 0, "", t) for k, t in K.items()]
O = pd.DataFrame(O).drop(columns=["kind", "up", "list"]); O.to_csv(f"results/squeeze_early/variants2_{MODE}.csv", index=False); pd.set_option("display.width", 250); print(O.round(2).to_string(index=False))
if MODE == "dev":
    q = O.set_index("trigger"); a = q.loc[list(A)]; b = q.loc[list(B)]; b = b[(b.n >= 40) & (b.late <= base_late - 20)]; z["A"] = a[a.n >= 40].sharpe.idxmax(); z["B"] = b.sharpe.idxmax() if len(b) else None; json.dump(z, open(FZ, "w"), indent=1)
print("picks", z["A"], "|", z["B"]); B1 = BASE.groupby("j").net.sum(); rng = np.random.default_rng(0)
for k in (z["A"], z["B"]):
    if k is None: continue
    t = K[k]; both = t.j.isin(B1.index); f = t.drop_duplicates("j").merge(BASE.drop_duplicates("j")[["j", "ep", "m"]], on="j", suffixes=("", "0")); al = pd.concat([t.groupby("j").net.sum().rename("a"), B1.rename("b")], axis=1).fillna(0)
    print("\n", k, "| mean", round(t.net.mean()), ci(t.net, t.ticker), "| without added days", round(t.net[~t.added].mean()), "| per stock-day minus today", round((al.a - al.b).mean()), ci(al.a - al.b, D.tk[al.index]), "days", len(al))
    print(f"  shared days: n {both.sum()} mean {t.net[both].mean():.0f} (today's own {B1.reindex(t.j[both].unique()).mean():.0f}); minutes sooner median {np.median(f.m0 - f.m):.0f}, price saved median {100 * np.median(1 - f.ep / f.ep0):.1f}% | other days: n {(~both).sum()} mean {t.net[~both].mean():.0f} win {100 * (t.net[~both] > 0).mean():.0f}% | missed days of today's {(~B1.index.isin(t.j)).sum()} mean {B1[~B1.index.isin(t.j)].mean():.0f}")
    days = pd.concat([t.groupby("ticker").net.apply(list).rename("a"), BASE.groupby("ticker").net.apply(list).rename("b")], axis=1); A_, B_ = ([x if isinstance(x, list) else [] for x in days[c]] for c in "ab"); bt = []
    for _ in range(2000): q = rng.integers(0, len(days), len(days)); a_, b_ = np.concatenate([A_[i] for i in q]), np.concatenate([B_[i] for i in q]); bt.append(a_.mean() / a_.std() - b_.mean() / b_.std())
    print("  mean / sd minus today's", round(risk(t, YRS)["m_sd"] - risk(BASE, YRS)["m_sd"], 3), np.nanpercentile(bt, [2.5, 97.5]).round(3))
print("\nC. today's trades in thirds"); lt = BASE.m - START[BASE.j]; ru = BASE.ep / D.C[BASE.j, START[BASE.j]] - 1
for nm, v in (("minutes after start", lt), ("gain at entry", BASE.gain), ("run-up since start", ru)):
    q = pd.qcut(v.rank(method="first"), 3, labels=["low", "mid", "high"]); print(nm, "|", "; ".join(f"{g} (median {np.median(v[q == g]):.2f}) n {(q == g).sum()} mean {BASE.net[q == g].mean():.0f} m/sd {BASE.net[q == g].mean() / BASE.net[q == g].std():.2f}" for g in ("low", "mid", "high")))
