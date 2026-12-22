"""moon_rx_v runner: several Replay Terminal tool calls in one process; waits on batches and sweeps.
usage: python rtv.py calls.json out_prefix"""
import json, sys, time, os
sys.path.insert(0, os.getcwd())
os.environ.setdefault("RT_AGENT_FULL_TIER", "1")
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
                    print(f"  job {jid}: {out['status']} {out['n_done']}/{out['n_total']}", file=sys.stderr, flush=True)
                    if out["status"] not in ("queued", "running"):
                        break
            elif tool == "start_sweep" and isinstance(out, dict):
                sid = out.get("sweep") or out.get("sweep_id") or out.get("id")
                print("  sweep", sid, json.dumps(out, default=str)[:400], file=sys.stderr, flush=True)
                while True:
                    time.sleep(30)
                    try:
                        st = T.call(svc, "sweep_status", {"sweep_id": sid})
                    except ToolError as e:
                        print("  sweep_status err", e, file=sys.stderr, flush=True); continue
                    print(f"  sweep {sid}: saved {st.get('n_saved')} pending {st.get('pending')}", file=sys.stderr, flush=True)
                    if not st.get("pending"):
                        out = st
                        break
            res = {"ok": True, "result": out}
        except ToolError as e:
            res = {"ok": False, **T.error_view(e)}
        except Exception as e:
            res = {"ok": False, "error": "exception", "detail": repr(e)}
        fn = f"{pref}_{k}_{tool}.json"
        json.dump(res, open(fn, "w", encoding="utf-8"), default=str, indent=1)
        print(f"[{k}] {tool} ok={res['ok']} {time.time()-t0:.0f}s -> {fn} {'' if res['ok'] else str(res)[:400]}", flush=True)


if __name__ == "__main__":
    main()
