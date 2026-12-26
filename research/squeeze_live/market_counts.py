"""PLAN_market_counts.md. `market_counts.py DIR score K N` = part K of N (writes DIR/counts_K.csv); `market_counts.py DIR report N` = the table. DIR = the replay arrays (see docs/squeeze/README.md)."""
import os
import sys
import time

sys.path.insert(0, os.getcwd())
import numpy as np
import pandas as pd

from Terminal.replay_terminal.live import squeeze_score as Q

I50, I5 = Q.FEATURES.index("n50"), Q.FEATURES.index("hot5")
NAN = float("nan")
VARIANTS = {"unchanged": (1, 0, 1), "up 50% x1.5": (1.5, 0, 1), "up 50% x2": (2, 0, 1), "up 50% x3": (3, 0, 1), "up 50% +5": (1, 5, 1), "doubled x1.5": (1, 0, 1.5), "doubled x2": (1, 0, 2), "doubled x3": (1, 0, 3),
            "both x1.5": (1.5, 0, 1.5), "both x2": (2, 0, 2), "both x3": (3, 0, 3), "both blank": (NAN, 0, NAN), "both x0.5": (.5, 0, .5)}      # up-50% count: times, plus; doubled count: times
ROOT = "E:/Trading Research/data/"


class Many(Q.Model):
    """Scores each minute under every variant and keeps the first minute each reaches the cut."""

    def score(self, X):
        who = [t for t, s in self.sc.stocks.items() if s.eligible(self.sc.minute)]
        Y = np.concatenate([X] * len(VARIANTS))
        n = len(X)
        for k, (a, b, c) in enumerate(VARIANTS.values()):
            Y[k * n:(k + 1) * n, I50] = X[:, I50] * a + b
            Y[k * n:(k + 1) * n, I5] = X[:, I5] * c
        S = super().score(Y).reshape(len(VARIANTS), n)
        for k, name in enumerate(VARIANTS):
            for i in np.flatnonzero(S[k] >= self.cut):
                self.first.setdefault((who[i], name), self.sc.minute)
        return S[0]


def score(D, K, N):
    import datetime as dt
    import glob

    import duckdb
    import zoneinfo
    t0, ET = time.time(), zoneinfo.ZoneInfo("America/New_York")
    ev = pd.read_parquet(D + "/ev2.parquet")
    ev = ev[ev.d.dt.year.isin([2023, 2024])]
    ev = ev[ev.d.isin(np.sort(ev.d.unique())[K::N])].reset_index(drop=True)
    z = pd.read_csv(D + "/slow_morning.csv", keep_default_na=False).set_index(["ticker", "date"]).apply(pd.to_numeric, errors="coerce")
    key = list(zip(ev.ticker, ev.d.dt.strftime("%Y-%m-%d")))
    have = np.array([q in z.index for q in key])
    z = z.reindex(key)
    for c in ("pc", "v3", "ssr1", "fil", "dil", "so", "ftd", "hot5", "serial", "si"):
        ev[c] = np.where(have, z[c].values, ev[c].astype(float))
    o4 = lambda d: int(dt.datetime.combine(pd.Timestamp(d).date(), dt.time(4), ET).timestamp()) * 10**9
    Z = np.load(D + "/bars.npz")
    A = {k: Z[k][ev.i.values].astype(np.float64) for k in ("HI", "LO", "FP", "LP", "VO", "SP")}
    con = duckdb.connect(ROOT + "duckdb/main.duckdb", read_only=True)
    con.execute("set threads=2; set memory_limit='800MB'")
    con.register("e2", ev[ev.in_scope][["ticker", "d"]].assign(j=ev.index[ev.in_scope]))
    b = con.execute("""select e2.j, minute_index m, first_trade_ts f, last_trade_ts l from event_minute_bars_v2 b join e2 on b.ticker = e2.ticker and cast(b.event_date_canonical as date) = cast(e2.d as date)
        where session_offset = 0 and minute_index between 0 and 959""").df()
    F, L = np.full((len(ev), 960), np.nan), np.full((len(ev), 960), np.nan)
    o, j, m = np.array([o4(d) for d in ev.d]), b.j.values.astype(int), b.m.values.astype(int)
    F[j, m], L[j, m] = (b.f.values - o[j]) / 1e6, (b.l.values - o[j]) / 1e6
    for r in ev[~ev.in_scope].itertuples():
        p = [q.replace("\\", "/") for q in glob.glob(ROOT + f"filtered/{r.ticker}_{str(r.d)[:10]}_*/trades*.parquet")]
        s = o4(r.d)
        q = duckdb.sql(f"""select ((sip_timestamp::bigint - {s}) // 60000000000)::int m, min(sip_timestamp::bigint) f, max(sip_timestamp::bigint) l from read_parquet({p}, union_by_name=true)
            where sip_timestamp::bigint >= {s} and sip_timestamp::bigint < {s + 960 * 60 * 10**9} group by 1""").df()
        F[r.Index, q.m], L[r.Index, q.m] = (q.f - s) / 1e6, (q.l - s) / 1e6
    out = []
    for d, g in ev.groupby("d"):
        mdl = Many()
        sc = Q.Scorer({r.ticker: Q.SlowInputs(prior_close=r.pc, shares_outstanding=r.so, short_interest=r.si, fails=r.ftd, volume_3d=r.v3, filings_24h=r.fil, offering=r.dil, ssr_carried=bool(r.ssr1),
                                              doubled_5d=r.hot5, doubled_180d=r.serial) for r in g.itertuples()}, mdl)
        mdl.sc, mdl.first = sc, {}
        idx = dict(zip(g.ticker, g.index))
        for m in range(661):
            sc.close_bars(m, {t: (Q.Bar(A["HI"][i, m], A["LO"][i, m], A["FP"][i, m], A["LP"][i, m], A["VO"][i, m], F[i, m], L[i, m]) if np.isfinite(A["LP"][i, m]) else None, A["SP"][i, m]) for t, i in idx.items()})
        out += [dict(ticker=t, date=str(d)[:10], variant=v, m=m) for (t, v), m in mdl.first.items()]
    pd.DataFrame(out).to_csv(D + f"/counts_{K}.csv", index=False)
    print("part", K, "stock-days", len(ev), "|", round(time.time() - t0), "s")


