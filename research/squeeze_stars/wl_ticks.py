"""The 2023-24 watchlist trades on ticks: buy the ask `lat` s after the signal minute, 25% trail on prints, sell the first bid 1 s after the breach, flat 15:55."""
import sys, os, zoneinfo, datetime as dt
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.getcwd())
import numpy as np, pandas as pd
from Terminal.replay_terminal.day_store import DayStore
T = pd.read_csv("results/squeeze_stars/watchlist_trades.csv"); ds = DayStore(); ET = zoneinfo.ZoneInfo("America/New_York"); S = 10**9; LAT = (1, 3, 10, 30)
def one(r):
    d = r.d[:10]; day = ds.get(r.ticker, d); tc, qc = day.trades.cols, day.quotes.cols; o = int(dt.datetime.fromisoformat(d).replace(hour=4, tzinfo=ET).timestamp()) * S; end = o + 715 * 60 * S; out = []
    if "bid" not in qc: return [np.nan] * (len(LAT) + 1)
    bid, ask = np.asarray(qc["bid"], float), np.asarray(qc["ask"], float); g = (bid > 0) & (ask > bid); qt, bid, ask = np.asarray(qc["ts"])[g], bid[g], ask[g]; az = np.asarray(qc[[k for k in qc if k in ("ask_sz", "ask_size", "asz", "as")][0]], float)[g] if any(k in qc for k in ("ask_sz", "ask_size", "asz", "as")) else np.full(len(ask), np.nan)
    ts, px = np.asarray(tc["ts"]), np.asarray(tc["price"], float); q = lambda t: max(np.searchsorted(qt, t, "right") - 1, 0)
    for L in LAT:
        t0 = o + (r.m + 1) * 60 * S + L * S; a = ask[q(t0)]; k = (ts > t0) & (ts < end); tt, p = ts[k], px[k]; pk = np.maximum.accumulate(np.r_[a, p])[1:]; h = np.flatnonzero(p <= .75 * pk)
        b = bid[min(np.searchsorted(qt, tt[h[0]] + S), len(bid) - 1)] if len(h) else bid[q(end)]; out.append((b - a - .013) / a * 1e4)
    return out + [ask[q(o + (r.m + 1) * 60 * S + S)] * az[q(o + (r.m + 1) * 60 * S + S)]]
with ThreadPoolExecutor(4) as ex: Z = np.array(list(ex.map(one, T.itertuples())), float)
def ci(x, t):
    g = pd.DataFrame(dict(x=x, n=1., t=t)).groupby("t").sum().values; q = g[np.random.default_rng(1).integers(0, len(g), (4000, len(g)))].sum(1); return np.percentile(q[:, 0] / q[:, 1], [2.5, 97.5]).round()
for j, L in enumerate(LAT):
    k = np.isfinite(Z[:, j]); x = Z[k, j]; s = np.sort(x); print(f"{L:>2} s late: n {k.sum()} mean {x.mean():.0f} {ci(x, T.ticker[k].values)} median {np.median(x):.0f} win {100 * (x > 0).mean():.0f}% without top5 {s[:-5].mean():.0f} top10 {s[:-10].mean():.0f} worst {s[:3].round()}")
T["tick"] = Z[:, 0]; T.to_csv("results/squeeze_stars/watchlist_trades_ticks.csv", index=False); print("minute vs tick correlation", round(T.tick.corr(T.net), 3), "| dollars showing at the ask, median", np.nanmedian(Z[:, -1]), "| lost over 30%:", int((T.tick < -3000).sum()))
