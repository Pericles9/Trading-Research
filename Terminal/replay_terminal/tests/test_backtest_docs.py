"""The backtest documentation cannot drift from the code: its tables list exactly the fields the dataclasses have, every ctx method it names exists, and every example (the template and the
strategies that ship) is real source that passes the load-time self-test."""
import asyncio
from dataclasses import fields

import pytest

from Terminal.replay_terminal.backtest import docs, selftest
from Terminal.replay_terminal.backtest.ctx import Ctx
from Terminal.replay_terminal.backtest.engine import Settings
from Terminal.replay_terminal.backtest.strategy import Exits, Plan, Size, Strategy


def test_the_tables_list_exactly_what_the_code_has_and_the_named_ctx_members_exist():
    d = docs.docs()
    a = d["api"]
    assert [x["name"] for x in a["plan"]] == [f.name for f in fields(Plan)] and all(x["doc"] and x["default"] for x in a["plan"])
    assert [x["name"] for x in a["exits"]] == [f.name for f in fields(Exits)] and [x["name"] for x in a["size"]] == [f.name for f in fields(Size)]
    assert [x["name"] for x in a["settings"]] == [f.name for f in fields(Settings)] and all(x["doc"] for x in a["settings"])          # every engine setting is explained
    assert a["cost_stack"]["round_trip_bp"] == pytest.approx(70.98)
    for x in a["ctx"]:
        name = x["name"].split(".", 1)[1].split("(")[0]
        assert hasattr(Ctx, name) or name in ("g", "context"), name                                                    # g and context are set in __init__
    assert len(d["guide"]) >= 6 and all(s["paragraphs"] for s in d["guide"])


def test_every_example_is_the_real_source_and_passes_the_self_test():
    d = docs.docs()
    ids = [e["id"] for e in d["examples"]]
    assert ids[0] == "template" and {"intensity_burst", "regime_gate", "buy_open_control"} <= set(ids)
    for e in d["examples"]:
        ns: dict = {"__name__": f"doc_example_{e['id']}"}
        exec(compile(e["code"], f"<doc example {e['id']}>", "exec"), ns)                                              # noqa: S102  (the project's own documented examples)
        found = [v for v in ns.values() if isinstance(v, Strategy)]
        assert len(found) == 1, e["id"]
        fails, info = selftest.check(found[0])
        assert not fails, (e["id"], fails)
        assert [p.key for p in found[0].params] == e["params"] or e["id"] == "template" and e["params"] == []


def test_the_docs_are_served():
    from aiohttp.test_utils import TestClient, TestServer
    from Terminal.replay_terminal.server import make_app

    async def go():
        async with TestClient(TestServer(make_app())) as cl:
            r = await cl.get("/api/backtest/docs")
            j = await r.json()
            assert r.status == 200 and j["guide"] and j["api"]["settings"] and j["examples"]
            assert "text/html" in (await cl.get("/backtest")).headers["Content-Type"]
    asyncio.run(go())
