"""PLAN_order_code.md, test 1: `orders_replay.py K N` = part K of N of the 50 reference trades through live/orders.py, every quote fed one at a time; `awake` as a third word lets the broker's own stop work too (a measurement).
Prints every trade that differs."""
import os
import sys
import time

sys.path.insert(0, os.getcwd())
os.environ["RT_INDICATOR_SELFTEST"] = os.environ["RT_STRATEGY_SELFTEST"] = "0"
import numpy as np
import pandas as pd

from Terminal.replay_terminal.backtest.engine import Market
from Terminal.replay_terminal.live.orders import FLAT, Orders
from Terminal.replay_terminal.live.pretend_broker import Pretend
from Terminal.replay_terminal.live.squeeze_signal import Signal
from Terminal.replay_terminal.plotting.load import Loader

K, N, AWAKE = int(sys.argv[1]), int(sys.argv[2]), "awake" in sys.argv
ref = pd.read_parquet("Terminal/replay_terminal/user/backtests/0c18bcf72458/trades.parquet").iloc[K::N]
L, bad, chg, t0 = Loader(True), 0, [], time.time()
for r in ref.itertuples():
    src, cx = L.source(r.ticker, r.date, 0)
    f = src.feed(None, 0.0, None, cx)
    mk, q, tk = Market(f, src.halts), f.quotes, r.ticker

    def price(_, now):
        e = mk.halt_end_at(now)
        if e is not None or mk.in_gap(now):
            return None
        j = int(np.searchsorted(mk.qt, now, "right")) - 1
        return (mk.bid[j], mk.ask[j]) if j >= 0 and (not len(mk.he) or mk.qt[j] > max([x for x in mk.he if x <= now], default=-1)) else None       # after a halt: only a quote made after it
    log = []
    b = Pretend(price, lambda _, now: mk.halt_end_at(now) is not None, 500.0, AWAKE)
    om = Orders(b, lambda **k: log.append(k))
    om.recover(r.t_dec - 1000.0)
    a, z = np.searchsorted(q.t, [r.t_dec - 120_000.0, FLAT + 3_600_000.0])
    qt, bid, ask = np.asarray(q.t[a:z]), np.asarray(q.col("bid")[a:z]), np.asarray(q.col("ask")[a:z])
    hs = sorted([(s, 0) for s in mk.hs] + [(e, 1) for e in mk.he])
    ticks = np.arange(qt[0], FLAT + 1_800_000.0, 500.0)
    ticks = np.concatenate([ticks, [r.t_dec, FLAT], [h for h, _ in hs]])
    ev = np.concatenate([qt, ticks])
    who = np.concatenate([np.arange(len(qt)), np.full(len(ticks), -1)])
    o = np.lexsort((who < 0, ev))
    sent, hk, t_exit, n_ev = False, 0, None, 0
    for t, i in zip(ev[o].tolist(), who[o].tolist()):
        while b.due and min(b.due.values()) < t:               # the fills that come before this moment
            d = min(b.due.values())
            b.advance(d)
            if b.due and min(b.due.values()) <= d:             # waits for a real quote
                break
            for s in b.messages():
                om.update(s, d)
        b.now = t
        if i >= 0:
            om.quote(tk, t, bid[i], ask[i])
        while hk < len(hs) and hs[hk][0] <= t:
            (om.resume if hs[hk][1] else om.halt)(tk, t)
            hk += 1
        if not sent and t >= r.t_dec:
            sent = om.signal(Signal(tk, 0, 0, 0, 0, 0, 0), t)
            assert sent, log[-1]
        b.now = t
        if b.due or AWAKE:
            b.advance(t)
        for s in b.messages():
            om.update(s, t)
        if i < 0:
            om.heard(t)
            om.tick(t)
            for s in b.messages():
                om.update(s, t)
        if sent and not om.pos:
            break
    buy, sell = [x for x in b.fills if x[3] == "buy"], [x for x in b.fills if x[3] == "sell"]
    why = [x["why"] for x in log if x["what"] == "closed"]
    x_t = sell[-1][0] if sell else float("nan")
    x_p = sell[-1][5] if sell else float("nan")
    ok = len(buy) == len(sell) == 1 and why == [r.exit_reason] and abs(buy[0][5] - r.entry_px) < 1e-9 and abs(x_p - r.exit_px) < 1e-9 and abs(x_t - r.exit_t) < 1e-3
    chg.append((x_p - r.exit_px) / r.entry_px * 1e4)
    if not ok:
        bad += 1
        print(tk, r.date, "backtest", r.exit_reason, round(r.exit_t), r.exit_px, "| orders", why, round(x_t), x_p, "| buys", [(round(x[0]), x[4], x[5]) for x in buy], round(r.entry_t), r.entry_px, "| alarms", om.alarms[:2])
print("part", K, "| trades", len(ref), "| different", bad, "| mean change of the exit, bp", round(float(np.mean(chg)), 1), "| sum", round(float(np.sum(chg)), 1), "|", round(time.time() - t0), "s")
