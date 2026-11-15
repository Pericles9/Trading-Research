"""Browser check of the composite-indicator editor in the chart's Indicators menu: open the menu, write a composite (a windowed one, from the pickers and by typing), Check it, see a
refusal for a hindsight function, Save, add it to the chart, confirm its values arrive from /api/indicator and the chart reports no error, then delete it. Leaves user/composites.json
as it found it. Needs the server on 127.0.0.1:8765.

    python Terminal/replay_terminal/scripts/composite_check.py MLGO 2024-02-08 [out.png]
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
  A.applyBuiltin('Single event'); await sleep(2500);
  const ch = A.panelsOfType('chart')[0], E = ch.engine;
  await A.setCtx(ch, { ticker: '__TK__', date: '__DATE__' });
  for (let i = 0; i < 200 && !(E.meta && E.meta.ticker === '__TK__'); i++) await sleep(100);
  await sleep(1500);
  window.confirm = () => true;
  await ch.indicatorMenu(ch.indBtn); await sleep(800);
  return true;
})()
"""

OPEN_EDITOR = r"""
(async () => {
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  [...document.querySelectorAll('button')].find(b => b.textContent.includes('New composite')).click(); await sleep(400);
  const ta = document.querySelector('textarea');
  const sel = [...document.querySelectorAll('select')].find(s => s.options[0] && s.options[0].text.startsWith('+ indicator'));
  const opts = [...sel.querySelectorAll('option')].map(o => o.value);
  // pick an indicator from the list, then type the rest
  sel.value = 'touch_share'; sel.dispatchEvent(new Event('change')); await sleep(100);
  ta.setRangeText(' / 100 + ema(trades_per_min, 120) / 1000', ta.value.length, ta.value.length, 'end');
  const name = document.querySelector('input[type=text]'); name.value = 'Check mix';
  return { opts: opts.length, has: opts.includes('touch_share') && opts.some(o => o.startsWith('kalman_intensity.')), expr: ta.value };
})()
"""

DOCS_STEP = r"""
(async () => {
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  const btn = (t, root = document) => [...root.querySelectorAll('button')].find(x => x.textContent.trim() === t);
  btn('Docs ?').click(); await sleep(1200);
  const box = document.querySelector('#cdocs'); if (!box) return { err: 'no popup' };
  const tabs = [...box.querySelectorAll('nav button')].map(x => x.textContent);
  btn('Functions & windows', box).click(); await sleep(200);
  const txt = box.querySelector('main').textContent;
  const out = { tabs, has_ticks: txt.includes('500t') && txt.includes('s or Nt'), causal_tags: box.querySelectorAll('.tag:not(.h):not(.t)').length, hindsight_tags: box.querySelectorAll('.tag.h').length };
  // click the causal function 'ema(x, s)' to insert 'ema(' at the cursor of the (still open) editor
  const ta = document.querySelector('textarea'); const before = ta.value;
  [...box.querySelectorAll('td.k.fn')].find(x => x.textContent.startsWith('ema(x, s)')).click(); await sleep(150);
  out.inserted = ta.value.slice(before.length);
  btn('Indicators', box).click(); await sleep(200);
  const q = box.querySelector('input.q'); q.value = 'touch'; q.dispatchEvent(new Event('input')); await sleep(200);
  out.indicator_hits = box.querySelectorAll('details').length;
  btn('Examples', box).click(); await sleep(200);
  const ex = [...box.querySelectorAll('.ex')].find(x => x.textContent.includes('Touch share over the last 200 prints'));
  btn('Use in the editor', ex).click(); await sleep(300);
  out.used = document.querySelector('textarea') ? document.querySelector('textarea').value : null;
  out.closed = !document.querySelector('#cdocs');
  out.editor_alive = !!document.querySelector('textarea') && !!btn('Save');
  return out;
})()
"""

CLICK = r"""
(async () => {
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  const b = [...document.querySelectorAll('button')].find(x => x.textContent.trim() === '__TXT__'); if (!b) return 'no button __TXT__';
  b.click(); await sleep(__WAIT__);
  const m = [...document.querySelectorAll('.warnbox, .dim.small')].map(e => e.textContent).filter(t => /OK:|Saved:|checking|saving|future|unknown|indicator/.test(t));
  return m.slice(-1)[0] || '';
})()
"""

