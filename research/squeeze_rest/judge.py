"""PLAN.md.  judge.py OUT_DIR pick | read   pick: the 2023 table, freezes the pick.  read: the pick, its controls and conditions, both years."""
import sys, json, numpy as np, pandas as pd
O, MODE = sys.argv[1:3]; FZ = "results/squeeze_rest/frozen.json"; WK = 52; pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40); pd.set_option("display.max_rows", 100)
def rd(f, job=None):
    t = pd.read_parquet(f"{O}/{f}.parquet"); t = t[t.status == "closed"]; t = t if job is None else t[t.job == job]
    return t.assign(pct=t.pnl_usd / 20, m=(t.t_dec // 6e4).astype(int) - 1, w=pd.to_datetime(t.date).dt.to_period("W").dt.start_time)      # pct: profit in % of the $2,000 order
def st(t, scale=1.):
    if len(t) < 2: return dict(n=len(t))
    x = np.sort(t.pct.values); g = t.groupby("ticker").pct.agg(["sum", "size"]).values; i = np.random.default_rng(1).integers(0, len(g), (3000, len(g))); s = g[i].sum(1); q = t.groupby("w").pct.sum().values; q = np.r_[q, np.zeros(max(0, WK - len(q)))]; k = max(1, round(len(x) * .05))
    return dict(n=len(t), tickers=len(g), per_week=len(t) / WK * scale, win=100 * (t.net_bp > 0).mean(), trade_bp=t.net_bp.mean(), t_lo=np.percentile(s[:, 0] / s[:, 1], 2.5) * 100, t_hi=np.percentile(s[:, 0] / s[:, 1], 97.5) * 100, sized_bp=x.mean() * 100, median_bp=t.net_bp.median(), week_pct=x.sum() / WK * scale, w_lo=np.percentile(s[:, 0], 2.5) / WK * scale, w_hi=np.percentile(s[:, 0], 97.5) / WK * scale, weeks_up=100 * (q > 0).mean(), sharpe=q.mean() / q.std() * 52 ** .5, week_wo_best5=x[:-k].sum() / WK * scale)
if MODE == "pick":
    t = rd("rest_23"); d = pd.read_parquet(f"{O}/rest_23.parquet.diag.parquet").groupby("job")[["posted", "unfilled"]].sum(); R = pd.DataFrame({j: st(g) for j, g in t.groupby("job")}).T; R["filled_pct"] = 100 * (1 - d.unfilled / d.posted); R.index.name = "list|buy|sell|state"
    R.round(3).to_csv("results/squeeze_rest/settings_2023.csv"); print("2023 settings:", len(R), "| gaining a week:", int((R.week_pct > 0).sum()), "| gaining a trade:", int((R.trade_bp > 0).sum())); print(R.sort_values("week_pct", ascending=False).round(1).to_string())
    q = R[(R.per_week >= 2) & (R.win >= 55)]; p = q.week_pct.idxmax() if (q.week_pct > 0).any() else q.trade_bp.idxmax(); json.dump(dict(pick=p, qualified=len(q)), open(FZ, "w")); print("\npick", p, "of", len(q), "that qualify"); print("after a fill, middle price against ours, bp (all fills of each buy, 2/4/30, any):"); u = t[t.job.str.contains("2/4/30|any", regex=False)]; print(u.groupby("job")[["a10", "a60", "a300", "a1800"]].agg(["mean", "median"]).round().to_string())
else:
    p = json.load(open(FZ))["pick"]; X = pd.read_parquet(f"{O}/x_read.parquet"); SRC = sys.argv[3]; ev = pd.read_parquet(SRC + "/ev2.parquet", columns=["ticker", "d"]); X["ticker"] = ev.ticker.values[X.i.values]; X["date"] = ev.d.dt.strftime("%Y-%m-%d").values[X.i.values]; import csv
    L = pd.read_csv("Terminal/replay_terminal/indicators/_squeeze_watchlist" + ("_wide" if p[:2] == "40" else "") + ".csv", keep_default_na=False).set_index(["ticker", "date"]).join_minute; med = {}
    for y in ("23", "24"):
        r = {}
        for nm, f, j, sc in (("the pick", f"rest_{y}", p, 1), ("queue fills", f"ctl_{y}", "queue", 1), ("touch fills (naive)", f"ctl_{y}", "touch", 1), ("higher fees", f"ctl_{y}", "fees", 1), ("buys at the ask", f"ctl_{y}", "market", 1), ("stocks not on the list (sample)", f"off_{y}", "off", 1)):
            t = rd(f, j); r[nm] = st(t, sc)
        t = rd(f"rest_{y}", p); print(f"\n20{y}  {p}"); print(pd.DataFrame(r).T.round(1).to_string()); print("result quantiles 1/5/25/50/75/95/99, bp", np.percentile(t.net_bp, [1, 5, 25, 50, 75, 95, 99]).round().tolist(), "| exits", t.groupby("exit_reason").net_bp.agg(["size", "mean"]).round().to_dict("index")); print("middle price after a fill against ours, bp:", {a: (round(t[a].mean()), round(t[a].median())) for a in ("a10", "a60", "a300", "a1800")})
        z = t.merge(X, on=["ticker", "date", "m"], how="left"); V = {"minute of day": z.m, "minutes since joining": z.m - pd.MultiIndex.from_frame(z[["ticker", "date"]]).map(L).values.astype(float), "price": z.entry_px, "spread": (z.entry_ask - z.entry_bid) / z.entry_px * 1e4, "gain so far": z.gain, "distance from the high": z["dist"], "above VWAP": z.vwap, "seconds until filled": (z.entry_t - z.t_dec) / 1000, "score": z.score, "halts before": z.nup}
        for k, v in V.items():
            if y == "23": med[k] = float(np.nanmedian(v))
            v = np.asarray(v, float); print(f"  {k} (split {med[k]:.4g}): " + "; ".join(f"{a} n {q.sum()} {z.net_bp[q].mean():.0f} bp, win {100 * (z.net_bp[q] > 0).mean():.0f}%" for a, q in (("low", v <= med[k]), ("high", v > med[k]), ("blank", np.isnan(v))) if q.any()))
