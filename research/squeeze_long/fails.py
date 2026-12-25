"""Runs PLAN_fails.md: SEC fails-to-deliver balances against the overnight before the close-out deadline."""
import sys, zipfile, glob, io
import numpy as np, pandas as pd, exchange_calendars as xc
T = pd.read_parquet("C:/Users/Cooper Leeming/AppData/Local/Temp/claude/s/817902563867/scratchpad/settle.parquet")   # from settlement.py
SRC = sys.argv[1] if len(sys.argv) > 1 else r"E:/Trading Research/data/raw/sec_fails"; L = []; badrows = 0
for p in sorted(glob.glob(SRC + "/cnsfails*.zip")):
    with zipfile.ZipFile(p) as z: raw = z.read(z.namelist()[0]).decode("latin-1").splitlines()
    k = [r.split("|") for r in raw[1:]]; g = [(r[0], r[2], r[3], r[-1]) for r in k if len(r) >= 6 and r[0].isdigit()]; badrows += len(k) - len(g)
    x = pd.DataFrame(g, columns=["s", "sym", "q", "px"]); x["half"] = p[-11:-4]; L.append(x)
F = pd.concat(L); F["s"] = pd.to_datetime(F.s, format="%Y%m%d"); F["q"] = pd.to_numeric(F.q, errors="coerce"); F["px"] = pd.to_numeric(F.px, errors="coerce"); F["sym"] = F.sym.str.replace(r"[. /-]", "", regex=True)
F = F[F.s < "2025-01-01"].groupby(["sym", "s"], as_index=False).agg(q=("q", "sum"), px=("px", "max"), half=("half", "first")); days = np.sort(F.s.unique())
print("fail rows", len(F), "symbols", F.sym.nunique(), "settlement dates", len(days), "non-data lines", badrows, str(days[0])[:10], str(days[-1])[:10])
ses = xc.get_calendar("XNYS", start="2019-12-01", end="2025-02-01").sessions.tz_localize(None); pos = pd.Series(np.arange(len(ses)), ses)
T["sym"] = T.ticker.str.replace(".", "", regex=False); post = (T.per == "after").values; i = pos.reindex(T.d).values; S = np.where(post, 1, 2)
T["S"], T["S0"] = ses[(i + S).astype(int)], ses[(i + S - 1).astype(int)]
for c_, k in (("qS", "S"), ("q0", "S0")):
    m = T[["sym", k]].merge(F[["sym", "s", "q", "px"]], left_on=["sym", k], right_on=["sym", "s"], how="left"); T[c_] = m.q.values; T["p" + c_] = m.px.values
cal = T.S.isin(days) & T.S0.isin(days); ref = np.where(post, T.c550, T.c551); r = T.pqS / ref; mism = T.qS.notna() & ~(r.between(.67, 1.5)) & T.pqS.notna()
print("events", len(T), "| settlement dates not both on file", int((~cal).sum()), "| price mismatch", int(mism.sum()), "of", int(T.qS.notna().sum()), "| median price ratio", round(r.median(), 3))
T = T[cal & ~mism].copy(); post = (T.per == "after").values; T["q0"], T["qS"] = T.q0.fillna(0), T.qS.fillna(0); T["new"] = (T.qS - T.q0).clip(lower=0) / T.vol
T["prev"] = np.where(post, T.ON1, T.ON2); T["pvx"] = np.where(post, T.x1, T.x2); T["h1"] = np.where(post, T.H12, T.H13); T["era"] = np.where(T.d < "2023-01-01", "2020-22", "2023-24")
cut = T[(T.new > 0) & (T.era == "2020-22")].new.quantile([1/3, 2/3]).values; T["g"] = np.select([T.new <= 0, T.new <= cut[0], T.new <= cut[1]], ["none", "lo", "mid"], "hi"); print("new-fails cuts, share of event-day volume", cut)
def ci(a, b, reps=1000):   # difference of means, tickers resampled together
    g = pd.concat([pd.DataFrame(dict(t=a[1], x=a[0], n=1., y=0., m=0.)), pd.DataFrame(dict(t=b[1], x=0., n=0., y=b[0], m=1.))]).groupby("t").sum().values
    j = np.random.default_rng(1).integers(0, len(g), (reps, len(g))); q = g[j].sum(1); return np.percentile(q[:, 0] / q[:, 1] - q[:, 2] / q[:, 3], [2.5, 97.5]).round()
