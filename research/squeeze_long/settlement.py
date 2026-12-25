"""Runs PLAN_settlement_clock.md on the minute bars."""
import duckdb, numpy as np, pandas as pd
c = duckdb.connect(r"E:/Trading Research/data/duckdb/main.duckdb", read_only=True); c.execute("set threads=8")
c.execute("""create temp table ev as select ticker, cast(event_date_canonical as date) d, any_value(momentum_pct) mom from momentum_events_canonical
  where in_scope and not flag_window_calendar_bug and trades_full_window and cast(event_date_canonical as date) < date '2025-01-01' group by 1,2""")
b = c.execute("""select b.ticker, cast(event_date_canonical as date) d, session_offset k,
  arg_max(last_price, minute_index) filter (minute_index between 690 and 715) c55, arg_min(first_price, minute_index) filter (minute_index between 330 and 345) op,
  arg_max(last_price, minute_index) filter (minute_index between 360 and 390) h1
  from event_minute_bars_v2 b join ev on b.ticker=ev.ticker and cast(b.event_date_canonical as date)=ev.d where session_offset between 0 and 3 group by 1,2,3""").df()
W = b.pivot(index=["ticker", "d"], columns="k", values=["c55", "op", "h1"]); W.columns = [f"{a}{k}" for a, k in W.columns]; W = W.reset_index()
p = c.execute("""with x as (select b.ticker, ev.d, b.minute_index m, volume::double v, vwap, last_price l from event_minute_bars_v2 b join ev on b.ticker=ev.ticker
    and cast(b.event_date_canonical as date)=ev.d where session_offset=0 and minute_index<=715), z as (select ticker, d, arg_max(l, m) px from x group by 1,2)
  select x.ticker, x.d, sum(v) filter (vwap < px)/sum(v) pain, sum(v) vol from x join z using (ticker, d) group by 1,2""").df()
q = c.execute("select ticker, cast(event_date as date) d, median(tw_spread_bp) sp from event_quote_metrics_v1 where minute_index between 660 and 715 group by 1,2").df()
f = c.execute("select ticker, event_id, shs_shares_outstanding::double so, si_shares_short::double si from read_parquet('E:/Trading Research/data/fundamentals/event_fundamentals.parquet')").df()
f["d"] = f.event_id.str.extract(r"_(\d{4}-\d{2}-\d{2})_")[0]
pc = c.execute("""select b.ticker, ev.d, arg_max(last_price, minute_index) pc from event_minute_bars_v2 b join ev on b.ticker=ev.ticker and cast(b.event_date_canonical as date)=ev.d
  where session_offset=-1 and minute_index between 330 and 719 group by 1,2""").df()
for t in (W, p, q, f, pc): t["d"] = pd.to_datetime(t.d)
T = W.merge(p, on=["ticker", "d"]).merge(q, on=["ticker", "d"], how="left").merge(f.drop(columns="event_id").drop_duplicates(["ticker", "d"]), on=["ticker", "d"], how="left").merge(pc, on=["ticker", "d"], how="left")
CH = pd.Timestamp("2024-05-28"); T["per"] = np.where(T.d < "2023-01-01", "2020-22", np.where(T.d < CH, "2023-May24", "after"))
for k in (1, 2, 3):
    T[f"ON{k}"] = (T[f"op{k}"] / T[f"c55{k-1}"] - 1) * 1e4; T[f"H1{k}"] = (T[f"h1{k}"] / T[f"op{k}"] - 1) * 1e4; T[f"DY{k}"] = (T[f"c55{k}"] / T[f"op{k}"] - 1) * 1e4
    T[f"x{k}"] = np.log(T[f"op{k}"] / T[f"c55{k-1}"]).abs() >= np.log(1.8)
T["turn"], T["sir"], T["price"], T["gain"] = T.vol / T.so, T.si / T.so, T.c550, T.c550 / T.pc - 1
print("events", len(T), T.per.value_counts().to_dict(), "flagged overnights", {k: int(T[f"x{k}"].sum()) for k in (1, 2, 3)})
a, z = T[T.per == "2020-22"].pain.quantile([1/3, 2/3]); T["pb"] = np.where(T.pain <= a, "lo", np.where(T.pain <= z, "mid", "hi")); print("pain cuts", round(a, 2), round(z, 2))
def boot(g, stat, reps=1000, seed=1):   # g: arrays of per-ticker sums/counts, (tickers, cols)
    j = np.random.default_rng(seed).integers(0, len(g), (reps, len(g))); return np.nanpercentile([stat(g[r].sum(0)) for r in j], [2.5, 97.5]).round()
def mean_ci(x, t):
    k = np.isfinite(x); g = pd.DataFrame(dict(x=x[k], n=1.0, t=t[k])).groupby("t")[["x", "n"]].sum().values
    return (*boot(g, lambda s: s[0] / s[1], 500), int(k.sum())) if len(g) > 9 else (np.nan, np.nan, int(k.sum()))
