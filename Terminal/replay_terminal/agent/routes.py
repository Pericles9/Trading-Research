"""The agent tools over HTTP, on the terminal's own server (registered from backtest/routes.py, which shares its job registry, so a batch an agent starts here shows in the Backtest panel's queue).

    GET  /api/agent/tools                -> {tools: [{name, description, inputSchema}]}
    POST /api/agent/call/{tool}          body: the arguments object -> {ok: true, result} | {ok: false, error, detail, data?} with 400 / 403 / 404 / 409 / 422

Bound to 127.0.0.1 like the rest of the server: it is for agents on this machine (curl, a script, an MCP-less client)."""
from __future__ import annotations

from . import tools as T
from .service import Service, ToolError


def add_routes(routes, A, jobs, run, _json) -> None:
    svc = Service(A, jobs, transport="http")

    @routes.get("/api/agent/tools")
    async def agent_tools(req):
        return _json({"tools": T.specs(), "start_here": "POST /api/agent/call/guide with {} returns the agent guide (AGENTS.md)"})

    @routes.post("/api/agent/call/{tool}")
    async def agent_call(req):
        name = req.match_info["tool"]
        try:
            args = await req.json() if req.can_read_body else {}
        except Exception:                                            # noqa: BLE001
            return _json({"ok": False, "error": "bad_json", "detail": "the body must be a JSON object of arguments"}, 400)
        try:
            out = await run(T.call, svc, name, args)
        except ToolError as e:
            return _json({"ok": False, **T.error_view(e)}, e.status)
        except Exception as e:                                       # noqa: BLE001
            import traceback
            traceback.print_exc()
            return _json({"ok": False, "error": "internal_error", "detail": f"{type(e).__name__}: {e}"}, 500)
        return _json({"ok": True, "result": out})


__all__ = ["add_routes"]
