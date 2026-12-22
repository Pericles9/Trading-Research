"""moon_ml: run several Replay Terminal tool calls in ONE process (the CLI's per-call startup is slow when 5 agents share the machine).
usage: python rt.py calls.json out_prefix      calls.json = [["tool", {args}], ...]; each result -> out_prefix_<k>_<tool>.json, one summary line each on stdout."""
import json, sys, time, os
sys.path.insert(0, os.getcwd())
os.environ.setdefault("RT_AGENT_FULL_TIER", "1")
os.environ.setdefault("RT_INDICATOR_SELFTEST", "0")   # load-time self-tests only; write_indicator / write_strategy still self-test what they install
os.environ.setdefault("RT_STRATEGY_SELFTEST", "0")
from Terminal.replay_terminal.agent import tools as T
from Terminal.replay_terminal.agent.service import Service, ToolError


def main():
    calls = json.load(open(sys.argv[1], encoding="utf-8"))
    pref = sys.argv[2]
    svc = Service(transport="cli")
    for k, (tool, args) in enumerate(calls):
        t0 = time.time()
        try:
            out = T.call(svc, tool, args)
            if tool == "start_batch" and isinstance(out, dict) and out.get("status") in ("queued", "running"):
                jid = out["id"]
                while True:
                    out = svc.job_status(jid, 30.0)
                    print(f"  [{time.strftime('%H:%M:%S')}] job {jid}: {out['status']} {out['n_done']}/{out['n_total']} ev, {out['n_trades']} trades", file=sys.stderr, flush=True)
                    if out["status"] not in ("queued", "running"):
                        break
            elif tool in ("build_dataset", "fit_model") and isinstance(out, dict) and out.get("status") in ("queued", "running"):
                tid = out["id"]
                while True:
                    out = svc.task_status(tid, 60.0)
                    print(f"  [{time.strftime('%H:%M:%S')}] task {tid}: {out['status']} {out['n_done']}/{out['n_total']} {out.get('message') or ''}", file=sys.stderr, flush=True)
                    if out["status"] not in ("queued", "running"):
                        break
            res = {"ok": True, "result": out}
        except ToolError as e:
            res = {"ok": False, **T.error_view(e)}
        except Exception as e:
            res = {"ok": False, "error": "exception", "detail": repr(e)}
        fn = f"{pref}_{k}_{tool}.json"
        json.dump(res, open(fn, "w", encoding="utf-8"), default=str, indent=1)
        print(f"[{k}] {tool} ok={res['ok']} {time.time()-t0:.0f}s -> {fn} {'' if res['ok'] else str(res.get('detail'))[:300]}", flush=True)


if __name__ == "__main__":
    main()
