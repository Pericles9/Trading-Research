"""The findings library (backtest/findings.py, the `findings` and `record_finding` agent tools, /api/findings): one tracked JSON file per finding, created or amended, never deleted. Everything runs
against a temporary directory, never the real findings/."""
import asyncio
import json

import pytest


@pytest.fixture()
def fdir(tmp_path, monkeypatch):
    from Terminal.replay_terminal.backtest import findings as F
    monkeypatch.setattr(F, "DIR", tmp_path / "findings")
    return F


def _mk(F, **kw):
    base = dict(title="The 09:25 book adds nothing beyond volatility", looked_at="whether the 09:25 book predicts the open's range", found="R-squared 0.07 -> 0.20 with volatility; n=210",
                status="observation", date="2026-12-18")
    return F.record(**{**base, **kw})


def test_record_get_search_newest_first(fdir):
    F = fdir
    a = _mk(F, title="Older study", date="2026-12-10", tags=["mbo", "book"], data="2020-22, 50 events", found="a different result, n=98")
    b = _mk(F, strategies=["agent_mbo_level_run"], evidence=["results/x.md", "run:abc123"])
    assert a["id"] == "2026-12-10-older-study" and b["id"] == "2026-12-18-the-09-25-book-adds-nothing-beyond-volatility"
    assert F.get(b["id"])["evidence"] == ["results/x.md", "run:abc123"]
    assert [d["id"] for d in F.all_findings()] == [b["id"], a["id"]]                          # newest first
    assert [d["id"] for d in F.search("volatility")] == [b["id"]]
    assert [d["id"] for d in F.search("2020-22")] == [a["id"]] and [d["id"] for d in F.search(tag="mbo")] == [a["id"]]
    assert [d["id"] for d in F.search(status="observation")] == [b["id"], a["id"]] and F.search("no-such-word") == []
    assert (F.DIR / f"{a['id']}.json").is_file() and json.loads((F.DIR / f"{a['id']}.json").read_text(encoding="utf-8"))["author"] == "agent"


def test_refusals(fdir):
    F = fdir
    for kw in ({"status": "closed"}, {"kind": "decision"}, {"title": ""}, {"found": " "}, {"date": "18/12/2026"}, {"strategies": ["Not An Id"]}, {"found": "x" * 9000}):
        with pytest.raises(F.FindingError):
            _mk(F, **kw)
    _mk(F)
    with pytest.raises(F.FindingError, match="exists"):
        _mk(F)                                                                                # a second write of the same id is refused, not merged
    with pytest.raises(F.FindingError):
        F.get("../etc/passwd")
    with pytest.raises(F.FindingError, match="no finding"):
        F.get("2026-01-01-nothing-here")


def test_amend_keeps_history_and_never_deletes(fdir):
    F = fdir
    d = _mk(F, not_tried="a fresh replication")
    out = F.amend(d["id"], text="re-ran with sigma in the baseline", status="inconclusive", evidence=["results/y.md"], not_tried="a cancel-rate detector")
    assert out["status"] == "inconclusive" and out["evidence"] == ["results/y.md"] and out["not_tried"].splitlines() == ["a fresh replication", "a cancel-rate detector"]
    u = out["updates"][0]
    assert u["status"] == "inconclusive" and u["was"] == "observation" and u["author"] == "agent" and u["evidence_added"] == ["results/y.md"]
    out = F.amend(d["id"], text="a second look, same status", status="inconclusive", author="human")
    assert len(out["updates"]) == 2 and "was" not in out["updates"][1] and out["updates"][1]["author"] == "human"
    assert out["found"] == d["found"] and out["created"] == d["created"] and out["updated"] >= d["updated"]            # the original fields are never rewritten
    for kw in ({"text": ""}, {"text": "x", "status": "closed"}):
        with pytest.raises(F.FindingError):
            F.amend(d["id"], **kw)
    with pytest.raises(F.FindingError, match="no finding"):
        F.amend("2026-01-01-nothing-here", text="x")
    assert not [n for n in dir(F) if "delete" in n.lower() or "remove" in n.lower()]                    # there is no way to delete a finding through the library


