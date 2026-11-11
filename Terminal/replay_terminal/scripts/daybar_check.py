"""Day bar (above the header) against the calendar (server on :8765). 2020-2024 days only.

  ‹ › go to the previous / next event day and the linked chart follows; « » go 7 calendar days, then to the nearest event day
  that way (checked against a brute-force walk of /api/calendar); a click on a strip bar opens that day; the date field opens
  an event day as typed, a day with no events opens the nearest event day with a toast, and a sealed 2025 date (D40, setting
  off) opens the last open day; the group chip moves group B without touching group A; the strip keeps the day in view and
  outlines it; the Timeline panel (same strip, shared code) still loads, clicks and zooms; [ ] { } step the focused panel.

    python -m Terminal.replay_terminal.scripts.daybar_check [DATE]
"""
import asyncio
import json
import sys

from .browser_harness import Browser

JS = r"""
(async () => {
  const A = window.__app, App = A.App, sleep = (ms) => new Promise(r => setTimeout(r, ms));
  const out = { problems: [] }, bad = (s) => out.problems.push(s);
  const bar = App.daybar, root = document.getElementById('daybar');
  const cal = (await (await fetch('/api/calendar')).json()).days.map(d => d.d);          // in-scope event days, brute force
  const DAY = 86400000, iso = (t) => new Date(t).toISOString().slice(0, 10), ms = (d) => Date.parse(d + 'T00:00:00Z');
  const chart = () => A.panelsOfType('chart')[0];
  // a move is async (setCtx fetches the new day's events first): wait for the group's date to change, then for the chart to load it
  let mark = null; const arm = () => { mark = JSON.stringify(App.groups); };
  const settle = async () => {
    for (let i = 0; i < 60 && mark != null && JSON.stringify(App.groups) === mark; i++) await sleep(100);
    mark = null;
    for (let i = 0; i < 80; i++) { await sleep(100); const c = chart(); if (!c || (c.cur && c.cur.date === App.groups.A.date && c.engine.meta)) break; } await sleep(300);
  };
  const click = async (sel) => { arm(); root.querySelector(sel).click(); await settle(); };
  A.applyBuiltin('Single event'); await sleep(2500);
  if (!bar || !root.querySelector('canvas')) { bad('no day bar'); return JSON.stringify(out); }
  if (root.getBoundingClientRect().bottom > document.getElementById('top').getBoundingClientRect().top + 1) bad('day bar is not above the header');
  out.bar_h = root.getBoundingClientRect().height;
  out.strip_days = bar.strip.days.length; if (!bar.strip.days.length) bad('strip has no days');
  if (bar.strip.days.some(d => d.d >= '2025-01-01')) bad('strip shows sealed 2025 with the setting off');
  const start = App.groups.A.date; out.start = start;
  const inView = (d) => { const t = ms(d) + DAY / 2, [a, b] = bar.strip.view; return t >= a && t <= b; };
  if (!inView(start)) bad('the current day is not in the strip view');
  if (bar.inp.value !== start) bad(`date field shows ${bar.inp.value}, group A is on ${start}`);

  // ---- day arrows
  const i0 = cal.indexOf(start);
  await click('[data-step="1"]'); out.next = App.groups.A.date;
  if (App.groups.A.date !== cal[i0 + 1]) bad(`› went to ${App.groups.A.date}, expected ${cal[i0 + 1]}`);
  if (chart().cur.date !== App.groups.A.date) bad('chart did not follow ›');
  await click('[data-step="-1"]'); if (App.groups.A.date !== start) bad(`‹ went to ${App.groups.A.date}, expected ${start}`);
  // ---- week arrows vs a brute-force walk
  const fwd = cal.find(d => d >= iso(ms(start) + 7 * DAY)), back = [...cal].reverse().find(d => d <= iso(ms(start) - 7 * DAY));
  await click('[data-step="7"]'); out.week_fwd = App.groups.A.date; if (App.groups.A.date !== fwd) bad(`» went to ${App.groups.A.date}, expected ${fwd}`);
  if (!inView(App.groups.A.date)) bad('after » the day is out of the strip view');
  await click('[data-step="-7"]'); const back2 = [...cal].reverse().find(d => d <= iso(ms(fwd) - 7 * DAY));
  if (App.groups.A.date !== back2) bad(`« went to ${App.groups.A.date}, expected ${back2}`);
  arm(); A.setCtx(chart(), { date: start }); await settle();
  await click('[data-step="-7"]'); if (App.groups.A.date !== back) bad(`« from the start went to ${App.groups.A.date}, expected ${back}`);

  // ---- a click on a strip bar
  bar.sync(); const cur = App.groups.A.date, h = bar.strip.hit.find(x => bar.strip.days[x.i].d !== cur && bar.strip.days[x.i].n_in > 0);
  if (!h) bad('no other bar in the strip view'); else {
    const want = bar.strip.days[h.i].d, r = bar.cv.getBoundingClientRect(), px = r.left + h.x + h.w / 2, py = r.top + r.height / 2;
    arm(); for (const t of ['pointerdown', 'pointermove', 'pointerup']) bar.cv.dispatchEvent(new PointerEvent(t, { clientX: px, clientY: py, pointerId: 1, bubbles: true }));
    await settle(); out.bar_click = { want, got: App.groups.A.date };
    if (App.groups.A.date !== want) bad(`strip click went to ${App.groups.A.date}, expected ${want}`);
  }

  // ---- date field
  const toasts = () => [...document.querySelectorAll('.toast')].map(t => t.textContent);
  const type = async (v) => { arm(); bar.inp.focus(); bar.inp.value = v; bar.inp.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true })); await sleep(300); await settle(); };
  const target = cal[Math.floor(cal.length * 0.3)]; await type(target); if (App.groups.A.date !== target) bad(`typed ${target}, opened ${App.groups.A.date}`);
  // a weekend with events on neither side's weekend day
  let wk = null; for (let t = ms(cal[100]); t < ms(cal[cal.length - 1]); t += DAY) { const d = iso(t), wd = new Date(t).getUTCDay(); if (wd === 6 && !cal.includes(d)) { wk = d; break; } }
  const near = (d) => { let best = null, bd = Infinity; for (const x of cal) { const dd = Math.abs(ms(x) - ms(d)); if (dd < bd || (dd === bd && x > best)) { bd = dd; best = x; } } return best; };
  await type(wk); out.weekend = { typed: wk, opened: App.groups.A.date, toast: toasts().slice(-1)[0] };
  if (App.groups.A.date !== near(wk)) bad(`typed ${wk} (no events), opened ${App.groups.A.date}, expected nearest ${near(wk)}`);
  if (!toasts().some(t => t.includes(wk))) bad('no toast for a day with no events');
  if (!App.settings.show_sealed_2025) { await type('2025-03-03'); out.sealed = App.groups.A.date; if (App.groups.A.date >= '2025-01-01' || App.groups.A.date !== cal[cal.length - 1]) bad(`a sealed 2025 date opened ${App.groups.A.date}`); if (!toasts().some(t => t.includes('sealed'))) bad('no sealed toast'); }
  bar.inp.blur(); bar.sync();
  if (!App.settings.show_sealed_2025 && !(root.querySelector('[data-step="1"]').disabled && root.querySelector('[data-step="7"]').disabled)) bad('› and » are not disabled on the last open day');

  // ---- group chip: B moves, A stays
  arm(); A.setCtx(chart(), { date: start }); await settle();
  const aDate = App.groups.A.date; App.groups.B = { ticker: App.groups.A.ticker, date: aDate };
  bar.chip.click(); await sleep(200); if (bar.group !== 'B') bad(`chip went to ${bar.group}`);
  await click('[data-step="1"]'); out.group_b = { A: App.groups.A.date, B: App.groups.B.date };
  if (App.groups.A.date !== aDate) bad('moving group B changed group A'); if (App.groups.B.date !== cal[cal.indexOf(aDate) + 1]) bad('group B did not move');
  while (bar.group !== 'A') { bar.chip.click(); await sleep(50); }

  // ---- keyboard [ ] { }
  arm(); A.setCtx(chart(), { date: start }); await settle();
  window.__dock.getPanel(chart().id).api.setActive(); document.activeElement && document.activeElement.blur();
  const key = async (k) => { arm(); window.dispatchEvent(new KeyboardEvent('keydown', { key: k })); await sleep(200); await settle(); };
  await key(']'); if (App.groups.A.date !== cal[i0 + 1]) bad(`] went to ${App.groups.A.date}`);
  await key('['); if (App.groups.A.date !== start) bad(`[ went to ${App.groups.A.date}`);
  await key('}'); if (App.groups.A.date !== fwd) bad(`} went to ${App.groups.A.date}, expected ${fwd}`);
  await key('{'); if (App.groups.A.date !== back2) bad(`{ went to ${App.groups.A.date}, expected ${back2}`);
  if (bar.inp.value !== App.groups.A.date) bad('date field did not follow a keyboard step');

  // ---- the Timeline panel still works on the shared strip (Market day layout)
  A.applyBuiltin('Market day'); await sleep(3000);
  const tl = A.panelsOfType('timeline')[0];
  if (!tl) bad('Market day has no timeline'); else {
    out.timeline_days = tl.days.length; if (!tl.days.length) bad('timeline has no days');
    const before = App.groups.A.date, hb = tl.hit.find(x => tl.days[x.i].d !== before && tl.days[x.i].n_in > 0);
    arm(); tl.mx = hb.x + hb.w / 2; tl.click(); await settle(); if (App.groups.A.date === before) bad('timeline click did not move the group');
    if (bar.inp.value !== App.groups.A.date) bad('day bar did not follow a timeline click');
    const v0 = tl.view[1] - tl.view[0]; tl.onWheel({ preventDefault() {}, deltaY: -200, clientX: tl.cv.getBoundingClientRect().left + 100 }); if (!(tl.view[1] - tl.view[0] < v0)) bad('timeline wheel did not zoom');
  }
  A.applyBuiltin('Single event'); await sleep(1500); A.setCtx(chart(), { date: start }); await settle();
  out.ok = out.problems.length === 0;
  return JSON.stringify(out);
})()
"""


async def main(date="2023-05-05", w=1600, h=900):
    async with Browser(w, h) as b:
        await b.goto(f"http://127.0.0.1:8765/#{date}/ABOS")
        await b.wait_js("window.__ready", 60)
        await asyncio.sleep(2.0)
        r = json.loads(await b.js(JS))
        r["console"] = b.console[:8]
        if r["console"]:
            r["ok"] = False
        print(json.dumps(r, indent=1))
        return r


if __name__ == "__main__":
    a = sys.argv[1:]
    sys.exit(0 if asyncio.run(main(*a)).get("ok") else 1)
