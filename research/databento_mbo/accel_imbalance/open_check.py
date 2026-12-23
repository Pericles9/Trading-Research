"""The one place the rule looked better than random before the spread, 09:30-10:00, against random entries in the SAME half hour. Chosen after the 2023 read: a check on a lead, not a registered test.

    python -m research.databento_mbo.accel_imbalance.open_check [workers]

Per stock-day: every rule entry of each w decided 09:30-10:00, and 20 random allowed moments in the half hour (the rule's exit, sold at the bid). Three comparisons, before the spread:
  all_days    random moments on every stock-day (each day once): what buying anything in that half hour does
  same_days   random moments on the days the rule traded, any time in the half hour: also catches the rise the rule needed, so it is too kind to randomness
  after       random moments at least 6 minutes after the rule's entry, same half hour, same day"""
import json
import sys
import zlib
from concurrent.futures import ProcessPoolExecutor

from . import run as R

import numpy as np
import pandas as pd

A, Z = 19.8e6, 21.6e6


def day(job):
    tk, date = job
    try:
        S = R.strat(); ctx, mk, st = R.load(tk, date); ok = S.eligible(ctx) & (ctx.g >= A) & (ctx.g < Z); j = np.flatnonzero(ok); rows = []
        if j.size:
            sell = S.selling(ctx)
            def first(i):
                h = np.flatnonzero(sell[i + 1:i + R.KN]); return int(h[0]) + 1 if h.size else R.KN
            rng = np.random.default_rng([9, zlib.crc32(f"{tk}{date}".encode())]); E = {w: [i for i in S.entries(ctx, w) if A <= ctx.g[i] < Z] for w in R.WS}; pts = [(0, int(x), -1) for x in rng.choice(j, min(20, j.size), replace=False)]
            for w in R.WS:
                pts += [(w, i, -1) for i in E[w]]
                for i in E[w]:
                    q = j[j >= i + 72]; pts += [(-w, int(x), i) for x in (rng.choice(q, 10) if q.size else [])]
            u = sorted({p[1] for p in pts}); k = [first(i) for i in u]; T = R.play(ctx, mk, st, u, k, "bid"); T = {i: t for (i, _), t in T.items()}
            rows = [dict(ticker=tk, date=date, kind=a, i=i, ref=r, gross=T[i]["gross_bp"], net=T[i]["net_bp"]) for a, i, r in pts if i in T]
        from Terminal.replay_terminal.backtest import jobs as J
        J._loader(None).app._isrc.clear(); return rows, None
    except Exception as ex:                                                  # noqa: BLE001
        return [], f"{tk} {date} {ex!r}"


def main():
    with ProcessPoolExecutor(int(sys.argv[1]) if len(sys.argv) > 1 else 6, initializer=R.X._init) as ex:
        res = list(ex.map(day, R.X.events("2023"), chunksize=4))
    d = pd.DataFrame([r for a, _ in res for r in a]); bad = [b for _, b in res if b]; d["p"] = np.where(d.date <= R.CFG["data"]["develop"][1], "H1", "H2"); out = {"failed": len(bad)}; print("failed", bad[:2])
    f = lambda v: [float(v[0]), *map(float, np.nanquantile(v[1:], [.025, .975]))]; F = lambda v: "{:6.1f} [{:6.1f},{:6.1f}]".format(*v)
    for w in R.WS:
        for p in ("H1", "H2"):
            e = d[d.p == p]; T = np.sort(e.ticker.unique()); W = np.random.default_rng(5).multinomial(len(T), np.ones(len(T)) / len(T), 2000).astype(float); W = np.vstack([np.ones(len(T)), W])
            def m(x, v="gross", wt=None):
                c = np.searchsorted(T, x.ticker); wt = np.ones(len(x)) if wt is None else wt; return (W @ np.bincount(c, x[v] * wt, len(T))) / (W @ np.bincount(c, wt, len(T)))
            r = e[e.kind == w]; n = r.groupby(["ticker", "date"]).size(); z = e[e.kind == 0]; cnt = z.groupby(["ticker", "date"]).i.transform("size").to_numpy(); on = z.set_index(["ticker", "date"]).index.map(n).to_numpy(float); s = np.isfinite(on)
            a = e[e.kind == -w].groupby(["ticker", "date", "ref"]).gross.mean().rename("g").reset_index(); y = r.merge(a, left_on=["ticker", "date", "i"], right_on=["ticker", "date", "ref"]); y["dif"] = y.gross - y.g
            o = {"n": len(r), "tickers": int(r.ticker.nunique()), "rule": f(m(r)), "rule_net": f(m(r, "net")), "all_days": f(m(z, wt=1 / cnt)), "vs_all_days": f(m(r) - m(z, wt=1 / cnt)), "same_days": f(m(z[s], wt=on[s] / cnt[s])), "vs_same_days": f(m(r) - m(z[s], wt=on[s] / cnt[s])), "vs_after": f(m(y, "dif")), "n_after": len(y)}
            out[f"{w}s {p}"] = o; print(f"{w}s {p} n {o['n']} {o['tickers']} rule {F(o['rule'])} net {F(o['rule_net'])} | all days {F(o['all_days'])} edge {F(o['vs_all_days'])} | same days {F(o['same_days'])} edge {F(o['vs_same_days'])} | after: edge {F(o['vs_after'])} n {o['n_after']}")
    json.dump(out, open(R.RES / "open_check_2023.json", "w"), indent=0)


if __name__ == "__main__":
    main()
