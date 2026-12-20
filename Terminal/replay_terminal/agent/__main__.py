"""The agent interface from a shell: the same tools as the MCP server, JSON in and JSON out (no server needed).

    python -m Terminal.replay_terminal.agent tools [--schemas]               the tools (name and description; --schemas adds each argument schema)
    python -m Terminal.replay_terminal.agent call TOOL ['{"json": "args"}' | -] [--pretty]
                                                                              run one tool; arguments as a JSON object, or '-' to read them from stdin
    python -m Terminal.replay_terminal.agent guide                           print the agent guide (AGENTS.md)
    python -m Terminal.replay_terminal.agent mcp                             serve the tools over MCP (stdio); see .mcp.json

stdout is the JSON result: {"ok": true, "result": ...} or {"ok": false, "error": CODE, "detail": ...} (exit code 1). Progress and anything the data layer prints go to stderr.
A batch started from the CLI runs in this process, so `call start_batch` waits for it to finish (progress on stderr) and prints the finished job: a background job would die with the process.
So do `call build_dataset` and `call fit_model`: they wait for their task (progress on stderr)."""
from __future__ import annotations

import argparse
import json
import sys
import time


def _emit(obj, pretty: bool) -> None:
    sys.__stdout__.write(json.dumps(obj, ensure_ascii=False, indent=1 if pretty else None, default=str) + "\n")
    sys.__stdout__.flush()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m Terminal.replay_terminal.agent", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("tools")
    p.add_argument("--schemas", action="store_true")
    p = sub.add_parser("call")
    p.add_argument("tool")
    p.add_argument("args", nargs="?", default="{}")
    p.add_argument("--pretty", action="store_true")
    sub.add_parser("guide")
    sub.add_parser("mcp")
    a = ap.parse_args(argv)

    from . import tools as T
    if a.cmd == "tools":
        _emit({"tools": T.specs() if a.schemas else [{"name": n, "description": d} for n, d, _ in T.TOOLS]}, True)
        return 0
    if a.cmd == "mcp":
        from .mcp import serve
        return serve()
    from .service import Service, ToolError
    svc = Service(transport="cli")
    if a.cmd == "guide":
        sys.__stdout__.write(svc.guide()["markdown"])
        return 0
    sys.stdout = sys.stderr                                          # only the JSON result goes to stdout
    try:
        args = json.loads(sys.stdin.read() if a.args == "-" else a.args)
    except ValueError as e:
        _emit({"ok": False, "error": "bad_json", "detail": f"arguments must be a JSON object: {e}"}, a.pretty)
        return 1
    try:
        out = T.call(svc, a.tool, args)
        if a.tool == "start_batch" and out.get("status") in ("queued", "running"):
            jid = out["id"]
            while True:
                out = svc.job_status(jid, 5.0)
                print(f"[{time.strftime('%H:%M:%S')}] job {jid}: {out['status']} {out['n_done']}/{out['n_total']} events, {out['n_trades']} trades", file=sys.stderr, flush=True)
                if out["status"] not in ("queued", "running"):
                    break
        elif a.tool in ("build_dataset", "fit_model") and out.get("status") in ("queued", "running"):
            tid = out["id"]
            while True:
                out = svc.task_status(tid, 30.0)
                print(f"[{time.strftime('%H:%M:%S')}] task {tid}: {out['status']} {out['n_done']}/{out['n_total']} {out.get('message') or ''}", file=sys.stderr, flush=True)
                if out["status"] not in ("queued", "running"):
                    break
    except ToolError as e:
        _emit({"ok": False, **T.error_view(e)}, a.pretty)
        return 1
    _emit({"ok": True, "result": out}, a.pretty)
    return 0


if __name__ == "__main__":
    sys.exit(main())
