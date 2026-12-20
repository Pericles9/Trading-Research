"""Browser check of the sweep path and the documentation popup: from the Backtest panel run a sweep of the order latency on two events, open the results of the first run (its sweep card draws every
point), then open the panel's Docs popup and look at its tabs. Needs the server on 127.0.0.1:8765.

    python Terminal/replay_terminal/scripts/backtest_sweep_check.py [out_prefix]
"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from Terminal.replay_terminal.scripts.backtest_batch_check import SETUP     # noqa: E402
from Terminal.replay_terminal.scripts.browser_harness import Browser       # noqa: E402

SWEEP = r"""
(async () => {
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  const det = document.querySelector('.btp details.btbatch');
  const sel = [...det.querySelectorAll('label.setrow')].find(l => l.textContent.startsWith('Sweep')).querySelector('select');
  sel.value = 'setting:order_latency_ms'; sel.dispatchEvent(new Event('change')); await sleep(200);
  const vals = [...det.querySelectorAll('label.setrow')].find(l => l.textContent.startsWith('values')).querySelector('input');
  vals.value = '250, 1000, 3000'; vals.dispatchEvent(new Event('change')); await sleep(200);
  [...document.querySelectorAll('.btp button')].find(b => b.textContent.includes('Run sweep')).click();
  let txt = '';
  for (let i = 0; i < 300; i++) { await sleep(1000); txt = document.querySelector('.btp .btjob').textContent; if (/3 of 3 runs finished/.test(txt) || /some runs did not finish/.test(txt)) break; }
  const a = document.querySelector('.btp .btjob a[href^="/backtest#"]:not([href="/backtest#library"])');
  return { text: txt, href: a ? a.getAttribute('href') : null };
})()
"""

PAGE = r"""
(async () => {
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  for (let i = 0; i < 300; i++) { await sleep(300); if (document.querySelectorAll('#cards .card .js-plotly-plot').length >= 11 || document.querySelector('#cards .err')) break; }
  await sleep(800);
  const first = document.querySelector('#cards .card');
  const pl = first && first.querySelector('.js-plotly-plot');
  return { first: first ? first.querySelector('h3').textContent : null, violins: pl ? pl.data.filter(t => t.type === 'violin').map(t => t.name) : [], note: !!document.querySelector('.note') && [...document.querySelectorAll('.note')].some(n => n.textContent.includes('one point of a sweep')),
           list: [...document.querySelectorAll('#runs .run .h')].map(h => h.textContent).filter(t => t.includes('sweep')).length, notes: first ? [...first.querySelectorAll('li')].map(l => l.textContent.slice(0, 90)) : [] };
})()
"""

DOCS = r"""
(async () => {
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  [...document.querySelectorAll('.btp button')].find(b => b.textContent.startsWith('Docs')).click();
  for (let i = 0; i < 100; i++) { await sleep(150); if (document.querySelector('#cdocs main h3')) break; }
  const out = {};
  for (const name of ['Guide', 'API & settings', 'Examples']) {
    const b = [...document.querySelectorAll('#cdocs nav button')].find(x => x.textContent === name); b.click(); await sleep(250);
    out[name] = { h3: [...document.querySelectorAll('#cdocs main h3')].map(h => h.textContent), rows: document.querySelectorAll('#cdocs main tr').length, pre: document.querySelectorAll('#cdocs main pre').length };
  }
  out.exampleTitles = [...document.querySelectorAll('#cdocs .ex b')].map(b => b.textContent);
  return out;
})()
"""


async def main(out=None):
    async with Browser(width=1700, height=1100) as b:
        await b.goto("http://127.0.0.1:8765/")
        await b.wait_js("!!window.__app", 60)
        await b.js(SETUP.replace("__KIND__", "list").replace("__CTL__", "0"))
        r = await b.js(SWEEP)
        print("sweep:", r)
        assert r["href"] and "3 of 3 runs finished" in r["text"], r
        d = await b.js(DOCS)
        print("docs:", json.dumps(d, indent=1)[:1400])
        assert len(d["Guide"]["h3"]) >= 6 and d["API & settings"]["rows"] > 20 and d["Examples"]["pre"] >= 4 and len(d["exampleTitles"]) >= 4, d
        if out:
            await b.screenshot(f"{out}_docs.png")
        errs = [c for c in b.console if "Error" in c or "EXC" in c]
        assert not errs, errs[:3]
        await b.goto("http://127.0.0.1:8765" + r["href"])
        p = await b.js(PAGE)
        print("page:", p)
        assert p["first"] == "Sweep: order_latency_ms" and len(p["violins"]) == 3 and p["note"] and p["list"] >= 3, p
        assert [v.split(" ")[0] for v in p["violins"]] == ["250", "1000", "3000"], p
        if out:
            await b.screenshot(f"{out}_sweep.png")
        errs = [c for c in b.console if "Error" in c or "EXC" in c]
        assert not errs, errs[:3]
        print("ok")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else None))
