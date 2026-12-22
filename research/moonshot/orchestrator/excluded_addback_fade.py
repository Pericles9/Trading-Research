"""Survivorship add-back for moon_fade_open and moon_fade_crack (2024 confirmation runs): replay both frozen rules by hand on the 2024 common-stock days that in_scope
drops with its whole-day outlier flag (list from research/moonshot/moon_rx_v/calls2.json), then pool with the engine's confirmation trades.
Fills: sell the bid ~1 s after the decision, cover the ask at 15:55:01, fees ~$0.013/sh + 2c locate (same approximation as moon_rx_v/excluded_proxy.py)."""
import sys, os, json
import numpy as np, pandas as pd
sys.path.insert(0, os.getcwd())
from Terminal.replay_terminal.day_store import DayStore
from Terminal.replay_terminal.meta import Catalog, prior_close_for
from Terminal.replay_terminal.backtest import store as BS
import zoneinfo, datetime as dt
ET = zoneinfo.ZoneInfo("America/New_York")
ds, cat = DayStore(), Catalog()
def ns(d, hh, mm, ss=0):
    return int(dt.datetime.fromisoformat(d).replace(hour=hh, minute=mm, second=ss, tzinfo=ET).timestamp() * 1e9)
FEE = 0.013 + 0.02
def quotes(day):
    qc = day.quotes.cols; return qc["ts"], qc["bid"], qc["ask"]
def q_at(qts, b, a, t):
    i = np.searchsorted(qts, t, "right") - 1
    return (float(b[i]), float(a[i])) if i >= 0 else (np.nan, np.nan)
def replay(tk, d):
    pc = prior_close_for(cat, ds, tk, d).get("price")
    if not pc: return {}
    day = ds.get(tk, d); tc = day.trades.cols
    ts, px = tc["ts"], tc["price"].astype(float)
    qts, b, a = quotes(day)
    out = {}
    o, c = ns(d, 9, 30), ns(d, 15, 55, 1)
    _, a_out = q_at(qts, b, a, c)
    # open short: at 09:30:05 last price >= +35% and high since 04:00 >= +100%, price >= $1
    t_dec = ns(d, 9, 30, 5) - 500_000_000
    m = ts <= t_dec
    if m.any():
        last, hi = px[m][-1], px[m].max()
        if last >= 1.35 * pc and hi >= 2.0 * pc and last >= 1:
            b_in, _ = q_at(qts, b, a, ns(d, 9, 30, 6))
            if b_in > 0 and a_out > 0: out["open"] = (b_in - a_out - FEE) / b_in * 1e4
    # crack short: RTH high >= +60%, first time last <= 0.9 * RTH high (price >= $1), before 15:55
    r = (ts >= o) & (ts < c)
    if r.any():
        rp, rt = px[r], ts[r]
        hi = np.maximum.accumulate(rp)
        k = np.flatnonzero((hi >= 1.6 * pc) & (rp <= 0.9 * hi) & (rp >= 1))
        if k.size:
            b_in, _ = q_at(qts, b, a, rt[k[0]] + 1_000_000_000)
            if b_in > 0 and a_out > 0: out["crack"] = (b_in - a_out - FEE) / b_in * 1e4
    return out
evs = [e for e in json.load(open("research/moonshot/moon_rx_v/calls2.json"))[0][1]["events"]["events"] if e.split(":")[1].startswith("2024")]
rows = []
for e in evs:
    tk, d = e.split(":")
    try: r = replay(tk, d)
    except Exception as ex: print("skip", e, repr(ex)[:80]); continue
    for k, v in r.items(): rows.append(dict(rule=k, ticker=tk, date=d, net_bp=v))
x = pd.DataFrame(rows); print(f"excluded 2024 days: {len(evs)}"); print(x.round(0).to_string())
def ci(df, reps=4000, seed=0):
    g = df.groupby("ticker").net_bp.agg(["sum", "count"]); S, N = g["sum"].values, g["count"].values; k = len(g)
    rng = np.random.default_rng(seed); ms = [S[i].sum() / N[i].sum() for i in (rng.integers(0, k, k) for _ in range(reps))]
    return np.round(np.percentile(ms, [2.5, 97.5]), 0), round(float(np.mean(np.array(ms) > 0)), 3)
for rule, rh in (("open", "9ab0448b152e"), ("crack", "9d3cbac6b2b3")):
    t = BS.load(rh)["trades"][["ticker", "date", "net_bp"]].copy()
    add = x[x.rule == rule][["ticker", "date", "net_bp"]]
    both = pd.concat([t, add])
    for nm, dfx in (("engine run", t), ("added back", add), ("pooled", both)):
        if len(dfx) < 2: print(rule, nm, "n", len(dfx), dfx.net_bp.round(0).tolist()); continue
        c, p = ci(dfx); print(f"{rule:5s} {nm:10s} n={len(dfx):5d} tickers={dfx.ticker.nunique():4d} mean={dfx.net_bp.mean():8.1f} ci={c} P(mean>0)={p}")
