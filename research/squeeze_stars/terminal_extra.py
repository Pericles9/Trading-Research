"""Late entries and the no-watchlist control, from saved Terminal runs.  terminal_extra.py BASE_HASH R2.json"""
import sys, json, numpy as np, pandas as pd
L = lambda h: (lambda t: t[t.status == "closed"])(pd.read_parquet(f"Terminal/replay_terminal/user/backtests/{h}/trades.parquet"))
def ci(x, t):
    g = pd.DataFrame(dict(x=np.asarray(x, float), n=1., t=np.asarray(t))).groupby("t").sum().values; q = g[np.random.default_rng(1).integers(0, len(g), (4000, len(g)))].sum(1); return np.percentile(q[:, 0] / q[:, 1], [2.5, 97.5]).round().tolist()
def line(n, t): s = np.sort(t.net_bp.values); print(f"{n}: run n {len(t)} tickers {t.ticker.nunique()} mean {s.mean():.0f} {ci(t.net_bp, t.ticker)} median {np.median(s):.0f} win {100 * (s > 0).mean():.0f}% wo5 {s[:-5].mean():.0f}")
R = json.load(open(sys.argv[2])); W = L(sys.argv[1]); line("base, 1 s", W)
for r, n in zip(R[:3], ("3.5 s", "10.5 s", "30.5 s")): print(r["run_hash"], end=" "); line(n + " after the minute", L(r["run_hash"]))
B = L(R[3]["run_hash"]); print(R[3]["run_hash"], end=" "); line("every breakout, no watchlist", B); J = pd.read_csv("Terminal/replay_terminal/indicators/_squeeze_watchlist.csv", keep_default_na=False).set_index(["ticker", "date"]).join_minute
j = np.array([J.get((a, b), 9e9) for a, b in zip(B.ticker, B.date)]); on = B.t_dec.values >= (j + 1) * 6e4; line("  of which on the list", B[on]); line("  of which off the list", B[~on])
g = pd.DataFrame(dict(t=B.ticker, a=np.where(on, B.net_bp, 0), n=on * 1., b=np.where(on, 0, B.net_bp), m=~on * 1.)).groupby("t").sum().values; q = g[np.random.default_rng(1).integers(0, len(g), (4000, len(g)))].sum(1); print("on minus off", round(B.net_bp[on].mean() - B.net_bp[~on].mean()), np.nanpercentile(q[:, 0] / q[:, 1] - q[:, 2] / q[:, 3], [2.5, 97.5]).round())
