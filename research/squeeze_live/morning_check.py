"""PLAN_morning.md test 1, and the inputs for test 2. `morning_check.py DIR`: the morning step for every scored stock-day of 2023-24, at the research's own moment and at 09:25, against the research's inputs."""
import sys, os, time, datetime as dt; sys.path.insert(0, os.getcwd()); t0 = time.time()
import numpy as np, pandas as pd
from Terminal.replay_terminal.live import morning as W
D = sys.argv[1]; pd.set_option("display.width", 200); ev = pd.read_parquet(D + "/ev2.parquet"); ev = ev[ev.d.dt.year.isin([2023, 2024])]; x = pd.read_parquet(D + "/stars.parquet", columns=["i"]); ev = ev[ev.i.isin(x.i.unique())].reset_index(drop=True)
A, S = W.Archive(), W.archive_sources(); ses = A._load(); f = pd.read_parquet(str(A.data / "fundamentals/event_fundamentals.parquet"), columns=["event_id", "ticker", "cik", "t0_ns"]); f["d"] = pd.to_datetime(f.event_id.str.extract(r"_(\d{4}-\d{2}-\d{2})_")[0]); f = f.drop_duplicates(["ticker", "d"]).set_index(["ticker", "d"]); print("loaded", round(time.time() - t0), "s")
out = {"t0": [], "0925": []}; days = {}; prob = {}
for r in ev.itertuples():
    d = r.d.date()
    if d not in days: b = set(A.before(d)); days[d] = A.before(d, 3), sum(q in b for _, q in A.doubles), {t for t, q in A.doubles if 0 < (d - q).days <= 180}
    back, hot, again = days[d]; k = (r.ticker, r.d); cik = f.cik.get(k) or None; cik = cik if isinstance(cik, str) else A.cik.get(r.ticker); s = ses.get((r.ticker, d), {}); kn = W.Known(cik, [W.Session(back[3 + j], *s[j]) for j in (-3, -2, -1) if j in s])
    n = dt.datetime.combine(d, W.OPEN_CHECK, W.ET); m = dt.datetime.fromtimestamp(f.t0_ns.get(k) / 1e9, W.ET) if k in f.index and r.in_scope else dt.datetime.combine(d, dt.time(9, 30), W.ET)
    for nm, at in (("t0", m), ("0925", n)):
        v, bad = W.slow_inputs(S, r.ticker, kn, at, hot, r.ticker in again); out[nm].append(dict(pc=v.prior_close, v3=v.volume_3d, ssr1=float(v.ssr_carried), fil=v.filings_24h, dil=v.offering, so=v.shares_outstanding, ftd=v.fails, hot5=v.doubled_5d, serial=v.doubled_180d, si=v.short_interest))
    for q in bad: q = q.split(" from")[0]; prob[q] = prob.get(q, 0) + 1
    out["t0"][-1]["fac"] = S.split_factor(cik, back[2], d) if cik else 1.; out["t0"][-1]["fac3"] = S.split_factor(cik, back[0], d) if cik else 1.
O = {k: pd.DataFrame(v) for k, v in out.items()}; k = ev.in_scope.values; print("stock-days", len(ev), "of which in scope", k.sum(), "| missing or stale at 09:25:", prob)
for nm in O:
    print(f"\nas of {nm}: agreement with the research, in-scope days")
    for c in ("pc", "v3", "ssr1", "fil", "dil", "so", "ftd", "hot5", "serial", "si"):
        a, b = O[nm][c][k].astype(float), ev[c][k].astype(float); same = (a.isna() & b.isna()) | ((a - b).abs() <= .001 * b.abs()); nos = same | ((O["t0"].fac3 != 1)[k] if c in ("pc", "v3", "ssr1") else False)
        print(f"  {c:7s} {100 * same.mean():6.2f}%  {'(not counting overnight splits %.2f%%)' % (100 * nos.mean()) if c in ('pc', 'v3', 'ssr1') else ''} only research {int((a.isna() & b.notna()).sum())}, only morning {int((a.notna() & b.isna()).sum())}, differ {int((~same & a.notna() & b.notna()).sum())}")
        if c != "si" and same.mean() < .995: q = ev[k][~same.values][["ticker", "d"]].assign(research=b[~same], morning=a[~same]); print(q.head(5).to_string(header=False))
print("\nsplit taking effect overnight into the day:", int((O["t0"].fac != 1).sum())); print(ev[["ticker", "d", "mom", "pc"]].assign(morning=O["t0"].pc, factor=O["t0"].fac)[O["t0"].fac != 1].head(12).to_string())
z = O["0925"].copy(); z.insert(0, "ticker", ev.ticker); z.insert(1, "date", ev.d.dt.strftime("%Y-%m-%d"))
for c in ("pc", "v3", "ssr1"): z.loc[~k, c] = ev[c][~k].astype(float)   # the added extreme days have no stored earlier sessions: the study's own
z["fac"] = O["t0"].fac; z.to_csv(D + "/slow_morning.csv", index=False); print(round(time.time() - t0), "s")
