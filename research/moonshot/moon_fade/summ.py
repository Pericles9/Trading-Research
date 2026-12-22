"""moon_fade: one-line summary of a start_batch result (stdin) appended to research/moonshot/moon_fade/runs.log."""
import json, sys
lab = sys.argv[1]
try:
    r = json.loads(sys.stdin.read())
    if not r.get("ok"): line = f"{lab} | ERROR {r.get('error')} {str(r.get('detail'))[:300]}"
    else:
        x = r["result"]; run = x.get("run") or {}; s = run.get("summary", {}); c = run.get("config", {})
        nb = s.get("net_bp", {}); nc = s.get("net_cents", {}); ci0 = s.get("net_bp_ci_by_ticker") or {}; ci = [round(ci0.get('lo') or float('nan')), round(ci0.get('hi') or float('nan'))]; ctl = s.get("control") or {}
        line = (f"{lab} | run {x.get('run_hash')} | n={s.get('n')} ev={s.get('n_events')} tk={s.get('n_tickers')} | net_bp mean={nb.get('mean', float('nan')):.1f} med={nb.get('median', float('nan')):.1f} "
                f"CI_tk={ci} | cents mean={nc.get('mean', float('nan')):.2f} | win={(s.get('win_rate') or {}).get('share')} pnl_usd={s.get('total_pnl_usd')} | ctl p_ge={ctl.get('p_ge')} ctl_null={ctl.get('null_mean')} | params={c.get('params')}")
except Exception as e:
    line = f"{lab} | PARSE ERROR {e}"
print(line); open("research/moonshot/moon_fade/runs.log", "a").write(line + "\n")
