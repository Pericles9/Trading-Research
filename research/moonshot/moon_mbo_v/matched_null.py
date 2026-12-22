"""moon_mbo_v: compare a strategy run with the null-parameter run (short at the first RTH point after the crossing, same floor and exits) on the SAME events.
Usage: matched_null.py STRAT_RUN NULL_RUN"""
import os, sys
import pandas as pd
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..")))
os.environ.setdefault("RT_AGENT_FULL_TIER", "1")
from Terminal.replay_terminal.agent.service import Service
from ssr_borrow import trades
from subset_ci import ci

svc = Service(transport="cli")
a, b = trades(svc, sys.argv[1]), trades(svc, sys.argv[2])
m = a.merge(b, on=["ticker", "date"], suffixes=("", "_null"))
print(f"events in both: {len(m)} of {len(a)} strategy trades; tickers {m.ticker.nunique()}")
for col, name in [("net_bp", "strategy"), ("net_bp_null", "null (short at first point after crossing)")]:
    g = m[["ticker", col, "pnl_usd" if col == "net_bp" else "pnl_usd_null"]].rename(columns={col: "net_bp", "pnl_usd_null": "pnl_usd"})
    mu, lo, hi = ci(g)
    print(f"  {name}: mean {mu:.0f} bp [{lo:.0f}, {hi:.0f}]")
d = m.assign(net_bp=m.net_bp - m.net_bp_null)
mu, lo, hi = ci(d)
print(f"  difference strategy - null, same events: {mu:.0f} bp [{lo:.0f}, {hi:.0f}]")
