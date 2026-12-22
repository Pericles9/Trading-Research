"""moon_mbo_v (verifier) driver, copied from moon_mbo/rt.py: run a list of Replay Terminal tool calls in ONE process (same tools as the CLI; avoids the per-call startup self-test).
Usage: rt.py calls.json out.json   calls.json = [{"tool": ..., "args": {...}}, ...]; start_batch waits for its job. Source fields may be given as
{"source_file": path}."""
import json, sys, time, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..")))
os.environ.setdefault("RT_AGENT_FULL_TIER", "1")


def main():
    from Terminal.replay_terminal.agent import tools as T
    from Terminal.replay_terminal.agent.service import Service, ToolError
    calls = json.load(open(sys.argv[1]))
    svc = Service(transport="cli")
    res = []
    for c in calls:
        a = dict(c["args"])
        if "source_file" in a:
            a["source"] = open(a.pop("source_file")).read()
        t0 = time.time()
        try:
            out = T.call(svc, c["tool"], a)
            if c["tool"] == "start_batch" and out.get("status") in ("queued", "running"):
                jid = out["id"]
                while True:
                    out = svc.job_status(jid, 30.0)
                    print(f"[{time.strftime('%H:%M:%S')}] job {jid}: {out['status']} {out['n_done']}/{out['n_total']} ev, {out['n_trades']} trades", file=sys.stderr, flush=True)
                    if out["status"] not in ("queued", "running"):
                        break
            if c["tool"] == "start_sweep" and (out.get("sweep") or out.get("id")):            # verifier addition: wait for every point of a sweep
                sid = out.get("sweep") or out["id"]
                while True:
                    time.sleep(30)
                    out = T.call(svc, "sweep_status", {"sweep_id": sid})
                    print(f"[{time.strftime('%H:%M:%S')}] sweep {sid}: saved {out.get('n_saved')} pending {out.get('pending')}", file=sys.stderr, flush=True)
                    if not out.get("pending"):
                        break
            r = {"tool": c["tool"], "ok": True, "result": out}
        except ToolError as e:
            r = {"tool": c["tool"], "ok": False, **T.error_view(e)}
        r["secs"] = round(time.time() - t0, 1)
        res.append(r)
        print(f"== {c['tool']} ok={r['ok']} {r['secs']}s", file=sys.stderr, flush=True)
        json.dump(res, open(sys.argv[2], "w"), default=str, indent=1)


if __name__ == "__main__":
    main()
