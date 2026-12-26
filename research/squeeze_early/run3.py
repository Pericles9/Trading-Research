"""PLAN3.md.  run3.py SRC_DIR OUT_DIR dev | read   (label shuffles, in parts: run3.py SRC_DIR OUT_DIR dev shuffle FIRST LAST)"""
import sys, io, os, contextlib, json, pickle
S_, O_, MODE = sys.argv[1:4]; SHUF = [int(v) for v in sys.argv[5:7]] if len(sys.argv) > 4 else None; src = open("research/squeeze_early/run.py", encoding="utf8").read(); ns = {}
with contextlib.redirect_stdout(io.StringIO()): sys.argv = sys.argv[:4]; exec(compile(src[:src.index('O = [row("today"')], "head", "exec"), ns)
globals().update({k: v for k, v in ns.items() if not k.startswith("__")}); from sklearn.ensemble import HistGradientBoostingClassifier as HGC; from sklearn.metrics import roc_auc_score as auc
FZ = "results/squeeze_early/frozen3.json"; z = json.load(open(FZ)) if MODE == "read" else {"cuts": {}}
# --- label: today's signal later in the day (off the list too, so that all stock-days can train)
sig = T["today"] & (D.gain >= .5) & tight & D.ok; P0 = D.C[J, M]; nr = len(J); y1, y2, before = np.zeros(nr, bool), np.zeros(nr, bool), np.ones(nr, bool); cur, mx, seen = -1, 0., False
for r in range(nr - 1, -1, -1):          # rows are sorted by stock-day and minute; walk back
    if J[r] != cur: cur, mx = J[r], 0.
    y1[r] = mx > 0; y2[r] = mx >= P0[r] * 1.05
    if sig[r]: mx = max(mx, P0[r])
assert (np.diff(J) >= 0).all(); q = pd.Series(sig & (D.arm >= CUT)); fired = q.groupby(J).cumsum().values > 0; f_any = pd.Series(sig).groupby(J).cumsum().values > 0
# --- inputs
dh, C = D.dh, D.C; lowp = np.full((N, 960), np.nan); hh, lw = np.full(N, -1.), np.full(N, np.inf)
for m in range(960): n = H[:, m] > hh; hh = np.where(n, H[:, m], hh); lw = np.where(n, L[:, m], np.minimum(lw, L[:, m])); lowp[:, m] = lw
cv = np.cumsum(vo, 1); rmx = lambda n: pd.DataFrame(D.HI.T).rolling(n, min_periods=1).max().values.T; rmn = lambda n: pd.DataFrame(D.LO.T).rolling(n, min_periods=1).min().values.T
g_ = lambda a: a[J, M]; ag = g_(age); FE = list(X.columns[2:-2]); lag = lambda a, n: a[J, np.maximum(M - n, 0)]
F = np.column_stack([X[FE].values, M, ag, P0 / g_(dh) - 1, g_(lowp) / g_(dh) - 1, (P0 - g_(lowp)) / (g_(dh) - g_(lowp)), P0 / lag(C, 10) - 1, P0 / lag(C, 30) - 1, g_(rmx(10)) / g_(rmn(10)) - 1, g_(rmx(30)) / g_(rmn(30)) - 1,
    (g_(cv) - lag(cv, 10)) / 10 / ((lag(cv, 10) - lag(cv, 40)) / 30), (g_(cv) - cv[J, np.maximum(M - ag, 0)]) / g_(cv), D.gain - .5]).astype(np.float32); F[~np.isfinite(F)] = np.nan
yc = pd.DatetimeIndex(D.d[J]).year.values; tkr = D.tk[J]; lst = D.arm >= CUT; base_ok = D.ok & ~f_any & (M % 5 == 0)
def fit(mask, y):
    k = mask; w = 1 / pd.Series(J[k]).groupby(J[k]).transform("size").values; return HGC(max_iter=120, learning_rate=.05, max_leaf_nodes=8, min_samples_leaf=200, l2_regularization=5, random_state=0).fit(F[k], y[k], sample_weight=w / w.mean())
elig = D.ok & lst & tight & (D.gain >= .3) & ~fired; el = np.flatnonzero(elig)
def oof(y, tset):
    s = np.full(nr, np.nan); tm = base_ok & (lst if tset == "list" else True)
    for Y in (2020, 2021, 2022): te = yc == Y; e = np.flatnonzero(te & elig); s[e] = fit(tm & ~te & ~np.isin(tkr, np.unique(tkr[te])), y).predict_proba(F[e])[:, 1]
    return s
def cuts(s): mxs = pd.Series(s[el]).groupby(J[el]).max(); return {str(p): float(mxs.quantile(1 - p / 100)) for p in (5, 10, 20)}
def play(s, c, stop): return trades(D, (elig & (np.nan_to_num(s, nan=-1) >= c)) | (T["today"] & (D.gain >= .5) & tight & lst), stop=stop)
Yt = {"comes": y1, "comes 5% higher": y2}; SC = {}; held = set(D.ev.ticker[D.ev.d.dt.year >= 2023])
if SHUF:      # labels dealt to other stock-days (whole days), same pipeline as the pick
    nm, st = json.load(open(FZ))["pick"]; tn, ts, p = nm.split("|"); y = Yt[tn]; days = np.unique(J); fl = pd.Series(y).groupby(J).max().reindex(days).values
    for r in range(*SHUF): pm = pd.Series(np.random.default_rng(r).permutation(fl), index=days); s = oof(pm.reindex(J).values, ts); t_ = play(s, cuts(s)[p], st); e_ = t_[~T["today"][t_.row]]; print("shuffle", r, "early n", len(e_), "mean", round(e_.net.mean()), "Sharpe", round(risk(t_, YRS)["sharpe"], 2), flush=True)
    sys.exit()
