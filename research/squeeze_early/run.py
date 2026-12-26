"""PLAN.md.  run.py SRC_DIR OUT_DIR dev | read"""
import sys, json, os; sys.path.insert(0, "research/squeeze_early"); from lib import *
D = Data(*sys.argv[1:4]); MODE = D.mode; YRS = 3 if MODE == "dev" else 2; FZ = "results/squeeze_early/frozen.json"; X = D.X; J, M = D.J, D.M
if MODE == "read" and not os.path.exists(FZ): sys.exit("nothing frozen")
N = len(D.u); cut10 = 0.023244484141469013; cut5 = 0.05372465997934348
# --- full-minute state, each value known at the close of its minute
H = np.where(D.tr, D.HI, -np.inf); L = np.where(D.tr, D.LO, np.inf); C, tr, bf = D.C, D.tr, np.nan_to_num(D.before, nan=np.inf)
def rested(H0):      # minutes the broken high had stood, where a close is above it (as in research/squeeze_stars/build.py)
    hh = np.full(N, -1.); last = np.zeros(N, int); out = np.full((N, 960), -1); age = np.zeros((N, 960), int)
    for m in range(960):
        n = tr[:, m] & (H0[:, m] > hh); b = n & (C[:, m] > hh) & (hh > 0); out[b, m] = (m - last)[b]; hh = np.where(n, H0[:, m], hh); last = np.where(n, m, last); age[:, m] = m - last
    return out, age, hh
R0, age, _ = rested(H); Hr = H.copy(); Hr[:, :330] = -np.inf; R1, _, _ = rested(Hr)
def cross(flag): return flag & ~np.concatenate([np.zeros((N, 1), bool), flag[:, :-1]], 1) & tr       # true now, not the minute before
agep = np.concatenate([np.zeros((N, 1), int), age[:, :-1]], 1); dh = D.dh; T = {"today": R0 >= 20, "rest 5": R0 >= 5, "rest 10": R0 >= 10, "rest 15": R0 >= 15}
for p in (2, 5, 10): T[f"near high {p}%"] = cross(C >= bf * (1 - p / 100)) & (agep >= 20)
for n in (15, 30, 60):
    mx = pd.DataFrame(np.where(tr, D.HI, np.nan).T).rolling(n, min_periods=1).max().shift(1).values.T; b = tr & (C > mx); last = np.full(N, -999); o = np.zeros_like(b)
    for m in range(n, 960): o[:, m] = b[:, m] & (m - last >= n); last = np.where(b[:, m], m, last)
    T[f"range break {n}"] = o
vo = np.where(tr, D.VO, 0); vw = np.cumsum(np.where(tr, (D.HI + D.LO + D.LP) / 3, 0) * vo, 1) / np.cumsum(vo, 1); ov = C > vw; run = np.zeros(N, int); vr = np.zeros_like(tr)
for m in range(960): vr[:, m] = ov[:, m] & tr[:, m] & (run >= 10); run = np.where(ov[:, m], 0, run + 1)
T["vwap reclaim"] = vr; low = np.full(N, np.inf); hb = np.zeros_like(tr); hh = np.full(N, -1.)
for m in range(960):
    n = H[:, m] > hh; mid = (hh + low) / 2; hb[:, m] = tr[:, m] & (low <= hh * .92) & (agep[:, m] >= 20) & (C[:, m] >= mid) & (C[:, max(m - 1, 0)] < mid); hh = np.where(n, H[:, m], hh); low = np.where(n, np.inf, np.minimum(low, L[:, m]))
T["half back"] = hb; T["rth high"] = R1 >= 20
T = {k: v[J, M] for k, v in T.items()}; tight = D.spread < 50; T["listing top10"] = D.arm >= cut10; T["listing top5"] = D.arm >= cut5; FIRST = {"listing top10", "listing top5"}
chk = T["today"] != (X.rest.values == 0); print("own 'today' flag against the study's, minutes that differ:", int(chk.sum()), "of", int(T["today"].sum()))
def ev(nm, g=.5, c=CUT, stop=0.): return trades(D, T[nm] & (D.gain >= g) & tight & (D.arm >= c), stop=stop, first=nm in FIRST)
def scale(nm):       # half at the trigger, half at today's breakout; per stock-day on the full amount
    a = ev(nm).drop_duplicates("j"); b = BASE.drop_duplicates("j"); q = a.merge(b[["j", "net", "m", "ep", "row", "mfe", "mae", "xm", "gain", "ticker", "d", "added"]], on="j", how="outer", suffixes=("", "_b")); f = q.net.isna()
    q["net"] = (q.net.fillna(0) + q.net_b.fillna(0)) / 2
    for k in ("m", "ep", "gain", "ticker", "d", "added", "mfe", "mae", "row", "xm"): q[k] = q[k].where(~f, q[k + "_b"])
    return q
