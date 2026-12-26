"""Tick check in the Terminal: all 1,222 watchlist days of 2023-24 of run 463488c8627e, other rest / gain settings.  terminal.py rest_min gain_pct"""
import sys, json, subprocess
c = json.load(open("Terminal/replay_terminal/user/backtests/463488c8627e/config.json")); r, g = map(int, sys.argv[1:3]); ev = [e if isinstance(e, str) else f"{e['ticker']}:{e['date']}" if isinstance(e, dict) else f"{e[0]}:{e[1]}" for e in c["events"]]
a = dict(strategy="squeeze_watchlist_breakout", params=dict(rest_min=r, gain_pct=g), events=dict(kind="list", events=ev, include_dropped=True), label=f"earlier entry: rest {r} min, up {g}% (failed its pre-set line on minute bars)", workers=2)
p = subprocess.run([sys.executable, "-m", "Terminal.replay_terminal.agent", "call", "start_batch", "-"], input=json.dumps(a), text=True, capture_output=True); print(p.stdout[:1500], p.stderr[-800:])
