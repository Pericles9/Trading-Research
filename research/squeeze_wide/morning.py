"""Pre-listed condition 'minute of day' (split 455 = 11:35, the 2020-22 median of the added trades) on real quotes; also, as an afterthought, on today's list and on minute bars.  morning.py SRC OUT"""
import subprocess, sys, io, contextlib, numpy as np, pandas as pd
def L(n, t, wk): x = np.sort(t.net.values); g = t.groupby("ticker").net.agg(["sum", "size"]).values; q = g[np.random.default_rng(1).integers(0, len(g), (5000, len(g)))].sum(1); print(f"{n}: n {len(t)} tickers {len(g)} mean {x.mean():.0f} {np.percentile(q[:, 0] / q[:, 1], [2.5, 97.5]).round().tolist()} median {np.median(x):.0f} win {100 * (x > 0).mean():.0f}% without best {x[:-1].mean():.0f} | {x.sum() / 100 / wk:.2f}% a week")
t = pd.read_csv("results/squeeze_wide/trades_quotes.csv", keep_default_na=False).rename(columns={"net_bp": "net"}); D_ = {"quotes 2023-24": (t, 104)}; src = open("research/squeeze_wide/minute.py", encoding="utf8").read(); src = src[:src.index("def ci(")]
for p, wk in (("dev", 156), ("read", 104)): sys.argv = ["x", sys.argv[1], sys.argv[2], p]; ns = {}; exec(compile(src, "m", "exec"), ns); w = ns["w"]; D_["minute bars " + ("2020-22" if p == "dev" else "2023-24")] = (w.drop(columns="added").rename(columns={"added_t": "added"}), wk)
for k, (t, wk) in D_.items():
    for a, an in ((True, "added"), (False, "today's list")):
        for e, en in ((True, "before 11:35"), (False, "after")): L(f"{k} | {an} | {en}", t[(t.added == a) & ((t.m <= 455) == e)], wk)
t = D_["quotes 2023-24"][0]; e = t[(t.m <= 455) | ~t.added]; L("quotes | today's list + added before 11:35", e, 104); a = t[t.added]; print("added without MLGO", round(a.net[a.ticker != "MLGO"].mean()))
