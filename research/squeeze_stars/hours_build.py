"""PLAN_hours.md: event day + next 3 sessions as one 3,840-minute row per stock-day, splits undone.  hours_build.py DIR -> DIR/hours.npz, DIR/hours.parquet, DIR/hours_pre.parquet"""
import sys, glob, json, time, zoneinfo, datetime as dt, numpy as np, pandas as pd, duckdb, exchange_calendars as xc
D = sys.argv[1]; R = "E:/Trading Research/data/"; t0 = time.time(); np.seterr(all="ignore"); ev = pd.read_parquet(D + "/ev2.parquet"); key = {(t, str(d)[:10]): i for i, t, d in zip(ev.i, ev.ticker, ev.d)}
J = pd.concat([pd.read_csv(f"{D}/join_{m}.csv", keep_default_na=False) for m in ("dev", "read")]); Sg = pd.concat([pd.read_csv(f"results/squeeze_stars/reentry_returns_{m}.csv", keep_default_na=False) for m in ("dev", "read")])
Z = np.load(D + "/bars.npz"); A0 = {k: Z[k] for k in ("HI", "LO", "FP", "LP", "VO", "SP")}; C = pd.DataFrame(A0["LP"][:, :326]).ffill(axis=1).values; usd = np.nancumsum(np.nan_to_num((A0["HI"][:, :326] + A0["LO"][:, :326] + A0["LP"][:, :326]) / 3 * A0["VO"][:, :326]), 1)
pre = ((np.nanmax(np.where(np.isfinite(C), C, 0)[:, 180:], 1) >= 1.5 * ev.pc.values) & (usd[:, -1] >= 2e6)); need = {key[k] for k in zip(J.ticker, J.date)} | {key[k] for k in zip(Sg.ticker, Sg.date)}; join = {key[(t, d)]: m for t, d, m in zip(J.ticker, J.date, J.join_minute)}
ses = xc.get_calendar("XNYS", start="2019-06-01", end="2025-02-01").sessions.tz_localize(None); E = ev[ev.i.isin(need | set(np.flatnonzero(pre)))].copy(); E["j3"] = [ses[ses.get_loc(d) + 3] for d in E.d]; n0 = len(E); E = E[E.j3 < "2025-01-01"].reset_index(drop=True); E["r"] = np.arange(len(E)); E["join"] = E.i.map(join); E["pre"] = pre[E.i.values]; N = len(E); print("stock-days", N, "dropped, window reaches 2025:", n0 - N, "pre-market candidates", int(E.pre.sum()))
B = {k: np.full((N, 3840), np.nan, np.float32) for k in ("HI", "LO", "FP", "LP", "VO")}; SPR = A0["SP"][E.i.values].copy()
for k in B: B[k][:, :960] = A0[k][E.i.values]
del A0, Z; c = duckdb.connect(R + "duckdb/main.duckdb", read_only=True); c.execute("set threads=4; set memory_limit='2500MB'"); c.register("e", E.loc[E.in_scope, ["ticker", "d", "r"]])
q = c.execute("""select e.r, session_offset*960+minute_index t, high, low, first_price f, last_price l, volume::double v from event_minute_bars_v2 b join e on b.ticker=e.ticker and cast(b.event_date_canonical as date)=cast(e.d as date) where session_offset between 1 and 3""").df()
for k, col in zip(("HI", "LO", "FP", "LP", "VO"), ("high", "low", "f", "l", "v")): B[k][q.r, q.t] = q[col]
ET = zoneinfo.ZoneInfo("America/New_York")
for r in E[~E.in_scope].itertuples():
    p = [x.replace(chr(92), "/") for x in glob.glob(R + f"filtered/{r.ticker}_{str(r.d)[:10]}_*/trades*.parquet")]; s0 = ses.get_loc(r.d)
    for k in (1, 2, 3):
        o = int(dt.datetime.combine(ses[s0 + k].date(), dt.time(4), ET).timestamp()) * 10**9; w = duckdb.sql(f"select (sip_timestamp-{o})//60000000000 m, max(price) h, min(price) l, arg_min(price,sip_timestamp) f, arg_max(price,sip_timestamp) e, sum(size) v from read_parquet({p}, union_by_name=true) where sip_timestamp>={o} and sip_timestamp<{o}+960*60000000000 group by 1").df(); t = (960 * k + w.m).astype(int)
        for kk, col in zip(("HI", "LO", "FP", "LP", "VO"), "hlfev"): B[kk][r.r, t] = w[col]
