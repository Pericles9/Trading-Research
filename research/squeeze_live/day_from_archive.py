"""A past session as the live system would see it: (slow inputs, tapes, halts) from the archive. Slow inputs from the morning step; a stock-day it does not hold keeps the research's own and only counts as a neighbour."""
import numpy as np
import pandas as pd

from Terminal.replay_terminal import halts as HLT
from Terminal.replay_terminal.day_store import DayStore
from Terminal.replay_terminal.live.orders import CLOSE
from Terminal.replay_terminal.live.squeeze_score import SlowInputs
from Terminal.replay_terminal.meta import rth_bounds

D = "E:/Trading Research/data/squeeze_replay"
_C = {}


def session(date, announced_at_start=True):
    if date >= "2025":
        raise ValueError("2025 is sealed")
    if not _C:
        ev = pd.read_parquet(D + "/ev2.parquet")
        _C.update(ev=ev.assign(date=ev.d.dt.strftime("%Y-%m-%d")), store=DayStore(max_days=1),
                  z=pd.read_csv(D + "/slow_morning.csv", keep_default_na=False).set_index(["ticker", "date"]).apply(pd.to_numeric, errors="coerce"))
    ev, z, slow, tapes, halts = _C["ev"], _C["z"], {}, {}, {}
    for r in ev[ev.date == date].itertuples():
        t = r.ticker
        s = z.loc[(t, date)] if (t, date) in z.index else r
        slow[t] = SlowInputs(prior_close=float(s.pc), shares_outstanding=float(s.so), short_interest=float(s.si), fails=float(s.ftd), volume_3d=float(s.v3), filings_24h=float(s.fil), offering=float(s.dil),
                             ssr_carried=bool(s.ssr1), doubled_5d=float(s.hot5), doubled_180d=float(s.serial))
        day = _C["store"].get(t, date)
        a, q, o = day.trades.cols, day.quotes.cols, day.t0400
        h = HLT.detect(a, q if day.quotes.n else None, rth_bounds(date), end_ns=day.t2000) if day.trades.n >= 2 else []
        ms = lambda x: (x - o) / 1e6
        halts[t] = [(ms(x.start_ns), ms(x.end_ns), ms(x.start_ns if announced_at_start else x.known_ns)) for x in h if x.excluded]
        end = o + int((CLOSE + 60_000) * 1e6)
        i, j = int(np.searchsorted(a["ts"], end)), int(np.searchsorted(q["ts"], end)) if day.quotes.n else 0
        tapes[t] = ((ms(a["ts"][:i]), a["price"][:i], a["size"][:i].astype(float)),
                    tuple(np.asarray(c, dtype=float) for c in ((ms(q["ts"][:j]), q["bid"][:j], q["ask"][:j], q["bsz"][:j], q["asz"][:j]) if j else [np.zeros(0)] * 5)))
    return slow, tapes, halts
