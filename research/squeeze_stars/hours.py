"""PLAN_hours.md.  hours.py DIR dev | read"""
import sys, json, numpy as np, pandas as pd, numba as nb
D, MODE = sys.argv[1:3]; np.seterr(all="ignore"); pd.set_option("display.width", 240); O = "results/squeeze_stars/"; FZ = O + "frozen_hours.json"
E = pd.read_parquet(D + "/hours.parquet"); yr = E.d.dt.year.values; keep = (yr < 2023) if MODE == "dev" else (yr >= 2023); Z = np.load(D + "/hours.npz"); E = E[keep].reset_index(drop=True); H, L, F, C0, V, S0 = (Z[k][keep].astype(np.float64) for k in ("HI", "LO", "FP", "LP", "VO", "SP")); del Z
N, T = C0.shape; tr = np.isfinite(C0); C = pd.DataFrame(C0).ffill(axis=1).values; Vz = np.where(tr, V, 0); mm = np.arange(T) % 960; part = np.where(mm < 330, 0, np.where(mm < 720, 1, 2)); E["ds"] = E.d.dt.strftime("%Y-%m-%d"); key = {k: r for r, k in enumerate(zip(E.ticker, E.ds))}
S = np.full((N, T), np.nan); S[:, :960] = pd.DataFrame(S0).ffill(axis=1).values                       # observed on the event day, the stock's own medians afterwards
md = np.stack([np.nanmedian(np.where(np.isfinite(S0[:, a:b]), S0[:, a:b], np.nan), 1) for a, b in ((0, 330), (330, 720), (720, 960))], 1); md = np.where(np.isfinite(md), md, 200.); md[:, [0, 2]] = np.maximum(md[:, [0, 2]], 100.); S[:, 960:] = md[:, part[960:]]; S = np.where(np.isfinite(S), np.minimum(S, 3000.), 200.)
Hf, Lf = np.where(tr, H, C), np.where(tr, L, C); vw = np.cumsum(np.nan_to_num((Hf + Lf + C) / 3) * Vz, 1) / np.cumsum(Vz, 1); b5h = np.fmax.reduceat(Hf, np.arange(0, T, 5), 1); b5l = np.fmin.reduceat(Lf, np.arange(0, T, 5), 1); c5 = C[:, 4::5]; p5 = np.c_[np.full(N, np.nan), c5[:, :-1]]
atr5 = pd.DataFrame(np.fmax(b5h - b5l, np.fmax(abs(b5h - p5), abs(b5l - p5)))).T.ewm(alpha=1 / 14, adjust=False).mean().T.values; ma15 = pd.DataFrame(C[:, 14::15]).T.rolling(20, min_periods=5).mean().T.values
reg = np.flatnonzero(part == 1); cv = np.cumsum(Vz[:, reg], 1); v30 = cv - np.c_[np.zeros((N, 30)), cv[:, :-30]]; mx30 = np.maximum.accumulate(v30, 1); FADE = np.zeros((N, T), bool); FADE[:, reg] = v30 < .1 * mx30; FADE[:, reg[:30]] = False
RULES = {"today: 25% trail, out 15:55": (0, .25, 0.), "25% trail all evening, out 19:55": (1, .25, 0.), "25% trail, out next open": (2, .25, 0.), "25% trail": (3, .25, 0.), "15% trail": (3, .15, 0.), "35% trail": (3, .35, 0.), "25% trail, every session": (4, .25, 0.), "no new high for 60 min": (5, .25, 60.), "no new high for 120 min": (5, .25, 120.),
    "under VWAP since event": (6, .25, 0.), "15-min close under its average": (7, .25, 0.), "volume dried up": (8, .25, 0.), "6x range under the high": (9, 0., 6.), "keep overnight if up 10%": (10, .25, .10), "keep overnight if near its high": (11, .25, .10), "X today, trail every session": (12, .25, 0.)}