f = pd.read_parquet(R + "fundamentals/event_fundamentals.parquet", columns=["ticker", "cik"]).dropna().drop_duplicates("ticker").set_index("ticker").cik; ns = nc = 0
for r in E.itertuples():
    if r.ticker not in f.index: nc += 1; continue
    try: x = json.load(open(glob.glob(R + f"raw/fundamentals/massive/*/splits/{str(int(f[r.ticker])).zfill(10)}.json")[0]))
    except (IndexError, OSError): nc += 1; continue
    for u in x:
        e = pd.Timestamp(u["execution_date"])
        if r.d < e <= r.j3 and u.get("ticker", r.ticker) == r.ticker:
            a = 960 * (ses.get_loc(e) - ses.get_loc(r.d)); z = float(u["split_to"]) / float(u["split_from"]); ns += 1; print("split undone", r.ticker, str(r.d)[:10], str(e)[:10], u["split_from"], "to", u["split_to"])
            for k in ("HI", "LO", "FP", "LP"): B[k][r.r, a:] *= z
            B["VO"][r.r, a:] /= z
L = pd.DataFrame(B["LP"]).ffill(axis=1).values; J_ = np.array([[abs(np.log(B["FP"][r, 960 * k + 330:960 * k + 720][np.isfinite(B["FP"][r, 960 * k + 330:960 * k + 720])][:1].sum() / L[r, 960 * (k - 1) + 719])) if np.isfinite(B["FP"][r, 960 * k + 330:960 * k + 720]).any() else 0 for k in (1, 2, 3)] for r in range(N)])
for k in (1, 2, 3): E[f"jump{k}"] = J_[:, k - 1] >= np.log(1.8)
print("splits undone", ns, "stocks without a split record file", nc, "overnight jumps flagged", {k: int(E[f"jump{k}"].sum()) for k in (1, 2, 3)}, "no bars at all on a later day", [int((~np.isfinite(B["LP"][:, 960 * k:960 * k + 960])).all(1).sum()) for k in (1, 2, 3)])
np.savez(D + "/hours.npz", SP=SPR, **B); E.to_parquet(D + "/hours.parquet")
# how much the archive's rule flatters event-day mornings: the same pre-market breakouts on the next 3 sessions, whatever that day then did in regular hours
c.unregister("e"); c.register("e", ev.loc[ev.in_scope & (ev.d < "2024-12-26"), ["ticker", "d", "i"]])
c.execute("""create temp table dy as select e.i, session_offset k, max(high) filter (minute_index between 330 and 719) rh, arg_max(last_price, minute_index) filter (minute_index between 330 and 719) cl, max(high) filter (minute_index between 180 and 325) ph,
 sum(vwap*volume::double) filter (minute_index<=325) usd from event_minute_bars_v2 b join e on b.ticker=e.ticker and cast(b.event_date_canonical as date)=cast(e.d as date) where session_offset between -1 and 3 group by 1,2""")
w = c.execute("""with x as (select a.i, a.k, a.rh, p.cl pc from dy a join dy p on a.i=p.i and a.k=p.k+1 where a.ph>=1.5*p.cl and a.usd>=2e6 and a.k between 0 and 3)
 select x.i, x.k, x.rh, x.pc, minute_index m, high h, low l, first_price f, last_price e, vwap*volume::double usd from event_minute_bars_v2 b join e on b.ticker=e.ticker and cast(b.event_date_canonical as date)=cast(e.d as date) join x on x.i=e.i and b.session_offset=x.k where minute_index<=715 order by 1,2,5""").df(); w.to_parquet(D + "/hours_pre.parquet")
print("mornings up 50% with $2M:", w.drop_duplicates(["i", "k"]).groupby("k").size().to_dict(), "| done", round(time.time() - t0), "s")
