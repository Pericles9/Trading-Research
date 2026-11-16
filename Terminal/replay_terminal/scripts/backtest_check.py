"""Browser check of the Backtest panel and the chart overlay: add the panel, run a strategy on the chart's event, see the trades listed and drawn (entry / exit arrows, holding bands, hover card),
click a trade to focus it, then Replay with "follow the clock": what is drawn stops at the clock and the run is as of the clock. Needs the server on 127.0.0.1:8765.

    python Terminal/replay_terminal/scripts/backtest_check.py MLGO 2024-02-08 [out.png]
"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from Terminal.replay_terminal.scripts.browser_harness import Browser           # noqa: E402

SETUP = r"""
(async () => {
  const A = window.__app, App = A.App, sleep = (ms) => new Promise(r => setTimeout(r, ms));
  App.settings = { ...App.settings, start_prior_close: false };
  A.applyBuiltin('Backtest'); await sleep(2500);
  const ch = A.panelsOfType('chart')[0], E = ch.engine;
  await A.setCtx(ch, { ticker: '__TK__', date: '__DATE__' });
  for (let i = 0; i < 200 && !(E.meta && E.meta.ticker === '__TK__'); i++) await sleep(100);
  await sleep(1500);
  for (let i = 0; i < 600; i++) { await sleep(250); if (document.querySelectorAll('.btp .btrow select option').length >= 3) break; }          // the first load self-tests the indicators too
  return document.querySelectorAll('.btp .btrow select option').length;
})()
"""

SET_PARAMS = r"""
(async () => {
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  const sel = document.querySelector('.btp .btrow select'); sel.value = 'intensity_burst'; sel.dispatchEvent(new Event('change')); await sleep(400);
  const set = async (label, v) => { const l = [...document.querySelectorAll('.btp .btform label.setrow')].find(x => x.textContent.startsWith(label)); const i = l.querySelector('input'); i.value = v; i.dispatchEvent(new Event('change')); await sleep(80); };
  await set('Stop', 400); await set('Trailing', 300); await set('Target', 1000); await set('Max hold', 600); await set('Entry: z-score', 1.5);
  return [...document.querySelectorAll('.btp .btform label.setrow')].map(l => l.textContent.slice(0, 30));
})()
"""

RUN = r"""
(async () => {
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  [...document.querySelectorAll('.btp button')].find(b => b.textContent.includes('Run')).click();
  for (let i = 0; i < 300; i++) { await sleep(200); if (document.querySelector('.btp .bttable') || document.querySelector('.btp .warnbox')) break; }
  await sleep(600);
  const rows = [...document.querySelectorAll('.btp .bttable tr')].slice(1);
  const x = window.__app.panelsOfType('chart')[0].engine.x;
  return { rows: rows.length, status: document.querySelector('.btp .btrow span.dim.small').textContent, summary: document.querySelector('.btp .btsum') ? document.querySelector('.btp .btsum').textContent : null,
           err: (document.querySelector('.btp .warnbox') || {}).textContent || null, onChart: x.trades.length, label: x.tradesLabel, first: x.trades[0] ? { i: x.trades[0].i, entry_t: x.trades[0].entry_t, exit_t: x.trades[0].exit_t } : null };
})()
"""

HOVER = r"""
(async () => {
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  const e = window.__app.panelsOfType('chart')[0].engine, x = e.x;
  const tr = x.trades[0];
  const rows = [...document.querySelectorAll('.btp .bttable tr')].slice(1); rows[0].click(); await sleep(800);          // focus the first trade: the chart centres on it
  e.invalidate(); await sleep(500);
  const m = x._tmarks[0];
  const txt = m ? x.tradeHover({ x: m.x, y: m.y }) : null;
  return { marks: x._tmarks.length, bands: x._tbands.length, txt, focus: x.tradeFocus, view: [e.view.x0, e.view.x1], t0: tr.entry_t };
})()
"""

REPLAY = r"""
(async () => {
  const A = window.__app, sleep = (ms) => new Promise(r => setTimeout(r, ms));
  const cb = document.querySelector('.btp .btrow input[type=checkbox]'); cb.click(); await sleep(300);
  document.querySelector('#viewMode button[data-vm="replay"]').click(); await sleep(800);
  A.App.clock.set(__CLOCK__, { jump: true });
  for (let i = 0; i < 200; i++) { await sleep(250); const s = document.querySelector('.btp .btrow span.dim.small').textContent; if (s.includes('as of')) break; }
  await sleep(1200);
  const e = A.panelsOfType('chart')[0].engine, x = e.x;
  return { status: document.querySelector('.btp .btrow span.dim.small').textContent, n: x.trades.length, maxEntry: Math.max(0, ...x.trades.map(t => t.entry_t)), closedAfter: x.trades.filter(t => t.exit_t != null && t.exit_t > __CLOCK__).length,
           follow: cb.checked, open: x.trades.filter(t => t.status === 'open').length };
})()
"""


async def main(tk, date, out=None):
    async with Browser(width=1700, height=1100) as b:
        await b.goto("http://127.0.0.1:8765/")
        await b.wait_js("!!window.__app", 60)
        n = await b.js(SETUP.replace("__TK__", tk).replace("__DATE__", date))
        print("panel strategies in the picker:", n)
        assert n and n >= 3, n
        labels = await b.js(SET_PARAMS)
        print("parameters:", labels)
        assert any(l.startswith("Stop") for l in labels), labels
        r = await b.js(RUN)
        print("run:", {k: v for k, v in r.items() if k != "summary"}, "|", (r["summary"] or "")[:160])
        assert not r["err"] and r["rows"] > 0 and r["onChart"] == r["rows"] and "Intensity burst" in r["label"], r
        h = await b.js(HOVER)
        print("overlay:", {k: v for k, v in h.items() if k != "txt"}, "|", (h["txt"] or "").replace("\n", " / ")[:200])
        assert h["marks"] >= 1 and h["bands"] >= 1 and h["txt"] and h["txt"].startswith("TRADE") and "bought" in h["txt"] and "stack of record" in h["txt"], h
        assert h["focus"] == r["first"]["i"] and h["view"][0] <= h["t0"] <= h["view"][1], h
        if out:
            await b.screenshot(out)
        clock = 27_000_000
        p = await b.js(REPLAY.replace("__CLOCK__", str(clock)))
        print("replay follow:", p)
        assert p["follow"] and "as of" in p["status"] and p["maxEntry"] <= clock and p["closedAfter"] == 0 and 0 < p["n"] <= r["rows"], p
        errs = [c for c in b.console if "Error" in c or "EXC" in c]
        assert not errs, errs[:3]


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None))
