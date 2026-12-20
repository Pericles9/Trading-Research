"""'Start at end of yesterday' across EVERY layout and panel type (server on :8765). 2020-2024 days only.

  For each built-in layout: the clock range and start, the scrub bar and every panel begin at the prior regular close (16:00 ET), and
  every canvas panel draws without error before and after 04:00. Cross-market panels on a watchlist: the grid, overlay, leaderboard and
  activity strip show yesterday's after-hours, and their numbers equal a brute-force read of the ticks (/api/state reads the prior
  session at a clock before 04:00): price, volume since 16:00, prints per minute. Switching the setting off returns every panel to 04:00
  and the per-second readers to event-day-only values.

    python -m Terminal.replay_terminal.scripts.start_all_check [DATE]
"""
import asyncio
import json
import sys

from .browser_harness import Browser

JS = r"""
(async () => {
  const A = window.__app, App = A.App, sleep = (ms) => new Promise(r => setTimeout(r, ms));
  const out = { problems: [] }, bad = (s) => out.problems.push(s);
  const J = async (u) => (await fetch(u)).json();
  const { trackSet } = await import('/static/app/tracks.js');
  const { Watch, clockSec } = await import('/static/app/crossmarket.js');
  const date = A.App.groups.A.date; out.date = date;
  const initial = await J('/api/settings');
  const on = document.getElementById('leadOn'); const setOn = async (v) => { if (on.checked !== v) { on.checked = v; on.dispatchEvent(new Event('change')); await sleep(1200); } };
  await setOn(true);
  const START = (await J(`/api/events?date=${date}`)).start_ms; out.start = START;
  const drawAll = (label) => { for (const p of App.panels.values()) { if (typeof p.draw === 'function' && p.cv) { try { p.draw(); } catch (e) { bad(`${label}: ${p.type} draw threw ${e.message}`); } } } };

  // ---- 1. every built-in layout starts at the prior close
  out.layouts = {};
  for (const name of ['Single event', 'Scanner replay', 'Cross-market', 'Market day']) {
    A.applyBuiltin(name); await sleep(3500);
    const tp = A.panelsOfType('transport')[0];
    const r = { lo: App.clock.lo, t: App.clock.t, replay: App.replay, scrub0: tp ? tp.scrub.domain()[0] : null, panels: [...App.panels.values()].map(p => p.type) };
    out.layouts[name] = r;
    if (Math.abs(App.clock.lo - START) > 1) bad(`${name}: clock range starts at ${App.clock.lo}`);
    // a layout opened on the SAME day in Replay keeps the clock where it was (by design); its Start button must go to the prior close
    if (App.replay && Math.abs(App.clock.t - START) > 1) { const b = tp && tp.body.querySelector('#tStart'); if (b) b.click(); await sleep(300); r.after_start_button = App.clock.t; if (Math.abs(App.clock.t - START) > 1) bad(`${name}: the Start button goes to ${App.clock.t}`); }
    if (tp && Math.abs(tp.scrub.domain()[0] - START) > 1) bad(`${name}: scrub bar starts at ${tp.scrub.domain()[0]}`);
    for (const c of A.panelsOfType('chart')) if (c.engine.meta && Math.abs(c.engine.view.x0 - START) > 1) bad(`${name}: chart view starts at ${c.engine.view.x0}`);
    App.clock.set(START + 1800000, { jump: true }); await sleep(900); drawAll(name + ' @16:30');
    App.clock.set(3600000, { jump: true }); await sleep(900); drawAll(name + ' @05:00');
  }

  // ---- 2. cross-market panels on a watchlist show yesterday's after-hours, numbers vs the ticks
  A.applyBuiltin('Cross-market'); await sleep(3500);
  const evs = (await A.eventsFor(date)).filter(e => e.in_scope);
  const names = [];
  for (const e of evs) { const st = await J(`/api/state?ticker=${e.ticker}&date=${date}&clock=${START + 3 * 3600e3}&n=1`); if (st.n_prints > 0) { const st0 = await J(`/api/state?ticker=${e.ticker}&date=${date}&clock=${START}&n=1`); if (st.n_prints - st0.n_prints > 20) names.push(e.ticker); } if (names.length >= 3) break; }
  out.watch = names; if (names.length < 2) { bad('fewer than 2 names traded after yesterday\'s close'); }
  Watch.clear(date); Watch.add(date, names);
  for (const t of ['grid', 'overlay', 'leaderboard', 'activity']) { const p = A.panelsOfType(t)[0]; p.setSetting('source', 'watch'); }
  for (let i = 0; i < 200 && !names.every(n => trackSet(date).has(n)); i++) await sleep(100);
  const clock = START + 2 * 3600e3 + 17300;                                      // 18:00:17.3 yesterday
  App.clock.pause(); App.clock.set(clock, { jump: true }); await sleep(1200);
  const ts = trackSet(date), { sec } = clockSec(), bound = (sec + 1) * 1000;
  const lb = A.panelsOfType('leaderboard')[0], rows = lb.rowsNow(); out.leaderboard = rows.map(x => [x.r.ticker, x.price, x.dayvol]);
  let cmp = 0;
  for (const x of rows) {
    const now = await J(`/api/state?ticker=${x.r.ticker}&date=${date}&clock=${bound - 0.000001}&n=1`), s0 = await J(`/api/state?ticker=${x.r.ticker}&date=${date}&clock=${START - 0.000001}&n=1`);
    if (!now.last) { if (x.price != null) bad(`${x.r.ticker}: price before any print`); continue; }
    cmp++;
    if (Math.abs(x.price - now.last.price) > 1e-5 * now.last.price) bad(`${x.r.ticker}: leaderboard price ${x.price} != tick ${now.last.price} at 18:00 yesterday`);
    const v = now.volume - s0.volume; if (Math.abs(x.dayvol - v) > 1e-5 * v + 1) bad(`${x.r.ticker}: volume since 16:00 ${x.dayvol} != tick ${v}`);
  }
  out.compared = cmp; if (cmp < 2) bad('too few leaderboard comparisons before 04:00');
  // activity: per-minute prints at minutes before 04:00 equal tick counts
  const act = A.panelsOfType('activity')[0]; let mism = 0, mins = 0;
  for (const tk of names.slice(0, 2)) for (let m = -235; m < -125; m += 7) {
    const c = act.count(ts, tk, m, sec, true); if (c == null) continue;
    const a = await J(`/api/state?ticker=${tk}&date=${date}&clock=${m * 60000 - 0.000001}&n=1`), b = await J(`/api/state?ticker=${tk}&date=${date}&clock=${(m + 1) * 60000 - 0.000001}&n=1`);
    mins++; if (c !== b.n_prints - a.n_prints) mism++;
  }
  out.activity = { minutes: mins, mismatches: mism }; if (!mins) bad('activity has no minutes before 04:00'); if (mism) bad(`activity counts differ from the ticks in ${mism} minutes before 04:00`);
  if (!(act._geo && act._geo.m0 === Math.floor(START / 60000))) bad('activity strip does not start at the prior close');
  // grid and overlay draw yesterday's series, and nothing after the clock
  const grid = A.panelsOfType('grid')[0], ov = A.panelsOfType('overlay')[0]; grid.draw(); ov.draw();
  out.grid_cells = grid.hits.length; if (!grid.hits.some(h => names.includes(h.ticker))) bad('grid shows no watchlist cell before 04:00');
  if (!(ov._dom && ov._dom.series.length)) bad('overlay draws no line before 04:00');
  else { if (ov._dom.a < Math.floor(START / 1000) - 1) bad('overlay window starts before the prior close'); const colSec = (ov._dom.b - ov._dom.a) / ov._dom.cols; for (const sr of ov._dom.series) { let last = -1; sr.ys.forEach((v, i) => { if (v === v) last = i; }); if (ov._dom.a + (last + 1) * colSec > sec + 1 + colSec) bad(`${sr.r.ticker}: overlay line passes the clock`); } }
  grid.setSetting('view', 'day'); ov.setSetting('view', 'day'); await sleep(400); grid.draw(); ov.draw();
  if (ov._dom && Math.abs(ov._dom.a - Math.round(START / 1000)) > 1) bad(`overlay whole-session window starts at ${ov._dom.a}`);
  grid.setSetting('view', 'last'); ov.setSetting('view', 'last');

  // ---- 3. OFF: the same readers go back to event-day-only values
  await setOn(false); await sleep(800);
  out.off = { lo: App.clock.lo, t: App.clock.t };
  if (App.clock.lo < -1) bad('off: clock range still starts before 04:00');
  const tk = names[0], first = ts.firstSec(tk), t = ts.m.get(tk);
  if (ts.price(tk, -100) != null) bad('off: a price before 04:00 is readable');
  if (t.ds0 != null) {
    if (ts.price(tk, t.ds0 - 1) != null && t.ds0 > 0) bad('off: a price before the first event-day print is readable');
    const st = await J(`/api/state?ticker=${tk}&date=${date}&clock=${(t.ds0 + 600) * 1000 + 999.999}&n=1`);
    const v = ts.cumVol(tk, t.ds0 + 600); if (Math.abs(v - st.volume) > 1e-5 * st.volume + 1) bad(`off: volume today ${v} != event-day tick volume ${st.volume}`);
  }
  if (first !== t.ds0) bad('off: first readable second is not the first event-day print');
  const actOff = A.panelsOfType('activity')[0]; actOff.draw(); if (actOff._geo.m0 !== 0) bad('off: activity strip does not start at 04:00');

  Watch.clear(date);
  await fetch('/api/settings', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ start_prior_close: initial.start_prior_close }) });
  out.ok = out.problems.length === 0;
  return JSON.stringify(out);
})()
"""


async def main(date="2023-05-05", w=1900, h=1000):
    async with Browser(w, h) as b:
        await b.goto(f"http://127.0.0.1:8765/#{date}/ABOS")
        await b.wait_js("window.__ready", 60)
        await asyncio.sleep(2.0)
        r = json.loads(await b.js(JS))
        r["console"] = b.console[:8]
        print(json.dumps(r, indent=1))
        return r


if __name__ == "__main__":
    a = sys.argv[1:]
    sys.exit(0 if asyncio.run(main(*a)).get("ok") else 1)
