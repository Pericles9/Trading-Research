"""'Start at end of yesterday' (on by default), system-wide (server on :8765). 2020-2024 days only.

  On: every day starts at the PRIOR regular close (16:00 ET; 13:00 after an early close): the clock range, the replay start, every chart's
  axis and default view and the scrub bar, for a name that traded yesterday AND for one that did not; yesterday's prints are on the chart
  up to the clock and nothing after it; the Quote/Tape state reads yesterday's session while the clock is there; playback runs on through
  04:00; Hindsight starts there too; switching it off puts every start back at 04:00.

    python -m Terminal.replay_terminal.scripts.leadin_check [DATE]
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
  const J = async (u) => (await fetch(u)).json();
  const post = async (b) => (await (await fetch('/api/settings', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) })).json());
  const settle = async (ms = 800) => { for (let i = 0; i < 120; i++) { await sleep(80); const c = chart(); if (c.engine && !c.engine.trades.inflight && !c.engine.quotes.inflight && !c.engine.bars.inflight) break; } await sleep(ms); };
  const date = A.App.groups.A.date; out.date = date;
  const initial = await J('/api/settings'); out.initial_settings = initial;
  const on = document.getElementById('leadOn');
  const setOn = async (v) => { on.checked = v; on.dispatchEvent(new Event('change')); await sleep(900); };
  const sess = await J(`/api/events?date=${date}`); out.start = { ms: sess.start_ms, prior_date: sess.prior_date, prior_close_et: sess.prior_close_et };
  if (sess.prior_close_et !== '16:00' || sess.start_ms !== -14400000) bad(`start for ${date} should be 16:00 / -4 h, got ${sess.prior_close_et} / ${sess.start_ms}`);
  const START = sess.start_ms;

  // ---- an early close moves the start (13:00 -> -7 h), from the server's calendar
  const ec = await J('/api/events?date=2023-07-05'); out.early_close = { ms: ec.start_ms, et: ec.prior_close_et }; if (ec.start_ms !== -25200000 || ec.prior_close_et !== '13:00') bad('the day after an early close should start at 13:00 (-7 h)');

  // ---- two names: one with yesterday's session on disk, one without
  const evs = (await A.eventsFor(date)).filter(e => e.in_scope);
  let withPrior = null, without = null;
  for (const e of evs) {
    const m = await J(`/api/day?ticker=${e.ticker}&date=${date}`); const has = (m.sessions || []).some(s => s.k === -1 && s.data_ms);
    if (has && !withPrior) withPrior = { t: e.ticker, m }; if (!has && !without) without = { t: e.ticker, m };
    if (withPrior && without) break;
  }
  out.names = { withPrior: withPrior && withPrior.t, without: without && without.t };
  if (!withPrior || !without) { bad('need one name with and one without a prior session'); return JSON.stringify(out); }
  if (!initial.start_prior_close) { await setOn(true); }
  if (!on.checked) bad('the setting should be ON by default');

  const openCheck = async (nm, label, replay, clockAtStart = true) => {
    document.querySelector(`#viewMode button[data-vm="${replay ? 'replay' : 'hindsight'}"]`).click(); await settle(400);
    await A.setCtx(chart(), { ticker: nm.t, date }); await settle(1800);
    const E = chart().engine, r = { lo: App.clock.lo, t: App.clock.t, view0: E.view.x0, axisLo: E.axisLo, startMs: E.startMs };
    out[label] = r;
    if (Math.abs(App.clock.lo - START) > 1) bad(`${label}: clock range starts at ${App.clock.lo}, expected ${START}`);
    if (clockAtStart && Math.abs(App.clock.t - START) > 1) bad(`${label}: the clock starts at ${App.clock.t}, expected ${START}`);
    if (Math.abs(E.view.x0 - START) > 1) bad(`${label}: the chart view starts at ${E.view.x0}, expected ${START}`);
    if (E.axisLo > START + 1) bad(`${label}: the chart axis does not reach the start`);
    const tp = A.panelsOfType('transport')[0]; if (tp && tp.scrub && Math.abs(tp.scrub.domain()[0] - START) > 1) bad(`${label}: the scrub bar starts at ${tp.scrub.domain()[0]}`);
    return E;
  };

  // ---- Replay, name WITH yesterday
  let E = await openCheck(withPrior, 'replay_with_prior', true);
  App.clock.set(START + 1800000, { jump: true }); await settle(1500);                        // 16:30 yesterday
  const bufs = [E.trades.coarse, E.trades.detail].filter(Boolean); out.prior_bufs = bufs.map(b => ({ mode: b.hdr.mode, n: b.hdr.n, t1: b.hdr.t1_ms }));
  if (!bufs.some(b => b.hdr.n > 0)) bad('no prints of yesterday are loaded at 16:30 yesterday');
  if (bufs.some(b => b.hdr.t1_ms > App.clock.t + 1e-6)) bad('prints loaded past the clock');
  if (!(E.drawn && E.drawn.n > 0)) bad('nothing drawn at 16:30 yesterday');
  const st = await J(`/api/state?ticker=${withPrior.t}&date=${date}&clock=${START + 1800000}&n=5`);
  out.state_yesterday = { n_prints: st.n_prints, last_t_ms: st.last && st.last.t_ms };
  if (!(st.n_prints > 0) || !st.last || !(st.last.t_ms > 12 * 3600e3 - 1)) bad('/api/state at 16:30 yesterday should read yesterday\'s session');
  if (st.last && st.last.t_ms > 12 * 3600e3 + 1800e3 + 1) bad('/api/state returned a print after the clock');
  // playback runs through 04:00
  App.clock.setSpeed(1000); App.clock.play(); let crossed = false; for (let i = 0; i < 200 && !crossed; i++) { await sleep(100); crossed = App.clock.t > 2000; } App.clock.pause();
  out.after_play = App.clock.t; if (!crossed) bad('playback did not carry the clock from yesterday through 04:00');
  await settle(800); if ([E.trades.coarse, E.trades.detail].some(b => b && b.hdr.t1_ms > App.clock.t + 1e-6)) bad('after playback: prints loaded past the clock');

  // ---- Replay, name WITHOUT yesterday: same start, empty lead-in, no fetch storm
  E = await openCheck(without, 'replay_without_prior', true, false);                        // Replay keeps the clock when another ticker of the day opens (by design)
  App.clock.set(App.clock.lo, { jump: true }); await settle(1200);
  out.without_after_rewind = App.clock.t; if (Math.abs(App.clock.t - START) > 1) bad('the clock start button does not return to the prior close');
  const n1 = E.trades.nFetch; await sleep(1500); const n2 = E.trades.nFetch; out.refetches_while_idle = n2 - n1; if (n2 - n1 > 1) bad(`the chart keeps refetching on an empty lead-in (${n2 - n1} fetches in 1.5 s)`);
  const st2 = await J(`/api/state?ticker=${without.t}&date=${date}&clock=${START + 600000}&n=5`); if (st2.n_prints !== 0) bad('state before 04:00 for a name with no prior session should be empty');

  // ---- Hindsight starts there too
  E = await openCheck(withPrior, 'hindsight_with_prior', false);

  // ---- the scanner too
  A.applyBuiltin('Scanner replay'); await sleep(3000);
  out.scanner = { lo: App.clock.lo, t: App.clock.t }; if (Math.abs(App.clock.lo - START) > 1 || Math.abs(App.clock.t - START) > 1) bad(`scanner: range/start ${App.clock.lo}/${App.clock.t}, expected ${START}`);
  const rows = [...(A.panelsOfType('scanner')[0].tableWrap.querySelectorAll('tbody tr'))]; if (rows.length) bad('scanner lists alerts at 16:00 yesterday');

  // ---- OFF: every start goes back to 04:00
  A.applyBuiltin('Single event'); await sleep(2500);
  document.querySelector('#viewMode button[data-vm="replay"]').click(); await settle(500);
  await setOn(false); await settle(800);
  out.off = { lo: App.clock.lo, t: App.clock.t, view0: chart().engine.view.x0, startMs: chart().engine.startMs };
  if (App.clock.lo < -1) bad(`off: clock range still starts at ${App.clock.lo}`); if (chart().engine.startMs != null) bad('off: the chart still has a start');
  if (chart().engine.view.x0 < -1) bad('off: the chart view still starts before 04:00');
  if ((await J('/api/settings')).start_prior_close !== false) bad('off was not saved');
  await setOn(true); await settle(800);
  if (Math.abs(App.clock.lo - START) > 1 || Math.abs(chart().engine.view.x0 - START) > 1) bad('on again: the start did not come back');

  await post({ start_prior_close: initial.start_prior_close });
  out.ok = out.problems.length === 0;
  return JSON.stringify(out);
})()
"""


async def main(date="2022-12-30", w=1700, h=950):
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