SET_EXPR = r"""
(() => { const ta = document.querySelector('textarea'); ta.value = '__EXPR__'; return ta.value; })()
"""


async def main(tk, date, out=None):
    async with Browser(width=1500, height=1100) as b:
        await b.goto("http://127.0.0.1:8765/")
        await b.wait_js("!!window.__app", 60)
        await b.js(CTX_JS.replace("__TK__", tk).replace("__DATE__", date))
        r = await b.js(OPEN_EDITOR)
        print("editor:", r)
        assert r["has"] and "touch_share / 100" in r["expr"], r
        # the documentation popup, opened from the editor: four tabs, the tick syntax, a function inserted, an example used, Esc closes it and the editor is still there
        docs = await b.js(DOCS_STEP)
        print("docs:", docs)
        assert docs["tabs"] == ["Guide", "Functions & windows", "Examples", "Indicators"], docs
        assert docs["has_ticks"] and docs["causal_tags"] > 8 and docs["hindsight_tags"] == 3, docs
        assert docs["inserted"].endswith("ema(") and docs["indicator_hits"] >= 1, docs
        assert docs["used"] == "ema(touch_share, 200t)" and docs["closed"] and docs["editor_alive"], docs
        msg = await b.js(CLICK.replace("__TXT__", "Check").replace("__WAIT__", "20000"))
        print("check (ticks):", msg)
        assert msg.startswith("OK:") and "windowed" in msg, msg
        await b.js("(() => { const ta = document.querySelector('textarea'); ta.value = 'touch_share / 100 + ema(trades_per_min, 120) / 1000'; return 1; })()")
        msg = await b.js(CLICK.replace("__TXT__", "Check").replace("__WAIT__", "20000"))
        print("check:", msg)
        assert msg.startswith("OK:") and "windowed" in msg, msg
        await b.js(SET_EXPR.replace("__EXPR__", "fwd(price, 30) + touch_share"))
        msg = await b.js(CLICK.replace("__TXT__", "Check").replace("__WAIT__", "8000"))
        print("refused:", msg[:120])
        assert "future" in msg, msg
        await b.js(SET_EXPR.replace("__EXPR__", "touch_share / 100 + ema(trades_per_min, 120) / 1000"))
        msg = await b.js(CLICK.replace("__TXT__", "Save").replace("__WAIT__", "20000"))
        print("saved:", msg)
        await asyncio.sleep(1.5)
        # the menu is back with the new entry; add it to the chart
        added = await b.js(r"""(async () => { const sleep = (ms) => new Promise(r => setTimeout(r, ms));
          const add = [...document.querySelectorAll('.indcrow .indit')].find(x => x.textContent.includes('Check mix')); if (!add) return false;
          add.click(); await sleep(6000); return true; })()""")
        assert added, "the saved composite is not in the menu"
        st = json.loads(await b.js("JSON.stringify({errs: [...window.__app.panelsOfType('chart')[0].engine.x.errors.entries()], inds: window.__app.panelsOfType('chart')[0].state.indicators.map(i => i.id)})"))
        print("chart:", st)
        assert st["inds"] == ["check_mix"] and not st["errs"], st
        v = json.loads(await b.js("(async () => JSON.stringify(await (await fetch('/api/indicator?id=check_mix&ticker=%s&date=%s&n=400&t0=19800000&t1=57600000')).json()))()" % (tk, date)))
        fin = [x for x in v["v"] if x is not None]
        print("values:", len(fin), "of", len(v["v"]), "| compute_ms", v["compute_ms"], "| range", min(fin), max(fin))
        assert len(fin) > 50 and v["peek_free"] in (None, True)
        if out:
            await b.screenshot(out)
        gone = await b.js(r"""(async () => { const sleep = (ms) => new Promise(r => setTimeout(r, ms));
          const ch = window.__app.panelsOfType('chart')[0]; await ch.indicatorMenu(ch.indBtn); await sleep(800);
          const btn = [...document.querySelectorAll('.indcrow')].find(r => r.textContent.includes('Check mix') && r.querySelector('button[title^="delete"]'));
          if (!btn) return 'no row'; btn.querySelector('button[title^="delete"]').click(); await sleep(2500);
          return (await (await fetch('/api/composites')).json()).composites.length; })()""")
        print("after delete:", gone)
        assert gone == 0, gone


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None))
