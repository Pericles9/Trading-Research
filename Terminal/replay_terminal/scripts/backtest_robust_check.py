"""Browser check of the robustness tools. From the Backtest panel run a 2x2 grid (strategy parameter x order latency) on two events, open the results of one cell (grid heatmap and neighbour cards, then the
Monte Carlo + leave-out section and the walk-forward section). With `dev` it also runs a 3x3 grid on the whole dev sample (a few minutes) and walks it forward. Needs the server on 127.0.0.1:8765.

    python Terminal/replay_terminal/scripts/backtest_robust_check.py [dev] [out_prefix]
"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from Terminal.replay_terminal.scripts.backtest_batch_check import SETUP     # noqa: E402
from Terminal.replay_terminal.scripts.browser_harness import Browser       # noqa: E402

GRID = r"""
(async () => {
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  const det = document.querySelector('.btp details.btbatch'), rows = [...det.querySelectorAll('label.setrow')];
  const sel = (p) => rows.find(l => l.textContent.startsWith(p)).querySelector('select'), inp = (p, k) => rows.filter(l => l.textContent.startsWith(p))[k].querySelector('input');
  const s1 = sel('Sweep'); s1.value = 'param:z'; s1.dispatchEvent(new Event('change'));
  inp('values', 0).value = '0.5, 1'; inp('values', 0).dispatchEvent(new Event('change'));
  const s2 = sel('Grid: 2nd axis'); s2.value = 'setting:order_latency_ms'; s2.dispatchEvent(new Event('change'));
  inp('values', 1).value = '250, 1000'; inp('values', 1).dispatchEvent(new Event('change')); await sleep(200);
  [...document.querySelectorAll('.btp button')].find(b => b.textContent.includes('Run grid')).click();
  let txt = '';
  for (let i = 0; i < 400; i++) { await sleep(1000); txt = document.querySelector('.btp .btjob').textContent; if (/4 of 4 runs finished/.test(txt) || /did not finish/.test(txt)) break; }
  const a = document.querySelector('.btp .btjob a[href^="/backtest#"]:not([href="/backtest#library"])');
  return { text: txt, href: a ? a.getAttribute('href') : null };
})()
"""

PAGE = r"""
(async () => {
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  const cards = () => [...document.querySelectorAll('.card h3')].map(h => h.textContent);
  for (let i = 0; i < 400; i++) { await sleep(300); if (cards().includes('Plateau or spike') && cards().includes('Equity and drawdown')) break; }
  const click = async (title, wait) => { const sec = [...document.querySelectorAll('.tool')].find(t => t.querySelector('h3').textContent.startsWith(title)); const b = [...sec.querySelectorAll('button')][0]; const before = cards(); b.click();
    for (let i = 0; i < wait; i++) { await sleep(300); if (cards().length > before.length || sec.querySelector('.err')) break; } await sleep(500); const left = [...before]; const added = cards().filter(t => { const k = left.indexOf(t); if (k >= 0) { left.splice(k, 1); return false; } return true; }); return { err: (sec.querySelector('.err') || {}).textContent || null, msg: sec.querySelector('.toolrow .dim').textContent, added }; };
  const mc = await click('Robustness', 200);
  const wf = document.querySelector('.tool + .tool') || [...document.querySelectorAll('.tool')].find(t => t.querySelector('h3').textContent.startsWith('Walk-forward'));
  const w = await click('Walk-forward', 200);
  const hm = document.querySelector('.card .js-plotly-plot');
  return { all: cards(), mc, wf: w, note: [...document.querySelectorAll('.note')].map(n => n.textContent.slice(0, 120)) };
})()
"""

DEV = r"""
(async () => {
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  const r = await fetch('/api/backtest/grids', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ strategy: 'intensity_burst', params: {}, settings: {}, events: { kind: 'dev' },
     axes: [{ kind: 'param', key: 'z', values: [1, 1.5, 2.5] }, { kind: 'setting', key: 'order_latency_ms', values: [250, 500, 1000] }], label: 'robust check' }) });
  const j = await r.json(); if (!r.ok) return { error: j };
  const ids = j.jobs.map(x => x.id);
  for (let i = 0; i < 1500; i++) { await sleep(2000); const js = (await (await fetch('/api/backtest/jobs')).json()).jobs.filter(x => ids.includes(x.id)); if (js.every(x => ['done', 'error', 'cancelled'].includes(x.status))) return { grid: j.grid, first: j.jobs[0].run_hash, states: js.map(x => x.status) }; }
  return { error: 'timeout' };
})()
"""


async def main(dev=False, out=None):
    async with Browser(width=1700, height=1200) as b:
        await b.goto("http://127.0.0.1:8765/")
        await b.wait_js("!!window.__app", 60)
        await b.js(SETUP.replace("__KIND__", "list").replace("__CTL__", "0"))
        r = await b.js(GRID)
        print("grid:", r)
        assert r["href"] and "4 of 4 runs finished" in r["text"], r
        errs = [c for c in b.console if "Error" in c or "EXC" in c]
        assert not errs, errs[:3]
        await b.goto("http://127.0.0.1:8765" + r["href"])
        p = await b.js(PAGE)
        print(json.dumps(p, indent=1)[:1800])
        assert "Parameter grid" in p["all"] and "Plateau or spike" in p["all"] and not p["mc"]["err"] and p["mc"]["added"] == ["Equity fan", "Final P&L distribution", "Drawdown distribution", "Leave-out"], p
        assert not p["wf"]["err"] and "Walk-forward folds" in p["wf"]["added"], p
        if out:
            await b.screenshot(f"{out}_small.png")
        errs = [c for c in b.console if "Error" in c or "EXC" in c]
        assert not errs, errs[:3]
        if dev:
            d = await b.js(DEV)
            print("dev grid:", d)
            assert d.get("grid") and all(s == "done" for s in d["states"]), d
            await b.goto(f"http://127.0.0.1:8765/backtest#{d['first']}")
            p = await b.js(PAGE)
            print(json.dumps({k: v for k, v in p.items() if k != "all"}, indent=1)[:1800])
            assert not p["mc"]["err"] and not p["wf"]["err"], p
            if out:
                await b.screenshot(f"{out}_dev.png")
                await b.js("document.querySelector('.tool + .cardsgrid, .tool').scrollIntoView(); 1")
            errs = [c for c in b.console if "Error" in c or "EXC" in c]
            assert not errs, errs[:3]
        print("ok")


if __name__ == "__main__":
    a = sys.argv[1:]
    dev = bool(a and a[0] == "dev")
    asyncio.run(main(dev, (a[1] if dev and len(a) > 1 else a[0] if a and not dev else None)))
