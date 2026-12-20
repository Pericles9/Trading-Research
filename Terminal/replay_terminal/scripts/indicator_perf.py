"""Cost of every indicator plug-in on the busiest day (AMC 2021-06-02, 3.6M prints): server latency at a late clock (first request,
which builds the Source and its caches, and warm), then playback smoothness at 60x in Replay with all of them on one chart.
Server must be running.

    python -m Terminal.replay_terminal.scripts.indicator_perf [start]      # 'start': with 'start at end of yesterday' on (prior session loaded too)
"""
import asyncio
import json
import sys

from .browser_harness import Browser

JS = r"""
(async () => {
  const A = window.__app, App = A.App, sleep = (ms) => new Promise(r => setTimeout(r, ms));
  App.settings = { ...App.settings, start_prior_close: __START__ };
  A.applyBuiltin('Single event'); await sleep(2500);
  const ch = A.panelsOfType('chart')[0], E = ch.engine;
  await A.setCtx(ch, { ticker: 'AMC', date: '2021-06-02' });
  for (let i = 0; i < 200 && !(E.meta && E.meta.ticker === 'AMC'); i++) await sleep(100);
  await sleep(2500);
  const specs = (await (await fetch('/api/indicators')).json()).indicators;
  const out = { n_trades: E.meta.trades.n, start_setting: __START__, indicators: specs.length };
  const t0 = __START__ ? -4 * 3600e3 : 0;
  // server latency of each indicator at a late clock (the heaviest case: most rows behind the clock)
  const dm = E.meta.data_ms, late = dm[0] + (dm[1] - dm[0]) * 0.9; out.latency_ms = {};
  for (const sx of specs) {
    const u = `/api/indicator?id=${sx.id}&ticker=AMC&date=2021-06-02&t0=${t0}&t1=57600000&n=1500&clock=${late}`;
    let t = performance.now(); const j = await (await fetch(u)).json(); const first = Math.round(performance.now() - t);
    t = performance.now(); const k = await (await fetch(u + '&lag=1')).json(); const warm = Math.round(performance.now() - t);
    out.latency_ms[sx.id] = { first, warm, compute_warm: k.compute_ms, sessions: (j.sessions || []).length, error: j.error || null };
  }
  ch.setSetting('indicators', specs.map(sx => ({ key: sx.id + '-t', id: sx.id, params: Object.fromEntries(sx.params.map(q => [q.key, q.default])), lagMs: 0, color: sx.color })));
  document.querySelector('#viewMode button[data-vm="replay"]').click(); await sleep(600);
  App.clock.pause(); App.clock.set(dm[0] + (dm[1] - dm[0]) * 0.8, { jump: true }); await sleep(3500);
  const iv = []; let last = performance.now(), run = true;
  (function loop() { const n = performance.now(); iv.push(n - last); last = n; if (run) requestAnimationFrame(loop); })();
  App.clock.setSpeed(60); App.clock.play(); await sleep(8000); App.clock.pause(); run = false;
  iv.sort((a, b) => a - b); const q = (p) => iv[Math.min(iv.length - 1, Math.floor(iv.length * p))];
  out.frames = { n: iv.length, median_ms: +q(0.5).toFixed(1), p95_ms: +q(0.95).toFixed(1), p99_ms: +q(0.99).toFixed(1), max_ms: +iv[iv.length - 1].toFixed(1) };
  out.clock_advanced_s = ((App.clock.t - (dm[0] + (dm[1] - dm[0]) * 0.8)) / 1000).toFixed(1);
  out.errors = [...E.x.errors.entries()];
  out.indicator_points = Object.fromEntries([...E.x.data.entries()].map(([k, d]) => [k, d.t.length]));
  return JSON.stringify(out);
})()
"""


async def main(start=False):
    async with Browser(1700, 950) as b:
        await b.goto("http://127.0.0.1:8765/#2021-06-02/AMC")
        await b.wait_js("window.__ready", 60)
        await asyncio.sleep(2)
        print(json.dumps(json.loads(await b.js(JS.replace("__START__", "true" if start else "false"))), indent=1))
        print("console:", b.console[:5])

if __name__ == "__main__":
    asyncio.run(main("start" in sys.argv[1:]))