xc = np.where(np.isfinite(D.HI), D.HI, -1); xc[:, :330] = -1; ge = np.maximum.accumulate(xc, 1) >= 1.3 * D.pc[:, None]; START = np.maximum(ge.argmax(1), 334)
BASE = ev("today"); late = lambda t: float(np.median(t.m - START[t.j])); base_late = late(BASE)
def row(nm, kind, g, cl, t): return dict(trigger=nm, kind=kind, up=g, list=cl, **risk(t, YRS), late=late(t))
def ci(x, tk, reps=3000): g = pd.DataFrame(dict(x=np.asarray(x, float), n=1., t=np.asarray(tk))).groupby("t").sum().values; q = g[np.random.default_rng(1).integers(0, len(g), (reps, len(g)))].sum(1); return np.percentile(q[:, 0] / q[:, 1], [2.5, 97.5]).round(0)
O = [row("today", "replace", 50, "top20", BASE)]; K = {}
for nm in T:
    if nm == "today": continue
    for g in (.5, .3):
        for cl, c in (("top20", CUT), ("top10", cut10)): t = ev(nm, g, c); K[nm, "replace", int(g * 100), cl] = t; O.append(row(nm, "replace", int(g * 100), cl, t))
    for kind, t in (("stop8", ev(nm, stop=.08)), ("scale", scale(nm))): K[nm, kind, 50, "top20"] = t; O.append(row(nm, kind, 50, "top20", t))
O = pd.DataFrame(O); O.to_csv(f"results/squeeze_early/variants_{MODE}.csv", index=False); pd.set_option("display.width", 250); pd.set_option("display.max_rows", 200); print(O.round(2).to_string(index=False))
if MODE == "dev":
    e = O[(O.n >= 40) & (O.late <= base_late - 20)]; r = O[(O.kind == "replace") & (O.trigger != "today")]; el = e[e.kind == "replace"]; av = r[r.trigger.isin(el.trigger)].groupby("trigger").sharpe.mean().sort_values(ascending=False); print("average Sharpe by trigger\n", av.round(2).to_string())
    p1 = el[el.trigger == av.index[0]].sort_values("sharpe").iloc[-1]; s = e[e.kind == "scale"].sort_values("sharpe"); p2 = s.iloc[-1] if len(s) else None
    z = [[p[k] if k != "up" else int(p[k]) for k in ("trigger", "kind", "up", "list")] for p in (p1, p2) if p is not None]; json.dump(z, open(FZ, "w"), indent=1)
z = json.load(open(FZ)); print("\npicks", z, "| today late", base_late)
rng = np.random.default_rng(0); B1 = BASE.groupby("j").net.sum()
for k in z:
    t = K[tuple(k)]; both = t.j.isin(B1.index); w = B1.reindex(t.j).values
    print("\n", k, "| mean", round(t.net.mean()), ci(t.net, t.ticker), "| without added days", round(t.net[~t.added].mean()))
    a = t.groupby("j").net.sum(); al = pd.concat([a.rename("a"), B1.rename("b")], axis=1).fillna(0); al["tk"] = D.tk[al.index]; print("  per stock-day traded by either, variant minus today, bp:", round((al.a - al.b).mean()), ci(al.a - al.b, al.tk), "days", len(al))
    f = t.drop_duplicates("j").merge(BASE.drop_duplicates("j")[["j", "ep", "m"]], on="j", suffixes=("", "0")); print(f"  days today's rule also trades: n {both.sum()} mean {t.net[both].mean():.0f} (today's own on them {B1.reindex(t.j[both].unique()).mean():.0f}), minutes sooner median {np.median(f.m0 - f.m):.0f}, price saved median {100 * np.median(1 - f.ep / f.ep0):.1f}%")
    print(f"  days it does not (no breakout, or none allowed): n {(~both).sum()} mean {t.net[~both].mean():.0f}, win {100 * (t.net[~both] > 0).mean():.0f}% | today's days the variant misses: {(~B1.index.isin(t.j)).sum()}, their mean {B1[~B1.index.isin(t.j)].mean():.0f}")
    boot = []; days = pd.concat([t.groupby("ticker").net.apply(list).rename("a"), BASE.groupby("ticker").net.apply(list).rename("b")], axis=1); A_ = [x if isinstance(x, list) else [] for x in days.a]; B_ = [x if isinstance(x, list) else [] for x in days.b]
    for _ in range(2000): q = rng.integers(0, len(days), len(days)); a_, b_ = np.concatenate([A_[i] for i in q]), np.concatenate([B_[i] for i in q]); boot.append(a_.mean() / a_.std() - b_.mean() / b_.std())
    print("  mean / sd per trade minus today's:", round(risk(t, YRS)["m_sd"] - risk(BASE, YRS)["m_sd"], 3), np.nanpercentile(boot, [2.5, 97.5]).round(3), "share of resamples at or above zero", round(np.mean(np.array(boot) >= 0), 2))
    if k[1] != "scale":
        e_ = np.flatnonzero(D.ok & (D.gain >= k[2] / 100) & tight & (D.arm >= (CUT if k[3] == "top20" else cut10))); n_ = len(e_); s_ = sim(D.HI, D.LO, D.FP, D.LP, D.SP, J[e_], M[e_], np.full(n_, .25), np.full(n_, .08 if k[1] == "stop8" else 0.))[0]; bk = M[e_] // 15; P = {q: s_[(bk == q) & np.isfinite(s_)] for q in np.unique(bk)}; cn = (t.m // 15).value_counts()
        m_ = [sum(rng.choice(P[q], c).sum() for q, c in cn.items() if len(P.get(q, []))) / len(t) for _ in range(1000)]; print("  random minutes, same time-of-day mix: mean", round(np.mean(m_)), "95th pct", round(np.percentile(m_, 95)), "share of draws below the variant", round(np.mean(np.array(m_) < t.net.mean()), 3))
