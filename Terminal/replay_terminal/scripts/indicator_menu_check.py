"""Browser check of the chart's Indicators menu: collapsible groups (on the chart, chart layers, composites, one per category), a pinned search box with ranking, abbreviations and
operators, keyboard (arrows, Enter adds, Esc clears), the remembered open groups, an active indicator's settings in a dropdown, and the ? button opening the documentation at that
indicator. Leaves the chart without indicators. Needs the server on 127.0.0.1:8765.

    python Terminal/replay_terminal/scripts/indicator_menu_check.py MLGO 2024-02-08 [out.png]
"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from Terminal.replay_terminal.scripts.browser_harness import Browser           # noqa: E402

CTX_JS = r"""
(async () => {
  const A = window.__app, App = A.App, sleep = (ms) => new Promise(r => setTimeout(r, ms));
  App.settings = { ...App.settings, start_prior_close: false };
  try { localStorage.removeItem('rt.indmenu.open'); } catch (e) {}
  A.applyBuiltin('Single event'); await sleep(2500);
  const ch = A.panelsOfType('chart')[0], E = ch.engine;
  await A.setCtx(ch, { ticker: '__TK__', date: '__DATE__' });
  for (let i = 0; i < 200 && !(E.meta && E.meta.ticker === '__TK__'); i++) await sleep(100);
  await sleep(1200);
  ch.setSetting('indicators', []); await sleep(300);
  await ch.indicatorMenu(ch.indBtn); await sleep(1500);
  return true;
})()
"""

STATE = r"""
(() => {
  const m = document.querySelector('.indmenu'); if (!m) return null;
  const groups = [...m.querySelectorAll(':scope > div > details.catbox')];
  const rows = (g) => [...g.querySelectorAll('.indit')].map((r) => r.querySelector('.id').textContent);
  return {
    focused: document.activeElement === m.querySelector('.indsearch'),
    meta: m.querySelector('.indmeta').textContent,
    groups: groups.map((g) => ({ t: g.querySelector('.ttl').textContent, n: g.querySelector('.n').textContent, open: g.open, rows: rows(g).length })),
    first: groups.filter((g) => g.open && !['On the chart', 'Chart layers'].includes(g.querySelector('.ttl').textContent)).map((g) => rows(g)[0]),
    sel: (m.querySelector('.indit.sel .id') || {}).textContent || null,
    active: [...m.querySelectorAll('details.indrow.act')].map((d) => ({ name: d.querySelector('summary b').textContent, open: d.open })),
    marks: m.querySelectorAll('mark').length,
  };
})()
"""

TYPE = r"""
(async () => {
  const s = document.querySelector('.indsearch'); s.focus(); s.value = %s; s.dispatchEvent(new Event('input')); await new Promise(r => setTimeout(r, 250));
})()
"""

KEY = r"""
(async () => { const s = document.querySelector('.indsearch'); s.dispatchEvent(new KeyboardEvent('keydown', { key: %s, bubbles: true, cancelable: true })); await new Promise(r => setTimeout(r, 300)); })()
"""


def cats(s):
    return [g for g in s["groups"] if g["t"] not in ("On the chart", "Chart layers", "Composite indicators", "Not offered")]


async def state(b):
    return await b.js(STATE)


async def search(b, text):
    await b.js(TYPE % json.dumps(text))
    return await state(b)


async def main(tk, date, out=None):
    async with Browser(width=1500, height=1100) as b:
        await b.goto("http://127.0.0.1:8765/")
        await b.wait_js("!!window.__app", 60)
        assert await b.js(CTX_JS.replace("__TK__", tk).replace("__DATE__", date))
        s = await state(b)
        print("opened:", s["meta"], "|", [(g["t"], g["n"], g["open"]) for g in s["groups"]][:6], "...")
        assert s["focused"], "the search box has the focus when the menu opens"
        titles = [g["t"] for g in s["groups"]]
        assert titles[:3] == ["On the chart", "Chart layers", "Composite indicators"] and len(titles) > 8, titles
        cs = cats(s)
        assert all(not g["open"] for g in cs) and sum(int(g["n"]) for g in cs) > 60, cs                       # every category starts collapsed
        assert s["groups"][0]["open"] and not s["groups"][1]["open"], s["groups"][:2]
        # a search: ranking, highlighting, groups forced open, others hidden
        s = await search(b, "touch share")
        print("search 'touch share':", s["meta"], "| groups:", [(g["t"], g["n"]) for g in s["groups"]], "| first", s["first"], "| marks", s["marks"])
        assert s["first"][0] == "touch_share" and s["sel"] == "touch_share" and s["marks"] >= 2, s
        assert all(g["open"] for g in cats(s)) and len(cats(s)) == 1, s["groups"]
        s = await search(b, "hwk exc")
        assert s["sel"] == "hawkes_excitation", s
        s = await search(b, "cat:book -spread")
        print("search 'cat:book -spread':", s["meta"], [(g["t"], g["n"]) for g in cats(s)])
        assert [g["t"] for g in cats(s)] == ["Book"] and "spread" not in " ".join(s["first"]), s
        s = await search(b, "zzzqqq")
        assert not cats(s) and "Nothing matches" in await b.js("document.querySelector('.indmenu').textContent"), s
        # keyboard: arrows move the selection, Enter adds the selected indicator, the query stays, Esc clears it
        await search(b, "hawkes")
        first = (await state(b))["sel"]
        await b.js(KEY % json.dumps("ArrowDown"))
        second = (await state(b))["sel"]
        assert first and second and first != second, (first, second)
        await b.js(KEY % json.dumps("Enter"))
        s = await state(b)
        print("after Enter:", [a["name"] for a in s["active"]], "| selected", s["sel"])
        assert len(s["active"]) == 1 and s["groups"][0]["n"] == "1" and s["focused"], s
        ids = await b.js("window.__app.panelsOfType('chart')[0].state.indicators.map(i => i.id)")
        assert ids == [second], (ids, second)
        assert "on chart" in await b.js("document.querySelector('.indit.sel').textContent")                       # the row says it is already on the chart
        await b.js(KEY % json.dumps("Escape"))
        s = await state(b)
        assert s["meta"].endswith("groups  ·  expand all · collapse all") and all(not g["open"] for g in cats(s)), s
        # an active indicator is a dropdown with its settings; the group remembers it
        await b.js("document.querySelector('details.indrow.act > summary').click()")
        await asyncio.sleep(0.3)
        s = await state(b)
        assert s["active"][0]["open"] and await b.js("!!document.querySelector('details.indrow.act[open] input[type=color]')"), s
        # a category opened by hand stays open when the menu is reopened (and when the page reloads: it is remembered)
        await b.js("[...document.querySelectorAll('.indmenu details.catbox > summary')].find(x => x.textContent.startsWith('Book')).click()")
        await asyncio.sleep(0.4)
        await b.js("(async () => { const ch = window.__app.panelsOfType('chart')[0]; await ch.indicatorMenu(ch.indBtn); await new Promise(r => setTimeout(r, 1200)); })()")
        s = await state(b)
        book = [g for g in s["groups"] if g["t"] == "Book"][0]
        assert book["open"] and book["rows"] > 3, book
        assert "rt.indmenu.open" in await b.js("Object.keys(localStorage).join(',')")
        await b.js("[...document.querySelectorAll('.indmenu .lnk')].find(x => x.textContent === 'expand all').click()")
        await asyncio.sleep(0.4)
        s = await state(b)
        assert all(g["open"] for g in cats(s)), "expand all"
        await b.js("[...document.querySelectorAll('.indmenu .lnk')].find(x => x.textContent === 'collapse all').click()")
        await asyncio.sleep(0.3)
        assert all(not g["open"] for g in cats(await state(b))), "collapse all"
        # ? opens the documentation at that indicator
        await search(b, "touch share")
        await b.js("document.querySelector('.indit .q').click()")
        await b.wait_js("!!document.querySelector('#cdocs')", 20)
        shown = await b.js("[...document.querySelectorAll('#cdocs details')].map(d => d.querySelector('.id').textContent)")
        print("docs at the indicator:", shown)
        assert shown == ["touch_share"] and await b.js("document.querySelector('#cdocs input.q').value") == "touch_share", shown
        await b.js("document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))")
        await b.wait_js("!document.querySelector('#cdocs')", 10)
        assert await b.js("!!document.querySelector('.indmenu')"), "the menu is still open behind the documentation"
        if out:
            await search(b, "spread")
            await b.screenshot(out)
        # remove the indicator again
        await b.js("document.querySelector('.indmenu details.indrow.act > summary .pbtn').click()")
        await asyncio.sleep(0.4)
        assert await b.js("window.__app.panelsOfType('chart')[0].state.indicators.length") == 0


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None))
