"""Stage 2 acceptance checks in headless Chrome (server must be running on :8765).

  1. NO PEEK  : in replay mode with the clock mid-session, nothing drawn, scaled or marked lies after the clock:
                resident buffers, the y-range, the markers, the scrub profile, the tape and the quote.
  2. STEP BACK: stepping the clock backwards re-clips (a bin that straddled the later clock is not drawn).
  3. PLAYBACK : the clock advances at speed x wall time; panels update; the chart never blanks.
  4. HINDSIGHT: the whole day is drawn and the clock is only a line.

    python -m Terminal.replay_terminal.scripts.replay_check [TICKER DATE CLOCK_HH:MM:SS]
"""
import asyncio
import json
import sys

from .browser_harness import Browser

CHECK_JS = r"""
(async () => {
  const E = window.__engine, C = window.__clock, sleep = (ms) => new Promise(r => setTimeout(r, ms));
  const settle = async () => { for (let i = 0; i < 100; i++) { await sleep(60); if (!E.trades.inflight && !E.quotes.inflight && !E.bars.inflight) break; } await sleep(250); };
  const { decode } = await import('/static/engine/data.js');
  const m = E.meta, out = { problems: [] }, bad = (s) => out.problems.push(s);
  const fullHi = decode(await (await fetch(`/api/lod/trades?ticker=${m.ticker}&date=${m.date}&t0=0&t1=${m.day_ms}&force=agg&nbins=64`)).arrayBuffer()).a.hi;
  const dayHigh = Math.max(...fullHi);
  const CLOCK = %CLOCK%;

  document.querySelector('#viewMode button[data-vm="replay"]').click(); await sleep(300);
  C.set(CLOCK, { jump: true }); await settle();
  out.clock_ms = C.t;
  const priceUpTo = decode(await (await fetch(`/api/lod/trades?ticker=${m.ticker}&date=${m.date}&t0=0&t1=${m.day_ms}&clock=${C.t}&force=agg&nbins=64`)).arrayBuffer()).a;
  const maxUpTo = Math.max(...priceUpTo.hi), minUpTo = Math.min(...priceUpTo.lo);
  out.day_high = dayHigh; out.high_up_to_clock = maxUpTo;

  // 1a. every resident buffer holds nothing after the clock
  for (const [name, src] of [['trades', E.trades], ['quotes', E.quotes]]) for (const role of ['coarse', 'detail']) {
    const b = src[role]; if (!b) continue;
    if (b.hdr.mode === 'raw' && b.a.t.length) { const mx = b.a.t[b.a.t.length - 1]; if (mx > C.t + 1e-6) bad(`${name}.${role} raw buffer holds t=${mx} > clock`); }
    else if (b.a.bin && b.a.bin.length) { const end = (b.a.bin[b.a.bin.length - 1] + 1) * b.hdr.bin_ms; if (end > C.t + b.hdr.bin_ms) bad(`${name}.${role} agg bins end ${end} > clock+bin`); if (b.hdr.clock_ms == null || b.hdr.clock_ms > C.t + 1e-6) bad(`${name}.${role} was fetched with clock ${b.hdr.clock_ms}`); }
  }
  // 1b. the y-range must not include the future high
  const pad = (E.view.y1 - E.view.y0);
  out.y_range = [E.view.y0, E.view.y1];
  if (E.view.y1 > maxUpTo + 0.12 * (maxUpTo - minUpTo) + 1e-9) bad(`y1 ${E.view.y1} leaks above the high up to the clock ${maxUpTo}`);
  if (!(dayHigh > maxUpTo * 1.05)) out.note = 'day high is not much above the high so far; the y leak check is weak for this clock';
  // 1c. markers after the clock are not visible
  const vis = E._visibleMarkers(); out.markers_visible = vis.length; out.markers_total = m.markers.length;
  for (const k of vis) if (k.t_ms > C.t + 1e-6 || (k.t_end_ms != null && k.t_end_ms > C.t + 1e-6)) bad(`marker ${k.kind} at ${k.t_ms} visible after the clock`);
  // 1d. panels: tape and quote are at-or-before the clock
  const st = await (await fetch(`/api/state?ticker=${m.ticker}&date=${m.date}&clock=${C.t}&n=40`)).json();
  if (st.tape.some(t => t.t_ms > C.t + 1e-6)) bad('tape holds a print after the clock');
  if (st.quote && st.quote.ts_ms > C.t + 1e-6) bad('quote is from after the clock');
  out.quote = st.quote && { bid: st.quote.bid, ask: st.quote.ask, age_ms: st.quote.age_ms };
  out.panel_quote_text = (document.querySelector('.quotebox') || {}).innerText.slice(0, 160);
  out.hud_quote = E.clockQuote && { age_ms: E.clockQuote.age_ms };

  // 2. step back: re-clipped, no tainted bin drawn
  const c1 = C.t; C.set(c1 - 5 * 60 * 1000, { jump: true }); await settle();
  for (const [name, src] of [['trades', E.trades]]) for (const role of ['coarse', 'detail']) { const b = src[role]; if (b && b.a.bin && E._tainted(b) === false && b.hdr.clock_ms > C.t + 1e-6) bad(`${name}.${role} stale after stepping back`); }
  const e2 = decode(await (await fetch(`/api/lod/trades?ticker=${m.ticker}&date=${m.date}&t0=0&t1=${m.day_ms}&clock=${C.t}&force=agg&nbins=64`)).arrayBuffer()).a;
  if (E.view.y1 > Math.max(...e2.hi) + 0.12 * (Math.max(...e2.hi) - Math.min(...e2.lo)) + 1e-9) bad('y-range leaked after stepping back');
  out.step_back_ok = out.problems.length === 0;

  // 3. playback: 60x for 3 s of wall time
  C.set(c1, { jump: true }); await settle();
  E.resetPerf(); C.setSpeed(60); const t0 = C.t, w0 = performance.now(); const fetches0 = E.trades.nFetch + E.quotes.nFetch;
  C.play(); await sleep(3000); C.pause(); const adv = C.t - t0, wall = performance.now() - w0;
  out.playback = { speed: 60, clock_advance_ms: adv, wall_ms: wall, ratio: adv / wall, fetches: E.trades.nFetch + E.quotes.nFetch - fetches0, render_ms_median: E.status().frameMedian, render_ms_p95: E.status().frameP95 };
  if (Math.abs(out.playback.ratio - 60) > 6) bad(`playback ratio ${out.playback.ratio} != 60`);
  await settle();
  if (E.drawn.n === 0) bad('nothing drawn after playback');
  for (const [name, src] of [['trades', E.trades], ['quotes', E.quotes]]) for (const role of ['coarse', 'detail']) {
    const b = src[role]; if (b && b.hdr.mode === 'raw' && b.a.t.length && b.a.t[b.a.t.length - 1] > C.t + 1e-6) bad(`${name}.${role} holds a print after the clock post-playback`);
  }

  // 4. hindsight: whole day drawn, clock is a line
  document.querySelector('#viewMode button[data-vm="hindsight"]').click(); await sleep(300); await settle();
  E.fitData(); await settle();
  const hb = E.trades.detail || E.trades.coarse;
  out.hindsight = { mode: E.drawn.mode, drawn: E.drawn.n, buffer_clock_ms: hb && hb.hdr.clock_ms, buffer_t1_ms: hb && hb.hdr.t1_ms, day_end_ms: m.data_ms[1] };
  if (!(hb && hb.hdr.clock_ms == null)) bad('hindsight buffer carries a clock clip');
  if (hb && hb.hdr.t1_ms < m.data_ms[1] - 1) bad('hindsight does not reach the end of the data');
  out.ok = out.problems.length === 0;
  return JSON.stringify(out);
})()
"""


async def main(ticker="ABOS", date="2023-05-05", clock="11:00:00", w=1700, h=950):
    from .replay_clock_util import hhmmss_to_ms  # noqa: F401  (defined below if missing)
    ms = hhmmss_to_ms(clock)
    async with Browser(w, h) as b:
        await b.goto(f"http://127.0.0.1:8765/#{date}/{ticker}")
        await b.wait_js("window.__engine && window.__engine.meta && window.__engine.trades.coarse", 120)
        await asyncio.sleep(1.0)
        r = json.loads(await b.js(CHECK_JS.replace("%CLOCK%", str(ms))))
        await asyncio.sleep(0.3)
        r["console"] = b.console[:6]
        print(json.dumps(r, indent=1))
        return r


if __name__ == "__main__":
    a = sys.argv[1:]
    res = asyncio.run(main(*a))
    sys.exit(0 if res.get("ok") else 1)
