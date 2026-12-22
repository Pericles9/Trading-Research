"""Cost breakdown for the price test (descriptive, added after the dev run): spread and fee per name at fading quiet moments, basket arm, 30-minute hold."""
import numpy as np, pandas as pd, duckdb, json
import run as R, price as Pz
K = Pz.K; Z = np.load(R.ART / "price_panel.npz"); mid, sp, qual = Z["mid"], Z["sp"], Z["qual"]
c = duckdb.connect(r"E:\Trading Research\data\duckdb\main.duckdb", read_only=True)
print("units: spread_dollars/mid*1e4 against tw_spread_bp, ratio quantiles", c.sql("select quantile_cont(tw_spread_dollars/tw_mid*1e4/tw_spread_bp,[.05,.5,.95]) from event_quote_metrics_v1 where tw_spread_bp>0 and tw_mid>0 and segment='rth' and event_date<date '2025-01-01'").fetchone())
P = pd.read_parquet(R.ART / "names.parquet"); D = np.load(R.ART / "dollars.npy", mmap_mode="r"); M = R.label(pd.read_parquet(R.ART / "a1_moments.parquet"))
M = M[M.quiet & ~M.halt & (M.seg == "regular") & (M.t <= 680) & (M.pool == "fading")]; G = {d: g.index.to_numpy() for d, g in P.groupby("event_date_canonical")}; o = []
for r in M.itertuples():
    ix = G[r.date]; pre = np.asarray(D[ix[0]:ix[-1] + 1, r.t - 40:r.t - 10]).mean(1); e = r.t + 1; x = min(e + 30, 715)
    ok = (P.tau_min.to_numpy()[ix] < r.t - 40) & (ix != r.leader) & (qual[ix] < r.t) & (pre >= 5000) & np.isfinite(mid[ix, e]) & np.isfinite(mid[ix, x]); s = sp[ix, e] / mid[ix, e] * 1e4; ok &= s <= 200
    for i in ix[ok]: o.append((r.year, mid[i, e], sp[i, e] / mid[i, e] * 1e4, sp[i, x] / mid[i, x] * 1e4, 130 / mid[i, e]))
d = pd.DataFrame(o, columns=["year", "price", "entry_spread_bp", "exit_spread_bp", "fee_bp"]); d["round_trip_bp"] = (d.entry_spread_bp + d.exit_spread_bp) / 2 + d.fee_bp
for k, ys in K["slices"].items(): print(k, "n names", d.year.isin(ys).sum()); print(d[d.year.isin(ys)].drop(columns="year").describe(percentiles=[.25, .5, .75]).loc[["mean", "25%", "50%", "75%"]].round(1).to_string())
d.to_parquet(R.ART / "price_cost.parquet")
