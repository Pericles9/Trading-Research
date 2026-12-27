"""PLAN_evening.md, test 1: `runner_replay.py K N` = part K of N of the 49 sessions of the reference trades through live/runner.py. Prints every trade that differs."""
import os
import sys
import time

sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pandas as pd
from day_from_archive import session

from Terminal.replay_terminal.live.runner import play

K, N, t0 = int(sys.argv[1]), int(sys.argv[2]), time.time()
ref = pd.read_parquet("Terminal/replay_terminal/user/backtests/0c18bcf72458/trades.parquet")
days = sorted(ref.date.unique())[K::N]
same = n = 0
for d in days:
    j, b = play(*session(d), stops_awake=False)
    mine, open_ = [], {}
    for t, _, tk, side, k, px in b.fills:
        if side == "buy":
            open_[tk] = (t, px)
        else:
            mine.append((tk, *open_.pop(tk), t, px))
    want = [(r.ticker, r.entry_t, r.entry_px, r.exit_t, r.exit_px) for r in ref[ref.date == d].itertuples()]
    hit = [w for w in want if any(w[0] == m[0] and all(abs(x - y) < 2e-3 for x, y in zip(w[1:], m[1:])) for m in mine)]
    n, same = n + len(mine), same + len(hit)
    if len(hit) != len(want) or len(mine) != len(want):
        print(d, "backtest", want, "| runner", mine, "| alarms", [x for x in j if x["what"] == "ALARM"][:3])
print("part", K, "| sessions", len(days), "| backtest trades", int(ref.date.isin(days).sum()), "| runner trades", n, "| identical", same, "|", round(time.time() - t0), "s")
