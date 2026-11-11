"""Multi-day chart check in headless Chrome (server on :8765): every session we have for a name on one broken axis,
zooming from one session out to all of them, and nothing after the replay clock in any session.

    python -m Terminal.replay_terminal.scripts.multiday_check [TICKER DATE]
"""
import asyncio
import json
import sys

from .browser_harness import Browser

JS = r"""
(async () => {
  const E = window.__engine, C = window.__clock, A = window.__app, App = A.App, sleep = (ms) => new Promise(r => setTimeout(r, ms));
  App.settings = { ...App.settings, start_prior_close: false }; E.setStart(null);          // this check is about the 04:00 default view; the start setting has its own check (leadin_check)
  const settle = async (ms = 600) => { for (let i = 0; i < 150; i++) { await sleep(80); if (!E.trades.inflight && !E.quotes.inflight && !E.bars.inflight) break; } await sleep(ms); };
  const out = { problems: [] }, bad = (s) => out.problems.push(s), DAY = 57600000;
  const m = E.meta; out.ticker = m.ticker; out.date = m.date;
  out.sessions = m.sessions.map(s => [s.date, s.k, s.n_trades]);
  if (m.sessions.length !== 7) bad(`expected 7 sessions, got ${m.sessions.length}`);
  if (m.axis_ms[0] !== -3 * DAY || m.axis_ms[1] !== 4 * DAY) bad('axis should span -3..+4 slots');
  const buf = () => E.trades.detail || E.trades.coarse;
  const slotsWithData = (b) => {
    const seen = new Set(), h = b.hdr, A_ = b.a;
    if (h.mode === 'raw') for (let i = 0; i < A_.t.length; i += Math.max(1, A_.t.length >> 12)) seen.add(Math.floor(A_.t[i] / DAY));
    else for (let i = 0; i < A_.bin.length; i++) seen.add(Math.floor(A_.bin[i] * h.bin_ms / DAY));
    return [...seen].sort((x, y) => x - y);
  };

  // ---- 1. one session (the default view) then every session
  await settle(800);
  out.initial_view = [E.view.x0, E.view.x1];
  if (E.view.x0 < -1 || E.view.x1 > DAY + 1) bad('the default view should be the event session');
  E.fitAll(); await settle(1500);
  const b1 = buf(); out.all_view = { x: [E.view.x0, E.view.x1], mode: b1.hdr.mode, n: b1.hdr.n, multi: b1.hdr.multi, slots: slotsWithData(b1), drawn: E.drawn };
  if (!b1.hdr.multi) bad('detail buffer is not a multi-session response');
  if (out.all_view.slots.join() !== '-3,-2,-1,0,1,2,3') bad(`not every session is in the buffer: ${out.all_view.slots}`);
  if (!(E.drawn.n > 0)) bad('nothing drawn in the all-days view');
  out.labels = { prev: E._stamp(-DAY / 2, 3), event: E._stamp(DAY / 2, 3), next: E._stamp(DAY * 1.5, 3) };
  if (!out.labels.prev.startsWith(m.sessions[2].date.slice(5)) || !out.labels.next.startsWith(m.sessions[4].date.slice(5))) bad('time labels carry the wrong session date');

  // ---- 2. zoom limits: cannot zoom out past the axis, can still zoom to individual prints inside a prior session
  E.setView(-1e12, 1e12); if (E.view.x1 - E.view.x0 > (E.axisHi - E.axisLo) * 1.05) bad('zoomed out past the whole axis');
  const prior = m.sessions[1], pm = prior.data_ms ? (prior.data_ms[0] + prior.data_ms[1]) / 2 : prior.off_ms + DAY / 2;   // mid-data of the T-2 session
  E.setView(pm - 30000, pm + 30000);
  await settle(1500);
  const bz = E.trades.detail || E.trades.coarse;      // a small name: one raw buffer holds every print, so zooming only re-projects it
  out.zoom_prior_session = { mode: bz.hdr.mode, buffer: [bz.hdr.t0_ms, bz.hdr.t1_ms], at: pm, date: prior.date, drawn: E.drawn };
  if (!(bz.hdr.t0_ms <= pm - 30000 && bz.hdr.t1_ms >= pm + 30000)) bad('the buffer does not cover the zoomed window in the prior session');
  if (!(E.drawn.n > 0 && E.drawn.mode === 'raw')) bad('prints of the prior session are not drawn as dots when zoomed in');

  // ---- 3. replay: nothing after the clock in ANY session; earlier sessions are in full
  document.querySelector('#viewMode button[data-vm="replay"]').click(); await sleep(400);
  const clock = 14 * 3600 * 1000 - 4 * 3600 * 1000 + 2.5 * 3600 * 1000 * 0;   // 14:00 ET on the event day (ms since 04:00)
  C.set(clock, { jump: true }); await settle(600);
  E.fitAll(); await settle(1800);
  const br = buf(), h = br.hdr;
  const end = h.mode === 'raw' ? br.a.t[br.a.t.length - 1] : (br.a.bin[br.a.bin.length - 1] + 1) * h.bin_ms;
  out.replay = { clock: C.t, buffer_end: end, buffer_clock_ms: h.clock_ms, slots: slotsWithData(br), mode: h.mode, drawn: E.drawn.n };
  if (end > C.t + h.bin_ms * 1 + 1e-6 && !(h.mode === 'raw')) bad('aggregate bin extends past the clock'); 
  if (h.mode === 'raw' && end > C.t + 1e-6) bad('a print after the clock is in the buffer');
  if (Math.max(...out.replay.slots) > 0) bad('replay shows a session after the event day');
  if (Math.min(...out.replay.slots) !== -3) bad('replay should show the three earlier sessions in full');
  const st = await (await fetch(`/api/lod/trades?ticker=${m.ticker}&date=${m.date}&t0=${E.axisLo}&t1=${E.axisHi}&clock=${C.t}&force=agg&nbins=500`)).arrayBuffer();
  const { decode } = await import('/static/engine/data.js'); const d2 = decode(st);
  const lastEnd = (d2.a.bin[d2.a.bin.length - 1] + 1) * d2.hdr.bin_ms; out.replay_server_last_bin_end = lastEnd;
  if (lastEnd > C.t + d2.hdr.bin_ms) bad('server returned a bin past the clock');
  // the y range must not include a later session's prices (the auto-Y reads drawn data only)
  const hi = Math.max(...d2.a.hi) , lo = Math.min(...d2.a.lo); out.replay_y = { y: [E.view.y0, E.view.y1], data: [lo, hi] };
  if (E.view.y1 > hi + 0.12 * (hi - lo) + 1e-9) bad('y range leaks above the visible data');

  // ---- 4. hindsight again: every session back
  document.querySelector('#viewMode button[data-vm="hindsight"]').click(); await sleep(600); E.fitAll(); await settle(1800);
  out.hindsight_slots = slotsWithData(buf()); if (out.hindsight_slots.join() !== '-3,-2,-1,0,1,2,3') bad('hindsight lost a session');

  // ---- 5. candles across sessions
  E.setConfig({ mode: 'candles', barSeconds: 60 }); await settle(1500); E.fitAll(); await settle(1500);
  const bb = E.bars.detail || E.bars.coarse; out.candles = { n: bb && bb.hdr.n, eff: bb && bb.hdr.effective_seconds };
  if (!bb || !bb.hdr.n) bad('no candles in the all-days view');
  E.setConfig({ mode: 'dots' }); await settle(800);
  out.status = E.status(); out.ok = out.problems.length === 0;
  return JSON.stringify(out);
})()
"""


async def main(ticker="ABOS", date="2023-05-05", w=1700, h=950):
    async with Browser(w, h) as b:
        await b.goto(f"http://127.0.0.1:8765/#{date}/{ticker}")
        await b.wait_js("window.__engine && window.__engine.meta && window.__engine.trades.coarse", 120)
        await asyncio.sleep(1.0)
        r = json.loads(await b.js(JS))
        r["console"] = b.console[:6]
        print(json.dumps(r, indent=1))
        return r


if __name__ == "__main__":
    a = sys.argv[1:]
    sys.exit(0 if asyncio.run(main(*a)).get("ok") else 1)
