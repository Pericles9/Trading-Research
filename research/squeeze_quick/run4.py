"""PLAN4.md.  run4.py SRC_DIR OUT_DIR dev | read"""
import sys, contextlib, io, json
a_ = open("research/squeeze_early/run.py", encoding="utf8").read(); r1 = open("research/squeeze_quick/run.py", encoding="utf8").read(); r3 = open("research/squeeze_quick/run3.py", encoding="utf8").read()
with contextlib.redirect_stdout(io.StringIO()): exec(compile(a_[:a_.index('T["half back"] = hb')], "state", "exec"))
exec(r1[r1.index("@nb.njit\ndef quick"):r1.index("ok60 = D.ok")]); T["rest 1"] = R0 >= 1; T["rest 20"] = T.pop("today"); TG = {k: v[J, M] for k, v in T.items() if k in ("rest 1", "rest 5", "rest 10", "rest 20", "near high 2%", "range break 15", "range break 30", "range break 60", "vwap reclaim")}
el = np.flatnonzero(D.ok & (D.spread < 50) & (D.gain >= .3)); jt, mt, px = J[el], M[el], D.C[J, M][el]; EX = {"2/4/30": (.02, .04, 30), "3/3/30": (.03, .03, 30), "3/6/60": (.03, .06, 60), "4/4/60": (.04, .04, 60), "8/8/120": (.08, .08, 120)}
R = {k: quick(D.HI, D.LO, D.FP, D.LP, D.SP, jt, mt, *v) for k, v in EX.items()}; tr25 = sim(D.HI, D.LO, D.FP, D.LP, D.SP, jt, mt, np.full(len(el), .25), np.zeros(len(el))); R["25% trail"] = (tr25[0], np.zeros(len(el), int), tr25[4])
days = pd.DatetimeIndex(D.d); wk = days.to_period("W").start_time.values; WK = 156 if MODE == "dev" else 104; exec(r3[r3.index("def st_(t"):r3.index("print(MODE, \"minutes allowed\"")])
def book(tg, ex, lo, extra=True):
    net, why, xm = R[ex]; k = np.flatnonzero(TG[tg][el] & np.isfinite(net) & (px >= lo) & extra); keep, busy, bj = [], -1, -1
    for a in k:
        if jt[a] != bj: bj, busy = jt[a], -1
        if mt[a] > busy: keep.append(a); busy = xm[a]
    a = np.array(keep, int); return pd.DataFrame(dict(k=a, j=jt[a], m=mt[a], x=xm[a], ticker=D.tk[jt[a]], d=D.d[jt[a]], w=wk[jt[a]], added=D.added[jt[a]], net=net[a], why=why[a]))
FZ = "results/squeeze_quick/frozen4.json"; O, K = [], {}
for tg in TG:
    for ex in EX:
        for lo in (1, 5): t = book(tg, ex, lo); K[tg, ex, lo] = t; O.append(dict(entry=tg, trade=ex, price=lo, **st_(t)))
O = pd.DataFrame(O); O.to_csv(f"results/squeeze_quick/settings4_{MODE}.csv", index=False); pd.set_option("display.width", 240); pd.set_option("display.max_columns", 30); print(MODE, "settings with a gain:", int((O.net_trade > 0).sum()), "of", len(O)); print(O.sort_values("week_pct", ascending=False).head(14).round(2).to_string(index=False)); print("net per trade, bp, $1+"); print(O[O.price == 1].pivot(index="entry", columns="trade", values="net_trade").round(0).to_string()); print("win %, $1+"); print(O[O.price == 1].pivot(index="entry", columns="trade", values="win").round(0).to_string())
if MODE == "dev": q = O[(O.per_week >= 2) & (O.win >= 50)]; b = q.loc[q.week_pct.idxmax() if (q.week_pct > 0).any() else q.net_trade.idxmax()]; json.dump(dict(pick=[b.entry, b.trade, int(b.price)]), open(FZ, "w"))
pk = json.load(open(FZ))["pick"]; t = K[tuple(pk)]; r0 = R[pk[1]][0]; rng = np.random.default_rng(0); pl = np.flatnonzero((px >= pk[2]) & np.isfinite(r0)); bk = mt[pl] // 15; PL = {q: r0[pl[bk == q]] for q in np.unique(bk)}; cn = (t.m // 15).value_counts(); dr = np.array([np.concatenate([rng.choice(PL[q], c) for q, c in cn.items()]).mean() for _ in range(1000)])
print("\npick", pk, {k: round(float(v), 2) for k, v in st_(t).items()}, f"| random minutes {dr.mean():.0f}, draws below {np.mean(dr < t.net.mean()):.3f}"); arm = D.arm[el]; up = D.gain[el] >= .5
print("beside it, 25% trail:"); [print(" ", n_, {k: round(float(v), 2) for k, v in st_(book("rest 20", "25% trail", 1, e_)).items()}) for n_, e_ in (("today's strategy", up & (arm >= CUT)), ("wider list, top 40%", up & (arm >= .0019388020271435382)), ("all rested breakouts up 50%", up), ("all rested breakouts up 30%", True))]
