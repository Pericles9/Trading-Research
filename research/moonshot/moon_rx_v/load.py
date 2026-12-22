import sys, os, json
sys.path.insert(0, os.getcwd())
from Terminal.replay_terminal.backtest import store
for rh in sys.argv[1:]:
    r = store.load(rh)
    c = r["config"]; t = r["trades"]; ev = r["events"]
    print("==", rh, c.get("strategy"), json.dumps(c.get("params")), json.dumps(c.get("settings")), c.get("events_desc"), c.get("created"), "ack", c.get("ack_frozen"), "control", c.get("control"))
    print(" trades", len(t), "events", len(ev), "ev_ok", int(ev["ok"].sum()) if "ok" in ev else None, "tickers", t["ticker"].nunique())
    print(" cols", list(t.columns))
    s = r.get("summary") or {}
    print(" summary keys", list(s.keys())[:30] if isinstance(s, dict) else type(s))
