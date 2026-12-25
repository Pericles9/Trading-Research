"""Every star of PLAN.md at every eligible minute, from what was known at that minute. Reads the arrays of research/squeeze_long/build.py."""
import sys, os, glob, json, zoneinfo, datetime as dt, time
sys.path.insert(0, os.getcwd())
import duckdb, numpy as np, pandas as pd, exchange_calendars as xc
np.seterr(all="ignore"); D = sys.argv[1]; t0 = time.time(); R = "E:/Trading Research/data/"
ev = pd.read_parquet(D + "/ev.parquet")[["ticker", "d", "mom", "in_scope", "i", "pc", "flag_cross_session_extreme"]]; Z = np.load(D + "/bars.npz"); HI, LO, FP, LP, VO, SP = (Z[k] for k in ("HI", "LO", "FP", "LP", "VO", "SP")); N = len(ev)
c = duckdb.connect(R + "duckdb/main.duckdb", read_only=True); c.execute("set threads=8"); c.register("ev", ev[ev.in_scope])
b = c.execute("""select ev.i, minute_index m, first_trade_ts f, last_trade_ts l from event_minute_bars_v2 b join ev on b.ticker=ev.ticker and cast(b.event_date_canonical as date)=cast(ev.d as date)
  where session_offset=0 and minute_index between 320 and 720 order by 1,2""").df()
day = c.execute("""select ev.i, session_offset k, sum(volume)::double v, min(low) filter (minute_index between 330 and 719) lo, arg_max(last_price, minute_index) filter (minute_index between 330 and 719) cl
  from event_minute_bars_v2 b join ev on b.ticker=ev.ticker and cast(b.event_date_canonical as date)=cast(ev.d as date) where session_offset between -3 and -1 group by 1,2""").df()
# the added extreme days, from their own tick files
ET = zoneinfo.ZoneInfo("America/New_York"); xb, xd = [], []; ses = xc.get_calendar("XNYS", start="2019-06-01", end="2025-02-01").sessions.tz_localize(None)
for r in ev[~ev.in_scope].itertuples():
    p = glob.glob(R + f"filtered/{r.ticker}_{str(r.d)[:10]}_*/trades*.parquet"); q = duckdb.sql(f"select sip_timestamp::bigint t, price::double p, size::double v from read_parquet({[x.replace(chr(92), '/') for x in p]}, union_by_name=true) order by 1").df(); s0 = ses.get_loc(r.d)
    for k in range(-3, 1):
        o = int(dt.datetime.combine(ses[s0 + k].date(), dt.time(4), ET).timestamp()) * 10**9; w = q[(q.t >= o) & (q.t < o + 960 * 60 * 10**9)]; m = (w.t - o) // (60 * 10**9); rt = w[(m >= 330) & (m < 720)]
        if k < 0 and len(w): xd.append((r.i, k, w.v.sum(), rt.p.min(), rt.p.iloc[-1] if len(rt) else np.nan))
        if k == 0: g = w.t.groupby(m).agg(["min", "max"]); g = g[(g.index >= 320) & (g.index <= 720)]; xb.append(pd.DataFrame(dict(i=r.i, m=g.index, f=g["min"].values, l=g["max"].values)))
