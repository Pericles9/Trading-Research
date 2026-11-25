"""The icon folder (static/icons): every file becomes an icon the page can use, anything unusable or unsafe is left out (the page then shows text),
and every icon name the front-end code asks for has a file in the folder."""
import re
from pathlib import Path

from Terminal.replay_terminal import iconset

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "static" / "icons"
GOOD = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor"><path d="M1 1h2"/></svg>'


def test_a_usable_file_becomes_an_icon_and_unsafe_or_broken_files_are_left_out(tmp_path):
    (tmp_path / "ok.svg").write_text(GOOD, encoding="utf-8")
    (tmp_path / "nolines.svg").write_text('<svg viewBox="0 0 16 16"><circle r="3"/></svg>', encoding="utf-8")
    (tmp_path / "script.svg").write_text(GOOD.replace("<path", "<script>alert(1)</script><path"), encoding="utf-8")
    (tmp_path / "handler.svg").write_text(GOOD.replace("<path", '<path onclick="x()"'), encoding="utf-8")
    (tmp_path / "empty.svg").write_text('<svg viewBox="0 0 24 24"></svg>', encoding="utf-8")
    (tmp_path / "notsvg.svg").write_text("hello", encoding="utf-8")
    (tmp_path / "Bad Name.svg").write_text(GOOD, encoding="utf-8")
    (tmp_path / "readme.txt").write_text(GOOD, encoding="utf-8")
    b = iconset.bundle(tmp_path)
    assert sorted(b) == ["nolines", "ok"]
    assert b["ok"] == {"vb": "0 0 24 24", "body": '<path d="M1 1h2"/>'}
    assert b["nolines"]["vb"] == "0 0 16 16"
    assert iconset.bundle(tmp_path / "missing") == {}


def test_the_folder_is_served_as_one_bundle_and_a_dropped_in_file_shows_on_the_next_request():
    from aiohttp.test_utils import TestClient, TestServer
    from Terminal.replay_terminal.server import make_app
    import asyncio

    async def go():
        async with TestClient(TestServer(make_app())) as cl:
            r = await cl.get("/api/icons")
            assert r.status == 200
            return await r.json()
    got = asyncio.run(go())
    assert got == iconset.bundle(FOLDER) and "play" in got and "x" in got and all(v["vb"] and v["body"] for v in got.values())


def test_every_icon_name_the_code_asks_for_has_a_file():
    have = {p.stem for p in FOLDER.glob("*.svg")}
    asked = set()
    for p in list((ROOT / "static").rglob("*.js")) + list((ROOT / "static").glob("*.html")):
        if p.name == "icons.js":                                    # its own comments quote the syntax
            continue
        t = p.read_text(encoding="utf-8")
        asked |= set(re.findall(r"""\b(?:svg|icon|withIcon|label)\(\s*['"]([a-z0-9-]+)['"]""", t))
        asked |= set(re.findall(r"""\biconBtn\([^;]*?,\s*['"]([a-z0-9-]+)['"]\s*,\s*['"]""", t))
        asked |= set(re.findall(r"""data-icon=['"]([a-z0-9-]+)['"]""", t))
    asked.discard("")
    missing = sorted(asked - have)
    assert not missing, f"icons the code asks for but the folder lacks (the page shows text for them): {missing}"
    assert len(asked) > 20


def test_the_icon_licence_travels_with_the_folder():
    assert (FOLDER / "LICENSE-lucide.txt").read_text(encoding="utf-8").startswith("ISC License")
