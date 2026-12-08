"""The agent interface (agent/): the tool registry and its documentation, argument validation, the MCP protocol (in process and as a real subprocess), the CLI, the HTTP routes, and the rules
an agent cannot switch off (2025 sealed, full tier refused, strategies installed only after their self-test, library fields the human owns). Everything writes to temporary folders: the strategy
folder, user/ and the library file are redirected, never the real ones."""
import asyncio
import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
APP = Path(__file__).resolve().parents[1]
TK, DATE = "ABOS", "2023-05-05"

GOOD = '''"""Agent test strategy: enter on a trade-rate burst."""
from Terminal.replay_terminal.backtest.strategy import Exits, Int, Number, Plan, Size, strategy


@strategy(id="agent_t", name="Agent test (long)", category="Agent",
          params=(Number("z", "Entry z above", 0.0, min=-5.0, max=10.0), Int("hold_s", "Max hold (s)", 60, min=10, max=3600)),
          settings={"session": "rth", "step_s": 5})
def signals(ctx, p):
    """Enter when trades per minute run p.z rolling standard deviations above their 15-minute mean."""
    z = ctx.value("rz(trades_per_min, 900)")
    return Plan(enter=ctx.rth() & ~ctx.halted() & (z > p["z"]), exits=Exits(stop_bp=150, trail_bp=100, max_hold_s=p["hold_s"]), size=Size(notional=2000), min_gap_s=30, max_trades=10)
'''

PEEK = '''"""Reads the future: must never be installed."""
import numpy as np
from Terminal.replay_terminal.backtest.strategy import Exits, Plan, Size, strategy


@strategy(id="agent_peek", name="Agent peek", category="Agent")
def signals(ctx, p):
    """Enters where the price 60 points later is higher."""
    px = np.asarray(ctx.value("price"), dtype=float)
    return Plan(enter=ctx.rth() & (np.roll(px, -60) > px), exits=Exits(max_hold_s=120), size=Size(notional=2000))
'''


@pytest.fixture()
def sandbox(tmp_path, monkeypatch):
    """user/, the library file and the strategy folder in tmp_path; the strategy registry starts empty and is restored afterwards."""
    from Terminal.replay_terminal import config as C
    from Terminal.replay_terminal import backtest as B
    from Terminal.replay_terminal.backtest import library, store
    strat = tmp_path / "strategies"
    strat.mkdir()
    monkeypatch.setattr(C, "USER_DIR", tmp_path / "user")
    monkeypatch.setattr(store, "DIR", tmp_path / "user" / "backtests")
    monkeypatch.setattr(library, "PATH", tmp_path / "user" / "strategy_library.json")
    monkeypatch.setattr(B, "DIR", strat)
    monkeypatch.setattr(B, "_files", {})
    monkeypatch.setattr(B, "_registry", {})
    return tmp_path


@pytest.fixture(scope="module")
def app():
    from Terminal.replay_terminal.plotting.load import Loader
    return Loader().app


def _svc(app):
    from Terminal.replay_terminal.agent.service import Service
    return Service(app)


# ---------------------------------------------------------------- the registry and its documentation
def test_every_tool_has_a_method_a_schema_and_a_line_in_the_guide():
    from Terminal.replay_terminal.agent import tools as T
    from Terminal.replay_terminal.agent.service import Service
    guide = (APP / "AGENTS.md").read_text(encoding="utf-8")
    assert len(T.NAMES) == len(set(T.NAMES)) >= 20
    for name, desc, sc in T.TOOLS:
        assert callable(getattr(Service, name, None)), name
        assert desc and sc["type"] == "object" and set(sc["required"]) <= set(sc["properties"]), name
        assert f"| `{name}` |" in guide, f"AGENTS.md's tool table does not document {name}"
        import inspect
        sig = set(inspect.signature(getattr(Service, name)).parameters) - {"self"}
        assert set(sc["properties"]) <= sig, f"{name}: schema arguments {set(sc['properties']) - sig} have no parameter"
    for code in ("sealed", "full_tier_human_only", "selftest_failed", "exists"):
        assert f"`{code}`" in guide


