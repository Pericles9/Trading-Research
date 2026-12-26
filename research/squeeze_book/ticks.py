"""The lead of PLAN.md on real 2023-24 quotes, from saved Terminal runs (fill engine 2) and the next-open bids of research/squeeze_stars/hours_ticks.py."""
import numpy as np, pandas as pd
U = "Terminal/replay_terminal/user/backtests/"; rd = lambda h: pd.read_parquet(U + h + "/trades.parquet"); K = ["ticker", "date"]
A = rd("463488c8627e"); F = rd("6c755075adf6"); W = rd("bf0b3dc17699"); H = pd.read_csv("results/squeeze_stars/hours_ticks.csv", keep_default_na=False).drop_duplicates(K).set_index(K); M = pd.read_csv("results/squeeze_book/trades_read.csv", keep_default_na=False); M["date"] = M.d.str[:10]; wt = M.drop_duplicates(K).set_index(K).w_atr
rows = []
for k, g in A.groupby(K):       # half sold at the next open when still held at 15:55; the other half sells failed breakouts (its re-entries included, as the Terminal trades them)
    op = []
    for t in g.itertuples():
        b = pd.to_numeric(H["09:30:05 next day"].get(k), errors="coerce") if k in H.index else np.nan; held = t.exit_reason == "flat_at"; op.append(b if held and np.isfinite(b) else t.net_bp)
        if held and not np.isfinite(b): print("no next-open price for", k, "- kept at 15:55")
    f = F[(F.ticker == k[0]) & (F.date == k[1])].net_bp.sum(); rows.append(dict(ticker=k[0], date=k[1], tier=1, today=g.net_bp.sum(), open_=sum(op), fail=f, w=wt.get(k, np.nan)))
b2 = M[M.tier == 2]; n2 = 0
for t in b2.itertuples():
    g = W[(W.ticker == t.ticker) & (W.date == t.date)]; g = g[(g.t_dec / 6e4 - t.m).between(-1, 3)]
    if len(g): x = g.net_bp.iloc[0]; rows.append(dict(ticker=t.ticker, date=t.date, tier=2, today=x, open_=x, fail=x, w=t.w_atr)); n2 += 1
T = pd.DataFrame(rows).sort_values("date", ignore_index=True); print("list days", (T.tier == 1).sum(), "| second tier", n2, "of", len(b2), "found on ticks | sizes missing (set to 1)", int(T.w.isna().sum())); T["w"] = T.w.fillna(1.); one = T.tier.values == 1
code, _ = pd.factorize(T.date); tick = pd.factorize(T.ticker)[0]; nt = tick.max() + 1; nd = 504; rng = np.random.default_rng(1); BW = [np.bincount(rng.integers(0, nt, nt), minlength=nt)[tick] for _ in range(5000)]; P = lambda sz, x, both: np.where(one, 1., .5 * both) * sz * x / 1e4
def sh(p, w=1.): s1, s2 = (p * w).sum(), (p * p * w).sum(); return s1 / nd / np.sqrt(s2 / nd - (s1 / nd) ** 2) * np.sqrt(252)
e = np.ones(len(T)); a, o, f, w = T.today.values, T.open_.values, T.fail.values, T.w.values; B = {"today": (e, a, 0), "next open": (e, o, 0), "failed breakout": (e, f, 0), "half next open, half failed breakout": (e, (o + f) / 2, 0), "same + second tier": (e, (o + f) / 2, 1), "same + second tier + volatility size (the pick)": (w, (o + f) / 2, 1)}
for lab, kp in (("all", e), ("without HOLO", (T.ticker != "HOLO").values.astype(float))):
    print("\n" + lab); p0 = P(*B["today"]) * kp
    for nm, b in B.items():
        p = P(*b) * kp; u = (one | bool(b[2])) & (kp > 0); v = p[u] / (np.where(one, 1., .5) * b[0])[u].mean(); d = np.bincount(code, p, code.max() + 1); q = np.r_[0, np.cumsum(d)]; dd = (np.maximum.accumulate(q) - q).max(); bt = [sh(p, x) - sh(p0, x) for x in BW]; s = np.sort(v)
        print(f"{nm}: n {u.sum()} mean {100 * v.mean():.1f}% median {100 * np.median(v):.1f}% win {100 * (v > 0).mean():.0f}% worst quarter {100 * s[:len(s) // 4].mean():.1f}% without best 5 {100 * s[:-5].mean():.1f}% mean/sd {v.mean() / v.std():.2f} | Sharpe {sh(p):.2f}, minus today's {sh(p) - sh(p0):+.2f} [{np.percentile(bt, 2.5):.2f}, {np.percentile(bt, 97.5):.2f}] better in {100 * np.mean(np.array(bt) > 0):.0f}% | gain/deepest fall {p.sum() / dd:.1f}")
T.to_csv("results/squeeze_book/tick_trades.csv", index=False)
