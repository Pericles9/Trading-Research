"""Browser check of the relationship plots: put indicators on a chart, press its "Relate" button (the URL it would open in a new tab is captured), load that page and confirm the
cards draw without an error, the chart's indicators arrive as chips and, in Replay, the plots are cut at the clock. Needs the server on 127.0.0.1:8765.

    python Terminal/replay_terminal/scripts/plots_check.py MLGO 2024-02-08 [out.png]
"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from Terminal.replay_terminal.scripts.browser_harness import Browser           # noqa: E402

JS = r"""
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
  const btn = [...document.querySelectorAll('button')].find(b => b.textContent.startsWith('Relate'));
  let url = null; window.open = (u) => { url = u; };
  btn.click(); await sleep(800);
  return { url };
})()
"""


async def main(tk, date, out=None):
    for replay in (False, True):
        async with Browser(width=1700, height=1400) as b:
            await b.goto("http://127.0.0.1:8765/")
            await b.wait_js("!!window.__app", 60)
            r = await b.js(JS.replace("__TK__", tk).replace("__DATE__", date).replace("__REPLAY__", "true" if replay else "false"))
            assert r["url"] and r["url"].startswith("/plots?ctx="), r
            await b.goto("http://127.0.0.1:8765" + r["url"])
            await b.wait_js("document.querySelectorAll('.card').length > 0 && document.querySelectorAll('.card .cap:not([hidden])').length + document.querySelectorAll('.err').length >= document.querySelectorAll('.card').length", 120)
            s = json.loads(await b.js("JSON.stringify({cards: document.querySelectorAll('.card').length, errs: [...document.querySelectorAll('.err')].map(e => e.textContent), chips: [...document.querySelectorAll('#mine .chip')].map(e => e.textContent), clock: document.querySelector('#useClock') ? document.querySelector('#useClock').checked : null, caps: [...document.querySelectorAll('.cap')].map(e => e.textContent.includes('replay clock'))})"))
            print("replay" if replay else "hindsight", s)
            assert s["cards"] >= 2 and not s["errs"] and "hawkes_excitation" in s["chips"], s
            if replay:
                assert s["clock"] and all(s["caps"]), s
            if out and replay:
                await b.screenshot(out)
    print("plots check ok")


asyncio.run(main(*sys.argv[1:4]))
