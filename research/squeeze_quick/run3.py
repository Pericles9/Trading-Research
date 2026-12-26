"""PLAN3.md.  run3.py SRC_DIR OUT_DIR dev | read   (fits only, in parts: ... dev fit TRADE [TRADE])"""
import sys, contextlib, io
FITS = sys.argv[5:] if len(sys.argv) > 4 else None; sys.argv = sys.argv[:4]
src = open("research/squeeze_quick/run.py", encoding="utf8").read(); exec(compile(src[:src.index("ok60 = D.ok")], "round1", "exec")); from sklearn.ensemble import HistGradientBoostingRegressor as HGR
FZ = "results/squeeze_quick/frozen3.json"; TR = {"2/4/30": (.02, .04, 30), "3/3/30": (.03, .03, 30), "3/6/60": (.03, .06, 60), "4/4/60": (.04, .04, 60)}; el = np.flatnonzero(D.ok & (D.spread < 50) & (since >= 0)); jt, mt, px = J[el], M[el], P0[el]; tk_, y_ = tkr[el], yc[el]; five = mt % 5 == 0; held = list(set(D.ev.ticker[D.ev.d.dt.year >= 2023]))
def fit(mask, y): k = np.flatnonzero(mask); w = 1 / pd.Series(jt[k]).groupby(jt[k]).transform("size").values; return HGR(max_iter=120, learning_rate=.05, max_leaf_nodes=12, min_samples_leaf=200, l2_regularization=5, random_state=0).fit(F[el[k]], y[k], sample_weight=w / w.mean())
R, SC = {}, {}
for nm, a in TR.items():
    if FITS and nm not in FITS: continue
    r = quick(D.HI, D.LO, D.FP, D.LP, D.SP, jt, mt, *a); g = np.isfinite(r[0]); f_ = f"{O_}/quick3_{nm.replace('/', '_')}"; s = np.full(len(el), np.nan)
    if MODE == "read": s = pickle.load(open(f_ + ".pkl", "rb")).predict(F[el])
    elif os.path.exists(f_ + ".npy"): s = np.load(f_ + ".npy")
    else:
        for Y in (2020, 2021, 2022): te = y_ == Y; s[te] = fit(g & five & ~te & ~np.isin(tk_, np.unique(tk_[te])), r[0]).predict(F[el[te]])
        pickle.dump(fit(g & five & ~np.isin(tk_, held), r[0]), open(f_ + ".pkl", "wb")); np.save(f_ + ".npy", s)
    R[nm], SC[nm] = r, s
if FITS: sys.exit()
@nb.njit
def gross(FP, LP, J, M, h):      # price change from the next traded minute over h minutes, no costs, no exits
    o = np.full(len(J), np.nan)
    for k in range(len(J)):
        i = J[k]; e = M[k] + 1
        while e < 715 and not np.isfinite(FP[i, e]): e += 1
        x = min(e + h, 715)
        while x > e and not np.isfinite(LP[i, x]): x -= 1
        if e < 715: o[k] = (LP[i, x] / FP[i, e] - 1) * 1e4
    return o
days = pd.DatetimeIndex(D.d); wk = days.to_period("W").start_time.values; WK = 156 if MODE == "dev" else 104
def book(nm, lo, th):
    net, why, xm = R[nm]; k = np.flatnonzero(np.isfinite(net) & (px >= lo) & (SC[nm] > th)); keep, busy, bj = [], -1, -1
    for a in k:
        if jt[a] != bj: bj, busy = jt[a], -1
        if mt[a] > busy: keep.append(a); busy = xm[a]
    a = np.array(keep, int); return pd.DataFrame(dict(k=a, j=jt[a], m=mt[a], x=xm[a], ticker=D.tk[jt[a]], d=D.d[jt[a]], w=wk[jt[a]], added=D.added[jt[a]], net=net[a], why=why[a]))
