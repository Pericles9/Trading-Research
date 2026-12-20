"""Browser check of batch backtests: in the Backtest panel choose the dev sample (or an event list), run the batch, watch the progress, then open the results page of the saved run and look at it
(summary tiles, every figure card with its question / n / caption hash, the events and trades tables). Needs the server on 127.0.0.1:8765.

    python Terminal/replay_terminal/scripts/backtest_batch_check.py [dev|list] [out_prefix|-] [control_reps]

`dev` runs the 50-event dev sample v3 (a few minutes; prints the measured time), `list` two events (ABOS 2023-05-05, MLGO 2024-02-08)."""
import asyncio
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from Terminal.replay_terminal.scripts.browser_harness import Browser           # noqa: E402

SETUP = r"""
(async () => {
  const A = window.__app, App = A.App, sleep = (ms) => new Promise(r => setTimeout(r, ms));
  App.settings = { ...App.settings, start_prior_close: false };
  const nOpt = () => document.querySelectorAll('.btp .btrow select option').length;
  for (let i = 0; i < 1600; i++) {          // the first applyBuiltin right after start-up can be replaced by the page's own initial layout: ask again whenever the panel is missing; the first load self-tests the indicators too
    if (nOpt() >= 3) { await sleep(3000); if (nOpt() >= 3) break; }
    else if (!document.querySelector('.btp') && i % 20 === 0) A.applyBuiltin('Backtest');
    await sleep(250);
  }
  if (!document.querySelector('.btp .btrow select option')) throw new Error('the Backtest panel did not list its strategies');
  const sel = document.querySelector('.btp .btrow select'); sel.value = 'intensity_burst'; sel.dispatchEvent(new Event('change')); await sleep(400);
  const det = document.querySelector('.btp details.btbatch'); det.open = true; det.dispatchEvent(new Event('toggle')); await sleep(200);
  const kind = det.querySelector('select'); kind.value = '__KIND__'; kind.dispatchEvent(new Event('change')); await sleep(600);
  if ('__KIND__' === 'list') { const ta = document.querySelector('.btp details.btbatch textarea'); ta.value = 'ABOS:2023-05-05\nMLGO:2024-02-08'; ta.dispatchEvent(new Event('change')); await sleep(900); }
  if (__CTL__ > 0) { const ci = [...document.querySelectorAll('.btp .btbatch label.setrow')].find(l => l.textContent.startsWith('Random-entry control')).querySelector('input'); ci.value = __CTL__; ci.dispatchEvent(new Event('change')); await sleep(200); }
  for (let i = 0; i < 40; i++) { const t = document.querySelector('.btp .bset').textContent; if (!t.startsWith('counting')) break; await sleep(250); }
  return document.querySelector('.btp .bset').textContent;
})()
"""

RUN = r"""
(async () => {
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  const btn = [...document.querySelectorAll('.btp button')].find(b => b.textContent.includes('Run batch')); btn.click();
  const t0 = performance.now(), seen = [];
  for (let i = 0; i < __ITERS__; i++) {
    await sleep(1000);
    const box = document.querySelector('.btp .btjob'), txt = box ? box.textContent : '';
    if (i % 10 === 0) seen.push(txt.slice(0, 140));
    if (/\bdone:|\berror:|\bcancelled:/.test(txt)) break;
  }
  const a = document.querySelector('.btp .btbatch a[href^="/backtest#"]:not([href="/backtest#library"])');
  return { secs: (performance.now() - t0) / 1000, seen, text: document.querySelector('.btp .btbatch').textContent.slice(-420), href: a ? a.getAttribute('href') : null };
})()
"""

PAGE = r"""
(async () => {
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  for (let i = 0; i < 400; i++) { await sleep(300); if (document.querySelectorAll('#cards .card .js-plotly-plot').length >= 10 || document.querySelector('#cards .err')) break; }
  await sleep(800);
  const cards = [...document.querySelectorAll('#cards .card')].map(c => ({ title: c.querySelector('h3').textContent, q: !!c.querySelector('.q'), fail: !!c.querySelector('.fail'), cap: c.querySelector('.cap').textContent.includes('config '),
                                                                           traces: (c.querySelector('.js-plotly-plot') || {}).data ? c.querySelector('.js-plotly-plot').data.length : 0, titleFig: ((c.querySelector('.js-plotly-plot') || {}).layout || {}).title ? c.querySelector('.js-plotly-plot').layout.title.text.slice(0, 90) : '' }));
  return { cards, tiles: [...document.querySelectorAll('.tiles .kv')].map(k => k.innerText.replace(/\n/g, ' | ')), events: document.querySelectorAll('h3.sec + .tw tr').length, runs: document.querySelectorAll('#runs .run').length,
           head: document.querySelector('.head').innerText.slice(0, 500), trades: document.querySelectorAll('#trades table tr').length, status: document.querySelector('#status').textContent };
})()
"""


async def main(kind="list", out=None, ctl=0):
    async with Browser(width=1700, height=1100) as b:
        await b.goto("http://127.0.0.1:8765/")
        await b.wait_js("!!window.__app", 60)
        s = await b.js(SETUP.replace("__KIND__", kind).replace("__CTL__", str(ctl)))
        print("event set:", s)
        assert "events" in s and "tier" in s, s
        r = await b.js(RUN.replace("__ITERS__", "1500" if kind == "dev" else "300"))
        print("batch:", {k: v for k, v in r.items() if k != "seen"}, "\nprogress:", r["seen"])
        assert r["href"] and "done:" in r["text"], r
        if out:
            await b.screenshot(f"{out}_panel.png")
        errs = [c for c in b.console if "Error" in c or "EXC" in c]
        assert not errs, errs[:3]
        await b.goto("http://127.0.0.1:8765" + r["href"])
        p = await b.js(PAGE)
        print(json.dumps({k: v for k, v in p.items() if k != "cards"}, indent=1))
        for c in p["cards"]:
            print(" ", c)
        ids = [c["title"] for c in p["cards"]]
        assert len(ids) == (12 if ctl else 11) and all(c["q"] and c["fail"] and c["cap"] and c["traces"] > 0 for c in p["cards"]), p["cards"]
        assert p["tiles"] and p["events"] > 1 and p["trades"] > 1 and p["runs"] >= 1, p
        if out:
            await b.screenshot(f"{out}_results_top.png")
            await b.js("document.querySelector('#cards').scrollIntoView(); window.scrollBy(0, 400)")
            await asyncio.sleep(0.5)
            await b.screenshot(f"{out}_results_cards.png")
        errs = [c for c in b.console if "Error" in c or "EXC" in c]
        assert not errs, errs[:3]
        print("ok", f"{time.strftime('%H:%M:%S')}")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "list", sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] != "-" else None, int(sys.argv[3]) if len(sys.argv) > 3 else 0))