def mci(v, t): g = pd.DataFrame(dict(x=v, n=1., t=t)).groupby("t").sum().values; q = g[np.random.default_rng(1).integers(0, len(g), (600, len(g)))].sum(1); return np.percentile(q[:, 0] / q[:, 1], [2.5, 97.5]).round()
R = []
for era in ("2020-22", "2023-24"):
    for g in ("none", "lo", "mid", "hi"):
        for nm, x, fl in (("deadline night", "due", "dx"), ("night before S", "prev", "pvx"), ("first hour after", "h1", "dx")):
            u = T[(T.era == era) & (T.g == g)]; al = u[x].dropna(); u = u[~u[fl]].dropna(subset=[x]); lo, hi = mci(u[x].values, u.ticker.values)
            R.append(dict(era=era, fails=g, win=nm, n=len(u), tickers=u.ticker.nunique(), mean=u[x].mean(), lo=lo, hi=hi, median=u[x].median(), p95=u[x].quantile(.95), untrimmed=al.mean()))
R = pd.DataFrame(R); R.to_csv("results/squeeze_long/fails_grid.csv", index=False); pd.set_option("display.width", 200); fm = lambda v: f"{v:.2f}" if abs(v) < 1.01 else f"{v:.0f}"; print(R.to_string(float_format=fm))
print("\nA. top third minus no new fails")
for era in ("2020-22", "2023-24"):
    for nm, x, fl in (("deadline night", "due", "dx"), ("night before S", "prev", "pvx")):
        u = T[(T.era == era) & ~T[fl]].dropna(subset=[x]); a, b = u[u.g == "hi"], u[u.g == "none"]; print(era, nm, round(a[x].mean() - b[x].mean()), ci((a[x].values, a.ticker.values), (b[x].values, b.ticker.values)), "n", len(a), len(b))
    u = T[(T.era == era) & ~T.dx].dropna(subset=["due"]).reset_index(drop=True); real = u.due[u.g == "hi"].mean() - u.due[u.g == "none"].mean(); rng = np.random.default_rng(0); grp = list(u.groupby(u.d.dt.to_period("M")).indices.values()); sh = []; gv = u.g.values; dv = u.due.values
    for _ in range(1000):
        s = gv.copy()
        for ix in grp: s[ix] = gv[rng.permutation(ix)]
        sh.append(dv[s == "hi"].mean() - dv[s == "none"].mean())
    print("   shuffled within month: share below real", np.mean(np.array(sh) < real))
# B: last balance already published by T0 (30 days after the half-month ends)
H = F.groupby("half").s.max(); pub = pd.Series({h: (pd.Timestamp(f"{h[:4]}-{h[4:6]}-15") if h[-1] == "a" else pd.Timestamp(f"{h[:4]}-{h[4:6]}-01") + pd.offsets.MonthEnd(0)) + pd.Timedelta(days=30) for h in H.index}).sort_values()
j = np.searchsorted(pub.values, T.d.values, "right") - 1; T = T[j >= 0].copy(); T["asof"] = H.loc[pub.index[j[j >= 0]]].values
T["old"] = T[["sym", "asof"]].merge(F[["sym", "s", "q"]], left_on=["sym", "asof"], right_on=["sym", "s"], how="left").q.fillna(0).values / T.so; T = T[T.so.notna()]
c2 = T[(T.old > 0) & (T.era == "2020-22")].old.quantile([1/3, 2/3]).values; T["o"] = np.select([T.old <= 0, T.old <= c2[0], T.old <= c2[1]], ["none", "lo", "mid"], "hi"); B = []
for era in ("2020-22", "2023-24"):
    for g in ("none", "lo", "mid", "hi"):
        u = T[(T.era == era) & (T.o == g) & ~T.dx].dropna(subset=["due"]); lo, hi = mci(u.due.values, u.ticker.values); B.append(dict(era=era, published=g, n=len(u), tickers=u.ticker.nunique(), gross=u.due.mean(), lo=lo, hi=hi, median=u.due.median(), net=u.net.mean()))
B = pd.DataFrame(B); B.to_csv("results/squeeze_long/fails_published.csv", index=False); print("\nB. already published fails / shares outstanding, cuts", c2); print(B.to_string(float_format=fm))
