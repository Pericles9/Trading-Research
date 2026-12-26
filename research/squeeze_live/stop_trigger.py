"""PLAN_stop_trigger.md: `stop_trigger.py`. The broker's stop set off by the bid or by the last trade, with and without a delay, on the 50 trades of results/squeeze_live/trades_morning.csv."""
import os
import sys
import time

sys.path.insert(0, os.getcwd())
os.environ["RT_INDICATOR_SELFTEST"] = os.environ["RT_STRATEGY_SELFTEST"] = "0"
import numpy as np
import pandas as pd

from Terminal.replay_terminal.backtest.engine import Market, Settings, fees_per_share
from Terminal.replay_terminal.plotting.load import Loader

M, FLAT, LAT = 60_000.0, 715 * 60_000.0, 500.0
ST = Settings.from_dict({"session": "rth", "step_s": 60, "fees": "retail"})


class Day:
    def __init__(self, loader, r):
        src, cx = loader.source(r.ticker, r.date, 1)
        self.mk = mk = Market(src.feed(None, 0.0, None, cx), src.halts)
        f = mk.fill(float(r.entry_t), "buy", ST, True)
        self.px, self.te, self.net0 = f["price"], f["t"], float(r.net_bp)
        k = (mk.qt > self.te) & (mk.qt < FLAT)
        self.q, self.b = mk.qt[k], mk.bid[k]
        k = (mk.tt > self.te) & (mk.tt < FLAT) & mk.tfq
        self.t, self.p = mk.tt[k], mk.tp[k]
        self.peak = np.maximum(self.px, np.maximum.accumulate(self.b)) if self.b.size else np.zeros(0)

    def level(self, t):
        """The resting stop at each time t: 25% under the highest bid up to the last full minute."""
        j = np.searchsorted(self.q, np.floor(t / M) * M, "left") - 1
        return 0.75 * np.where(j >= 0, self.peak[np.maximum(j, 0)], self.px)

    def own(self):
        return first(self.q, self.b <= 0.75 * self.peak)

    def by_bid(self):
        return first(self.q, self.b <= self.level(self.q))

    def by_trade(self):
        return first(self.t, self.p <= self.level(self.t))

    def native(self):
        return first(self.t, self.p <= 0.75 * np.maximum(self.px, np.maximum.accumulate(self.p)))

    def net(self, trig, late):
        """Sold `late` ms after the trigger (halts and stale quotes as the engine has them); the 15:55 order always takes the usual 0.5 s."""
        f = self.mk.fill(FLAT + LAT if trig >= FLAT else trig + late, "sell", ST, False)
        return ((f["price"] - self.px) - fees_per_share(ST, f["price"], int(2000 // self.px), True, 0.0)) / self.px * 1e4


def first(t, hit):
    k = np.flatnonzero(hit)
    return float(t[k[0]]) if k.size else FLAT


def main():
    t0, loader = time.time(), Loader(True)
    T = pd.read_csv("results/squeeze_live/trades_morning.csv", keep_default_na=False)
    D = [Day(loader, r) for r in T.itertuples()]
    base = np.array([d.net(d.own(), LAT) for d in D])
    print("trades", len(D), "| tickers", T.ticker.nunique(), "| largest difference to the saved trades, bp", round(np.abs(base - [d.net0 for d in D]).max(), 2))
    rows = [("1. own watch on the bid, 0.5 s", base)]
    for s in (0.0, 500.0, 2000.0):
        rows.append((f"2. broker stop set off by the bid, {s / 1000:g} s", np.array([d.net(d.by_bid(), s) for d in D])))
    for s in (0.0, 500.0, 2000.0):
        rows.append((f"3. broker stop set off by a trade, {s / 1000:g} s", np.array([d.net(d.by_trade(), s) for d in D])))
    rows.append(("4. broker's own 25% trail on trades, 0.5 s", np.array([d.net(d.native(), LAT) for d in D])))
    rows.append(("5. own watch and broker stop on trades, 0.5 s", np.array([d.net(min(d.own(), d.by_trade()), LAT) for d in D])))
    out = []
    for name, v in rows:
        x = v - base
        g = pd.DataFrame(dict(t=T.ticker.values, x=x)).groupby("t").x.agg(["sum", "size"]).values
        s = g[np.random.default_rng(2).integers(0, len(g), (5000, len(g)))].sum(1)
        lo, hi = np.percentile(s[:, 0] / s[:, 1], [2.5, 97.5])
        out.append(dict(rule=name, n=len(v), mean=v.mean(), median=np.median(v), change=x.mean(), lo=lo, hi=hi, changed=int((np.abs(x) > 1).sum()), worst_change=x.min(), best_change=x.max(), worst_trade=v.min()))
    print(pd.DataFrame(out).to_string(float_format=lambda x: f"{x:.0f}"))
    k = np.array([d.by_trade() < FLAT and d.own() >= FLAT for d in D])
    print("\nstop set off by a trade although the bid never reached the level:", int(k.sum()), [(a, b) for a, b, c in zip(T.ticker, T.date, k) if c])
    print(round(time.time() - t0), "s")


if __name__ == "__main__":
    main()
