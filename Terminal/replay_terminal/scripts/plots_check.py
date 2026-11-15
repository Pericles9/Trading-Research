"""Browser check of the relationship-plots page: put indicators on a chart, press its "Relate" button (the URL it would open in a new tab is captured), load that page and confirm
the chart (the terminal's engine, with the indicators) and the plot tabs draw without an error, the chart's indicators arrive as chips, a Shift+drag on the chart crops the plots to that
time window (the caption says so and the row count falls), the crop buttons and typed times work, and in Replay the plots are cut at the clock. Needs the server on 127.0.0.1:8765.

    python Terminal/replay_terminal/scripts/plots_check.py MLGO 2024-02-08 [out.png]
"""
import asyncio
import json
import re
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
  await sleep(2000);
  const specs = (await (await fetch('/api/indicators')).json()).indicators;
  const sel = specs.filter(s => ['hawkes_excitation', 'kalman_intensity', 'rsi_bars'].includes(s.id));
  ch.setSetting('indicators', sel.map(sx => ({ key: sx.id + '-t', id: sx.id, params: Object.fromEntries(sx.params.map(q => [q.key, q.default])), lagMs: 0, color: sx.color })));
  await sleep(1500);
  if (__REPLAY__) { document.querySelector('#viewMode button[data-vm="replay"]').click(); await sleep(600); App.clock.set(27000000, { jump: true }); await sleep(2500); }
  let url = null; window.open = (u) => { url = u; };
  [...document.querySelectorAll('button')].find(b => b.textContent.startsWith('Relate')).click(); await sleep(800);
  return { url };
})()
"""

DRAG = r"""
(async () => {
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  const e = window.__engine, ov = e.ov, r = ov.getBoundingClientRect(), y = r.top + 60;
  const x0 = r.left + e._X(21600000), x1 = r.left + e._X(30600000);                        // 10:00 -> 12:30 ET
  const ev = (type, x) => new PointerEvent(type, { clientX: x, clientY: y, pointerId: 1, bubbles: true, shiftKey: true });
  ov.dispatchEvent(ev('pointerdown', x0)); ov.dispatchEvent(ev('pointermove', (x0 + x1) / 2)); ov.dispatchEvent(ev('pointermove', x1)); ov.dispatchEvent(ev('pointerup', x1));
  await sleep(500);
  return { from: document.querySelector('#cropFrom').value, to: document.querySelector('#cropTo').value };
})()
"""

REGIME_Z = r"""
(async () => {
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  document.querySelector('#addCond').click(); await sleep(300);
  const c = document.querySelector('#regConds .cond');
  const ex = c.querySelector('input[type=text]'); ex.value = 'kalman_intensity'; ex.dispatchEvent(new Event('change')); await sleep(300);
  const kind = document.querySelector('#regConds .cond select'); kind.value = 'z'; kind.dispatchEvent(new Event('change')); await sleep(300);
  const band = document.querySelectorAll('#regConds .cond input[type=text]')[1]; band.value = '>0.5'; band.dispatchEvent(new Event('change'));
  return true;
})()
"""

REGIME_STATES = r"""
(async () => {
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  const ex = document.querySelector('#regConds .cond input[type=text]'); ex.value = 'hawkes_regime'; ex.dispatchEvent(new Event('change')); await sleep(300);
  const kind = document.querySelector('#regConds .cond select'); kind.value = 'states'; kind.dispatchEvent(new Event('change')); await sleep(300);
  const labs = [...document.querySelectorAll('#regConds .cond label.cb')].map(l => l.textContent.trim()).filter(t => /\(\d\)/.test(t));
  const cb = [...document.querySelectorAll('#regConds .cond label.cb input')].filter(i => i.parentElement.textContent.includes('Building'))[0]; cb.click();
  return labs;
})()
"""

STATE = "JSON.stringify({tabs: document.querySelectorAll('#tabs .tab').length, errs: [...document.querySelectorAll('.err')].map(e => e.textContent), chips: [...document.querySelectorAll('#mine .chip')].map(e => e.textContent), clock: document.querySelector('#useClock') ? document.querySelector('#useClock').checked : null, cap: (document.querySelector('#reading .cap') || {textContent: ''}).textContent, plotted: !!document.querySelector('#figHost.js-plotly-plot'), chart: !!window.__engine})"


async def main(tk, date, out=None):
    for replay in (False, True):
        async with Browser(width=1760, height=1500) as b:
            await b.goto("http://127.0.0.1:8765/")
            await b.wait_js("!!window.__app", 60)
            r = await b.js(CTX_JS.replace("__TK__", tk).replace("__DATE__", date).replace("__REPLAY__", "true" if replay else "false"))
            assert r["url"] and r["url"].startswith("/plots?ctx="), r
            await b.goto("http://127.0.0.1:8765" + r["url"])
            await b.wait_js("!!window.__engine && document.querySelector('#figHost.js-plotly-plot') && document.querySelector('#reading .cap')", 120)
            await asyncio.sleep(2)
            s = json.loads(await b.js(STATE))
            print("replay" if replay else "hindsight", {k: v for k, v in s.items() if k != "cap"})
            assert s["tabs"] >= 2 and not s["errs"] and s["plotted"] and s["chart"] and "hawkes_excitation" in s["chips"], s
            n_before = int(re.search(r"n = ([\d,]+) complete", s["cap"]).group(1).replace(",", ""))
            await b.js("document.querySelector('#compDocs').click()")                        # the composite-indicator documentation popup opens from the page and closes on Esc
            await b.wait_js("!!document.querySelector('#cdocs') && document.querySelectorAll('#cdocs main td.k').length > 10", 30)
            await b.js("document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))")
            await b.wait_js("!document.querySelector('#cdocs')", 10)
            if replay:
                assert s["clock"] and "replay clock" in s["cap"], s
                continue
            d = await b.js(DRAG)
            assert d == {"from": "10:00:00", "to": "12:30:00"}, d
            await b.wait_js("document.querySelector('#reading .cap') && document.querySelector('#reading .cap').textContent.includes('time crop 10:00:00 to 12:30:00')", 60)
            s = json.loads(await b.js(STATE))
            n_crop = int(re.search(r"n = ([\d,]+) complete", s["cap"]).group(1).replace(",", ""))
            assert 0 < n_crop < n_before, (n_before, n_crop)
            await b.js("document.querySelector('[data-crop=first30]').click()")
            await b.wait_js("document.querySelector('#reading .cap').textContent.includes('time crop 09:30:00 to 10:00:00')", 60)
            await b.js("document.querySelector('#bClear').click()")
            await b.wait_js("!document.querySelector('#reading .cap').textContent.includes('time crop')", 60)
            if out:
                await b.screenshot(out)
            print("crop: n", n_before, "->", n_crop, "-> cleared")
            await b.js(REGIME_Z)
            await b.wait_js("document.querySelector('#reading .cap') && document.querySelector('#reading .cap').textContent.includes('regime: z-score of kalman_intensity over 30 min')", 90)
            await b.wait_js("window.__engine.x.regions && window.__engine.x.regions.list.length > 0", 60)
            summ = await b.js("document.querySelector('#regSummary').textContent")
            s = json.loads(await b.js(STATE))
            n_reg = int(re.search(r"n = ([\d,]+) complete", s["cap"]).group(1).replace(",", ""))
            assert 0 < n_reg < n_before and not s["errs"], (n_reg, n_before, s["errs"])
            print("regime z: n", n_before, "->", n_reg, "|", summ[:150])
            await b.js("(() => { const u = [...document.querySelectorAll('#regConds .cond select')].find(s => [...s.options].some(o => o.value === 'prints')); u.value = 'prints'; u.dispatchEvent(new Event('change')); })()")
            await b.wait_js("document.querySelector('#reading .cap').textContent.includes('over the last 500 prints')", 90)         # the regime's window unit: prints (ticks)
            print("regime z in ticks:", (await b.js("document.querySelector('#regSummary').textContent"))[:100])
            labs = await b.js(REGIME_STATES)
            assert any("Building (1)" in t for t in labs), labs
            await b.wait_js("document.querySelector('#reading .cap').textContent.includes('Building (1)')", 90)
            print("regime states:", labs, "|", (await b.js("document.querySelector('#regSummary').textContent"))[:120])
            if out:
                await b.screenshot(out)
            await b.js("document.querySelector('#clearCond').click()")
            await b.wait_js("!document.querySelector('#reading .cap').textContent.includes('regime:')", 60)
    print("plots check ok")


asyncio.run(main(*sys.argv[1:4]))
