"""Agent runs (agent/runs.py, /api/agent-runs): transcripts in, a record of every step out. Everything runs on made-up transcripts in a temporary directory, never the real ~/.claude or user/agent_runs."""
import asyncio
import datetime as dt
import json
import os

import pytest

T0 = 1_790_000_000
SID = "0a1b2c3d-1111-2222-3333-444455556666"
H1, H2 = "aaaaaaaaaaa1", "bbbbbbbbbbb2"


def _iso(s):
    return dt.datetime.fromtimestamp(T0 + s, dt.timezone.utc).isoformat().replace("+00:00", "Z")


def _user(s, text, uid, **kw):
    return {"type": "user", "uuid": uid, "timestamp": _iso(s), "message": {"role": "user", "content": text}, **kw}


def _say(s, uid, *blocks):
    return {"type": "assistant", "uuid": uid, "timestamp": _iso(s), "message": {"model": "m", "content": list(blocks)}}


def _use(i, name, **inp):
    return {"type": "tool_use", "id": i, "name": name, "input": inp}


def _result(s, uid, i, text, err=False):
    return _user(s, [{"type": "tool_result", "tool_use_id": i, "content": [{"type": "text", "text": text}], "is_error": err}], uid)


def _dump(p, recs, tail=""):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(json.dumps(r) for r in recs) + "\n" + tail, encoding="utf-8")


@pytest.fixture()
def world(tmp_path, monkeypatch):
    """One session that moved into a worktree half way (two main transcripts), a workflow with a finished hunter and one stopped by the limit, and a plain subagent."""
    from Terminal.replay_terminal.agent import runs as R
    repo, projects = tmp_path / "repo", tmp_path / "projects"
    monkeypatch.setattr(R, "DIR", tmp_path / "store")
    monkeypatch.setattr(R.C, "REPO", repo)
    monkeypatch.setattr(R.thinking, "ACCOUNTS", tmp_path / "accounts")
    from Terminal.replay_terminal.backtest import findings as F, library as LIB
    monkeypatch.setattr(F, "DIR", tmp_path / "findings")
    monkeypatch.setattr(LIB, "PATH", tmp_path / "library.json")
    assert R._slug(r"C:\MomDB\Trading Research") == "C--MomDB-Trading-Research"
    slug = "R"                                                                                 # the real name of a temporary folder is too long a path for Windows
    monkeypatch.setattr(R, "_slug", lambda p: slug)
    main, wt = projects / slug, projects / f"{slug}--claude-worktrees-x"
    first = [_user(0, "find signals", "u1", cwd=str(repo)), _say(1, "u2", {"type": "text", "text": "Starting."})]
    _dump(main / f"{SID}.jsonl", first)
    _dump(wt / f"{SID}.jsonl", [*first, {"type": "custom-title", "customTitle": "Signals"}, _user(500, "also show the work", "u3"), _user(501, "<task-notification>x</task-notification>", "u4")], tail='{"type": "assi')
    sub = wt / SID / "subagents"
    chart = repo / "research" / "c.html"
    chart.parent.mkdir(parents=True)
    chart.write_text("<script>1</script>")
    os.utime(chart, (T0 + 60, T0 + 60))
    _dump(sub / "workflows" / "wf_1" / "agent-aaaaaaaa1.jsonl", [
        _user(0, "[Workflow harness — user request] relayed", "h0"), _user(10, "[Workflow harness — computed task] follows:\n  \n  Hunt for shorts.", "h1"),
        _say(12, "h2", {"type": "thinking", "thinking": ""}, _use("t1", "Bash", command="python x.py --api_key=ABCDEFGHIJKLMNOPQRST", description="Screen fades")),
        _result(20, "h3", "t1", "boom" + "x" * 20_000, err=True),
        _say(30, "h4", _use("t2", "Write", file_path=str(repo / ".claude" / "worktrees" / "x" / "research" / "s.py"), content="print(1)")), _result(31, "h5", "t2", "ok"),
        _say(40, "h6", _use("t3", "mcp__replay-terminal__start_batch", strategy="moon_a")), _result(70, "h7", "t3", f"runs {H1} and {H2}; chart c.html"),
        _say(80, "h8", _use("t4", "StructuredOutput", summary="nothing"))])
    _dump(sub / "workflows" / "wf_1" / "agent-aaaaaaaa2.jsonl", [_user(100, "Try to refute.", "v1"), _say(120, "v2", {"type": "text", "text": "You've hit your 5-hour limit · resets 2pm"})])
    res = {"summary": f"best was {H1}", "candidates": [{"strategy_id": "moon_a", "status": "abandoned", "description": "d"}]}
    _dump(sub / "workflows" / "wf_1" / "journal.jsonl", [{"type": "started", "agentId": "aaaaaaaa1", "label": "hunt:fade", "phase": "Hunt"}, {"type": "started", "agentId": "aaaaaaaa2", "label": "verify:fade", "phase": "Verify"},
                                                        {"type": "result", "agentId": "aaaaaaaa1", "result": res}])
    _dump(sub / "agent-aaaaaaaa3.jsonl", [_user(200, "Read only.", "s1"), _say(210, "s2", {"type": "text", "text": "All good."})])
    _dump(sub / "agent-aaaaaaaa4.jsonl", [_user(300, "Review it.", "r1"), _say(310, "r2", _use("t9", "SubagentHandback", message="## Verdict\nNot new.")), _result(311, "r3", "t9", "sent"), _say(312, "r4", {"type": "text", "text": "Done."})])
    (sub / "agent-aaaaaaaa4.meta.json").write_text(json.dumps({"description": "Review"}))
    (sub / "agent-aaaaaaaa3.meta.json").write_text(json.dumps({"description": "Data check"}))
    _dump(main / "ffffffff-0000.jsonl", [_user(0, "a session without agents", "z")])
    _dump(projects / "C--Other" / f"{SID}.jsonl", first)
    listing = [{"hash": H1, "strategy": "moon_a", "created": T0 + 50, "n": 5, "mean_net_bp": 3.0}, {"hash": H2, "strategy": "moon_a", "created": T0 + 60, "n": 9, "mean_net_bp": -4.0},
               {"hash": "cccccccccccc", "strategy": "moon_a", "created": T0 + 900, "n": 1}, {"hash": "dddddddddddd", "strategy": "other", "created": T0 + 50, "n": 1}]
    return R, repo, projects, listing, sub