F = lambda v: f"{v:.2f}" if abs(v) < 1.01 else f"{v:.0f}"; pd.set_option("display.width", 220); R = []
for grp, G in (("all", T), ("pain hi", T[T.pb == "hi"]), ("pain lo", T[T.pb == "lo"])):
    for per in ("2020-22", "2023-May24", "after"):
        u = G[G.per == per]
        for w in ("ON", "H1", "DY"):
            for k in (1, 2, 3):
                x = u[f"{w}{k}"]; y = x.where(~u[f"x{k}"]); lo, hi, n = mean_ci(y.values, u.ticker.values)
                R.append(dict(group=grp, per=per, win=w, day=k, due=k == (2 if per == "after" else 3), n=n, mean_all=x.mean(), mean=y.mean(), lo=lo, hi=hi, median=y.median()))
R = pd.DataFrame(R); R.to_csv("results/squeeze_long/settlement_grid.csv", index=False); print(R[R.win == "ON"].to_string(float_format=F)); print(R[(R.win != "ON") & (R.group == "pain hi")].to_string(float_format=F))
def jump(G, cut, flagged, ci=False, lo_d=None):
    v = G.ON3 - G.ON2; v = v if flagged else v.where(~(G.x3 | G.x2)); k = v.notna(); u, v, pre = G[k], v[k], (G[k].d < cut).values
    if not ci: return v[pre].mean() - v[~pre].mean()
    g = pd.DataFrame(dict(a=v * pre, b=1.0 * pre, c=v * ~pre, e=1.0 * ~pre, t=u.ticker)).groupby("t").sum().values
    return v[pre].mean() - v[~pre].mean(), boot(g, lambda s: s[0] / s[1] - s[2] / s[3]), int(pre.sum()), int((~pre).sum()), v[pre].median() - v[~pre].median()
print("\nPRIMARY jump (bp), interval, n before, n after, jump in medians")
for grp, G in (("pain hi", T[T.pb == "hi"]), ("pain mid", T[T.pb == "mid"]), ("pain lo", T[T.pb == "lo"]), ("all", T)):
    print(grp, "untrimmed", jump(G, CH, True, True), "| no flagged", jump(G, CH, False, True))
H = T[(T.pb == "hi")]; pre = H[H.d < CH]; fl = []
for cut in pd.date_range("2020-07-01", "2023-11-01", freq="MS"): # same 7-month 'after' length as the real one
    fl.append(jump(pre[pre.d < cut + pd.DateOffset(months=7)], cut, False))
real = jump(H, CH, False); print("placebo dates", len(fl), "quantiles", np.percentile(fl, [2.5, 25, 50, 75, 97.5]).round(), "real", round(real), "share of placebos below real", np.mean(np.array(fl) < real).round(3))
# due-day overnight by condition, net of assumed costs
T["due"] = np.where(T.per == "after", T.ON2, T.ON3); T["dx"] = np.where(T.per == "after", T.x2, T.x3); T["since"] = np.where(T.per == "after", T.c551, T.c552) / T.c550 - 1
T["oth"] = np.where(T.per == "after", T.ON3, T.ON2); T["ox"] = np.where(T.per == "after", T.x3, T.x2); ep = np.where(T.per == "after", T.c551, T.c552); T["net"] = T.due - T.sp.fillna(200) * 1.5 - 130 / ep
C = []
for f_ in ("pain", "turn", "so", "sir", "price", "gain", "since"):
    a, z = T[T.per == "2020-22"][f_].replace(np.inf, np.nan).quantile([1/3, 2/3]); bn = np.where(T[f_].isna(), "na", np.where(T[f_] <= a, "lo", np.where(T[f_] <= z, "mid", "hi")))
    for y in ("lo", "mid", "hi"):
        r = dict(cond=f_, bin=y, a=a, b=z)
        for per, s in (("2020-22", "d"), ("2023-May24", "c"), ("after", "a")):
            u = T[(bn == y) & (T.per == per) & ~T.dx]; r |= {f"n_{s}": len(u), f"gross_{s}": u.due.mean(), f"net_{s}": u.net.mean(), f"vs_other_{s}": u.due.mean() - T[(bn == y) & (T.per == per) & ~T.ox].oth.mean()}
        C.append(r)
C = pd.DataFrame(C); C.to_csv("results/squeeze_long/settlement_conditions.csv", index=False); print(C.to_string(float_format=lambda v: f"{v:.2f}" if abs(v) < 5 else f"{v:.0f}"))
T.to_parquet("C:/Users/Cooper Leeming/AppData/Local/Temp/claude/s/817902563867/scratchpad/settle.parquet")
