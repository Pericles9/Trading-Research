"""moon_mbo_v: exact locate-fee sensitivity of a saved short run. Locate is charged once per trade per share (engine._finish) and does not change entries or exits, so a
different locate_cents shifts each trade's net by -(delta cents) per share: net_bp by -delta/entry_px*100 bp... computed exactly here. Usage: locate_sens.py out/ssr_<hash>.csv [base_cents]"""
import sys
import numpy as np, pandas as pd
from subset_ci import ci  # noqa: E402  (same folder)

t = pd.read_csv(sys.argv[1]); base = float(sys.argv[2]) if len(sys.argv) > 2 else 2.0
for loc in (0.0, 2.0, 5.0):
    d = (loc - base) / 100.0                                   # $ per share
    u = t.copy()
    u["net_bp"] = t.net_bp - d / t.entry_px * 1e4
    u["pnl_usd"] = t.pnl_usd - d * t.shares
    m, lo, hi = ci(u)
    print(f"locate {loc:.0f}c: n={len(u)} mean {m:.0f} bp [{lo:.0f}, {hi:.0f}] net cents {(t.net_cents - d*100).mean():.1f} total ${u.pnl_usd.sum():,.0f} win {100*(u.net_bp>0).mean():.0f}%")
