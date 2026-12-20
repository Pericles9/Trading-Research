"""Browser check of the strategy library and of saving. Files a chart run and a batch run through the API, opens /backtest#library, sets a status, tags, verdict, notes, a log entry, a run note and a star,
reloads the page and checks that everything came back (and that the chart run is returned from the saved run the second time); then the overview (#library): one row per strategy with its
newest run, the tier picker, the forest plot and the sidebar filters. WRITES NOTES AND RUNS: point it at a throwaway server (a temporary user/
folder), not at the one you use:

    python Terminal/replay_terminal/scripts/backtest_library_check.py [http://127.0.0.1:8765] [png-prefix]
"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from Terminal.replay_terminal.scripts.browser_harness import Browser       # noqa: E402

SEED = r"""
(async () => {
  const post = async (u, b) => { const r = await fetch(u, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) }); return { status: r.status, j: await r.json() }; };
  const base = { strategy: 'intensity_burst', params: { z: 0, hold_s: 60 }, settings: { step_s: 5 } };
  const one = await post('/api/backtest/event', { ...base, ticker: 'ABOS', date: '2023-05-05' });
  const two = await post('/api/backtest/event', { ...base, ticker: 'ABOS', date: '2023-05-05' });
  const dev = await post('/api/backtest/events', { kind: 'dev' });                      // a real batch: two dev-sample events (one event is the chart run above, the same run)
  const job = await post('/api/backtest/jobs', { ...base, events: { kind: 'list', events: dev.j.events.slice(0, 2) }, workers: 0, label: 'library check' });
  for (let i = 0; i < 200; i++) { const j = await (await fetch('/api/backtest/jobs/' + job.j.id)).json(); if (['done', 'error', 'cancelled'].includes(j.status)) return { first: { cached: one.j.cached, run: one.j.run_hash, n: one.j.trades.length }, second: { cached: two.j.cached, run: two.j.run_hash }, job: j.status, run: j.run_hash, chart_run: one.j.run_hash }; await new Promise(r => setTimeout(r, 300)); }
  return { error: 'job timeout' };
})()
"""

FILL = r"""
(async () => {
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  const until = async (f, n = 100) => { for (let i = 0; i < n; i++) { const v = f(); if (v) return v; await sleep(150); } return null; };
  const item = await until(() => [...document.querySelectorAll('#libside .ls')].find(d => d.textContent.includes('Intensity burst')));
  if (!item) return { error: 'no list item', n: document.querySelectorAll('#libside .ls').length };
  item.click();
  await until(() => document.querySelector('#libmain h2') && document.querySelector('#libmain h2').textContent.includes('Intensity burst') && document.querySelector('#libmain table.t:not(.params) tr:nth-child(2)'));
  const fire = (el, type = 'input') => el.dispatchEvent(new Event(type, { bubbles: true }));
  const main = document.querySelector('#libmain');
  const sel = main.querySelector('.lctl select'); sel.value = 'testing'; fire(sel, 'change');
  const [tags, verdict] = main.querySelectorAll('.lctl input'); tags.value = 'example, burst'; fire(tags); verdict.value = 'a control, not a candidate'; fire(verdict);
  const notes = main.querySelector('textarea.ln'); notes.value = 'First notes.\nSecond line.'; fire(notes);
  const add = [...main.querySelectorAll('textarea.ln')][1]; add.value = 'ran it on ABOS'; [...main.querySelectorAll('button')].find(b => b.textContent === 'Add entry' || b.getAttribute('aria-label') === 'add this to the log (dated)').click();
  const rn = main.querySelector('input.rn'); rn.value = 'my first run'; fire(rn);
  main.querySelector('.star').click();
  await sleep(2500);
  const saved = [...main.querySelectorAll('.saved')].map(x => x.textContent);
  return { rows: main.querySelectorAll('table.t:not(.params) tr').length - 1, saved, plot: !!main.querySelector('.js-plotly-plot') };
})()
"""

CHECK = r"""
(async () => {
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  const until = async (f, n = 100) => { for (let i = 0; i < n; i++) { const v = f(); if (v) return v; await sleep(150); } return null; };
  await until(() => document.querySelector('#libmain .lctl select') && document.querySelector('#libmain table.t:not(.params) tr:nth-child(2)'));
  const main = document.querySelector('#libmain');
  const [tags, verdict] = main.querySelectorAll('.lctl input');
  return { status: main.querySelector('.lctl select').value, tags: tags.value, verdict: verdict.value, notes: main.querySelector('textarea.ln').value, entries: [...main.querySelectorAll('.entry')].map(e => e.lastChild.textContent),
    runNote: main.querySelector('input.rn').value, starred: !!main.querySelector('.star.on'), side: (document.querySelector('#libside .ls.on') || {}).textContent || '', rows: main.querySelectorAll('table.t:not(.params) tr').length - 1,
    meta: main.querySelector('.meta').textContent.slice(0, 120) };
})()
"""

OVERVIEW = r"""
(async () => {
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  const until = async (f, n = 100) => { for (let i = 0; i < n; i++) { const v = f(); if (v) return v; await sleep(150); } return null; };
  const tbl = await until(() => document.querySelector('#ovTable tr:nth-child(2)') && document.querySelector('#ovTable'));
  if (!tbl) return { error: 'no overview table' };
  const lib = await (await fetch('/api/backtest/library')).json();
  const heads = [...tbl.querySelectorAll('th')].map(t => t.textContent.replace(/ [▼▲]$/, ''));
  const rowOf = (name) => [...tbl.querySelectorAll('tr')].find(tr => tr.firstChild.textContent.startsWith(name));
  const cells = (tr) => Object.fromEntries(heads.map((h, i) => [h, tr.children[i].textContent]));
  const ib = cells(rowOf('Intensity burst'));
  const first = cells(tbl.querySelectorAll('tr')[1]);                                     // sorted by last tried, newest first: the one strategy that was run is on top
  const out = { n_rows: tbl.querySelectorAll('tr').length - 1, n_lib: lib.strategies.length, ib, first: first.strategy, plot: !!document.querySelector('#ovPlot.js-plotly-plot'),
    plotRows: document.querySelector('#ovPlot.js-plotly-plot') ? document.querySelector('#ovPlot').data[0].y.length : 0, never: cells(rowOf('EPG rapid') || tbl.querySelectorAll('tr')[2])['latest run'] };
  const sel = document.querySelector('#ovTier'); sel.value = 'single'; sel.dispatchEvent(new Event('change'));
  await sleep(300);
  out.single = cells(rowOf('Intensity burst'))['latest run'];
  sel.value = 'any'; sel.dispatchEvent(new Event('change'));
  const q = document.querySelector('#libside input[type=text]'); q.value = 'intensity'; q.dispatchEvent(new Event('input'));
  await sleep(300);
  out.filtered = tbl.querySelectorAll('tr').length - 1; out.filteredHasIb = !!rowOf('Intensity burst');
  q.value = ''; q.dispatchEvent(new Event('input'));
  await sleep(300);
  return out;
})()
"""

RUNS_TAB = r"""
(async () => {
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  document.querySelector('#tabRuns').click();
  for (let i = 0; i < 100; i++) { await sleep(150); const t = document.querySelector('#main textarea'); if (t) return { note: t.value, star: document.querySelector('#main .star').classList.contains('on'), listStar: !!document.querySelector('#runs .run .starred'), lib: document.querySelector('#wrap').classList.contains('lib') }; }
  return { error: 'no run page' };
})()
"""


async def main(base, out):
    async with Browser(width=1500, height=1100) as b:
        await b.goto(f"{base}/backtest")
        await b.wait_js("!!document.querySelector('#tabLib')", 30)
        seed = await b.js(SEED)
        print("seed:", seed)
        assert seed.get("job") == "done" and seed["first"]["cached"] is False and seed["first"]["run"] and seed["second"]["cached"] is True and seed["second"]["run"] == seed["first"]["run"] and seed["run"] != seed["first"]["run"], seed
        await b.goto(f"{base}/backtest#library")
        r = await b.js(FILL)
        print("filled:", r)
        assert not r.get("error") and r["rows"] == 1 and r["plot"] and all(x.startswith(("saved", "added")) for x in r["saved"]), r
        errs = [c for c in b.console if "Error" in c or "EXC" in c]
        assert not errs, errs[:3]
        await b.goto("about:blank")
        await b.goto(f"{base}/backtest#library/intensity_burst")
        c = await b.js(CHECK)
        print("after reload:", json.dumps(c, indent=1)[:900])
        assert c["status"] == "testing" and c["tags"] == "example, burst" and c["verdict"] == "a control, not a candidate" and c["notes"] == "First notes.\nSecond line.", c
        assert c["entries"] == ["ran it on ABOS"] and c["runNote"] == "my first run" and c["starred"] and "Intensity burst" in c["side"] and c["rows"] == 1, c
        if out:
            await b.screenshot(f"{out}_library.png")
        await b.goto("about:blank")
        await b.goto(f"{base}/backtest#library")
        o = await b.js(OVERVIEW)
        print("overview:", json.dumps(o, indent=1)[:1600])
        ib = o.get("ib") or {}
        assert not o.get("error") and o["n_rows"] == o["n_lib"] and o["first"].startswith("Intensity burst"), o
        assert ib["latest run"].startswith(seed["run"]) and ib["status"] == "testing" and ib["verdict"] == "a control, not a candidate" and ib["n trades"] and ib["runs"] == "1 + 1 chart", ib
        assert o["single"].startswith(seed["chart_run"]) and o["never"] == "not run yet" and o["plot"] and o["plotRows"] == 1 and 1 <= o["filtered"] < o["n_rows"] and o["filteredHasIb"], o
        assert ib["mean net ¢/sh"] not in ("", "–") and ib["net, stack of record bp"] not in ("", "–"), ib
        if out:
            await b.screenshot(f"{out}_overview.png")
        await b.goto("about:blank")
        await b.goto(f"{base}/backtest#library/intensity_burst")
        await b.js(CHECK)
        t = await b.js(RUNS_TAB)
        print("runs tab:", t)
        assert t.get("note") == "my first run" and t["star"] and t["listStar"] and t["lib"] is False, t
        errs = [c for c in b.console if "Error" in c or "EXC" in c]
        assert not errs, errs[:3]
        print("ok")


if __name__ == "__main__":
    a = sys.argv[1:]
    asyncio.run(main(a[0] if a else "http://127.0.0.1:8765", a[1] if len(a) > 1 else None))
