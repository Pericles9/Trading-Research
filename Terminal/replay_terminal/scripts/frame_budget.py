"""Acceptance test 5 (PLAN_chart_engine.md): frame budget while zooming full session -> single print -> back, then panning.

Drives the real engine in headless Chrome (software-rasterised Canvas2D, i.e. no GPU: a conservative floor).
Every step calls engine.setView() exactly as the wheel handler does, then waits one animation frame.

    python -m Terminal.replay_terminal.scripts.frame_budget AMC 2021-06-02
"""
import asyncio
import json
import sys

from .browser_harness import Browser

PAGE_JS = r"""
(async () => {
  const E = window.__engine, raf = () => new Promise(r => requestAnimationFrame(r));
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  const { decode } = await import('/static/engine/data.js');
  const d = E.meta.data_ms, mid = (d[0] + d[1]) / 2, m = E.meta;
  // centre the zoom on a real print: take the median print of a one-minute raw slice around mid-session
  const rawUrl = (t0, t1) => `/api/lod/trades?ticker=${m.ticker}&date=${m.date}&t0=${t0}&t1=${t1}&force=raw&raw_budget=100000000`;
  const slice = decode(await (await fetch(rawUrl(mid - 30000, mid + 30000))).arrayBuffer());
  const c = slice.a.t.length ? slice.a.t[slice.a.t.length >> 1] : mid;
  const out = { center_ms: c, zoom_in_end_prints_in_view: null };
  const q = (a, p) => { const s = [...a].sort((x, y) => x - y); return s.length ? s[Math.min(s.length - 1, Math.floor(s.length * p))] : 0; };
  const truth = async (a, b) => decode(await (await fetch(`/api/lod/trades?ticker=${m.ticker}&date=${m.date}&t0=${a}&t1=${b}&force=agg&nbins=8`)).arrayBuffer()).hdr.n_in_view;
  async function run(name, views) {
    E.resetPerf(); const f0 = E.trades.nFetch + E.quotes.nFetch + E.bars.nFetch;
    const deltas = [], rec = []; let last = performance.now(); const modes = new Set(); let maxMarks = 0;
    for (const [a, b] of views) {
      E.setView(a, b); await raf(); const now = performance.now(); deltas.push(now - last); last = now;
      rec.push([a, b, E.drawn.n, E.drawn.mode]); modes.add(E.drawn.mode.split(' ')[0]); maxMarks = Math.max(maxMarks, E.drawn.n);
    }
    const rt = E.frameTimes.slice(), stale = E.staleFrames, frames = E.framesDrawn;
    await sleep(500);                                           // let the refined buffer land, then re-check the last frame
    // ground truth: a frame is BLANK if nothing was drawn although the day has prints in that view
    let blank = 0, worst = null;
    for (const [a, b, n] of rec) { if (n === 0 && (await truth(a, b)) > 0) { blank++; worst = worst || [a, b]; } }
    out[name] = { steps: views.length, render_ms: { median: q(rt, .5), p95: q(rt, .95), max: Math.max(...rt) },
      raf_interval_ms: { median: q(deltas, .5), p95: q(deltas, .95), max: Math.max(...deltas) },
      blank_frames: blank, stale_frames: `${stale}/${frames}`, fetches: E.trades.nFetch + E.quotes.nFetch + E.bars.nFetch - f0,
      modes: [...modes], max_marks_drawn: maxMarks, settled: `${E.drawn.mode} ${E.drawn.n}` };
    return rec;
  }
  const full = E.dayMs, minSpan = 2, N = 240, spans = [];
  for (let i = 0; i <= N; i++) spans.push(full * Math.pow(minSpan / full, i / N));
  const inViews = spans.map(s => [c - s / 2, c + s / 2]);
  await run('zoom_in', inViews);
  out.zoom_in_end_prints_in_view = await truth(c - 1, c + 1);
  await run('zoom_out', [...inViews].reverse());
  const span = 60000, pv = []; for (let i = 0; i < 300; i++) { const x0 = c - 900000 + i * 6000; pv.push([x0, x0 + span]); }
  await run('pan_1min', pv);
  E.setView(c - 1, c + 1); await sleep(600);
  const t = performance.now(); for (let i = 0; i < 200; i++) { E.mouse = { x: 100 + i * 5, y: 200 }; E._updateHover(); } out.hover_ms_each = (performance.now() - t) / 200;
  out.final = E.status();
  return JSON.stringify(out);
})()
"""


async def main(ticker, date, w=1600, h=900):
    async with Browser(w, h) as b:
        await b.goto(f"http://127.0.0.1:8765/#{date}/{ticker}")
        await b.wait_js("window.__engine && window.__engine.meta && window.__engine.trades.coarse && !window.__engine.trades.inflight", 120)
        await asyncio.sleep(1.0)
        r = json.loads(await b.js(PAGE_JS))
        r["ticker"], r["date"], r["viewport"] = ticker, date, f"{w}x{h}"
        r["console"] = b.console[:8]
        print(json.dumps(r, indent=1))


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2]))