def report(D, N):
    J = pd.concat([pd.read_csv(D + f"/counts_{k}.csv", keep_default_na=False) for k in range(N)])
    T = pd.read_csv("Terminal/replay_terminal/studies/squeeze/data/run_bf0b3dc17699.csv", keep_default_na=False)
    live = pd.read_csv("Terminal/replay_terminal/indicators/_squeeze_watchlist_live.csv", keep_default_na=False)
    lists = {v: g.set_index(["ticker", "date"]).m.to_dict() for v, g in J.groupby("variant")}
    base, rows = lists["unchanged"], []
    ref = live.set_index(["ticker", "date"]).join_minute.to_dict()
    print("unchanged against the committed live list:", len(base), "and", len(ref), "| on one list only", len(set(base) ^ set(ref)), "| other minute", sum(base[k] != ref[k] for k in set(base) & set(ref)))
    key, sig = list(zip(T.ticker, T.date)), np.floor((T.entry_t.astype(float).values - 1000.0) / 60_000.0) - 1      # the minute whose close gave the signal
    inn = {v: np.array([k in q and q[k] <= s for k, s in zip(key, sig)]) for v, q in lists.items()}
    for v in VARIANTS:
        q, t = lists[v], T[inn[v]]
        g = t.groupby("ticker").net_bp.agg(["sum", "size"]).values
        s = g[np.random.default_rng(1).integers(0, len(g), (10000, len(g)))].sum(1)
        lo, hi = np.percentile(s[:, 0] / s[:, 1], [2.5, 97.5])
        rows.append(dict(variant=v, listed=len(q), new=len(set(q) - set(base)), gone=len(set(base) - set(q)), trades=len(t), tickers=t.ticker.nunique(), mean=t.net_bp.mean(), lo=lo, hi=hi,
                         added=int((inn[v] & ~inn["unchanged"]).sum()), lost=int((~inn[v] & inn["unchanged"]).sum()), added_sum=T.net_bp[inn[v] & ~inn["unchanged"]].sum(), lost_sum=T.net_bp[~inn[v] & inn["unchanged"]].sum()))
    print(pd.DataFrame(rows).to_string(float_format=lambda x: f"{x:.0f}"))


if __name__ == "__main__":
    if sys.argv[2] == "score":
        score(sys.argv[1], int(sys.argv[3]), int(sys.argv[4]))
    else:
        report(sys.argv[1], int(sys.argv[3]))
