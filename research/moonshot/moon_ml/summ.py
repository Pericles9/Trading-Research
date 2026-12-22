import json, sys
def g(s, *ks):
    for k in ks:
        s = (s or {}).get(k) if isinstance(s, dict) else None
    return s
for fn in sys.argv[1:]:
    d = json.load(open(fn, encoding="utf-8"))
    if not d.get("ok"):
        print(fn, "ERROR", str(d)[:300]); continue
    run = d["result"].get("run") or d["result"]
    c, s = run.get("config", {}), run.get("summary", {})
    ctl = s.get("control") or {}
    out = {"hash": c.get("run_hash"), "params": c.get("params"), "events": c.get("events_desc", "")[:60], "n": s.get("n_closed"), "ev": s.get("n_events"), "tk": s.get("n_tickers"),
           "net_bp": round(g(s, "net_bp", "mean") or float("nan"), 1), "ci_tk": s.get("net_bp_ci_by_ticker"), "net_c": round(g(s, "net_cents", "mean") or float("nan"), 2),
           "gross_bp": round(g(s, "gross_bp", "mean") or float("nan"), 1), "pnl_total": round(s.get("total_pnl_usd") or 0, 0),
           "win": s.get("win_rate"), "ctl_p": ctl.get("p_ge"), "ctl_mean": ctl.get("mean_net_bp", ctl.get("null_mean"))}
    print(json.dumps(out, default=str))
