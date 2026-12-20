"""Stage 3 acceptance checks in headless Chrome (server must be running on :8765). Uses 2020-2024 days only:
it never opens a sealed-2025 chart (it does check that the 2025 CALENDAR is hidden and the toggle reveals it).

  link groups, unlinked panels, timeline -> events -> chart, per-panel settings that survive a layout round trip,
  save / load / default / export / import, floating a panel, replay masking in the event list, shortcut keys.

    python -m Terminal.replay_terminal.scripts.stage3_check
"""
import asyncio
import json

from .browser_harness import Browser

JS = r"""
(async () => {
  const A = window.__app, App = A.App, D = window.__dock, sleep = (ms) => new Promise(r => setTimeout(r, ms));
  App.settings = { ...App.settings, start_prior_close: false };           // these checks assume Replay starts at 04:00; the user's saved setting is not touched
  const out = { problems: [] }, bad = (s) => out.problems.push(s);
  const settle = async (ms = 900) => { for (let i = 0; i < 80; i++) { await sleep(80); if (A.panelsOfType('chart').every(c => !c.engine.trades.inflight && !c.engine.quotes.inflight)) break; } await sleep(ms); };
  const chart = () => A.panelsOfType('chart')[0];
  const post = (u, m, b) => fetch(u, { method: m, headers: { 'Content-Type': 'application/json' }, body: b ? JSON.stringify(b) : undefined }).then(r => r.json());

  await settle();
  out.panels = D.panels.map(p => p.id.split('-')[0]);
  // ---- 1. link group: an events-row click retargets every panel linked to group A
  const ev = A.panelsOfType('events')[0], c0 = chart();
  const rows = [...ev.tableWrap.querySelectorAll('tbody tr')]; const target = rows.find(r => r.dataset.t !== c0.cur.ticker);
  const t1 = target.dataset.t; target.click(); await settle(1200);
  out.link_group = { clicked: t1, chart: c0.cur.ticker, quote_ctx_ticker: App.groups.A.ticker };
  if (c0.cur.ticker !== t1 || App.groups.A.ticker !== t1) bad('events click did not retarget the linked chart');
  // ---- 2. unlink the chart: it keeps its ticker while the group moves on
  c0.setLink('none'); c0.state.ticker = c0.cur.ticker; c0.state.date = c0.cur.date;
  const other = [...ev.tableWrap.querySelectorAll('tbody tr')].find(r => r.dataset.t !== t1); const t2 = other.dataset.t; other.click(); await settle(1000);
  out.unlinked = { chart: c0.cur.ticker, group: App.groups.A.ticker };
  if (c0.cur.ticker !== t1 || App.groups.A.ticker !== t2) bad('unlinked chart should keep its ticker while the group changes');
  c0.setLink('A'); await settle(1200);
  if (c0.cur.ticker !== t2) bad('re-linking should adopt the group context');

  // ---- 3. per-panel settings survive a layout round trip
  c0.setSetting('dotSize', 4); c0.setSetting('buyColor', '#ff00ff'); c0.setSetting('spread', true); c0.setSetting('qageLine', true);
  A.panelsOfType('events')[0].setSetting('session', 'rth');
  const saved = A.capture('rt'); out.layout_keys = Object.keys(saved);
  D.panels.forEach(p => p.api.setTitle(p.api.title));            // no-op, keeps API touched
  A.apply({ ...saved, dock: JSON.parse(JSON.stringify(saved.dock)) }); await settle(1500);
  const c1 = chart();
  out.round_trip = { dot: c1.engine.theme.dotSize, buy: c1.engine.theme.buy, spread: c1.engine.cfg.spread, qage: c1.engine.cfg.qageLine, session: A.panelsOfType('events')[0].state.session, ticker: c1.cur && c1.cur.ticker };
  if (c1.engine.theme.dotSize !== 4 || c1.engine.theme.buy !== '#ff00ff' || !c1.engine.cfg.spread || !c1.engine.cfg.qageLine) bad('chart settings were not restored from the layout');
  if (A.panelsOfType('events')[0].state.session !== 'rth') bad('events settings were not restored');
  if (!c1.cur || c1.cur.ticker !== t2) bad('link-group context was not restored with the layout');

  // ---- 4. server-side save / list / default / load / delete
  await post('/api/layouts/stage3-test', 'PUT', saved);
  let lst = await (await fetch('/api/layouts')).json(); out.layouts_after_save = lst;
  if (!lst.names.includes('stage3-test')) bad('layout was not saved');
  lst = await post('/api/layouts-default', 'POST', { name: 'stage3-test' }); if (lst.default !== 'stage3-test') bad('default not set');
  const back = await (await fetch('/api/layouts/stage3-test')).json(); if (!back.dock || !back.groups) bad('saved layout is missing dock/groups');
  lst = await post('/api/layouts-default', 'POST', { name: null }); if (lst.default !== null) bad('default not cleared');
  await fetch('/api/layouts/stage3-test', { method: 'DELETE' });
  lst = await (await fetch('/api/layouts')).json(); if (lst.names.includes('stage3-test')) bad('layout was not deleted');

  // ---- 5. float a panel with its button
  const tapePanel = A.panelsOfType('tape')[0]; tapePanel.bar.querySelectorAll('.pbtn')[tapePanel.bar.querySelectorAll('.pbtn').length - 1].click(); await sleep(400);
  out.floating_groups = D.groups.filter(g => g.api.location.type === 'floating').length;
  if (out.floating_groups < 1) bad('float button did not create a floating group');

  // ---- 6. replay masking in the event list
  const evp = A.panelsOfType('events')[0]; evp.setSetting('session', 'all'); evp.setSetting('inScopeOnly', true); await sleep(300);
  App.replay = false; document.dispatchEvent(new Event('x'));
  const mode = (on) => { App.replay = on; window.__app.App.clock && 0; };
  // flip the real mode through the transport buttons
  const tp = A.panelsOfType('transport')[0];
  tp.body.querySelector('#viewMode button[data-vm="replay"]').click(); await settle(600);
  App.clock.set(App.clock.lo, { jump: true }); await sleep(900);
  evp.render();
  const cells = [...evp.tableWrap.querySelectorAll('tbody tr')].map(tr => [...tr.children].map(td => td.textContent));
  const notYet = cells.filter(c => c[2] === 'not yet').length, crossedShown = cells.filter(c => /^\d\d:\d\d:\d\d$/.test(c[2])).length;
  out.replay_events = { rows: cells.length, not_yet: notYet, crossed_shown: crossedShown, label_masked: cells.every(c => c[1] === '·'), count: evp.count.textContent };
  if (!out.replay_events.label_masked) bad('+% label should be masked in replay');
  // Replay lists only events that have crossed: no "not yet" rows, every listed crossing time <= the clock
  if (notYet !== 0) bad('replay must not list events that have not crossed');
  if (/ of \d+/.test(evp.count.textContent)) bad('replay count must not reveal the total');
  const nCross = evp.rows.filter(r => evp.state.inScopeOnly ? r.in_scope : true).filter(r => r.tau_ms != null && r.tau_ms <= App.clock.t).length;
  if (cells.length !== nCross) bad(`replay lists ${cells.length}, ${nCross} have crossed at the clock`);
  // advance the clock past the last crossing of the day: every in-scope timed event is listed, and the list grows with the clock
  const taus = evp.rows.filter(r => r.in_scope && r.tau_ms != null).map(r => r.tau_ms).sort((a, b) => a - b);
  if (taus.length > 2) {
    App.clock.set(taus[1] + 1, { jump: true }); await sleep(500);
    const n2 = evp.tableWrap.querySelectorAll('tbody tr').length; out.replay_events.after_second = n2;
    if (n2 !== taus.filter(t => t <= taus[1] + 1).length) bad('events panel did not follow the clock');
    App.clock.set(taus[taus.length - 1] + 1, { jump: true }); await sleep(500);
    if (evp.tableWrap.querySelectorAll('tbody tr').length !== taus.length) bad('events panel missing crossed events at the end of the day');
  }
  tp.body.querySelector('#viewMode button[data-vm="hindsight"]').click(); await settle(600);

  // ---- 7. timeline click loads a day and the group follows
  A.apply(A.capture('x')); await settle(500);
  const added = D.addPanel({ id: 'timeline-test', component: 'timeline', title: 'Timeline', params: { link: 'A' }, position: { referencePanel: D.panels[0], direction: 'above' } }); await sleep(1800);
  const tl = A.panelsOfType('timeline')[0];
  out.timeline = { days: tl.days.length, first: tl.days[0] && tl.days[0].d, last: tl.days[tl.days.length - 1] && tl.days[tl.days.length - 1].d };
  if (!tl.days.length || tl.days[tl.days.length - 1].d >= '2025-01-01') bad('timeline must hide 2025 by default');
  const before = App.groups.A.date;
  const bar = tl.hit.find(h => tl.days[h.i].d !== before) || tl.hit[0];
  tl.mx = bar.x + bar.w / 2; tl.click(); await settle(1500);
  out.timeline_click = { from: before, to: App.groups.A.date, ticker: App.groups.A.ticker, chart_date: chart().cur && chart().cur.date };
  if (App.groups.A.date === before || chart().cur.date !== App.groups.A.date) bad('timeline click did not load the day into the linked chart');
  // zoom
  const v0 = tl.view[1] - tl.view[0]; tl.onWheel({ preventDefault() {}, deltaY: -200, clientX: tl.cv.getBoundingClientRect().left + 100 }); const v1 = tl.view[1] - tl.view[0];
  if (!(v1 < v0)) bad('timeline wheel did not zoom in');

  // ---- 8. sealed 2025: hidden by default, revealed (calendar only) by the switch, and refused by the API when off
  const calOff = (await (await fetch('/api/calendar')).json()).days; if (calOff.some(d => d.d >= '2025')) bad('2025 in the calendar while sealed');
  const r403 = await fetch('/api/day?ticker=ZZZ&date=2025-03-03'); out.sealed_403 = r403.status; if (r403.status !== 403) bad('sealed day not refused');
  await post('/api/settings', 'POST', { show_sealed_2025: true }); const calOn = (await (await fetch('/api/calendar')).json()).days; out.calendar_2025_days_when_on = calOn.filter(d => d.d >= '2025').length;
  if (!out.calendar_2025_days_when_on) bad('2025 calendar not revealed by the switch');
  await post('/api/settings', 'POST', { show_sealed_2025: false });

  // ---- 9. shortcut keys
  document.activeElement && document.activeElement.blur();
  const c = App.clock; c.setSpeed(1); window.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowUp' })); const faster = c.speed;
  window.dispatchEvent(new KeyboardEvent('keydown', { key: 'h' })); const rp = App.replay; window.dispatchEvent(new KeyboardEvent('keydown', { key: 'h' }));
  window.dispatchEvent(new KeyboardEvent('keydown', { key: '?' })); const sheet = !!document.querySelector('.modal'); document.querySelector('.modal') && document.querySelector('.modal').remove();
  out.keys = { faster, h_toggled: rp, sheet };
  if (faster !== 2 || !rp || !sheet) bad('keyboard shortcuts misbehaved');
  out.ok = out.problems.length === 0;
  return JSON.stringify(out);
})()
"""


async def main(w=1800, h=1000):
    async with Browser(w, h) as b:
        await b.goto("http://127.0.0.1:8765/#2023-05-05/ABOS")
        await b.wait_js("window.__ready", 60)
        await asyncio.sleep(2.5)
        r = json.loads(await b.js(JS))
        r["console"] = b.console[:8]
        print(json.dumps(r, indent=1))
        return r


if __name__ == "__main__":
    import sys
    sys.exit(0 if asyncio.run(main()).get("ok") else 1)
