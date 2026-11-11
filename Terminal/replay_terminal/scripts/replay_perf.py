"""Playback frame rate on a busy day (headless Chrome, software-rasterised: a floor, not a GPU figure).

For each speed: start at the first print in REPLAY mode, play for N wall seconds with the chart following the clock,
and record requestAnimationFrame intervals (page-level fps), engine render cost, fetch count and stale frames.

    python -m Terminal.replay_terminal.scripts.replay_perf AMC 2021-06-02 [seconds] [view_minutes]
"""
import asyncio
import json
import sys

from .browser_harness import Browser

PERF_JS = r"""
(async () => {
  const E = window.__engine, C = window.__clock, sleep = (ms) => new Promise(r => setTimeout(r, ms));
  const SECS = %SECS%, VIEW_MIN = %VIEW%;
  const settle = async () => { for (let i = 0; i < 100; i++) { await sleep(60); if (!E.trades.inflight && !E.quotes.inflight && !E.bars.inflight) break; } await sleep(200); };
  document.querySelector('#viewMode button[data-vm="replay"]').click(); await sleep(300);
  const out = {};
  for (const speed of [1, 60, 1000]) {
    const START = E.meta.data_ms[0]; C.pause(); C.set(START, { jump: true }); await settle();   // the first print (Replay now spans the whole session, so C.lo is 04:00)
    const span = VIEW_MIN * 60000; E.view.x0 = START - span * 0.1; E.view.x1 = E.view.x0 + span; E.follow = true; E._scheduleFetch(0); await settle();
    E.resetPerf(); const f0 = E.trades.nFetch + E.quotes.nFetch, s0 = performance.now(), c0 = C.t;
    const deltas = []; let last = performance.now(), running = true;
    const tick = (now) => { deltas.push(now - last); last = now; if (running) requestAnimationFrame(tick); }; requestAnimationFrame(tick);
    C.setSpeed(speed); C.play(); await sleep(SECS * 1000); C.pause(); running = false; await sleep(50);
    const wall = performance.now() - s0, st = E.status(), d = deltas.slice(1).sort((a, b) => a - b);
    const q = (p) => d[Math.min(d.length - 1, Math.floor(d.length * p))];
    out['x' + speed] = { speed, wall_s: wall / 1000, market_s_advanced: (C.t - c0) / 1000, fps_mean: d.length / (d.reduce((a, b) => a + b, 0) / 1000),
      frame_interval_ms: { median: q(.5), p95: q(.95), p99: q(.99), max: d[d.length - 1] }, render_ms: { median: st.frameMedian, p95: st.frameP95, max: st.frameMax },
      fetches: E.trades.nFetch + E.quotes.nFetch - f0, stale: `${st.stale}/${st.frames}`, coarse_width_pct: st.staleWidthPct, drawn: st.drawn, mode: st.mode,
      server_ms_last: { trades: st.fetchMs.trades, quotes: st.fetchMs.quotes } };
  }
  return JSON.stringify(out);
})()
"""


async def main(ticker="AMC", date="2021-06-02", secs=8, view_min=30, w=1700, h=950):
    async with Browser(w, h) as b:
        await b.goto(f"http://127.0.0.1:8765/#{date}/{ticker}")
        await b.wait_js("window.__engine && window.__engine.meta && window.__engine.trades.coarse", 120)
        await asyncio.sleep(1.0)
        r = json.loads(await b.js(PERF_JS.replace("%SECS%", str(secs)).replace("%VIEW%", str(view_min))))
        r["ticker"], r["date"], r["viewport"], r["console"] = ticker, date, f"{w}x{h}", b.console[:5]
        print(json.dumps(r, indent=1))


if __name__ == "__main__":
    a = sys.argv[1:]
    asyncio.run(main(*(a[:2] + [int(x) for x in a[2:]])))
