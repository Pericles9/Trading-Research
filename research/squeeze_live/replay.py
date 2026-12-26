"""PLAN.md, both tests. `replay.py DIR bars K N` = part K of N of all 2023-24 stock-days from stored minute bars, with three short-interest versions; `replay.py DIR ticks K N` = part K of N of the 40 random
sessions from raw ticks. DIR = the arrays of research/squeeze_long/build.py and research/squeeze_stars/build.py. Writes DIR/live_{mode}_{K}.csv.
`replay.py DIR morning K N` = the bars replay on the inputs of the morning step (DIR/slow_morning.csv, from morning_check.py); `official` = the same with the exchange official close (split-adjusted) as prior close."""
import sys, os, json, glob, time, datetime as dt, zoneinfo; sys.path.insert(0, os.getcwd())
import numpy as np, pandas as pd, duckdb
from Terminal.replay_terminal.live import squeeze_score as Q
D, MODE, K, NP = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]); R = "E:/Trading Research/data/"; ET = zoneinfo.ZoneInfo("America/New_York"); t0 = time.time()
ev = pd.read_parquet(D + "/ev2.parquet"); x = pd.read_parquet(D + "/stars.parquet", columns=["i"]); ev["scored"] = ev.i.isin(x.i.unique()); del x; ev = ev[ev.d.dt.year.isin([2023, 2024])]; days = np.sort(ev.d.unique())
if MODE == "ticks": days = np.sort(np.random.default_rng(1).choice(days, 40, replace=False))
days = days[K::NP]; ev = ev[ev.d.isin(days)].reset_index(drop=True); o4 = lambda d: int(dt.datetime.combine(pd.Timestamp(d).date(), dt.time(4), ET).timestamp()) * 10**9
f = pd.read_parquet(R + "fundamentals/event_fundamentals.parquet", columns=["ticker", "cik"]).dropna().drop_duplicates("ticker").set_index("ticker").cik; J = {}
def published(t, d):   # the newest short interest settled more than 14 days before the day, adjusted for splits since
    if t not in f.index: return np.nan
    if t not in J:
        k = str(int(f[t])).zfill(10); rd = lambda s: json.load(open(R + f"raw/fundamentals/massive/2026-09-12/{s}/{k}.json"))
        try: a = [(pd.Timestamp(u["settlement_date"]), u["short_interest"]) for u in rd("short_interest") if u.get("ticker", t) == t]
        except (OSError, KeyError): a = []
        try: b = [(pd.Timestamp(u["execution_date"]), u["split_to"] / u["split_from"]) for u in rd("splits")]
        except (OSError, KeyError): b = []
        J[t] = a, b
    a, b = J[t]; a = [u for u in a if u[0] + pd.Timedelta(days=14) < d]
    if not a: return np.nan
    s, v = max(a); return v * float(np.prod([q for e, q in b if s < e <= d]) if b else 1)
ev["si_pub"] = [published(t, d) for t, d in zip(ev.ticker, ev.d)]
if MODE in ("morning", "official"):
    z = pd.read_csv(D + f"/slow_{MODE}.csv", keep_default_na=False).set_index(["ticker", "date"]).apply(pd.to_numeric, errors="coerce"); k = list(zip(ev.ticker, ev.d.dt.strftime("%Y-%m-%d"))); have = np.array([q in z.index for q in k]); z = z.reindex(k)
    for c in ("pc", "v3", "ssr1", "fil", "dil", "so", "ftd", "hot5", "serial", "si"): ev[c] = np.where(have, z[c].values, ev[c].astype(float))   # a stock-day the research never scored keeps its own: it only counts as a neighbour
class Three(Q.Model):   # the same minute scored with the short interest of the research, the published one, and none
    def score(self, X):
        who = [t for t, s in self.sc.stocks.items() if s.eligible(self.sc.minute)]; out = super().score(X); so = X[:, 0]
        if MODE in ("morning", "official"): return out
        for nm, si in (("pub", np.array([self.pub[t] for t in who])), ("none", np.nan)):
            Y = X.copy(); Y[:, 1] = si / so
            for t, v in zip(who, super().score(Y)):
                if v >= self.cut: self.first[nm].setdefault(t, (self.sc.minute, v))
        return out
