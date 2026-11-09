"""'Start at end of yesterday' setting (server on :8765). 2020-2024 days only.

  Off: Replay starts where it always did. On: the clock range reaches back into the prior session and Replay starts at that
  session's regular close minus N minutes; the chart shows yesterday's tail and nothing after the clock; playback runs on through
  04:00 without a hiccup; turning it off puts the start back; Hindsight is unaffected; the setting persists server-side.

    python -m apps.replay_terminal.scripts.leadin_check [DATE]
"""
import asyncio
import json
import sys

from .browser_harness import Browser

JS = r"""
(async () => {
  const A = window.__app, App = A.App, sleep = (ms) => new Promise(r => setTimeout(r, ms));
  const out = { problems: [] }, bad = (s) => out.problems.push(s);
  const chart = () => A.panelsOfType('chart')[0];
  const post = async (b) => (await (await fetch('/api/settings', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) })).json());
  const settle = async (ms = 800) => { for (let i = 0; i < 120; i++) { await sleep(80); const c = chart(); if (c.engine && !c.engine.trades.inflight && !c.engine.quotes.inflight && !c.engine.bars.inflight) break; } await sleep(ms); };
  const date = A.App.groups.A.date; out.date = date;
  const initial = await (await fetch('/api/settings')).json(); out.initial_settings = initial;
  await post({ start_prior_close: false, lead_in_min: 30 });
  App.settings = { ...App.settings, start_prior_close: false, lead_in_min: 30 };
  document.getElementById('leadOn').checked = false;

  // ---- find an event of the day whose prior session is on disk
  const evs = (await A.eventsFor(date)).filter(e => e.in_scope);
  let pick = null, meta = null;
  for (const e of evs) {
    const m = await (await fetch(`/api/day?ticker=${e.ticker}&date=${date}`)).json();
    const ps = (m.sessions || []).find(s => s.k === -1 && s.data_ms);
    if (ps) { pick = e.ticker; meta = m; break; }
  }
  if (!pick) { bad('no event of this day has a prior session on disk'); return JSON.stringify(out); }
  const ps = meta.sessions.find(s => s.k === -1);
  out.pick = pick; out.prior = { date: ps.date, data_ms: ps.data_ms };

  // ---- OFF: Replay opens at the ticker's first print / 0 as before
  await A.setCtx(chart(), { ticker: pick, date }); await settle(1200);
  document.querySelector('#viewMode button[data-vm="replay"]').click(); await settle(500);
  const offStart = App.clock.lo; out.off = { lo: App.clock.lo, t: App.clock.t };
  if (App.clock.lo !== 0) bad(`setting off: clock range starts at ${App.clock.lo}, expected 0`);

  // ---- ON via the UI control (30 min)
  const on = document.getElementById('leadOn'); on.checked = true; document.getElementById('leadMin').value = 30;
  on.dispatchEvent(new Event('change')); await settle(1500);
  if (!(await (await fetch('/api/settings')).json()).start_prior_close) bad('setting did not persist on the server');
  const want = Math.max(ps.off_ms, ps.rth_ms[1] - 30 * 60000);                // the prior REGULAR close (16:00), not the last after-hours print
  out.on = { lo: App.clock.lo, t: App.clock.t, want };
  if (Math.abs(App.clock.lo - want) > 1) bad(`range start ${App.clock.lo} != prior last print - 30 min (${want})`);
  if (!(App.clock.lo < 0)) bad('range does not reach into yesterday');
  // the clock was parked at the start, so it moves with it; reload the day to be sure a fresh open also starts there
  await A.setCtx(chart(), { ticker: pick, date }); App.clock.set(App.clock.lo, { jump: true }); await settle(1500);
  if (App.clock.t !== App.clock.lo) bad('clock is not at the start of the lead-in');
  const E = chart().engine, v = E.view;
  out.view = [v.x0, v.x1];
  if (!(E.clockMs >= v.x0 && E.clockMs <= v.x1)) bad('the chart view does not contain the clock');
  // yesterday's tail is on the chart, and nothing right of the clock is
  const bufs = [E.trades.coarse, E.trades.detail].filter(Boolean); out.trades_bufs = bufs.map(b => ({ mode: b.hdr.mode, n: b.hdr.n, t1: b.hdr.t1_ms }));
  if (!bufs.some(b => b.hdr.n > 0)) bad('no prints of yesterday are loaded at the start of the lead-in');
  if (bufs.some(b => b.hdr.t1_ms > App.clock.t + 1e-6)) bad('prints loaded past the clock');
  out.drawn = E.drawn; if (!(E.drawn && E.drawn.n > 0)) bad('nothing drawn at the start of the lead-in');

  // ---- play through the overnight junction into 04:00: no stall, no error, the clock crosses 0
  App.clock.setSpeed(1000); const t0 = App.clock.t; App.clock.play();
  let crossed = false; for (let i = 0; i < 160 && !crossed; i++) { await sleep(100); crossed = App.clock.t > 2000; }
  App.clock.pause(); out.after_play = { t0, t: App.clock.t };
  if (!crossed) bad('playback did not carry the clock from yesterday through 04:00');
  await settle(800);
  if ([E.trades.coarse, E.trades.detail].some(b => b && b.hdr.t1_ms > App.clock.t + 1e-6)) bad('after playback: prints loaded past the clock');

  // ---- Hindsight is unaffected by the setting
  document.querySelector('#viewMode button[data-vm="hindsight"]').click(); await settle(600);
  out.hindsight_range = [App.clock.lo, App.clock.hi];
  if (App.clock.lo < 0) bad('Hindsight clock range reaches into yesterday');
  document.querySelector('#viewMode button[data-vm="replay"]').click(); await settle(600);

  // ---- OFF again: the start goes back; a clock parked at the start follows it
  App.clock.set(App.clock.lo, { jump: true });
  on.checked = false; on.dispatchEvent(new Event('change')); await settle(1000);
  out.off_again = { lo: App.clock.lo, t: App.clock.t };
  if (App.clock.lo !== offStart) bad(`turning it off left the range start at ${App.clock.lo}`);
  if (App.clock.t !== App.clock.lo) bad('clock parked at the lead-in start did not follow the start back');

  // ---- a name with no prior session on disk: ON changes nothing for it
  const lone = await (async () => { for (const e of evs) { const m = await (await fetch(`/api/day?ticker=${e.ticker}&date=${date}`)).json(); if (!(m.sessions || []).some(s => s.k === -1 && s.data_ms)) return e.ticker; } return null; })();
  out.no_prior_ticker = lone;
  if (lone) {
    on.checked = true; on.dispatchEvent(new Event('change')); await settle(600);
    await A.setCtx(chart(), { ticker: lone, date }); await settle(1500);
    out.lone = { lo: App.clock.lo };
    if (App.clock.lo !== 0) bad('a name with no prior session got a lead-in');
    on.checked = false; on.dispatchEvent(new Event('change')); await settle(400);
  }
  await post({ start_prior_close: initial.start_prior_close, lead_in_min: initial.lead_in_min });
  out.ok = out.problems.length === 0;
  return JSON.stringify(out);
})()
"""


async def main(date="2023-05-05", w=1700, h=950):
    async with Browser(w, h) as b:
        await b.goto(f"http://127.0.0.1:8765/#{date}")
        await b.wait_js("window.__ready", 60)
        await asyncio.sleep(2.0)
        r = json.loads(await b.js(JS))
        r["console"] = b.console[:8]
        print(json.dumps(r, indent=1))
        return r


if __name__ == "__main__":
    a = sys.argv[1:]
    sys.exit(0 if asyncio.run(main(*a)).get("ok") else 1)
