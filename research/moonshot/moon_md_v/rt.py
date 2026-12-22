"""moon_md_v (verifier copy of moon_md rt.py): several Replay Terminal tool calls in ONE process (CLI startup is slow on a shared machine). usage: python rt.py calls.json out_prefix ; calls.json = [["tool", {args}], ...].
Each result -> out_prefix_<k>_<tool>.json; one line per call on stdout. A call's args may be {"@file": path} for write_* (source read from that file)."""
import json, os, sys, time
sys.path.insert(0, os.getcwd())
os.environ.setdefault("RT_AGENT_FULL_TIER", "1")



def main():
    from Terminal.replay_terminal.agent import tools as T
    from Terminal.replay_terminal.agent.service import Service, ToolError
    calls = json.load(open(sys.argv[1], encoding="utf-8"))
    pref = sys.argv[2]
    svc = Service(transport="cli")
    for k, (tool, args) in enumerate(calls):
        if isinstance(args.get("source"), str) and args["source"].startswith("@"):
            args["source"] = open(args["source"][1:], encoding="utf-8").read()
        t0 = time.time()
        try:
            out = T.call(svc, tool, args)
            if tool in ("start_batch", "start_sweep") and isinstance(out, dict) and out.get("status") in ("queued", "running") and "id" in out:
                jid = out["id"]
                while True:
                    out = svc.job_status(jid, 60.0)
                    print(f"  [{time.strftime('%H:%M:%S')}] job {jid}: {out['status']} {out['n_done']}/{out['n_total']} ev, {out['n_trades']} trades", file=sys.stderr, flush=True)
                    if out["status"] not in ("queued", "running"):
                        break
            if tool == "start_sweep" and isinstance(out, dict) and "jobs" in out:
                for j in out["jobs"]:
                    while True:
                        js = svc.job_status(j["id"], 60.0)
                        print(f"  [{time.strftime('%H:%M:%S')}] sweep job {j['id']}: {js['status']} {js['n_done']}/{js['n_total']}", file=sys.stderr, flush=True)
                        if js["status"] not in ("queued", "running"):
                            break
                out = {"sweep_start": out, "status": T.call(svc, "sweep_status", {"sweep_id": out["sweep"]})}
            res = {"ok": True, "result": out}
        except ToolError as e:
            res = {"ok": False, **T.error_view(e)}
        except Exception as e:                                        # noqa: BLE001
            res = {"ok": False, "error": "exception", "detail": repr(e)}
        fn = f"{pref}_{k}_{tool}.json"
        json.dump(res, open(fn, "w", encoding="utf-8"), default=str, indent=1)
        r = res.get("result") if res["ok"] else None
        brief = ""
        if isinstance(r, dict):
            brief = " ".join(f"{x}={r.get(x)}" for x in ("run_hash", "status", "message") if r.get(x) is not None)[:300]
        print(f"[{k}] {tool} ok={res['ok']} {time.time()-t0:.0f}s -> {fn} {brief} {'' if res['ok'] else str(res.get('detail'))[:400]}", flush=True)


if __name__ == '__main__':
    main()
