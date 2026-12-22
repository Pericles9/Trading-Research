"""A Model Context Protocol server over stdio for the agent tools (tools.py): what Claude Code, Claude Desktop and other MCP clients connect to.

    python -m Terminal.replay_terminal.agent mcp          (the repository's .mcp.json registers it for Claude Code)

Written on the standard library only: the environment is offline (D14) and no MCP package is installed. It implements the part of the protocol a tool server needs: JSON-RPC 2.0 messages,
one per line on stdin / stdout; `initialize` (protocol version negotiated), `notifications/initialized`, `ping`, `tools/list`, `tools/call`; anything else with an id gets "method not found".

stdout carries the protocol and nothing else. Everything a strategy, an indicator or the data layer prints goes to stderr (sys.stdout is pointed there while the server runs, and the batch worker
processes it starts are told to do the same through RT_STDOUT_TO_STDERR=1). A tool's refusal is a normal result with isError = true and a JSON body {error, detail, data}; a crash inside a tool is
reported the same way with its traceback on stderr, and the server keeps serving."""
from __future__ import annotations

import json
import os
import sys
import traceback

from . import tools as T
from .service import Service, ToolError

SERVER = {"name": "replay-terminal", "version": "1.0.0"}
VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")                      # newest first; the client's version is used when we know it

INSTRUCTIONS = ("Research tools for the Replay Terminal (Mom_db): build indicators (any computation from data available at the time, including the other names of the day and fitted "
                "models), composites, datasets and walk-forward models, and strategies; backtest them; test their robustness; chart them. Everything is checked for look-ahead before it is "
                "accepted. Call `guide` first: it holds the standing rules (2025 sealed, no look-ahead, long or short with costs paid, exploration vs confirmation, costs in bp and cents, ticker-clustered "
                "uncertainty) and the workflow: library -> indicator_docs / list_indicators -> write_indicator or save_composite -> probe / plot -> (build_dataset -> write_model -> fit_model) "
                "-> write_strategy -> start_batch (dev sample to catch bugs, larger when the question needs it) -> robustness / start_sweep / start_grid -> record_note. Say what you are thinking with record_thought as you go.")


def _result(rid, result) -> dict:
    return {"jsonrpc": "2.0", "id": rid, "result": result}


def _error(rid, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}}


def _text(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=1, default=str)


class Server:
    def __init__(self, svc: Service | None = None):
        self.svc = svc or Service(transport="mcp")
        self.version = VERSIONS[0]

    def handle(self, msg) -> dict | list | None:
        """One JSON-RPC message (or a batch) -> the response(s), or None for a notification."""
        if isinstance(msg, list):
            out = [r for r in (self.handle(m) for m in msg) if r is not None]
            return out or None
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
            return _error(msg.get("id") if isinstance(msg, dict) else None, -32600, "invalid request")
        rid, method, params = msg.get("id"), msg["method"], msg.get("params") or {}
        notification = "id" not in msg
        try:
            if method == "initialize":
                want = str(params.get("protocolVersion") or "")
                self.version = want if want in VERSIONS else VERSIONS[0]
                res = {"protocolVersion": self.version, "capabilities": {"tools": {"listChanged": False}}, "serverInfo": SERVER, "instructions": INSTRUCTIONS}
            elif method == "ping":
                res = {}
            elif method == "tools/list":
                res = {"tools": T.specs()}
            elif method == "tools/call":
                res = self.call(str(params.get("name") or ""), params.get("arguments"))
            elif method.startswith("notifications/"):
                return None
            else:
                return None if notification else _error(rid, -32601, f"method not found: {method}")
        except Exception as e:                                       # noqa: BLE001  (never let one message take the server down)
            traceback.print_exc(file=sys.stderr)
            return None if notification else _error(rid, -32603, f"{type(e).__name__}: {e}")
        return None if notification else _result(rid, res)

    def call(self, name: str, args) -> dict:
        try:
            out, err = T.call(self.svc, name, args), False
        except ToolError as e:
            out, err = T.error_view(e), True
        except Exception as e:                                       # noqa: BLE001  (a bug or an unexpected strategy error: report it as a tool error, keep serving)
            traceback.print_exc(file=sys.stderr)
            out, err = {"error": "internal_error", "detail": f"{type(e).__name__}: {e}"}, True
        res = {"content": [{"type": "text", "text": _text(out)}], "isError": err}
        if self.version >= "2025-06-18":
            res["structuredContent"] = out
        return res


def serve(stdin=None, stdout=None, svc: Service | None = None) -> int:
    """Read JSON-RPC lines from stdin until it closes; write one response line per request to stdout."""
    inp = stdin or sys.stdin.buffer
    out = stdout or sys.stdout.buffer
    real_stdout = sys.stdout
    sys.stdout = sys.stderr                                          # anything printed by the data layer, an indicator or a strategy must not reach the protocol stream
    os.environ["RT_STDOUT_TO_STDERR"] = "1"                         # ... nor from the batch worker processes (backtest/jobs.py _init_worker)
    srv = Server(svc)
    try:
        for raw in inp:
            line = raw.decode("utf-8", "replace").strip() if isinstance(raw, bytes) else str(raw).strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except ValueError:
                resp = _error(None, -32700, "parse error")
            else:
                resp = srv.handle(msg)
            if resp is not None:
                data = (json.dumps(resp, ensure_ascii=False, default=str) + "\n").encode("utf-8")
                if hasattr(out, "write") and not hasattr(out, "encoding"):
                    out.write(data)
                else:
                    out.write(data.decode("utf-8"))
                out.flush()
    finally:
        sys.stdout = real_stdout
    return 0


__all__ = ["Server", "serve", "VERSIONS"]
