"""PLAN.md.  run.py SRC_DIR OUT_DIR dev | read"""
import sys, json, itertools; sys.path.insert(0, "research/squeeze_early"); from lib import *
D = Data(*sys.argv[1:4]); MODE = D.mode; YRS = 3 if MODE == "dev" else 2; FZ = "results/squeeze_book/frozen.json"; R_ = "results/squeeze_stars/"; CUT10, CUT40 = 0.023244484141469013, 0.0019388020271435382
h = pd.read_csv(f"{R_}hours_returns_{MODE}.csv", keep_default_na=False); w = pd.read_csv(f"{R_}winners_returns_{MODE}.csv", keep_default_na=False); w["date"] = w.d.str[:10]; G = h.merge(w[["ticker", "date", "m", "close under broken high", "today: trail 25%"]], on=["ticker", "date", "m"], validate="1:1")
assert len(G) == len(h) and np.abs(G["today: 25% trail, out 15:55"].astype(float) - G["today: trail 25%"].astype(float)).max() < 1e-6
jk = {(t, str(d)[:10]): j for j, (t, d) in enumerate(zip(D.tk, D.d))}; L = pd.DataFrame(dict(ticker=G.ticker, d=pd.to_datetime(G.date), j=[jk[k] for k in zip(G.ticker, G.date)], m=G.m.astype(int), today=G["today: trail 25%"].astype(float), open_=G["25% trail, out next open"].astype(float), fail=G["close under broken high"].astype(float), flag=G.pick_flagged.astype(str) == "True", tier=1))
q = trades(D, (D.X.rest.values == 0) & (D.gain >= .5) & (D.spread < 50) & (D.arm >= CUT40)); q = q[~q.j.isin(L.j)]; row = pd.Series(D.arm[q.row], index=q.index); q = q[row < CUT]; q = q[~q.duplicated("j")]
B = pd.DataFrame(dict(ticker=q.ticker, d=q.d, j=q.j, m=q.m, today=q.net / 1e4, open_=q.net / 1e4, fail=q.net / 1e4, flag=False, tier=2)); T = pd.concat([L, B], ignore_index=True).sort_values(["d", "m"], ignore_index=True)
# --- volatility at the close of the signal minute
C = D.C; Hf, Lf = np.where(D.tr, D.HI, C), np.where(D.tr, D.LO, C); j, m = T.j.values, T.m.values
pc = np.roll(C, 1, 1); pc[:, 0] = np.nan; tr_ = np.fmax(Hf - Lf, np.fmax(abs(Hf - pc), abs(Lf - pc))); atr = pd.DataFrame(tr_[j]).T.ewm(alpha=1 / 14, adjust=False).mean().T.values; P = C[j, m]; k = np.arange(len(T)); lr = np.log(C[:, 1:] / C[:, :-1])
V = dict(atr=atr[k, m] / P, range30=np.array([np.nanmax(Hf[a, b - 29:b + 1]) / np.nanmin(Lf[a, b - 29:b + 1]) - 1 for a, b in zip(j, m)]), sd60=np.array([np.nanstd(lr[a, b - 60:b]) for a, b in zip(j, m)]))
arm = np.full(len(T), np.nan); idx = pd.Series(D.arm, index=pd.MultiIndex.from_arrays([D.J, D.M])); arm = idx.reindex(pd.MultiIndex.from_arrays([j, m])).values
z = json.load(open(FZ)) if MODE == "read" else dict(med={a: float(np.median(v[T.tier.values == 1])) for a, v in V.items()})
W = dict(equal=np.ones(len(T)), **{a: np.clip(z["med"][a] / v, .5, 2) for a, v in V.items()}, score=np.where(arm >= CUT10, 1.5, .75)); a_, o_, f_ = T.today.values, T.open_.values, T.fail.values
X = {"today": a_, "next open": o_, "today+open": (a_ + o_) / 2, "today+fail": (a_ + f_) / 2, "thirds": (a_ + o_ + f_) / 3, "open+fail": (o_ + f_) / 2}; one = T.tier.values == 1; code, days = pd.factorize(T.d); tick = pd.factorize(T.ticker)[0]; nd = 252 * YRS
def pnl(s, x, t): return np.where(one, 1., .5 if t == "both" else 0.) * W[s] * X[x]
def sh(p, w=None):       # yearly Sharpe of daily results; w = how often each trade is drawn
    d = np.bincount(code, p, len(days)) if w is None else None
    if w is None: return d.sum() / nd / np.sqrt((d ** 2).sum() / nd - (d.sum() / nd) ** 2) * np.sqrt(252)
    s1, s2 = (p * w).sum(), (p * p * w).sum(); return s1 / nd / np.sqrt(s2 / nd - (s1 / nd) ** 2) * np.sqrt(252)