def st_(t, full=False):
    x = np.sort(t.net.values); q = t.groupby("w").net.sum() / 100; q = np.r_[q.values, np.zeros(max(0, WK - len(q)))]; g = t.groupby("ticker").net.sum().values / 100; b = g[np.random.default_rng(1).integers(0, len(g), (3000, len(g)))].sum(1) / WK
    ev = np.r_[np.c_[t.d.values.astype("datetime64[m]").astype(np.int64) + t.m.values, np.ones(len(t))], np.c_[t.d.values.astype("datetime64[m]").astype(np.int64) + t.x.values, -np.ones(len(t))]]; ev = ev[np.lexsort((ev[:, 1], ev[:, 0]))]
    return dict(n=len(t), tickers=len(g), per_week=len(t) / WK, win=100 * (x > 0).mean(), net_trade=x.mean(), week_pct=x.sum() / 100 / WK, lo=np.percentile(b, 2.5), hi=np.percentile(b, 97.5), weeks_up=100 * (q > 0).mean(), sharpe=q.mean() / q.std() * np.sqrt(52), wo_best5pct=x[:-max(1, len(x) // 20)].sum() / 100 / WK, most_open=int(np.cumsum(ev[:, 1]).max()))
print(MODE, "minutes allowed", len(el), "stock-days", len(np.unique(jt)), "| weeks", WK); G30 = gross(D.FP, D.LP, jt, mt, 30)
for nm in TR:
    g = np.isfinite(R[nm][0]); s, y = SC[nm][g], R[nm][0][g]; e = [-1e9, *np.percentile(s, [10, 50, 90, 99, 99.9]), 1e9]; b = np.digitize(s, e[1:-1]); print(nm, f"rank corr {pd.Series(s).corr(pd.Series(y), method='spearman'):.3f} | score bands bottom 10%, to 50, to 90, to 99, to 99.9, top 0.1%: predicted", [round(s[b == i].mean()) for i in range(6)], "actual net", [round(y[b == i].mean()) for i in range(6)], "win %", [round(100 * (y[b == i] > 0).mean()) for i in range(6)], "30-min price change before costs", [round(np.nanmean(G30[g][b == i])) for i in range(6)])
O, K = [], {}
for nm in TR:
    for lo in (1, 5):
        for th in (-1e9, 0, 20, 50):
            t = book(nm, lo, th); K[nm, lo, th] = t; O.append(dict(trade=nm, price=lo, over="every chance" if th < 0 else th, **(st_(t) if len(t) > 5 else dict(n=len(t)))))
O = pd.DataFrame(O); O.to_csv(f"results/squeeze_quick/settings3_{MODE}.csv", index=False); pd.set_option("display.width", 240); pd.set_option("display.max_columns", 30); print(O.round(2).to_string(index=False))
if MODE == "dev":
    q = O[(O.over != "every chance") & (O.per_week >= 3) & (O.win >= 50)]; b = None if not len(q) else q.loc[q.week_pct.idxmax() if (q.week_pct > 0).any() else q.net_trade.idxmax()]
    if b is None: q = O[(O.over != "every chance") & (O.n >= 100)]; b = q.loc[q.net_trade.idxmax()]
    json.dump(dict(pick=[b.trade, int(b.price), int(b.over)]), open(FZ, "w"))
pk = json.load(open(FZ))["pick"]; nm, lo, th = pk; t = K[nm, lo, th]; rng = np.random.default_rng(0); r0 = R[nm][0]; pl = np.flatnonzero((px >= lo) & np.isfinite(r0)); bk = mt[pl] // 15; PL = {q: r0[pl[bk == q]] for q in np.unique(bk)}; cn = (t.m // 15).value_counts(); dr = np.array([np.concatenate([rng.choice(PL[q], c) for q, c in cn.items()]).mean() for _ in range(1000)])
print("\npick", pk, {k: round(float(v), 2) for k, v in st_(t).items()}, f"| random minutes {dr.mean():.0f} a trade, draws below {np.mean(dr < t.net.mean()):.3f} | without added days {t.net[~t.added].mean():.0f}"); print("by year", t.groupby(pd.to_datetime(t.d).dt.year).net.agg(["size", "mean"]).round().to_dict("index")); t.to_csv(f"results/squeeze_quick/trades3_{MODE}.csv", index=False)