def _sync(w):
    R, repo, projects, listing, _ = w
    return R.sync(repo, projects, listing)


def test_import(world):
    R = world[0]
    assert _sync(world) == {"imported": [SID[:8]], "failed": {}}                              # the session without agents and the other project are not runs
    (row,) = R.listing_rows()
    assert row["title"] == "Signals" and row["n_agents"] == 4 and row["n_backtests"] == 2
    run = R.get(SID[:8])
    ag = {a["label"]: a for a in run["agents"]}
    assert run["request"] == "find signals"
    assert {k: a["state"] for k, a in ag.items()} == {"coordinator": "session", "hunt:fade": "finished", "verify:fade": "stopped by the usage limit", "Data check": "finished", "Review": "finished"}
    m = R.get_agent(SID[:8], "main")["steps"]
    assert [(s["k"], s["text"]) for s in m] == [("said", "Starting."), ("user", "also show the work")]      # both halves, the repeated part once, the half-written line skipped
    h = ag["hunt:fade"]
    assert {k: a["parent"] for k, a in ag.items()} == {"coordinator": None, "hunt:fade": "main", "verify:fade": h["id"], "Data check": "main", "Review": "main"}
    assert h["marks"][0] == [T0 + 12, "screened", 1, 8] and all(len(a["marks"]) == a["n_steps"] for a in run["agents"])
    assert [(b["hash"], b["reported"]) for b in h["backtests"]] == [(H1, True), (H2, False)]     # H2 was run and left out of the report
    assert h["candidates"][0]["status"] == "abandoned" and h["files"] == ["research/s.py"] and h["n_errors"] == 1
    assert [c["name"] for c in h["charts"]] == ["c.html"] and R.chart_path(SID[:8], h["charts"][0]["file"]).read_text() == "<script>1</script>"


def test_a_plain_subagents_handed_back_report_is_its_report(world):
    R = world[0]
    _sync(world)
    a = R.get_agent(SID[:8], "aaaaaaaa4")
    assert a["summary"] == a["result"] == "## Verdict\nNot new."


