"""moon_rx_v survivorship proxy: the 2023-24 common-stock events that in_scope drops via the whole-day trades-x-momentum outlier flag.
The engine refuses them (not in scope), so this replays the gap-fade rule by hand on their ticks: open gap = first RTH print / prior close
(meta.prior_close_for, same rule as the engine), short at the bid 09:31:01 (lag+latency ~1 s after 09:31), cover at the ask at 15:55,
fees ~ retail approximated as $0.013/sh + 2c locate. Same rule is applied to the in-scope confirmation events as a calibration."""
import sys, os, json
import numpy as np, pandas as pd
sys.path.insert(0, os.getcwd())
from Terminal.replay_terminal.day_store import DayStore
from Terminal.replay_terminal.meta import Catalog, prior_close_for

import zoneinfo, datetime as dt
ET = zoneinfo.ZoneInfo("America/New_York")
store = DayStore(); cat = Catalog()
def ns(date, hh, mm, ss=0):
    d = dt.datetime.fromisoformat(date).replace(hour=hh, minute=mm, second=ss, tzinfo=ET)
    return int(d.timestamp() * 1e9)
def one(tk, d):
    pc = prior_close_for(cat, store, tk, d).get("price")
    if not pc: return None
    day = store.get(tk, d)
    tc, qc = day.trades.cols, day.quotes.cols
    o = ns(d, 9, 30)
    m = tc["ts"] >= o
    if not m.any(): return None
    op = float(tc["price"][np.flatnonzero(m)[0]])
    gap = 100 * (op / pc - 1)
    qts = qc["ts"]
    bidk = "bid" if "bid" in qc else [k for k in qc if "bid" in k and "s" not in k][0]
    askk = "ask" if "ask" in qc else [k for k in qc if "ask" in k and "s" not in k][0]
    def q(t):
        i = np.searchsorted(qts, t, "right") - 1
        return (float(qc[bidk][i]), float(qc[askk][i])) if i >= 0 else (np.nan, np.nan)
    b_in, _ = q(ns(d, 9, 31, 1)); _, a_out = q(ns(d, 15, 55, 1))
    if not (b_in > 0 and a_out > 0): return dict(ticker=tk, date=d, gap=gap, net_bp=np.nan)
    fee = 0.013 + 0.02
    net = (b_in - a_out - fee) / b_in * 1e4
    return dict(ticker=tk, date=d, gap=gap, pc=pc, open=op, bid_in=b_in, ask_out=a_out, net_bp=net)
evs = json.load(open("research/moonshot/moon_rx_v/calls2.json"))[0][1]["events"]["events"]
rows = []
for e in evs:
    tk, d = e.split(":")
    try:
        r = one(tk, d)
    except Exception as ex:
        r = dict(ticker=tk, date=d, err=repr(ex)[:100])
    if r: rows.append(r)
x = pd.DataFrame(rows); print(x.to_string())
x.to_csv("research/moonshot/moon_rx_v/excluded_proxy.csv", index=False)
g = x[(x.gap >= 60)]
print("excluded events with gap>=60:", len(g), "mean net bp", g.net_bp.mean(), "sum of $2000 trades", (g.net_bp / 1e4 * 2000).sum())