slow = lambda r: Q.SlowInputs(prior_close=r.pc, shares_outstanding=r.so, short_interest=r.si, fails=r.ftd, volume_3d=r.v3, filings_24h=r.fil, offering=r.dil, ssr_carried=bool(r.ssr1), doubled_5d=r.hot5, doubled_180d=r.serial)
if MODE != "ticks":
    Z = np.load(D + "/bars.npz"); A = {k: Z[k][ev.i.values].astype(np.float64) for k in ("HI", "LO", "FP", "LP", "VO", "SP")}
    c = duckdb.connect(R + "duckdb/main.duckdb", read_only=True); c.execute("set threads=3; set memory_limit='900MB'"); e2 = ev[ev.in_scope][["ticker", "d"]].assign(j=ev.index[ev.in_scope]); c.register("e2", e2)
    b = c.execute("""select e2.j, minute_index m, first_trade_ts f, last_trade_ts l from event_minute_bars_v2 b join e2 on b.ticker=e2.ticker and cast(b.event_date_canonical as date)=cast(e2.d as date) where session_offset=0 and minute_index between 0 and 959""").df()
    T0, T1 = np.full((len(ev), 960), np.nan), np.full((len(ev), 960), np.nan); o = np.array([o4(d) for d in ev.d]); j, m = b.j.values.astype(int), b.m.values.astype(int); T0[j, m] = (b.f.values - o[j]) / 1e6; T1[j, m] = (b.l.values - o[j]) / 1e6
    for r in ev[~ev.in_scope].itertuples():
        p = [q.replace("\\", "/") for q in glob.glob(R + f"filtered/{r.ticker}_{str(r.d)[:10]}_*/trades*.parquet")]; q = duckdb.sql(f"select ((sip_timestamp::bigint - {o4(r.d)}) // 60000000000)::int m, min(sip_timestamp::bigint) f, max(sip_timestamp::bigint) l from read_parquet({p}, union_by_name=true) where sip_timestamp::bigint >= {o4(r.d)} and sip_timestamp::bigint < {o4(r.d) + 960 * 60 * 10**9} group by 1").df()
        T0[r.Index, q.m] = (q.f - o4(r.d)) / 1e6; T1[r.Index, q.m] = (q.l - o4(r.d)) / 1e6
    def bars(j): return [(Q.Bar(A["HI"][j, m], A["LO"][j, m], A["FP"][j, m], A["LP"][j, m], A["VO"][j, m], T0[j, m], T1[j, m]) if np.isfinite(A["LP"][j, m]) else None, A["SP"][j, m]) for m in range(661)]
else:
    from Terminal.replay_terminal.day_store import DayStore
    store = DayStore(max_days=1, use_disk_cache=False)
    def bars(j):
        r = ev.loc[j]; day = store.get(r.ticker, str(r.d)[:10]); a, q = day.trades.cols, day.quotes.cols; o = o4(r.d); tp = Q.Tape(); tp.tr.append(Q.Scorer._cols((a["ts"] - o) / 1e6, a["price"], a["size"]))
        if len(q.get("ts", ())): tp.qu.append(Q.Scorer._cols((q["ts"] - o) / 1e6, q["bid"], q["ask"], q["bsz"], q["asz"]))
        return [tp.close(m) for m in range(661)]
out, bad = [], []
for d, g in ev.groupby("d"):
    B = {}
    for r in g.itertuples():
        try: B[r.ticker] = bars(r.Index)
        except Exception as e: bad.append((r.ticker, str(d)[:10], repr(e)[:80])); B[r.ticker] = [(None, np.nan)] * 661
    mdl = Three(); sc = Q.Scorer({r.ticker: slow(r) for r in g.itertuples()}, mdl); mdl.sc, mdl.pub, mdl.first = sc, dict(zip(g.ticker, g.si_pub)), dict(pub={}, none={})
    for m in range(661): sc.close_bars(m, {t: b[m] for t, b in B.items()})
    for r in g.itertuples():
        q = sc.joined.get(r.ticker); p, n = mdl.first["pub"].get(r.ticker, (None, None)), mdl.first["none"].get(r.ticker, (None, None))
        out.append(dict(ticker=r.ticker, date=str(d)[:10], in_scope=r.in_scope, scored=r.scored, si=r.si, si_pub=r.si_pub, m=q and q.minute, s=q and q.score, m_pub=p[0], s_pub=p[1], m_none=n[0], best=sc.scores.get(r.ticker)))
pd.DataFrame(out).to_csv(D + f"/live_{MODE}_{K}.csv", index=False); print(MODE, K, "stock-days", len(out), "| not loaded", bad, "|", round(time.time() - t0), "s")