for tn, y in Yt.items():
    for ts in ("all", "list"):
        k = f"{tn}|{ts}"
        c_ = f"{O_}/oof_{tn[:9].strip()}{len(tn)}_{ts}.npy"
        if MODE == "dev" and os.path.exists(c_): s = np.load(c_); z["cuts"][k] = cuts(s)
        elif MODE == "dev": s = oof(y, ts); np.save(c_, s); z["cuts"][k] = cuts(s); pickle.dump(fit(base_ok & (lst if ts == "list" else True) & ~np.isin(tkr, list(held)), y), open(f"{O_}/coming_{tn.replace(' ', '').replace('%', '')}_{ts}.pkl", "wb"))
        else: s = np.full(nr, np.nan); s[el] = pickle.load(open(f"{O_}/coming_{tn.replace(' ', '').replace('%', '')}_{ts}.pkl", "rb")).predict_proba(F[el])[:, 1]
        SC[k] = s; fr = el[np.unique(J[el], return_index=True)[1]]; h = pd.DataFrame(dict(j=J[el], s=s[el])).groupby("j").s.max()
        print(k, "| AUC over minutes", round(auc(y[el], s[el]), 3), "| between stock-days at their first eligible minute", round(auc(y[fr], s[fr]), 3), f"(n {len(fr)}, base rate {y[fr].mean():.3f})")
ek = lambda t: t[~T["today"][t.row]]; O = [dict(setting="today", stop=0, **risk(BASE, YRS), late=late(BASE))]; K = {("today", 0.): BASE}
O.append(dict(setting="today", stop=10, **risk(ev("today", stop=.1), YRS)))
def add(nm, s, c, st):
    t = play(s, c, st); e = ek(t); K[nm, st] = t; f = e.drop_duplicates("j").merge(BASE.drop_duplicates("j")[["j", "m", "ep"]], on="j", suffixes=("", "0")); r = risk(t, YRS)
    O.append(dict(setting=nm, stop=int(st * 100), **{q: r[q] for q in ("n", "tickers", "mean", "median", "win", "sd", "m_sd", "m_dsd", "worstQ", "wo5", "sharpe", "total", "maxdd", "tot_dd")}, late=late(t), n_early=len(e), early_mean=e.net.mean() / 100, came=100 * y1[e.row].mean(), days_shared=len(f), sooner=np.median(f.m0 - f.m) if len(f) else np.nan, saved=100 * np.median(1 - f.ep / f.ep0) if len(f) else np.nan))
for k, s in SC.items():
    for p in ("5", "10", "20"):
        for st in (0., .1): add(f"{k}|{p}", s, z["cuts"][k][p], st)
OT = [dict(O[i]) for i in range(len(O))]; add("perfect knowledge: comes", y1.astype(float), .5, 0.); add("perfect knowledge: 5% higher", y2.astype(float), .5, 0.); add("every eligible minute", np.ones(nr), .5, 0.)
O = pd.DataFrame(O); O.to_csv(f"results/squeeze_early/variants3_{MODE}.csv", index=False); pd.set_option("display.width", 290); pd.set_option("display.max_columns", 40); print(O.drop(columns=["gain_in", "min_in", "tickers", "m_dsd", "median", "maxdd"]).round(2).to_string(index=False))
if MODE == "dev":
    q = pd.DataFrame(O)[2:26]; q = q[q.n_early >= 20]; b = q.loc[q.sharpe.idxmax()]; z["pick"] = [b.setting, float(b.stop) / 100]; json.dump(z, open(FZ, "w"), indent=1)
nm, st = z["pick"]; t = K[nm, st]; e = ek(t); print("\npick", z["pick"], "| mean", round(t.net.mean()), ci(t.net, t.ticker), "| early entries n", len(e), "mean", round(e.net.mean()), ci(e.net, e.ticker), "| their own days under today's rule", round(BASE.groupby("j").net.sum().reindex(e.j.unique()).fillna(0).mean()))
came = y1[e.row]; print(f"  early buys where the breakout came: {came.sum()} mean {e.net[came].mean():.0f}; where it did not: {(~came).sum()} mean {e.net[~came].mean():.0f}; today's days entered early {e.j[e.j.isin(BASE.j)].nunique()} of {BASE.j.nunique()}")
rng = np.random.default_rng(0); n_ = len(el); s_ = sim(D.HI, D.LO, D.FP, D.LP, D.SP, J[el], M[el], np.full(n_, .25), np.full(n_, st))[0]; bk = M[el] // 15; PL = {q: s_[(bk == q) & np.isfinite(s_)] for q in np.unique(bk)}; cn = (e.m // 15).value_counts(); m_ = [sum(rng.choice(PL[q], c).sum() for q, c in cn.items()) / len(e) for _ in range(1000)]
print("  random early minutes on the list, same time-of-day mix: mean", round(np.mean(m_)), "| draws below the early entries", round(np.mean(np.array(m_) < e.net.mean()), 3))
gA = {k: v.values for k, v in t.groupby("ticker").net}; gB = {k: v.values for k, v in BASE.groupby("ticker").net}; ks = sorted(set(gA) | set(gB)); em = np.array([]); bt = []
for _ in range(3000): i = rng.integers(0, len(ks), len(ks)); a, b = (np.concatenate([g.get(ks[j], em) for j in i]) for g in (gA, gB)); bt.append(a.mean() / a.std() - b.mean() / b.std())
print("  mean / sd minus today's", round(risk(t, YRS)["m_sd"] - risk(BASE, YRS)["m_sd"], 3), np.percentile(bt, [2.5, 97.5]).round(3))
