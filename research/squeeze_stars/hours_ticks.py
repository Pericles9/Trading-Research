"""PLAN_hours.md part C: the Terminal's 51 trades of 2023-24; those it sold at 15:55 are instead sold at the real bid later.  hours_ticks.py DIR"""
import sys, glob, zoneinfo, datetime as dt, numpy as np, pandas as pd, duckdb
D = sys.argv[1]; R = "E:/Trading Research/data/filtered/"; ET = zoneinfo.ZoneInfo("America/New_York"); T = pd.read_csv("results/squeeze_stars/terminal_trades.csv", keep_default_na=False)
E = pd.read_parquet(D + "/hours.parquet"); E["ds"] = E.d.dt.strftime("%Y-%m-%d"); Z = np.load(D + "/hours.npz"); LPz = Z["LP"]; key = {k: r for r, k in enumerate(zip(E.ticker, E.ds))}
import exchange_calendars as xc; ses = xc.get_calendar("XNYS", start="2019-06-01", end="2025-02-01").sessions.tz_localize(None)
sec = lambda d, h, m, s=0: int(dt.datetime.combine(d.date(), dt.time(h, m, s), ET).timestamp()) * 10**9
W = {"15:55": (0, 15, 55, 0), "19:55": (0, 19, 55, 0), "09:30:05 next day": (1, 9, 30, 5), "09:31 next day": (1, 9, 31, 0), "09:35 next day": (1, 9, 35, 0)}; O = []
for t in T.itertuples():
    b = dict(ticker=t.ticker, date=t.date, today=float(t.net_bp), reason=t.exit_reason)
    if t.exit_reason == "flat_at":
        d = pd.Timestamp(t.date); q = [x.replace(chr(92), "/") for x in glob.glob(f"{R}{t.ticker}_{t.date}_*/quotes*.parquet")]; j = ses.get_loc(d); r = key[(t.ticker, t.date)]
        raw = duckdb.sql(f"select arg_max(price, sip_timestamp) from read_parquet({[x.replace('quotes', 'trades') for x in q]}, union_by_name=true) where sip_timestamp between {sec(ses[j+1],9,30)} and {sec(ses[j+1],9,59,59)}").fetchone()[0]; w = LPz[r, 1290:1320]; w = w[np.isfinite(w)]; z = 1. if raw is None or not len(w) else float(w[-1]) / raw; b["split"] = round(z, 4)
        for nm, (k, h, m, s) in W.items():
            a = sec(ses[j + k], h, m, s); x = duckdb.sql(f"select sip_timestamp, bid_price, ask_price, bid_size from read_parquet({q}, union_by_name=true) where sip_timestamp<={a} and sip_timestamp>{sec(ses[j+k], 4 if h<12 else 9, 30 if h>12 else 0)} and bid_price>0 and ask_price>bid_price order by 1 desc limit 1").fetchone()
            if x is None: b[nm] = np.nan; continue
            b[nm] = (x[1] * z / float(t.entry_px) - 1) * 1e4 - float(t.fees_bp); b["spread " + nm] = (x[2] - x[1]) / (x[1] + x[2]) * 2e4; b["age_s " + nm] = (a - x[0]) / 1e9
    else: b.update({k: b["today"] for k in W})
    O.append(b)
O = pd.DataFrame(O); O.to_csv("results/squeeze_stars/hours_ticks.csv", index=False); h = O[O.reason == "flat_at"]; sr = lambda x: x.mean() / x.std(ddof=1); tk = O.ticker.values; c = pd.factorize(tk)[0]; w = [np.flatnonzero(c == j) for j in range(c.max() + 1)]; g = np.random.default_rng(1); J = [np.concatenate([w[j] for j in g.integers(0, len(w), len(w))]) for _ in range(4000)]
ci = lambda f: np.percentile([f(k) for k in J], [2.5, 97.5]); print("trades", len(O), "held at 15:55", len(h), "| my 15:55 bid against the Terminal's exit, median difference bp", round((h["15:55"] - h.today).median(), 1), "| missing", {k: int(O[k].isna().sum()) for k in W})
y = O.today.values
for nm in ["today", *W]:
    v = O[nm].fillna(O.today).values; a, b_ = ci(lambda k: v[k].mean()); a1, b1 = ci(lambda k: (v[k] - y[k]).mean()); a2, b2 = ci(lambda k: sr(v[k]) - sr(y[k])) if nm != "today" else (0, 0); s_ = h.get("spread " + nm)
    print(f"{nm}: mean {v.mean():.0f} [{a:.0f}, {b_:.0f}] median {np.median(v):.0f} win {100 * (v > 0).mean():.0f}% worst quarter {np.sort(v)[:12].mean():.0f} worst {v.min():.0f} without best 5 {np.sort(v)[:-5].mean():.0f} | per volatility {sr(v):.3f}, against today {sr(v) - sr(y):+.3f} [{a2:+.3f}, {b2:+.3f}] | mean change {(v - y).mean():+.0f} [{a1:.0f}, {b1:.0f}]" + (f" | spread median {s_.median():.0f}, 90% {s_.quantile(.9):.0f} bp; oldest quote {h['age_s ' + nm].max():.0f} s" if s_ is not None else ""))
v = O["09:30:05 next day"].fillna(O.today); d = (v - O.today)[O.reason == "flat_at"].sort_values(); print("change per held trade, next open against 15:55: up", int((d > 0).sum()), "down", int((d < 0).sum()), "median", round(d.median())); print(O.loc[[*d.index[:4], *d.index[-5:]], ["ticker", "date", "today", "19:55", "09:30:05 next day", "split"]].round(2).to_string()); k = (v - O.today).abs().idxmax(); m = np.arange(len(O)) != k; print("without the single largest change:", round((v - O.today)[m].mean()), "| per volatility", round(sr(v[m]) - sr(O.today[m]), 3))
print("share of the summed gain from the best trade", round(d.iloc[-1] / d.sum(), 2))
f = pd.read_csv("results/squeeze_stars/hours_returns_read.csv", keep_default_na=False); print("flagged jump in the pick:", f[f.pick_flagged.astype(str) == "True"][["ticker", "date", "today: 25% trail, out 15:55", "25% trail, out next open"]].to_string(index=False))