def _account(R, **agents):
    R.thinking.ACCOUNTS.mkdir()
    (R.thinking.ACCOUNTS / f"{SID[:8]}.json").write_text(json.dumps({"run": SID[:8], "written": "2026-12-22", "question": "Q?", "answer": "No.", "agents": agents}))


def test_what_agents_wrote_down_is_found_and_a_written_account_comes_first(world):
    """A finding made by a step that names it, a note whose text the command carries escaped, and a thought the agent recorded; then the same run with an account written for one agent."""
    from Terminal.replay_terminal.agent.service import Service, ToolError
    from Terminal.replay_terminal.backtest import findings as F
    R, _, _, _, sub = world
    F.DIR.mkdir()
    for fid, t, author in (("2026-12-22-short-the-crack", 95, "agent"), ("2026-12-22-by-a-person", 95, "human"), ("2026-12-22-from-another-day", 90_000, "agent")):
        (F.DIR / f"{fid}.json").write_text(json.dumps({"id": fid, "title": fid, "found": "x", "status": "inconclusive", "author": author, "created": T0 + t}))
    from Terminal.replay_terminal.backtest import library as LIB
    LIB.PATH.write_text(json.dumps({"version": 1, "strategies": {"moon_a": {"entries": [{"id": "1", "t": T0 + 97, "text": '[agent] PLAN: short the "crack"\nthen hold'}, {"id": "2", "t": T0 + 97, "text": "[agent] wrote strategies/moon_a.py"}]}}, "runs": {}}))
    said = Service.record_thought(None, "hunch", "It fades; password=ABCDEFGHIJKLMNOPQRST")
    log = R.DIR / "thoughts.jsonl"
    log.write_text(json.dumps({**json.loads(log.read_text()), "t": T0 + 105.5}) + "\n{half a li")
    cmd = json.dumps({"entry": 'PLAN: short the "crack"\nthen hold'})
    _dump(sub / "agent-aaaaaaaa5.jsonl", [_user(90, "Hunt.", "q1"), _say(94, "q2", _use("k1", "Bash", command=f"record '{cmd}'")), _result(98, "q3", "k1", "created 2026-12-22-short-the-crack 2026-12-22-by-a-person 2026-12-22-from-another-day"),
                                          _say(105, "q4", _use("k2", "mcp__replay-terminal__record_thought", kind="hunch", text="It fades")), _result(106, "q5", "k2", json.dumps(said)),
                                          _say(400, "q6", _use("k3", "Bash", command="cat thoughts.jsonl")), _result(401, "q7", "k3", said["recorded"])])
    _sync(world)
    a = R.get_agent(SID[:8], "aaaaaaaa5")
    assert [(o["src"], o["steps"]) for o in a["own"]] == [("finding", [0]), ("note", [0]), ("recorded", [1])] and a["own"][1]["text"].startswith("PLAN") and a["own"][0]["id"].endswith("crack")
    assert [(t["kind"], t["src"], t["text"]) for t in a["thoughts"]] == [("hunch", "recorded", "It fades; password=[hidden]")]
    assert all(not x["own"] for x in R.get(SID[:8])["agents"] if x["id"] != "aaaaaaaa5") and R.get(SID[:8])["account"] is None
    (F.DIR / "2026-12-22-short-the-crack.json").write_text(json.dumps({"id": "2026-12-22-short-the-crack", "title": "changed since", "status": "superseded", "author": "agent", "created": T0 + 95}))
    assert R.get_agent(SID[:8], "aaaaaaaa5")["own"][0]["status"] == "superseded"                 # a finding reads as it does today, not as it was imported
    _account(R, aaaaaaaa5={"idea": "I", "ended": "E", "thoughts": [{"kind": "question", "text": "Does it fade?", "steps": []}, {"kind": "learned", "text": "No.", "steps": [0, 1, 99]}]})
    run = R.get(SID[:8])
    a = next(x for x in run["agents"] if x["id"] == "aaaaaaaa5")
    assert run["account"]["answer"] == "No." and a["idea"] == "I" and R.listing_rows()[0]["question"] == "Q?"
    assert [(t["src"], t["steps"], t["t"]) for t in a["thoughts"]] == [("account", [], T0 + 90), ("account", [0, 1], T0 + 105), ("recorded", [1], T0 + 105.5)]      # a step that is not there is not cited
    for bad in (("musing", "x"), ("hunch", "  "), ("hunch", "x" * 2001)):
        with pytest.raises(ToolError):
            Service.record_thought(None, *bad)