def stats(s, x, t):
    p = pnl(s, x, t); u = one | (t == "both"); sz = np.where(one, 1., .5) * W[s]; sz = sz[u]; v = p[u] / sz.mean(); d = np.bincount(code, p, len(days)) / sz.mean(); eq = np.r_[0, np.cumsum(d)]; dd = (np.maximum.accumulate(eq) - eq).max(); r = np.sort(v)
    return dict(n=len(v), mean=100 * v.mean(), median=100 * np.median(v), sd=100 * v.std(), m_sd=v.mean() / v.std(), sharpe=sh(p), worstQ=100 * r[:len(r) // 4].mean(), wo1=100 * r[:-1].mean(), wo5=100 * r[:-5].mean(), total=100 * v.sum(), tot_dd=v.sum() / dd)
O = pd.DataFrame([dict(size=s, exit=x, tier=t, **stats(s, x, t)) for t in ("list", "both") for s in W for x in X]); O.to_csv(f"results/squeeze_book/books_{MODE}.csv", index=False); pd.set_option("display.width", 220); print(MODE, "list trades", one.sum(), "second tier", (~one).sum(), "mean", round(1e4 * a_[~one].mean()))
for t in ("list", "both"): print(f"\nSharpe, tier {t}"); print(O[O.tier == t].pivot(index="size", columns="exit", values="sharpe").reindex(index=list(W), columns=list(X)).round(2).to_string())
av = {c: O.groupby(c).sharpe.mean().sort_values(ascending=False) for c in ("size", "exit", "tier")}; print(); [print(c, v.round(2).to_dict()) for c, v in av.items()]
if MODE == "dev": z["pick"] = [av[c].index[0] for c in ("size", "exit", "tier")]; json.dump(z, open(FZ, "w"), indent=1)
pk = z["pick"]; base = ("equal", "today", "list"); rng = np.random.default_rng(1); nt = tick.max() + 1; bw = [np.bincount(rng.integers(0, nt, nt), minlength=nt)[tick] for _ in range(5000)]
def diff(a, b, keep=None):
    kp = np.ones(len(T)) if keep is None else keep.astype(float); p, q_ = pnl(*a) * kp, pnl(*b) * kp; e = [sh(p, w_) - sh(q_, w_) for w_ in bw]; return round(sh(p) - sh(q_), 2), np.nanpercentile(e, [2.5, 97.5]).round(2).tolist()
print("\npick", pk); print(pd.DataFrame({" / ".join(b): stats(*b) for b in (base, (pk[0], "today", "list"), ("equal", pk[1], "list"), ("equal", "today", "both"), (pk[0], pk[1], "list"), tuple(pk))}).T.round(2).to_string())
for b in ((pk[0], "today", "list"), ("equal", pk[1], "list"), ("equal", "today", "both"), tuple(pk)): print("Sharpe minus today's,", " / ".join(b), *diff(b, base))
p0 = pnl(*pk); top = np.arange(len(T)) != np.argmax(pnl(*pk)); print("without the pick's largest winner", T.ticker[~top].iloc[0], *diff(tuple(pk), base, top), "| without flagged jumps", *diff(tuple(pk), base, ~T.flag.values))
if pk[0] != "equal":
    u = np.flatnonzero(one | (pk[2] == "both")); f = p0 / W[pk[0]]; r = []
    for _ in range(2000): s_ = W[pk[0]].copy(); s_[u] = s_[rng.permutation(u)]; r.append(sh(f * s_))
    print("sizes dealt at random: Sharpe mean", round(np.mean(r), 2), "95th pct", round(np.percentile(r, 95), 2), "| real", round(sh(p0), 2), "beats", round(np.mean(np.array(r) < sh(p0)), 3))
for a, v in V.items(): print("rank correlation,", a, "with result", round(pd.Series(v[one]).corr(pd.Series(a_[one]), method="spearman"), 2), "with |result|", round(pd.Series(v[one]).corr(pd.Series(abs(a_[one])), method="spearman"), 2))
T.assign(**{f"w_{s}": v for s, v in W.items()}).to_csv(f"results/squeeze_book/trades_{MODE}.csv", index=False)