b = pd.concat([b, *xb]).sort_values(["i", "m"], ignore_index=True); day = pd.concat([day, pd.DataFrame(xd, columns=["i", "k", "v", "lo", "cl"])]); print("tapes", round(time.time() - t0), "s")
ev["pc_est"] = ev.pc.isna() & ~ev.in_scope; rh = np.nanmax(np.where(np.isfinite(HI[:, 330:720]), HI[:, 330:720], 0), 1); ev.loc[ev.pc_est, "pc"] = (rh / (1 + ev.mom / 100))[ev.pc_est]
P = day.pivot(index="i", columns="k"); ev["v3"] = ev.i.map(P["v"].mean(axis=1)); ev["ssr1"] = ev.i.map(P["lo"][-1] <= .9 * P["cl"][-2]).fillna(False).astype(bool)
# pauses: a silence of k x 300 s (-1 to +8 s) in regular hours in a stock trading in at least 5 of the 10 minutes before
g = b.groupby("i"); pl, pm = g.l.shift(1), g.m.shift(1); s = (b.f - pl) / 1e9; k = np.round(s / 300); C = pd.DataFrame(LP).ffill(axis=1).values; TR = np.isfinite(LP); ct = np.cumsum(TR, 1)
h = b[(k >= 1) & (k <= 12) & ((s - 300 * k).between(-1, 8)) & (pm >= 330) & (b.m < 720)].assign(pm=pm); i, a, z = h.i.values.astype(int), h.pm.values.astype(int), h.m.values.astype(int)
act = ct[i, a] - ct[i, a - 10] >= 5; i, a, z = i[act], a[act], z[act]; up = C[i, a] > C[i, a - 5]; reup = FP[i, z] > C[i, a]
nup = np.zeros((N, 960), np.int16); np.add.at(nup, (i[up], z[up]), 1); nup = np.cumsum(nup, 1); lastre = np.full((N, 960), np.nan, np.float32); lastre[i, z] = reup; lastre = pd.DataFrame(lastre).ffill(axis=1).values
pd.DataFrame(dict(i=i, a=a, z=z, up=up, reup=reup)).to_parquet(D + "/pauses.parquet"); print("pauses", len(i), "in", len(np.unique(i)), "events, up", int(up.sum()))
# structure
f = pd.read_parquet(R + "fundamentals/event_fundamentals.parquet"); f["d"] = pd.to_datetime(f.event_id.str.extract(r"_(\d{4}-\d{2}-\d{2})_")[0]); f = f.drop_duplicates(["ticker", "d"]); cik = f.dropna(subset=["cik"]).drop_duplicates("ticker").set_index("ticker").cik
adj = lambda v, asof: np.where((f.spl_last_split_ns.astype(float) > asof.astype(float)) & f.spl_last_split_ratio.notna(), v.astype(float) * f.spl_last_split_ratio.astype(float), v.astype(float))
f["so"] = adj(f.shs_shares_outstanding, f.shs_asof_ns); f["si"] = adj(f.si_shares_short, pd.to_datetime(f.si_settlement_date).astype("datetime64[ns]").astype("int64")); f["fil"] = f.flg_n_filings_24h.astype(float); f["dil"] = f.flg_dilution_form_before_t0.astype(float)
ev = ev.merge(f[["ticker", "d", "so", "si", "fil", "dil"]], on=["ticker", "d"], how="left"); fr = R + "raw/fundamentals/"; DIL = ("S-1", "S-3", "F-1", "F-3", "424B")
for r in ev[~ev.in_scope].itertuples():   # same sources, read directly; only filings accepted before 09:30 of the day
    if r.ticker not in cik.index: continue
    k = str(int(cik[r.ticker])).zfill(10); lim = pd.Timestamp(r.d) + pd.Timedelta(hours=9.5)
    try:
        z_ = json.load(open(fr + f"sec/2026-09-12/submissions/{k}.json", encoding="utf8"))["filings"]["recent"]; ac = pd.to_datetime(pd.Series(z_["acceptanceDateTime"]), utc=True).dt.tz_convert(ET).dt.tz_localize(None); fm = pd.Series(z_["form"])
        if ac.min() < lim: ev.loc[r.Index, "fil"] = ((ac < lim) & (ac >= lim - pd.Timedelta(hours=24))).sum(); ev.loc[r.Index, "dil"] = float(fm[(ac < lim) & (ac >= lim - pd.Timedelta(days=30))].str.startswith(DIL).any())
    except (OSError, KeyError): pass
    spl = []; 
    try: spl = [(pd.Timestamp(x["execution_date"]), x["split_to"] / x["split_from"]) for x in json.load(open(fr + f"massive/2026-09-12/splits/{k}.json"))]
    except (OSError, KeyError): pass
    fac = lambda a_: float(np.prod([q for e, q in spl if a_ < e <= r.d]) if spl else 1)
    try:
        x = [u for v in json.load(open(fr + f"sec/2026-09-12/companyfacts/{k}.json"))["facts"]["dei"]["EntityCommonStockSharesOutstanding"]["units"].values() for u in v if u["filed"] < str(r.d)[:10]]
        if x: u = max(x, key=lambda u: (u["filed"], u["end"])); ev.loc[r.Index, "so"] = u["val"] * fac(pd.Timestamp(u["end"]))
    except (OSError, KeyError): pass
    try:
        x = [u for u in json.load(open(fr + f"massive/2026-09-12/short_interest/{k}.json")) if pd.Timestamp(u["settlement_date"]) + pd.Timedelta(days=14) < r.d]
        if x: u = max(x, key=lambda u: u["settlement_date"]); ev.loc[r.Index, "si"] = u["short_interest"] * fac(pd.Timestamp(u["settlement_date"]))
    except (OSError, KeyError): pass
ev.loc[ev.so < 1e4, "so"] = np.nan; F = []
import zipfile
for p in sorted(glob.glob(R + "raw/sec_fails/cnsfails*.zip")):   # last balance of each half-month, public 30 days after it ends
    with zipfile.ZipFile(p) as z_: x = [q.split("|") for q in z_.read(z_.namelist()[0]).decode("latin-1").splitlines()[1:]]
    x = pd.DataFrame([(q[0], q[2].replace(".", ""), q[3]) for q in x if len(q) >= 6 and q[0].isdigit()], columns=["s", "sym", "q"]); x = x[x.s == x.s.max()]; hf = p[-11:-4]
    e = pd.Timestamp(f"{hf[:4]}-{hf[4:6]}-15") if hf[-1] == "a" else pd.Timestamp(f"{hf[:4]}-{hf[4:6]}-01") + pd.offsets.MonthEnd(0); x["pub"] = e + pd.Timedelta(days=30); F.append(x)