def test_arguments_are_validated_and_defaults_filled():
    from Terminal.replay_terminal.agent import tools as T
    from Terminal.replay_terminal.agent.service import ToolError
    assert T.validate("list_runs", {}) == {"limit": 20, "include_single": False}
    assert T.validate("probe", {"ticker": "A", "date": "2020-01-02", "exprs": ["price"], "step_s": "10"})["step_s"] == 10.0
    for name, args, frag in (("nope", {}, "no tool"), ("probe", {"ticker": "A"}, "missing"), ("list_runs", {"limit": "x"}, "integer"), ("list_runs", {"bogus": 1}, "unknown"),
                             ("probe", {"ticker": "A", "date": "d", "exprs": [1]}, "list of strings"), ("probe", {"ticker": "A", "date": "d", "exprs": ["x"], "session": "night"}, "one of"),
                             ("record_note", {"strategy": "a", "status": "rejected"}, "unknown"), ("list_runs", {"include_single": 1}, "boolean")):
        with pytest.raises(ToolError, match=frag):
            T.validate(name, args)


# ---------------------------------------------------------------- MCP
def test_mcp_protocol_in_process():
    from Terminal.replay_terminal.agent.mcp import Server
    from Terminal.replay_terminal.agent.service import Service
    srv = Server(Service())
    r = srv.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}})
    assert r["result"]["protocolVersion"] == "2024-11-05" and r["result"]["capabilities"] == {"tools": {"listChanged": False}} and "guide" in r["result"]["instructions"]
    assert srv.handle({"jsonrpc": "2.0", "id": 2, "method": "initialize", "params": {"protocolVersion": "1999-01-01"}})["result"]["protocolVersion"] == "2025-06-18"
    assert srv.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    assert srv.handle({"jsonrpc": "2.0", "id": 3, "method": "ping"})["result"] == {}
    tl = srv.handle({"jsonrpc": "2.0", "id": 4, "method": "tools/list"})["result"]["tools"]
    assert {t["name"] for t in tl} >= {"guide", "write_strategy", "start_batch", "probe"} and all("inputSchema" in t for t in tl)
    assert srv.handle({"jsonrpc": "2.0", "id": 5, "method": "resources/list"})["error"]["code"] == -32601
    assert srv.handle({"id": 6, "method": "x"})["error"]["code"] == -32600
    g = srv.handle({"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "guide", "arguments": {}}})["result"]
    assert g["isError"] is False and g["structuredContent"]["markdown"].startswith("# Replay Terminal") and json.loads(g["content"][0]["text"])["path"].endswith("AGENTS.md")
    bad = srv.handle({"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": {"name": "probe", "arguments": {"ticker": "AAA", "date": "2025-02-03", "exprs": ["price"]}}})["result"]
    assert bad["isError"] is True and bad["structuredContent"]["error"] == "sealed"
    unk = srv.handle({"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "rm_rf", "arguments": {}}})["result"]
    assert unk["isError"] and unk["structuredContent"]["error"] == "unknown_tool"
    batch = srv.handle([{"jsonrpc": "2.0", "id": 10, "method": "ping"}, {"jsonrpc": "2.0", "method": "notifications/x"}])
    assert [m["id"] for m in batch] == [10]


def test_mcp_serve_writes_only_protocol_lines_to_stdout(capsys):
    from Terminal.replay_terminal.agent.mcp import serve
    from Terminal.replay_terminal.agent.service import Service

    class Noisy(Service):
        def guide(self):
            print("a strategy printing to stdout")                 # must land on stderr
            return {"markdown": "x", "path": "AGENTS.md"}
    inp = io.BytesIO(b'{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}\nnot json\n\n'
                     b'{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"guide","arguments":{}}}\n')
    out = io.BytesIO()
    assert serve(inp, out, Noisy()) == 0
    lines = out.getvalue().decode().splitlines()
    msgs = [json.loads(x) for x in lines]
    assert [m.get("id") for m in msgs] == [1, None, 2] and msgs[1]["error"]["code"] == -32700 and msgs[2]["result"]["isError"] is False
    assert "a strategy printing to stdout" in capsys.readouterr().err
    assert sys.stdout is not sys.stderr, "serve() restores stdout"


def test_mcp_server_starts_from_the_repository_config_in_another_folder(tmp_path):
    cfg = json.loads((ROOT / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]["replay-terminal"]
    assert cfg["args"] == ["-m", "Terminal.replay_terminal.agent", "mcp"] and Path(cfg["env"]["PYTHONPATH"]).resolve() == ROOT.resolve()
    cmd = [sys.executable, *cfg["args"]]                             # the interpreter running the tests (the config names the project's .venv one)
    msgs = (b'{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18"}}\n{"jsonrpc":"2.0","method":"notifications/initialized"}\n'
            b'{"jsonrpc":"2.0","id":2,"method":"tools/list"}\n'
            b'{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"run_event","arguments":{"strategy":"x","ticker":"AAA","date":"2025-06-02"}}}\n')
    p = subprocess.run(cmd, input=msgs, capture_output=True, cwd=tmp_path, env={**os.environ, **cfg["env"]}, timeout=600)
    out = [json.loads(x) for x in p.stdout.decode("utf-8").splitlines()]
    assert p.returncode == 0 and [m["id"] for m in out] == [1, 2, 3], p.stderr.decode()[-2000:]
    assert out[0]["result"]["serverInfo"]["name"] == "replay-terminal" and len(out[1]["result"]["tools"]) >= 20
    assert out[2]["result"]["isError"] and out[2]["result"]["structuredContent"]["error"] in ("sealed", "unknown_strategy")


# ---------------------------------------------------------------- CLI
def test_cli_prints_json_and_exits_1_on_a_refusal(tmp_path):
    env = {**os.environ, "PYTHONPATH": str(ROOT), "PYTHONIOENCODING": "utf-8"}
    p = subprocess.run([sys.executable, "-m", "Terminal.replay_terminal.agent", "call", "probe", '{"ticker":"AAA","date":"2025-02-03","exprs":["price"]}'],
                       capture_output=True, cwd=tmp_path, env=env, timeout=600)
    assert p.returncode == 1 and json.loads(p.stdout) == {"ok": False, "error": "sealed", "detail": json.loads(p.stdout)["detail"]}
    p = subprocess.run([sys.executable, "-m", "Terminal.replay_terminal.agent", "tools"], capture_output=True, cwd=tmp_path, env=env, timeout=600)
    assert p.returncode == 0 and len(json.loads(p.stdout)["tools"]) >= 20
    p = subprocess.run([sys.executable, "-m", "Terminal.replay_terminal.agent", "call", "list_runs", "{not json"], capture_output=True, cwd=tmp_path, env=env, timeout=600)
    assert p.returncode == 1 and json.loads(p.stdout)["error"] == "bad_json"


# ---------------------------------------------------------------- the rules
def test_2025_and_full_tier_are_refused_whatever_the_terminal_shows(sandbox, app, monkeypatch):
    from Terminal.replay_terminal.agent import tools as T
    from Terminal.replay_terminal.agent.service import ToolError
    (sandbox / "strategies" / "agent_t.py").write_text(GOOD, encoding="utf-8")
    monkeypatch.setitem(app.settings, "show_sealed_2025", True)         # the human shows 2025 in the terminal: the agent still may not read it
    svc = _svc(app)
    for name, args in (("probe", {"ticker": "AAA", "date": "2025-03-03", "exprs": ["price"]}), ("run_event", {"strategy": "agent_t", "ticker": "AAA", "date": "2025-03-03"}),
                       ("list_events", {"events": {"kind": "list", "events": ["AAA:2025-03-03"]}}), ("start_batch", {"strategy": "agent_t", "events": {"kind": "list", "events": [f"{TK}:{DATE}", "AAA:2025-03-03"]}})):
        with pytest.raises(ToolError) as e:
            T.call(svc, name, args)
        assert e.value.code == "sealed" and e.value.status == 403, (name, e.value.code)
    full = {"kind": "filter", "date_from": "2023-01-01", "date_to": "2023-01-31"}
    monkeypatch.delenv("RT_AGENT_FULL_TIER", raising=False)
    with pytest.raises(ToolError) as e:
        T.call(svc, "start_batch", {"strategy": "agent_t", "events": full})
    assert e.value.code == "full_tier_human_only" and e.value.data["tier"] == "full"
    monkeypatch.setenv("RT_AGENT_FULL_TIER", "1")                      # the human's switch only lets the engine's own gate decide: no dev run of this configuration yet
    with pytest.raises(ToolError) as e:
        T.call(svc, "start_batch", {"strategy": "agent_t", "events": full})
    assert e.value.code == "full_tier_needs_dev_run"
    r = T.call(svc, "list_events", {"events": {"kind": "filter"}, "limit": 0})                  # one job may cover the whole pre-2025 universe, and nothing in it is 2025
    assert r["tier"] == "full" and r["n"] > 15000 and max(r["years"]) == "2024" and r["full_tier_enabled"] is True
    env = json.loads((ROOT / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]["replay-terminal"]["env"]
    assert env["RT_AGENT_FULL_TIER"] == "1"                             # switched on by the human, 2026-12-07


def test_a_strategy_is_installed_only_after_its_self_test(sandbox, app):
    from Terminal.replay_terminal import backtest as B
    from Terminal.replay_terminal.agent import tools as T
    from Terminal.replay_terminal.agent.service import ToolError
    from Terminal.replay_terminal.backtest import library as L
    svc = _svc(app)
    sd = sandbox / "strategies"
    for src, sid, code in (("def f(:\n", "agent_t", "syntax_error"), ("raise RuntimeError('boom')\n", "agent_t", "import_error"), ("x = 1\n", "agent_t", "not_one_strategy"),
                           (GOOD, "agent_other", "id_mismatch"), (PEEK, "agent_peek", "selftest_failed")):
        with pytest.raises(ToolError) as e:
            T.call(svc, "write_strategy", {"strategy": sid, "source": src})
        assert e.value.code == code, (code, e.value.code, str(e.value))
        assert sorted(p.name for p in sd.iterdir()) == [] or all(p.name == "__pycache__" for p in sd.iterdir()), "a refused file leaves nothing behind (no staging file, no install)"
    assert any("REPLAY" in p for p in e.value.data["problems"]), "the look-ahead is named"
    tpl = T.call(svc, "strategy_template", {"strategy": "agent_tpl"})
    assert 'category="Agent"' in tpl["source"] and T.call(svc, "write_strategy", {"strategy": "agent_tpl", "source": tpl["source"]})["installed"]
    r = T.call(svc, "write_strategy", {"strategy": "agent_t", "source": GOOD, "log": "first version"})
    assert r["installed"] and r["backup"] is None and (sd / "agent_t.py").read_text(encoding="utf-8") == GOOD and B.get("agent_t").source_sha == r["sha"]
    with pytest.raises(ToolError) as e:
        T.call(svc, "write_strategy", {"strategy": "agent_t", "source": GOOD})
    assert e.value.code == "exists" and e.value.status == 409
    r2 = T.call(svc, "write_strategy", {"strategy": "agent_t", "source": GOOD.replace("min_gap_s=30", "min_gap_s=45"), "overwrite": True, "log": "longer gap"})
    assert r2["backup"] and (sandbox / "user" / "agent" / "strategy_backups").is_dir() and r2["sha"] != r["sha"]
    log = [e["text"] for e in L.get_strategy("agent_t")["entries"]]
    assert log[0].startswith("[agent] replaced") and "longer gap" in log[0] and log[1].startswith("[agent] wrote") and "first version" in log[1]
    assert T.call(svc, "check_strategy", {"strategy": "agent_t"})["passed"] is True
    got = T.call(svc, "get_strategy", {"strategy": "agent_t"})
    assert got["offered"] and "min_gap_s=45" in got["source"] and got["library"]["log"][0]["text"].startswith("[agent]")
    assert [s["id"] for s in T.call(svc, "list_strategies", {})["strategies"]] == ["agent_t", "agent_tpl"] or {"agent_t", "agent_tpl"} <= {s["id"] for s in T.call(svc, "list_strategies", {})["strategies"]}


# ---------------------------------------------------------------- the workflow on a real event
def test_probe_run_batch_and_record_on_a_real_event(sandbox, app):
    from Terminal.replay_terminal.agent import tools as T
    from Terminal.replay_terminal.agent.service import ToolError
    from Terminal.replay_terminal.backtest import library as L, store
    svc = _svc(app)
    T.call(svc, "write_strategy", {"strategy": "agent_t", "source": GOOD})
    pr = T.call(svc, "probe", {"ticker": TK, "date": DATE, "exprs": ["price", "rz(trades_per_min, 900)", "fwd(price, 60)", "no_such_thing"], "points": 3})
    v = {x["expr"]: x for x in pr["values"]}
    assert pr["n_in_session"] > 0 and v["price"]["n_blank"] < v["price"]["n"] and v["price"]["quantiles"]["min"] > 0 and len(v["price"]["points"]) == 3
    assert "reads the future" in v["fwd(price, 60)"]["error"] and "not an indicator" in v["no_such_thing"]["error"] and "tau_ms" not in pr["context"]
    one = T.call(svc, "run_event", {"strategy": "agent_t", "ticker": TK, "date": DATE, "trades_limit": 2})
    assert one["n_trades"] > 0 and len(one["trades"]) == min(2, one["n_trades"]) and one["run_hash"] and store.exists(one["run_hash"]) and one["cached"] is False
    t0 = one["trades"][0]
    assert {"net_bp", "net_cents", "net_stack_bp", "gross_bp", "entry_t_et"} <= set(t0) and t0["entry_t_et"] >= "09:30"
    assert T.call(svc, "run_event", {"strategy": "agent_t", "ticker": TK, "date": DATE})["cached"] is True
    cut = T.call(svc, "run_event", {"strategy": "agent_t", "ticker": TK, "date": DATE, "clock_ms": t0["entry_t"] + 1000.0})
    assert cut["run_hash"] is None and cut["clock_et"]
    with pytest.raises(ToolError) as e:
        T.call(svc, "run_event", {"strategy": "agent_t", "ticker": TK, "date": DATE, "params": {"zz": 1}})
    assert e.value.code == "bad_params"
    job = T.call(svc, "start_batch", {"strategy": "agent_t", "params": {"hold_s": 90}, "events": {"kind": "list", "events": [f"{TK}:{DATE}"]}, "workers": 0, "label": "test", "wait_s": 300})
    assert job["status"] == "done" and job["run"]["summary"]["n"] > 0 and job["run"]["config"]["label"] == "[agent] test" and job["results_url"].endswith(job["run_hash"])
    rh = job["run_hash"]
    assert T.call(svc, "job_status", {"job_id": job["id"]})["status"] == "done" and any(j["id"] == job["id"] for j in T.call(svc, "list_jobs", {})["jobs"])
    run = T.call(svc, "get_run", {"run_hash": rh})
    assert run["config"]["params"]["hold_s"] == 90 and run["summary"]["net_bp"]["n"] == run["summary"]["n_closed"] and run["events"][0]["ticker"] == TK
    tr = T.call(svc, "get_trades", {"run_hash": rh, "limit": 1})
    assert tr["n"] == run["n_trades"] and len(tr["trades"]) == 1
    runs = T.call(svc, "list_runs", {"strategy": "agent_t"})["runs"]
    assert [r["hash"] for r in runs] == [rh] and runs[0]["current"] is True and runs[0]["changed"] == [["hold_s", 90]]
    L.set_run(rh, note="the human's note")
    rec = T.call(svc, "record_note", {"strategy": "agent_t", "entry": "hold 90 on one event", "run_hash": rh, "run_note": "one event only"})
    assert rec["entry"]["text"] == "[agent] hold 90 on one event" and rec["run"]["note"] == "the human's note\n[agent] one event only"
    with pytest.raises(ToolError):
        T.call(svc, "record_note", {"strategy": "agent_t"})
    lib = {s["id"]: s for s in T.call(svc, "library", {})["strategies"]}
    assert lib["agent_t"]["newest_run"]["hash"] == rh and lib["agent_t"]["status"] == "" and lib["agent_t"]["n_entries"] >= 2


# ---------------------------------------------------------------- HTTP
def test_http_routes_serve_the_same_tools(sandbox):
    from aiohttp.test_utils import TestClient, TestServer
    from Terminal.replay_terminal.server import make_app

    async def go():
        async with TestClient(TestServer(make_app())) as cl:
            tl = await (await cl.get("/api/agent/tools")).json()
            assert len(tl["tools"]) >= 20
            r = await cl.post("/api/agent/call/list_events", json={"events": {"kind": "dev"}, "limit": 2})
            j = await r.json()
            assert r.status == 200 and j["ok"] and j["result"]["n"] == 50 and j["result"]["tier"] == "dev" and len(j["result"]["events"]) == 2
            r = await cl.post("/api/agent/call/probe", json={"ticker": "AAA", "date": "2025-01-02", "exprs": ["price"]})
            assert r.status == 403 and (await r.json())["error"] == "sealed"
            r = await cl.post("/api/agent/call/nope", json={})
            assert r.status == 404 and (await r.json())["error"] == "unknown_tool"
            r = await cl.post("/api/agent/call/list_runs", data=b"{bad", headers={"Content-Type": "application/json"})
            assert r.status == 400 and (await r.json())["error"] == "bad_json"
    asyncio.run(go())