def test_agent_tools(fdir):
    from Terminal.replay_terminal.agent import tools as T
    from Terminal.replay_terminal.agent.service import Service, ToolError
    svc = object.__new__(Service)                                                              # these two tools use no engine state
    assert "findings" in T.NAMES and "record_finding" in T.NAMES and not [n for n in T.NAMES if "delete" in n and "finding" in n]
    made = T.call(svc, "record_finding", {"title": "Reach gradient depends on flow", "looked_at": "ask size in the way vs reaching the level", "found": "-0.203 pooled, -0.170 matched, n=...",
                                          "status": "supported", "tags": ["mbo"], "evidence": ["results/databento_mbo/regimes/REPORT.md"]})
    fid = made["created"]
    assert fid.endswith("-reach-gradient-depends-on-flow") and made["path"].endswith(f"findings/{fid}.json")
    lst = T.call(svc, "findings", {"query": "reach gradient"})
    assert lst["n"] == 1 and lst["n_total"] == 1 and lst["findings"][0]["id"] == fid and "Nothing here is closed" in lst["reading"]
    one = T.call(svc, "findings", {"id": fid})
    assert one["finding"]["status"] == "supported" and one["finding"]["author"] == "agent"
    am = T.call(svc, "record_finding", {"id": fid, "note": "confirmed on 2023", "status": "inconclusive", "not_tried": "a size-over-flow null"})
    assert am["amended"] == fid and am["n_updates"] == 1 and am["status"] == "inconclusive"
    for name, args, code in (("record_finding", {"id": fid}, "findings_refused"),                                      # an amendment needs a note
                             ("record_finding", {"title": "t"}, "findings_refused"),                                    # a creation needs the rest
                             ("findings", {"id": "2026-01-01-nothing-here"}, "findings_refused"),
                             ("findings", {"status": "closed"}, "bad_arguments"), ("record_finding", {"delete": True}, "bad_arguments")):
        with pytest.raises(ToolError) as e:
            T.call(svc, name, args)
        assert e.value.code == code, (name, e.value.code)


def test_http_routes(fdir):
    from aiohttp.test_utils import TestClient, TestServer
    from Terminal.replay_terminal.server import make_app

    async def go():
        async with TestClient(TestServer(make_app())) as cl:
            r = await cl.get("/api/findings")
            j = await r.json()
            assert r.status == 200 and j["n"] == 0 and "not_supported_here" in j["statuses"]
            r = await cl.post("/api/findings", json={"title": "Round numbers hold ask walls", "looked_at": "where the biggest ask walls sit", "found": "5-23% on whole dollars vs ~1% by chance",
                                                     "status": "observation", "kind": "observation"})
            new = await r.json()
            assert r.status == 200 and new["author"] == "human"
            r = await cl.post("/api/findings", json={"title": "x", "looked_at": "y", "found": "z", "status": "closed"})
            assert r.status == 400 and "status" in (await r.json())["error"]
            r = await cl.post(f"/api/findings/{new['id']}/updates", json={"text": "checked again", "status": "supported"})
            assert r.status == 200 and (await r.json())["status"] == "supported"
            r = await cl.get(f"/api/findings/{new['id']}")
            assert (await r.json())["updates"][0]["author"] == "human"
            assert (await cl.get("/api/findings/2026-01-01-nothing-here")).status == 404
            assert (await cl.get("/api/findings?q=whole+dollars&status=supported")).status == 200
            assert (await (await cl.get("/api/findings?q=whole+dollars&status=supported")).json())["n"] == 1
            assert (await (await cl.get("/api/findings?status=superseded")).json())["n"] == 0
            page = await (await cl.get("/backtest")).text()
            assert 'id="tabFind"' in page
    asyncio.run(go())