F = pd.concat(F); F["q"] = pd.to_numeric(F.q, errors="coerce"); F = F.groupby(["pub", "sym"]).q.sum(); pubs = np.sort(F.index.get_level_values(0).unique()); j = np.searchsorted(pubs, ev.d.values, "right") - 1
ev["ftd"] = [F.get((pd.Timestamp(pubs[a_]), t.replace(".", "")), 0.) if a_ >= 0 else np.nan for a_, t in zip(j, ev.ticker)]
# market and history
gain = C / ev.pc.values[:, None] - 1; RHm = np.where(np.isfinite(HI), HI, -1); RHm[:, :330] = -1; RHm = np.maximum.accumulate(RHm, 1); dbl = RHm[:, 719] / ev.pc.values >= 2
dd = ev.d.values; ud = np.unique(dd); nd = pd.Series(dbl).groupby(dd).sum(); sn = pd.Series(np.arange(len(ses)), ses); daily = nd.reindex(ses).fillna(0); roll = daily.rolling(5).sum().shift(1); ev["hot5"] = roll.reindex(ev.d).values
up50 = (gain >= .5); n50 = np.zeros((N, 960), np.int16)
for ix in pd.Series(np.arange(N)).groupby(dd).indices.values(): n50[ix] = up50[ix].sum(0)[None, :] - up50[ix]
hist = {}; ev["serial"] = 0.
for r in ev[dbl].itertuples(): hist.setdefault(r.ticker, []).append(r.d)
ev["serial"] = [float(any(0 < (d - q).days <= 180 for q in hist.get(t, []))) for t, d in zip(ev.ticker, ev.d)]
# minute stars
typ = np.where(TR, (HI + LO + LP) / 3, 0); vo = np.where(TR, VO, 0); cu, cv = np.cumsum(typ * vo, 1), np.cumsum(vo, 1); op = np.array([r[np.isfinite(r)][0] if np.isfinite(r).any() else np.nan for r in FP[:, 330:720]])
ok = TR & (C >= 1) & (cu >= 2e6) & (RHm / ev.pc.values[:, None] >= 1.3); ok[:, :334] = False; ok[:, 661:] = False; I, M = np.nonzero(ok); print("eligible minutes", len(I), "events", len(np.unique(I)))
DH = np.fmax.accumulate(HI, 1); last = np.zeros(N, int); hh = np.full(N, -1.); br = np.full((N, 960), -99)   # minute of the latest rested new high
for m in range(960):
    n_ = TR[:, m] & (HI[:, m] > hh); r_ = n_ & (m - last >= 20) & (C[:, m] > hh); br[:, m] = np.where(r_, m, br[:, m - 1] if m else -99); hh = np.where(n_, HI[:, m], hh); last = np.where(n_, m, last)
SPd = pd.DataFrame(SP); s10 = SPd.T.rolling(10, min_periods=3).median().T.values; s30 = SPd.T.rolling(30, min_periods=5).median().T.values
under = np.zeros(len(I), np.float32)
for e, ix in pd.Series(np.arange(len(I))).groupby(I).indices.items(): under[ix] = [vo[e, :m + 1][typ[e, :m + 1] < C[e, m]].sum() for m in M[ix]]
g_ = lambda a: ev[a].astype(float).values[I]; v10 = cv[I, M] - cv[I, M - 10]
X = pd.DataFrame(dict(i=I, m=M, so=g_("so"), sir=g_("si") / g_("so"), ftd=g_("ftd") / g_("so"), pain=under / cv[I, M], ssr=(ev.ssr1.values[I] | (np.fmin.accumulate(np.where(np.arange(960) < 330, np.nan, LO), 1)[I, M] <= .9 * g_("pc"))).astype(float),
    fil=g_("fil"), dil=g_("dil"), turn=cv[I, M] / g_("so"), rvol=cv[I, M] / g_("v3"), usd10=cu[I, M] - cu[I, M - 10], accel=(v10 / 10) / ((cv[I, M - 10] - cv[I, M - 40]) / 30), gain=gain[I, M], dist=C[I, M] / DH[I, M] - 1,
    vwap=C[I, M] / (cu[I, M] / cv[I, M]) - 1, gopen=C[I, M] / op[I] - 1, rest=np.minimum(M - br[I, M], 999), nup=nup[I, M], reup=lastre[I, M], spread=s10[I, M], tight=s10[I, M] / s30[I, M - 10], n50=n50[I, M], hot5=g_("hot5"), price=C[I, M], serial=g_("serial"))).replace([np.inf, -np.inf], np.nan)
X.loc[X.reup.isna(), "reup"] = 0; X.astype({k: np.float32 for k in X.columns[2:]}).to_parquet(D + "/stars.parquet"); ev.to_parquet(D + "/ev2.parquet"); print("done", round(time.time() - t0), "s"); print("known share"); print(X.notna().mean().round(2).to_dict()); print("added days, known:", ev[~ev.in_scope][["so", "si", "fil", "dil", "ftd", "v3"]].notna().sum().to_dict())
