"""PLAN_signal.md, test 3: `chain_replay.py run K N` = part K of N of the sessions of the 50 reference trades: score and buy rule together from raw ticks of every stock-day of the session, joins by the live scorer.
`chain_replay.py report N`. Slow inputs from the morning step; a stock-day it does not hold keeps the research's own and only counts as a neighbour. Halts announced when they start, as in test 1."""
import datetime as dt
import os
import sys
import time
import zoneinfo

sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ["RT_INDICATOR_SELFTEST"] = os.environ["RT_STRATEGY_SELFTEST"] = "0"
import numpy as np
import pandas as pd
from signal_replay import KEYS, RUN, feed_halts

D, OUT = "E:/Trading Research/data/squeeze_replay", "results/squeeze_live/chain_part_%s.csv"


def run(K, N):
    from Terminal.replay_terminal import halts as HLT
    from Terminal.replay_terminal.backtest.engine import Market, Settings, simulate
    from Terminal.replay_terminal.backtest.strategy import Exits, Plan, Size
    from Terminal.replay_terminal.day_store import DayStore
    from Terminal.replay_terminal.live.squeeze_score import MIN_MS, SlowInputs
    from Terminal.replay_terminal.live.squeeze_signal import DELAY_MS, Live
    from Terminal.replay_terminal.plotting.load import Loader
    t0 = time.time()
    st = Settings.from_dict({"session": "rth", "step_s": 60, "fees": "retail"})
    days = sorted(pd.read_parquet(RUN + "/trades.parquet").date.unique())[K::N]
    ev = pd.read_parquet(D + "/ev2.parquet")
    ev["date"] = ev.d.dt.strftime("%Y-%m-%d")
    ev = ev[ev.date.isin(days)]
    z = pd.read_csv(D + "/slow_morning.csv", keep_default_na=False).set_index(["ticker", "date"]).apply(pd.to_numeric, errors="coerce")
    store, L, g = DayStore(max_days=1), Loader(True), np.arange(960) * MIN_MS + 500.0
    from Terminal.replay_terminal.meta import rth_bounds
    out, bad, n = [], [], 0
    for date, e in ev.groupby("date"):
        slow, own = {}, []
        for r in e.itertuples():
            s = z.loc[(r.ticker, date)] if (r.ticker, date) in z.index else r
            slow[r.ticker] = SlowInputs(prior_close=s.pc, shares_outstanding=s.so, short_interest=s.si, fails=s.ftd, volume_3d=s.v3, filings_24h=s.fil, offering=s.dil, ssr_carried=bool(s.ssr1),
                                        doubled_5d=s.hot5, doubled_180d=s.serial)
        live, hs, state = Live(slow), {}, {t: {} for t in slow}
        for t in slow:
            try:
                day = store.get(t, date)
            except Exception as x:                                 # noqa: BLE001
                bad.append((t, date, repr(x)[:60]))
                continue
            n += 1
            a, q, o = day.trades.cols, day.quotes.cols, day.t0400
            end = o + int(662 * MIN_MS * 1e6)
            k = int(np.searchsorted(a["ts"], end))
            live.trades(t, (a["ts"][:k] - o) / 1e6, a["price"][:k], a["size"][:k])
            if day.quotes.n:
                k = int(np.searchsorted(q["ts"], end))
                live.quotes(t, (q["ts"][:k] - o) / 1e6, q["bid"][:k], q["ask"][:k], q["bsz"][:k], q["asz"][:k])
            h = HLT.detect(a, q if day.quotes.n else None, rth_bounds(date), end_ns=day.t2000) if day.trades.n >= 2 else []
            hs[t] = [((x.start_ns - o) / 1e6, (x.end_ns - o) / 1e6, (x.start_ns - o) / 1e6) for x in h if x.excluded]
            del day, a, q
        joins, enter = {}, {}
        for m in range(661):
            for t, h in hs.items():
                feed_halts(live, t, h, (m + 1) * MIN_MS + DELAY_MS, state[t])
            j, buys = live.close_minute(m)
            joins.update({x.ticker: x.minute for x in j})
            for b in buys:
                enter.setdefault(b.ticker, np.zeros(960, bool))[m + 1] = True
        del live
        for t, en in enter.items():
            src, cx = L.source(t, date, 0)
            tr, _ = simulate(Plan(enter=en, exits=Exits(trail_bp=2500.0, flat_at="15:55"), size=Size(notional=2000.0)), g, Market(src.feed(None, 0.0, None, cx), src.halts), st)
            out += [dict(ticker=t, date=date, join=joins[t], **{k: x[k] for k in KEYS + ["net_bp"]}) for x in tr]
    pd.DataFrame(out).to_csv(OUT % K, index=False)
    print("part", K, "sessions", len(days), "stock-days", n, "not loaded", bad, round(time.time() - t0), "s")


def report(N):
    t = pd.concat([pd.read_csv(OUT % k, keep_default_na=False) for k in range(N)])
    ref = pd.read_parquet(RUN + "/trades.parquet")[["ticker", "date"] + KEYS + ["net_bp"]]
    j = ref.merge(t, on=["ticker", "date", "t_dec"], how="outer", suffixes=("", "_l"), indicator=True)
    b = j[j._merge == "both"]
    print("sessions", ref.date.nunique(), "| reference trades", len(ref), "| whole chain", len(t), "| same minute", len(b), "| largest difference in any time or price", max(float((b[k] - b[k + "_l"]).abs().max()) for k in KEYS[1:]))
    if (j._merge != "both").any():
        print(j[j._merge != "both"][["ticker", "date", "t_dec", "net_bp", "net_bp_l", "join"]].to_string(index=False))


if __name__ == "__main__":
    run(int(sys.argv[2]), int(sys.argv[3])) if sys.argv[1] == "run" else report(int(sys.argv[2]))