def test_the_written_accounts_are_well_formed():
    """The tracked accounts, checked without the transcripts: known kinds, plain text, step numbers, lessons that name agents of the run."""
    from Terminal.replay_terminal.agent import thinking as K, tools
    kinds = next(s for n, _, s in tools.TOOLS if n == "record_thought")["properties"]["kind"]["enum"]
    assert tuple(kinds) == K.KINDS
    for p in K.ACCOUNTS.glob("*.json"):
        d = K.account(p.stem)
        assert d["run"] == p.stem and dt.date.fromisoformat(d["written"]) and d["question"] and d["answer"] and d["open"]
        assert all(l["text"] and set(l["agents"]) <= set(d["agents"]) for l in d["lessons"])
        for aid, a in d["agents"].items():
            assert a["idea"] and a["ended"] and a["thoughts"], aid
            assert all(set(t) == {"kind", "text", "steps"} and t["kind"] in K.KINDS and t["text"] and all(isinstance(i, int) and i >= 0 for i in t["steps"]) for t in a["thoughts"]), aid


def test_steps_keep_the_command_and_say_what_was_cut(world):
    R = world[0]
    _sync(world)
    a = R.get_agent(SID[:8], "aaaaaaaa1")
    s = a["steps"][0]
    assert a["brief"].strip() == "Hunt for shorts." and a["start"] == T0 + 10 and [x["k"] for x in a["steps"][:3]] == ["screened", "wrote", "backtest"]
    assert s["title"] == "Screen fades" and s["err"] is True and s["secs"] == 8 and s["out"].startswith("boom") and s["cut"] >= 20_004 - R.MAX_OUT
    assert "ABCDEFGHIJ" not in json.dumps(a) and "[hidden]" in s["in"]


def test_only_changes_are_read_and_nothing_is_lost(world):
    R, _, _, _, sub = world
    _sync(world)
    assert _sync(world) == {"imported": [], "failed": {}}
    (sub / "agent-aaaaaaaa3.jsonl").unlink()                                                   # Claude Code cleaned a transcript up
    assert _sync(world)["imported"] == [SID[:8]]
    kept = R.get_agent(SID[:8], "aaaaaaaa3")
    assert kept["gone"] and kept["steps"][-1]["text"] == "All good."


def test_refusals(world):
    R = world[0]
    _sync(world)
    for call in (lambda: R.get("../x"), lambda: R.get("99999999"), lambda: R.get_agent(SID[:8], "../run"), lambda: R.get_agent(SID[:8], "abbbbbbbb"), lambda: R.chart_path(SID[:8], "..\\run.json"),
                 lambda: R.chart_path(SID[:8], "run.json")):
        with pytest.raises(R.RunError):
            call()


def test_routes(world):
    from aiohttp import web
    from aiohttp.test_utils import TestClient, TestServer

    from Terminal.replay_terminal.backtest import routes as BR
    _sync(world)

    async def go():
        table = web.RouteTableDef()

        async def run(fn):
            return fn()
        BR.add_routes(table, None, run, lambda o, status=200: web.json_response(o, status=status))
        app = web.Application()
        app.add_routes(table)
        async with TestClient(TestServer(app)) as c:
            assert len((await (await c.get("/api/agent-runs")).json())["runs"]) == 1
            r = await (await c.get(f"/api/agent-runs/{SID[:8]}")).json()
            f = next(a["charts"][0]["file"] for a in r["agents"] if a["charts"])
            got = await c.get(f"/api/agent-runs/{SID[:8]}/files/{f}")
            assert got.status == 200 and "sandbox" in got.headers["Content-Security-Policy"]
            assert (await (await c.get(f"/api/agent-runs/{SID[:8]}/agents/aaaaaaaa1")).json())["label"] == "hunt:fade"
            assert (await c.get("/api/agent-runs/99999999")).status == 404
    asyncio.run(go())
