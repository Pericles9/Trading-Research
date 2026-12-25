"""Study collections: every chart comes from a committed file and matches a separate calculation, periods are never joined, 2025 is refused, and nothing private is in the folder."""
import asyncio
import csv
import json
import math
import re
from pathlib import Path

import pytest

from Terminal.replay_terminal.backtest import studies as ST
from Terminal.replay_terminal.scripts import export_conversation as EC

ROOT = Path(__file__).resolve().parents[3]


def rows(rel):
    with open(ROOT / rel, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def compound(returns, bet):
    w = peak = 1.0
    low = 0.0
    for r in returns:
        w *= 1 + bet * r
        peak = max(peak, w)
        low = min(low, w / peak - 1)
    return 100 * w, 100 * low


def test_every_collection_is_complete():
    cs = ST.listing()
    assert "squeeze" in [c["id"] for c in cs]
    for c in cs:
        assert ST.check(c["id"]) == []


@pytest.mark.parametrize("bet", [0.1, 0.35, 1.0])
def test_equity_matches_a_plain_loop_and_keeps_periods_apart(bet):
    d = ST.chart("squeeze", "collection", "equity", bet)
    dev = sorted(rows("results/squeeze_stars/winners_returns_dev.csv"), key=lambda r: (r["d"], int(r["m"])))
    ticks = sorted(rows("results/squeeze_stars/terminal_trades.csv"), key=lambda r: (r["date"], float(r["entry_t"])))
    want = [compound([float(r["today: trail 25%"]) for r in dev], bet), compound([float(r["net_bp"]) / 1e4 for r in ticks], bet)]
    tr = d["figure"]["data"]
    assert len(tr) == 4 and len({t["xaxis"] for t in tr[::2]}) == 2             # one curve and one drawdown per period, each period in its own panel
    for (end, low), r in zip(want, d["table"]["rows"]):
        assert r[6] == f"{end:.0f}" and r[7] == f"{low:.0f}%"
    for (end, low), t, u in zip(want, tr[::2], tr[1::2]):
        y, x = ST_values(t["y"]), ST_values(t["x"])
        assert math.isclose(y[0], 100) and math.isclose(y[-1], end, rel_tol=1e-9) and math.isclose(min(ST_values(u["y"])), low, abs_tol=1e-9)
        assert len({v[:4] for v in x} & {"2020", "2021", "2022"}) in (0, 3) and not ({"2022", "2023"} <= {v[:4] for v in x})


def ST_values(v):
    """Plotly writes arrays as lists or as base64 with a dtype."""
    if isinstance(v, dict):
        import base64
        import numpy as np
        return np.frombuffer(base64.b64decode(v["bdata"]), dtype=v["dtype"]).tolist()
    return list(v)


def test_same_risk_bets_come_from_the_table():
    d = ST.chart("squeeze", "08-sizing", "same_risk")
    want = {r["exit"]: float(r["f_same_risk"]) for r in rows("results/squeeze_stars/sizing_checks.csv") if r["edge"] == "as measured" and r["period"] == "both"}
    assert d["bet"] is None and {r[1]: r[4] for r in d["table"]["rows"]}["sell when the breakout fails"] == f"{100 * want['close under broken high']:.0f}%"
    assert sorted({r[4] for r in d["table"]["rows"]}) == sorted({f"{100 * v:.0f}%" for v in want.values()})


def test_growth_agrees_with_the_study():
    d = ST.chart("squeeze", "08-sizing", "growth")
    s = {r["exit"]: r for r in rows("results/squeeze_stars/sizing.csv")}["today: trail 25%"]
    got = [r for r in d["table"]["rows"] if "as measured" in r[1]]
    assert [r[5] for r in got] == [f"{float(s['growth_20']):+.0f}%", f"{float(s['growth_23']):+.0f}%"]


def test_watchlist_split_covers_the_run():
    r = ST.chart("squeeze", "06-in-the-terminal", "watchlist_trades")["table"]["rows"]
    assert [x[2] for x in r] == [50, 97]


def test_refusals(tmp_path, monkeypatch):
    for bad in ("../x", "nope", ""):
        with pytest.raises(ST.StudyError):
            ST.summary(bad)
    with pytest.raises(ST.StudyError):
        ST.chart("squeeze", "collection", "equity", 1.5)
    for f in ("CLAUDE.md", "results/../CLAUDE.csv", "data/x.csv"):
        with pytest.raises(ST.StudyError):
            ST.table(f)
    monkeypatch.setattr(ST.C, "REPO", tmp_path)
    (tmp_path / "results").mkdir()
    (tmp_path / "results" / "t.csv").write_text("ticker,date,r\nNA,2024-05-01,0.1\nBB,2025-01-02,0.2\n")
    src = {"file": "results/t.csv", "date": "date", "ret": "r", "unit": "fraction"}
    with pytest.raises(ST.StudyError, match="sealed"):
        ST.trades(src)
    assert ST.trades({**src, "where": {"ticker": "NA"}})[0].ticker.tolist() == ["NA"]     # the ticker NA is a name, not a missing value


def test_a_new_study_is_only_a_file(tmp_path, monkeypatch):
    import shutil
    shutil.copytree(ST.DIR / "squeeze", tmp_path / "squeeze")
    monkeypatch.setattr(ST, "DIR", tmp_path)
    new = {"title": "New", "status": "running", "answer": "a", "messages": [26], "charts": [{"id": "e", "kind": "equity", "title": "t", "question": "q", "failure": "f", "series": [{"name": "s", "source": "strategy_ticks"}]}]}
    (tmp_path / "squeeze" / "99-new.json").write_text(json.dumps(new), encoding="utf-8")
    assert ST.summary("squeeze")["studies"][-1]["id"] == "99-new"
    assert "spawn an agent" in ST.study("squeeze", "99-new")["asked"][0]["text"] and ST.chart("squeeze", "99-new", "e")["n"] == 51
    (tmp_path / "squeeze" / "98-broken.json").write_text("{", encoding="utf-8")
    assert any(s.get("error") for s in ST.summary("squeeze")["studies"]) and ST.check("squeeze")


def test_nothing_private_is_in_the_folder():
    for p in ST.DIR.rglob("*"):
        if p.is_file():
            t = p.read_text(encoding="utf-8")
            for kind, rx in EC.REDACT:
                if kind == "phone number" and p.suffix != ".json":
                    continue
                assert not rx.search(t), f"{kind} in {p.name}"
            assert not re.search(r"(?i)[\\/]users[\\/]", t.replace("\\\\", "\\")), p.name


def test_conversation_export_redacts_and_marks_gaps():
    def user(t, **k):
        return json.dumps({"type": "user", "timestamp": "2026-01-01T00:00:00Z", "origin": {"kind": "human"}, "message": {"content": t}, **k})

    def bot(t, stop="end_turn"):
        return json.dumps({"type": "assistant", "timestamp": "2026-01-01T00:00:01Z", "message": {"stop_reason": stop, "content": [{"type": "text", "text": t}]}})
    mail = "some.one" + "@" + "example.com"
    d = EC.convert([user(f"write to {mail}"), bot("working", "tool_use"), user("second"), bot(r"see C:\Users\Some One\x.txt and /home/me/y"), json.dumps({"type": "user", "isCompactSummary": True, "message": {"content": "summary"}}),
                    json.dumps({"type": "user", "timestamp": "x", "origin": {"kind": "task-notification"}, "message": {"content": "auto"}}), user("third")])
    assert [m["who"] for m in d["messages"]] == ["Cooper", "Cooper", "Claude", "Cooper"] and len(d["gaps"]) == 2
    text = json.dumps(d)
    assert mail not in text and "Some One" not in text and "/home/me" not in text and d["removed"] == {"email address": 1, "home folder": 2}
    assert d["left_out"] == {"progress lines written while working": 1, "automatic summaries": 1, "automatic messages": 1}


def test_routes_and_page():
    from aiohttp.test_utils import TestClient, TestServer
    from Terminal.replay_terminal.server import make_app

    async def go():
        async with TestClient(TestServer(make_app())) as cl:
            c = (await (await cl.get("/api/studies")).json())["collections"]
            assert len(next(x for x in c if x["id"] == "squeeze")["studies"]) >= 8
            s = await (await cl.get("/api/studies/squeeze/06-in-the-terminal")).json()
            assert s["asked"][0]["text"] == "Build it" and s["asked"][0]["reply_to"].startswith("Build this strategy") and all(r["committed"] for r in s["runs"])
            conv = await (await cl.get("/api/studies/squeeze/conversation")).json()
            assert conv["messages"][0]["who"] == "Cooper" and conv["notes"]["19"]
            assert (await cl.get("/api/studies/squeeze/collection/charts/equity?bet=0.2")).status == 200
            for u, st in (("/api/studies/nope/x", 404), ("/api/studies/squeeze/nope", 404), ("/api/studies/squeeze/collection/charts/nope", 404), ("/api/studies/squeeze/collection/charts/equity?bet=x", 400), ("/api/studies/squeeze/collection/charts/equity?bet=2", 400)):
                assert (await cl.get(u)).status == st, u
            page = await (await cl.get("/backtest")).text()
            assert 'id="tabStudies"' in page and (await cl.get("/static/app/studies.js")).status == 200
    asyncio.run(go())


def test_the_best_mark_is_one_real_run_and_a_wrong_one_is_reported():
    b = next(c for c in ST.listing() if c["id"] == "squeeze")["best"]
    assert (b["study"], b["run"], b["strategy"]) == ("06-in-the-terminal", "9d19517cf247", "squeeze_watchlist_breakout")
    assert ST._check_best("squeeze", b) == [] and ST._check_best("squeeze", None) == []
    assert ST._check_best("squeeze", {**b, "run": "000000000000"}) and ST._check_best("squeeze", {**b, "study": "99-none"}) and ST._check_best("squeeze", {**b, "strategy": "other"}) and ST._check_best("squeeze", {**b, "sure": ""})


def test_an_automatic_note_inside_a_message_is_not_quoted_as_the_persons_words():
    def msg(t):
        return json.dumps({"type": "user", "timestamp": "2026-12-25T00:00:00Z", "origin": {"kind": "human"}, "message": {"content": t}})
    d = EC.convert([msg("<system-reminder>\nautomatic\n</system-reminder>\n\nI've done both"), msg("<system-reminder>only a note</system-reminder>")])
    assert [m["text"] for m in d["messages"]] == ["I've done both"]
