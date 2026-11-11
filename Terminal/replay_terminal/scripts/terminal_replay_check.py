"""Terminal-wide replay check (server on :8765): in Replay the clock belongs to the DAY, so choosing another ticker in the
Events panel keeps the clock (and playback) and the new chart replays from that clock; in Hindsight it still opens at the
ticker's first print. 2020-2024 days only.

    python -m Terminal.replay_terminal.scripts.terminal_replay_check [DATE]
"""
import asyncio
import json
import sys

from .browser_harness import Browser

JS = r"""
(async () => {
  const A = window.__app, App = A.App, sleep = (ms) => new Promise(r => setTimeout(r, ms));
  App.settings = { ...App.settings, start_prior_close: false };           // these checks assume Replay starts at 04:00; the user's saved setting is not touched
  const out = { problems: [] }, bad = (s) => out.problems.push(s);
  const chart = () => A.panelsOfType('chart')[0], ev = () => A.panelsOfType('events')[0];
  const settle = async (ms = 800) => { for (let i = 0; i < 100; i++) { await sleep(80); const c = chart(); if (c.engine && !c.engine.trades.inflight && !c.engine.quotes.inflight && !c.engine.bars.inflight) break; } await sleep(ms); };
  const DAY = 16 * 3600 * 1000;

  A.applyBuiltin('Single event'); await settle(2000);
  const E = ev(), taus = E.rows.filter(r => r.in_scope && r.tau_ms != null).sort((a, b) => a.tau_ms - b.tau_ms);
  if (taus.length < 4) { bad('day has fewer than 4 timed events'); return JSON.stringify(out); }
  out.hindsight_range = [App.clock.lo, App.clock.hi];

  // ---- Replay on: the clock range becomes the whole session; the clock stays where it is
  const t0 = App.clock.t;
  document.querySelector('#viewMode button[data-vm="replay"]').click(); await settle(600);
  out.replay_range = [App.clock.lo, App.clock.hi];
  if (App.clock.lo !== 0 || App.clock.hi < DAY - 1) bad('Replay clock range should be the whole 04:00-20:00 session');
  if (App.clock.t !== t0) bad('switching to Replay moved the clock');

  // ---- click another ticker in the events list at a clock where several have crossed
  const clock = taus[3].tau_ms + 2000;
  App.clock.set(clock, { jump: true }); await settle(1200);
  const rows = () => [...E.tableWrap.querySelectorAll('tbody tr')].map(tr => tr.dataset.t);
  out.listed = rows();
  const cur = chart().cur.ticker, other = rows().find(t => t !== cur);
  if (!other) { bad('no other ticker listed in Replay to click'); return JSON.stringify(out); }
  E.tableWrap.querySelector(`tr[data-t="${other}"]`).click(); await settle(1800);
  out.after_click = { from: cur, to: chart().cur.ticker, clock_before: clock, clock_after: App.clock.t, replay: App.replay };
  if (chart().cur.ticker !== other) bad('chart did not open the clicked ticker');
  if (Math.abs(App.clock.t - clock) > 1) bad(`clicking a ticker in Replay moved the clock (${clock} -> ${App.clock.t})`);
  if (!App.replay) bad('left Replay mode');
  // the new chart is replaying: nothing drawn or buffered after the clock
  const eng = chart().engine; let leak = 0;
  for (const src of [eng.trades, eng.quotes]) for (const role of ['coarse', 'detail']) { const b = src[role]; if (b && b.hdr.mode === 'raw' && b.a.t.length && b.a.t[b.a.t.length - 1] > App.clock.t + 1e-6) leak++; if (b && b.hdr.clock_ms != null && b.hdr.clock_ms > App.clock.t + 1e-6) leak++; }
  out.new_chart_leak_buffers = leak; if (leak) bad('new chart holds data fetched after the clock');
  const st = await (await fetch(`/api/state?ticker=${other}&date=${chart().cur.date}&clock=${App.clock.t}&n=20`)).json();
  if (st.tape.some(t => t.t_ms > App.clock.t + 1e-6)) bad('tape holds a print after the clock');

  // ---- playback keeps running across a ticker change
  App.clock.setSpeed(60); App.clock.play(); await sleep(600);
  const playingBefore = App.clock.playing, tp = App.clock.t, next = rows().find(t => t !== chart().cur.ticker);
  if (next) { E.tableWrap.querySelector(`tr[data-t="${next}"]`).click(); await sleep(1500); }
  out.playing = { before: playingBefore, after: App.clock.playing, advanced: App.clock.t - tp, ticker: chart().cur.ticker };
  if (!App.clock.playing) bad('playback stopped when the ticker changed');
  if (!(App.clock.t > tp)) bad('clock did not advance across the ticker change');
  App.clock.pause();

  // ---- the events panel updates LIVE while playing: it re-renders repeatedly, prices move, new crossings appear without a poke
  document.querySelector('#viewMode button[data-vm="replay"]').click(); await settle(600);
  App.clock.pause(); App.clock.setSpeed(300); App.clock.set(taus[0].tau_ms - 30000, { jump: true }); await sleep(900);
  let renders = 0; const orig = E.render.bind(E); E.render = () => { renders++; return orig(); };
  const snap = () => JSON.stringify([...E.tableWrap.querySelectorAll('tbody tr')].map(tr => [...tr.children].map(td => td.textContent)));
  const s0 = snap(), n0 = rows().length;
  App.clock.play(); await sleep(4500); const mid = snap(); await sleep(3000); const s1 = snap(), n1 = rows().length; App.clock.pause();
  E.render = orig;
  out.live = { renders, rows_before: n0, rows_after: n1, changed_midway: s0 !== mid, changed_after: mid !== s1, clock: App.clock.t };
  if (renders < 6) bad(`events panel re-rendered only ${renders} times in 7.5 s of playback`);
  if (s0 === mid || mid === s1) bad('events panel contents did not change while the clock was running');
  if (n1 < n0) bad('events panel lost rows during forward playback');

  // ---- the live numbers are the tick data: track values equal a brute-force read at the end of the completed second
  const { trackSet } = await import('/static/app/tracks.js'); const tset = trackSet(E._date);
  out.tracks = { complete: tset.complete, done: tset.done, total: tset.total };
  if (!tset.complete) bad('tick tracks did not finish loading');
  let compared = 0;
  for (const r of E.rows.filter(r => r.in_scope && r.trades_ingested !== false).slice(0, 6)) {
    for (const c of [taus[1].tau_ms + 37123.4, taus[3].tau_ms + 1234567.8]) {
      const a = tset.at(r.ticker, c, true), bound = Math.floor(c / 1000) * 1000;
      const st = await (await fetch(`/api/state?ticker=${r.ticker}&date=${E._date}&clock=${bound - 0.000001}&n=1`)).json();
      if (!st.last) { if (a) bad(`${r.ticker}: track has a price before the first print`); continue; }
      compared++;
      if (!a || Math.abs(a.price - st.last.price) > 1e-5 * st.last.price) bad(`${r.ticker} @ ${c}: track price ${a && a.price} != tick ${st.last.price}`);
      else if (Math.abs(a.vol - st.volume) > 1e-6 * st.volume + 1) bad(`${r.ticker} @ ${c}: track volume ${a.vol} != tick ${st.volume}`);
    }
  }
  out.tracks.compared = compared; if (compared < 4) bad('too few track comparisons');
  // the table shows the track value at the clock, and is sorted by the live % in Replay
  App.clock.set(taus[3].tau_ms + 90000, { jump: true }); await sleep(600);
  const trs = [...E.tableWrap.querySelectorAll('tbody tr')].map(tr => ({ t: tr.dataset.t, px: tr.children[5].textContent, pct: tr.children[6].textContent }));
  const first = E.rows.find(r => r.ticker === trs[0].t), tv = tset.at(trs[0].t, App.clock.t, true);
  out.table_first = { row: trs[0], track_price: tv && tv.price };
  if (!tv || trs[0].px !== tv.price.toFixed(2)) bad('Price column does not show the track value at the clock');
  const pcts = trs.map(r => parseFloat(r.pct)).filter(x => !isNaN(x));
  out.sorted_by_live_pct = pcts.every((x, i) => i === 0 || pcts[i - 1] >= x);
  if (!out.sorted_by_live_pct) bad('Replay list is not ordered by the live % @ clock');

  // ---- Hindsight: a ticker change opens at that ticker's first print again (Stage 2 behaviour), range back to the data
  document.querySelector('#viewMode button[data-vm="hindsight"]').click(); await settle(800);
  out.hindsight_again_range = [App.clock.lo, App.clock.hi];
  const o2 = [...E.tableWrap.querySelectorAll('tbody tr')].map(tr => tr.dataset.t).find(t => t !== chart().cur.ticker);
  E.tableWrap.querySelector(`tr[data-t="${o2}"]`).click(); await settle(1800);
  const dm = chart().engine.meta.data_ms;
  out.hindsight_click = { ticker: chart().cur.ticker, clock: App.clock.t, first_print: dm && dm[0] };
  if (dm && Math.abs(App.clock.t - dm[0]) > 1) bad('Hindsight: a new ticker should open at its first print');
  out.ok = out.problems.length === 0;
  return JSON.stringify(out);
})()
"""


async def main(date="2023-05-05", w=1800, h=1000):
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
