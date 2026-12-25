"""Write the frozen watchlist as the Terminal reads it: for each stock-day, the minute whose close first put the score at or over the frozen cut (2020-22 out of fold, 2023-24 frozen model).
`export_watchlist.py DIR` -> Terminal/replay_terminal/indicators/_squeeze_watchlist.csv, plus DIR/term_events.json (event lists) and DIR/ref_*.csv (my own trades, for the comparison)."""
import sys, json, hashlib, subprocess, os
import numpy as np, pandas as pd
D = sys.argv[1]
if len(sys.argv) == 2:   # the two periods at the same time
    P = [subprocess.Popen([sys.executable, "-W", "ignore", __file__, D, m]) for m in ("dev", "read")]; assert not any(p.wait() for p in P)
    J = pd.concat([pd.read_csv(D + f"/join_{m}.csv", keep_default_na=False) for m in ("dev", "read")]).sort_values(["date", "ticker"]); out = "Terminal/replay_terminal/indicators/_squeeze_watchlist.csv"
    open(out, "w", newline="\n").write(J[["ticker", "date", "join_minute", "score"]].to_csv(index=False, lineterminator="\n", float_format="%.4f")); print(len(J), "stock-days;", "sha256", hashlib.sha256(open(out, "rb").read()).hexdigest()[:16])
    print(J.groupby(J.date.str[:4]).agg(n=("ticker", "size"), dropped=("added", "sum")).to_string()); sys.exit()
MODE = sys.argv[2]; src = open("research/squeeze_stars/watchlist.py", encoding="utf8").read(); ns = {}; sys.argv = ["watchlist.py", D, MODE]; exec(compile(src[:src.index("if MODE == \"dev\":\n    o = pd.DataFrame(R)")], "head", "exec"), ns)
I, M, ev, arm, s, X, seq, bk, tight = (ns[k] for k in ("I", "M", "ev", "arm", "s", "X", "seq", "bk", "tight")); z = json.load(open("results/squeeze_stars/frozen_watchlist.json")); c = z["cuts"][str(z["top"])]
k = np.flatnonzero(s >= c); k = k[np.unique(I[k], return_index=True)[1]]; e = ev.iloc[I[k]]; pd.DataFrame(dict(ticker=e.ticker.values, date=e.d.dt.strftime("%Y-%m-%d").values, join_minute=M[k], score=s[k], added=(~e.in_scope).values, pc=e.pc.values, pc_est=e.pc_est.values)).to_csv(D + f"/join_{MODE}.csv", index=False)
W = seq(np.flatnonzero(bk & tight & (arm >= c))); W.to_csv(D + f"/ref_{MODE}.csv", index=False); B = seq(np.flatnonzero(bk & tight)); B.to_csv(D + f"/refall_{MODE}.csv", index=False); print(MODE, "joined", len(k), "my trades", len(W), round(W.net.mean()))
