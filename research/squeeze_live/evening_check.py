"""PLAN_evening.md, test 2: three sessions of the reference trades (seed 7) recorded, checked untouched, then with ten errors planted one at a time. `evening_check.py K` = the K-th of the three; `list` names them."""
import copy
import os
import shutil
import sys
import tempfile
import time

sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dataclasses import asdict

import numpy as np
import pandas as pd
from day_from_archive import session

from Terminal.replay_terminal.live import evening as E
from Terminal.replay_terminal.live.runner import play


def errors(j, s):
    """{what must be found: (journal, statement)} with one error each."""
    out = {}
    first = next(x["ticker"] for x in j if x["what"] == "signal")

    def plant(kind, f):
        a, b = copy.deepcopy(j), copy.deepcopy(s)
        r = f(a, b)
        out[kind] = r if r is not None else (a, b)
    buy = lambda b: next(o for o in b if o["ticker"] == first and o["side"] == "buy" and o["fills"])
    sale = lambda b: [o for o in b if o["ticker"] == first and o["side"] == "sell" and o["fills"]][0]
    other = next(x["ticker"] for x in j if x["what"] == "joined" and x["ticker"] != first) if sum(x["what"] == "joined" for x in j) > 1 else "ZZZZ"

    plant("join missing", lambda a, b: ([x for x in a if not (x["what"] == "joined" and x["ticker"] == first)], b))
    plant("join in another minute", lambda a, b: next(x for x in a if x["what"] == "joined").update(minute=next(x for x in a if x["what"] == "joined")["minute"] + 1))
    plant("buy missed", lambda a, b: ([x for x in a if not (x.get("ticker") == first and x["what"] not in ("joined",))], [o for o in b if o["ticker"] != first]))

    def extra(a, b):
        for o in copy.deepcopy([o for o in b if o["ticker"] == first]):
            o.update(ticker=other + "X", id="X" + o["id"])
            b.append(o)
        a += [{**x, "ticker": other + "X", "id": "X" + x["id"]} for x in a if x["what"] == "filled" and x["ticker"] == first]
    plant("buy without a signal", extra)

    def size(a, b):
        for o in b:
            if o["ticker"] == first:
                o["qty"] *= 2
                o["fills"] = [(t, 2 * n, p) for t, n, p in o["fills"]]
        for x in a:
            if x["what"] == "filled" and x["ticker"] == first:
                x["shares"] *= 2
    plant("wrong size", size)

    def late(a, b):
        o = buy(b)
        o["began"] += 30_000
        o["fills"] = [(t + 30_000, n, p) for t, n, p in o["fills"]]
        for k in b:
            if k["id"] == o["id"] + "S":
                k["began"] += 30_000
    plant("buy late", late)

    def early(a, b):
        o = sale(b)
        cut = buy(b)["fills"][0][0] + 300_000.0
        o["began"] = cut
        o["fills"] = [(cut + 500, n, p) for t, n, p in o["fills"]]
        o["ended"] = cut + 500
    plant("sold early", early)

    def nostop(a, b):
        t0 = buy(b)["fills"][-1][0]
        for o in b:
            if o["ticker"] == first and o["kind"] == "stop":
                o["began"] = max(o["began"], t0 + 120_000.0)
    plant("no stop", nostop)

    def twice(a, b):
        o = copy.deepcopy(sale(b))
        o["id"] += "again"
        b.append(o)
        a.append(dict(now=o["fills"][-1][0], what="filled", ticker=first, id=o["id"], shares=sum(f[1] for f in o["fills"]), price=o["fills"][0][2]))
    plant("sold twice", twice)
    plant("books differ", lambda a, b: next(x for x in a if x["what"] == "filled").update(price=next(x for x in a if x["what"] == "filled")["price"] * 1.01))
    return out


if __name__ == "__main__":
    ref = pd.read_parquet("Terminal/replay_terminal/user/backtests/0c18bcf72458/trades.parquet")
    days = np.random.default_rng(7).choice(sorted(ref.date.unique()), 3, replace=False).tolist()
    if sys.argv[1] == "list":
        sys.exit(print(days))
    d, t0 = days[int(sys.argv[1])], time.time()
    slow, tapes, halts = session(d)
    j, b = play(slow, tapes, halts)
    tmp = tempfile.mkdtemp()
    f = os.path.join(tmp, "day")
    E.save_day(f, dict(day=d, as_of=d, stocks={t: asdict(s) for t, s in slow.items()}, problems={}), tapes, halts, j, b.statement())
    print(d, "| stocks", len(slow), "| size on disk", round(sum(os.path.getsize(os.path.join(f, x)) for x in os.listdir(f)) / 1e6), "MB")
    code = E.main([f])
    slow, tapes, halts, j, s = E.load_day(f)
    shutil.rmtree(tmp)
    rj, rb = play(slow, tapes, halts)
    rs, found = rb.statement(), 0
    for kind, (a, c) in errors(j, s).items():
        k = [x for x in E.compare(a, c, rj, rs, halts)[0]]
        hit = any(x["kind"] == kind for x in k)
        found += hit
        print(f"  planted: {kind:<24} {'found' if hit else 'NOT FOUND'} | {'; '.join(sorted({x['kind'] for x in k}))}")
    print("untouched day clean:", code == 0, "| planted 10, found", found, "|", round(time.time() - t0), "s")