@nb.njit(cache=False)
def leg(H, L, F, C, S, tr, vw, atr5, ma15, fade, mm, part, dec, kind, a, b):       # net bp, entry t, exit t, reason 1 stop 2 signal 3 clock 4 data end, sign that a stop was paid across a gap
    e = dec + 1; T = len(C)
    while e < T and not tr[e]: e += 1
    if e >= T or e - dec > 60: return np.nan, 0, 0, 0
    ep = F[e]; pk = ep; lp = ep; x = e; go = False; xp = np.nan; why = 4; still = 0.; allh = kind in (1, 4, 12); end = 715 if kind == 0 else (955 if kind == 1 else 3 * 960 + 715)
    if kind == 12: end = (e // 960) * 960 + 715; end = end if e < end else end + 960
    for y in range(e, end + 1):
        m = mm[y]; r = part[y] == 1
        if kind == 2 and y >= (e // 960 + 1) * 960 + 330 and tr[y]: xp = F[y]; x = y; why = 3; break
        if r: still += 1.
        if tr[y]:
            x = y
            if go: xp = F[y]; why = 2; break
            if r or allh:
                s = pk * (1 - a) if a > 0 else 0.
                if kind == 9: s = pk - b * atr5[max(y // 5 - 1, 0)]
                if L[y] <= s: xp = min(s, F[y]); why = 1; break
                if H[y] > pk: pk = H[y]; still = 0.
            lp = C[y]
        if r and y > e:
            if kind == 5: go = still >= b
            elif kind == 6: go = (y + 1) % 5 == 0 and lp < vw[y]
            elif kind == 7: go = (y + 1) % 15 == 0 and lp < ma15[y // 15]
            elif kind == 8: go = fade[y]
            if m == 715 and y < end and ((kind == 10 and lp < ep * (1 + b)) or (kind == 11 and lp < pk * (1 - b))): xp = lp; why = 3; break
    if not np.isfinite(xp): xp = lp; why = 3 if kind in (0, 1, 12) else 4
    return (xp * (1 - S[x] / 2e4) - ep * (1 + S[e] / 2e4) - .013) / ep * 1e4, e, x, why
def run(rows, decs, rule):
    k, a, b = RULES[rule]; o = np.array([leg(H[r], L[r], F[r], C[r], S[r], tr[r], vw[r], atr5[r], ma15[r], FADE[r], mm, part, int(d), k, a, b) for r, d in zip(rows, decs)]).reshape(-1, 4); return o[:, 0], o[:, 1].astype(int), o[:, 2].astype(int), o[:, 3].astype(int)
flag = lambda r, e, x: np.array([any(E[f"jump{k}"].values[i] and a < 960 * k + 330 <= b for k in (1, 2, 3)) for i, a, b in zip(r, e, x)], bool)
sr = lambda x: x.mean() / x.std(ddof=1) if len(x) > 2 else np.nan; wq = lambda x: np.sort(x)[:max(1, len(x) // 4)].mean()
def boot(x, y, t, fn, reps=3000):
    c = pd.factorize(t)[0]; w = [np.flatnonzero(c == j) for j in range(c.max() + 1)]; g = np.random.default_rng(1); o = []
    for _ in range(reps): k = np.concatenate([w[j] for j in g.integers(0, len(w), len(w))]); o.append(fn(x[k]) - (fn(y[k]) if y is not None else 0))
    return np.percentile(o, [2.5, 97.5])
# ---------------------------------------------------------------- A
G = pd.read_csv(f"{O}reentry_returns_{MODE}.csv", keep_default_na=False); rows = np.array([key.get(k, -1) for k in zip(G.ticker, G.date)]); G = G[rows >= 0]; rows = rows[rows >= 0]; dec = G.m.values; tk = G.ticker.values; Q, RR = [], {}
for nm in list(RULES)[:-1]: RR[nm] = run(rows, dec, nm)
B = RR["today: 25% trail, out 15:55"][0]; print(MODE, "A signals", len(G), "tickers", len(set(tk)), "| largest difference from the earlier file for today's exit (bp):", round(float(np.abs(B - G["25% trail"].values.astype(float) * 1e4).max()), 4)); big, bad = B > 2500, B <= -1000
for nm, (v, e, x, w) in RR.items():
    fl = flag(rows, e, x); lo, hi = boot(v, None, tk, np.mean); act = np.array([(part[a:b] == 1).sum() for a, b in zip(e, x)])
    Q.append(dict(exit=nm, mean=v.mean(), lo=lo, hi=hi, median=np.median(v), win=100 * (v > 0).mean(), worst_q=wq(v), worst=v.min(), ret_vol=sr(v), wo5=np.sort(v)[:-5].mean(), hold_h=np.median(act) / 60, overnight=100 * (x >= 960).mean(), data_end=100 * (w == 4).mean(), flagged=int(fl.sum()), mean_unfl=v[~fl].mean(), rv_unfl=sr(v[~fl]), big=v[big].mean(), bad=v[bad].mean()))
Q = pd.DataFrame(Q); Q.to_csv(f"{O}hours_exits_{MODE}.csv", index=False); print(Q.round(2).to_string())
q = Q.iloc[1:]
if MODE == "dev": pick = q.loc[q.ret_vol.idxmax(), "exit"]; fz = dict(pick=pick)
else: fz = json.load(open(FZ)); pick = fz["pick"]
v, e, x, w = RR[pick]; fl = flag(rows, e, x); print(f"\npick: {pick} | return per volatility against today's {sr(v) - sr(B):+.3f} {boot(v, B, tk, sr).round(3).tolist()}, without flagged jumps {sr(v[~fl]) - sr(B[~fl]):+.3f} {boot(v[~fl], B[~fl], tk[~fl], sr).round(3).tolist()} | mean {v.mean() - B.mean():+.0f} {boot(v, B, tk, np.mean).round().tolist()}")
pos = np.cumsum(tr, 1); g = np.random.default_rng(3); dr = []
for _ in range(1000):
    h = (x - e)[g.permutation(len(x))]; z = np.minimum(e + h, 3 * 960 + 715); xp = C[rows, z]; ep = F[rows, e]; dr.append((xp * (1 - S[rows, z] / 2e4) - ep * (1 + S[rows, e] / 2e4) - .013) / ep * 1e4)
dr = np.array(dr); s0 = np.array([sr(u) for u in dr]); print(f"holding times dealt at random: mean {dr.mean():.0f}, return per volatility {np.nanmean(s0):.3f}; the pick is above {100 * (s0 < sr(v)).mean():.1f}% of draws, on the mean {100 * (dr.mean(1) < v.mean()).mean():.1f}%")
W = G[["ticker", "date", "m"]].copy()
for nm, o in RR.items(): W[nm] = o[0] / 1e4
W["pick_exit_t"], W["pick_flagged"] = x, fl; W.to_csv(f"{O}hours_returns_{MODE}.csv", index=False)
# after 15:55: what today's exit leaves behind, by session part, for the trades still open then
op = RR["today: 25% trail, out 15:55"][3] == 3; pts = [("15:55 to 19:55", 715, 955), ("19:55 to next 09:30", 955, 1290), ("next 09:30 to 15:55", 1290, 1675), ("day 2", 1675, 2635), ("day 3", 2635, 3595)]; print(f"the {op.sum()} trades still open at 15:55, price change after it (bp, no costs):")
for nm, a, b in pts: u = (C[rows, b] / C[rows, a] - 1)[op] * 1e4; lo, hi = boot(u, None, tk[op], np.mean); print(f"  {nm}: mean {u.mean():.0f} [{lo:.0f}, {hi:.0f}] median {np.median(u):.0f} up {100 * (u > 0).mean():.0f}%")
# ---------------------------------------------------------------- B
usd = np.cumsum(np.nan_to_num((Hf + Lf + C) / 3) * Vz, 1); d0 = np.c_[usd[:, :960], *[usd[:, 960 * k:960 * k + 960] - usd[:, [960 * k - 1]] for k in (1, 2, 3)]]; u30 = usd - np.c_[np.zeros((N, 30)), usd[:, :-30]]; pc = E.pc.values[:, None]; hh = np.fmax.accumulate(np.where(tr, H, -1), 1); ph = np.c_[np.full(N, -1.), hh[:, :-1]]; new = tr & (H > ph) & (ph > 0); last = np.maximum.accumulate(np.where(tr & (H > ph), np.arange(T), -1), 1); pl = np.c_[np.full(N, -1), last[:, :-1]]
brk = new & (C0 > ph) & (np.arange(T) - pl >= 20); up = tr & (C0 >= 1.5 * pc) & (C0 >= 1); on = (E["join"].values <= 660)[:, None]; day = np.arange(T) // 960
PARTS = {"evening of the event day": (up & on & (d0 >= 2e6) & (S < 100) & (day == 0) & (mm >= 720) & (mm <= 930), 0), "pre-market, next 3 sessions": (up & on & (u30 >= 5e5) & (day > 0) & (mm <= 325), 1), "regular hours, next 3 sessions": (up & on & (u30 >= 5e5) & (day > 0) & (mm >= 335) & (mm <= 660), 1), "pre-market of the event day (NOT CLEAN)": (up & E.pre.values[:, None] & (d0 >= 2e6) & (S < 100) & (day == 0) & (mm >= 180) & (mm <= 325), 0)}; K, TR_ = [], []
for nm, (el, _) in PARTS.items():
    r, t = np.nonzero(el & brk); f = pd.DataFrame(dict(r=r, t=t, k=t // 960)).drop_duplicates(["r", "k"]); r, t = f.r.values, f.t.values
    er, et = np.nonzero(el); grp = {k: v.values for k, v in pd.Series(et).groupby([er, et // 960])}
    for rule in ("X today, trail every session", pick):
        if len(r) < 3: K.append(dict(entry=nm, exit=rule, n=len(r))); continue
        v, e, x, w = run(r, t, rule); g_ = np.isfinite(v); rr, tt = r[g_], t[g_]; v, e, x, w = v[g_], e[g_], x[g_], w[g_]; t_ = E.ticker.values[rr]; lo, hi = boot(v, None, t_, np.mean); g = np.random.default_rng(4); P = np.array([run([a] * 40, g.choice(grp[(a, b // 960)], 40), rule)[0] for a, b in zip(rr, tt)]); dm = np.array([np.nanmean(P[np.arange(len(P)), g.integers(0, 40, len(P))]) for _ in range(1000)]); fl = flag(rr, e, x)
        K.append(dict(entry=nm, exit=rule, n=len(v), tickers=len(set(t_)), mean=v.mean(), lo=lo, hi=hi, median=np.median(v), win=100 * (v > 0).mean(), worst_q=wq(v), ret_vol=sr(v), wo5=np.sort(v)[:-5].mean(), random=dm.mean(), beats=100 * (dm < v.mean()).mean(), flagged=int(fl.sum()), mean_unfl=v[~fl].mean(), stop=100 * (w == 1).mean()))
        TR_.append(pd.DataFrame(dict(entry=nm, exit=rule, ticker=t_, date=E.ds.values[rr], t_dec=tt, t_exit=x, net=v / 1e4, flagged=fl)))
K = pd.DataFrame(K); K.to_csv(f"{O}hours_entries_{MODE}.csv", index=False); print("\nB"); print(K.round(1).to_string()); pd.concat(TR_).to_csv(f"{O}hours_entry_trades_{MODE}.csv", index=False)
if MODE == "dev": fz["entries_positive"] = K[(K["mean"] > 0) & ~K.entry.str.contains("NOT")][["entry", "exit"]].values.tolist(); json.dump(fz, open(FZ, "w"), indent=1); print("frozen:", fz)
# how much the archive's rule flatters event-day mornings
P = pd.read_parquet(D + "/hours_pre.parquet"); ev = pd.read_parquet(D + "/ev2.parquet", columns=["i", "d", "ticker"]); P = P.merge(ev, on="i"); P = P[(P.d.dt.year < 2023) if MODE == "dev" else (P.d.dt.year >= 2023)]; P = P.sort_values(["i", "k", "m"]); g = P.groupby(["i", "k"]); P["ph"] = g.h.cummax().groupby([P.i, P.k]).shift(1); P["cu"] = g.usd.cumsum(); nh = P.h > P.ph.fillna(-1); P["lm"] = P.m.where(nh).groupby([P.i, P.k]).ffill().groupby([P.i, P.k]).shift(1)
s = P[(P.m >= 180) & (P.m <= 325) & (P.e > P.ph) & (P.m - P.lm >= 20) & (P.cu >= 2e6) & (P.e >= 1.5 * P.pc) & (P.e >= 1)].drop_duplicates(["i", "k"]); cl = g.e.last().rename("cl"); s = s.merge(cl, left_on=["i", "k"], right_index=True); s["g"] = (s.cl / s.e - 1) * 1e4; s["hit"] = s.rh >= 1.3 * s.pc; print("\nlater-day mornings: regular-hours high over the previous close, smallest five", np.sort((s.rh / s.pc - 1)[s.k > 0].values)[:5].round(2), "event days", np.sort((s.rh / s.pc - 1)[s.k == 0].values)[:5].round(2))
print("\nmornings: price change from the breakout to 15:55, no stop, no costs"); [print(f"  {nm}: n {len(u)}, mean {u.g.mean():.0f}, median {u.g.median():.0f}") for nm, u in (("event days", s[s.k == 0]), ("next session", s[s.k == 1]), ("next 3 sessions, all", s[s.k > 0]), ("   of which reached +30% in regular hours", s[(s.k > 0) & s.hit]), ("   of which did not", s[(s.k > 0) & ~s.hit])) if len(u)]
