// The day bar above the header: a compact calendar histogram (the Timeline panel's strip, calendar.js) between day and week
// arrows, and a date field. It moves ONE link group (A by default; the chip picks B, C or D) to another day, exactly as
// clicking a Timeline bar does: every panel linked to that group follows, unlinked panels do not.
//   ‹ ›  previous / next day that has events      « »  back / forward a week (7 calendar days, then the nearest event day that way)
//   date field: any date; a day with no events opens the nearest event day (a toast says so); sealed 2025 (D40) is respected.
import { App, GROUPS, GROUP_COLOR, bus, setCtx, sealedDate } from './store.js';
import { CalendarStrip, DAY, WEEKDAYS, dayMs, isoOf, loadCalendar } from './calendar.js';
import { svg } from './icons.js';

const LS_GROUP = 'rt.daybar.group', LS_SPAN = 'rt.daybar.spanDays';
const lsGet = (k, d) => { try { const v = localStorage.getItem(k); return v == null ? d : v; } catch (e) { return d; } };
const lsSet = (k, v) => { try { localStorage.setItem(k, String(v)); } catch (e) { /* storage blocked: the bar still works */ } };

/** The event day `dir` steps from `cur` (dir = +-1 for a day, +-7 for a week); null when there is none that way. */
export function stepTarget(days, cur, dir) {
  if (!days.length) return null;
  if (!cur) return dir > 0 ? days[0] : days[days.length - 1];
  if (Math.abs(dir) === 1) {
    const i = days.findIndex((d) => d >= cur);
    const k = dir > 0 ? (i < 0 ? days.length : days[i] === cur ? i + 1 : i) : (i < 0 ? days.length - 1 : i - 1);
    return days[k] || null;
  }
  const target = isoOf(dayMs(cur) + dir * DAY);
  if (dir > 0) return days.find((d) => d >= target) || null;
  for (let i = days.length - 1; i >= 0; i--) if (days[i] <= target) return days[i];
  return null;
}
/** The event day closest to `date` (ties go forward). */
export function nearestDay(days, date) {
  if (!days.length) return null;
  const t = dayMs(date); let best = days[0], bd = Infinity;
  for (const d of days) { const x = Math.abs(dayMs(d) - t); if (x < bd || (x === bd && d > best)) { bd = x; best = d; } }
  return best;
}

export class DayBar {
  constructor(root) {
    this.root = root; this.group = GROUPS.includes(lsGet(LS_GROUP, 'A')) && lsGet(LS_GROUP, 'A') !== 'none' ? lsGet(LS_GROUP, 'A') : 'A';
    this.spanDays = Math.max(12, +lsGet(LS_SPAN, 365) || 365);
    root.innerHTML = `
      <button class="dbgrp" title="link group this bar moves (every panel linked to it follows; unlinked panels do not). Click to cycle A → B → C → D."></button>
      <span class="grp dbnav">
        <button data-step="-7" title="back a week (7 days, then the nearest day with events)">${svg('chevrons-left', '', '«')}</button><button data-step="-1" title="previous day with events ( [ )">${svg('chev-left', '', '‹')}</button>
      </span>
      <div class="dbstrip"><canvas class="dbcanvas"></canvas></div>
      <span class="grp dbnav">
        <button data-step="1" title="next day with events ( ] )">${svg('chev-right', '', '›')}</button><button data-step="7" title="forward a week (7 days, then the nearest day with events)">${svg('chevrons-right', '', '»')}</button>
      </span>
      <input class="dbdate" type="date" title="go to a date (a day with no events opens the nearest event day)">
      <span class="dbinfo dim"></span>`;
    this.tip = document.createElement('div'); this.tip.className = 'tltip dbtip'; document.body.appendChild(this.tip);
    this.cv = root.querySelector('.dbcanvas'); this.inp = root.querySelector('.dbdate'); this.info = root.querySelector('.dbinfo'); this.chip = root.querySelector('.dbgrp');
    this.strip = new CalendarStrip(this.cv, this.tip, {
      compact: true, style: () => ({ colorBy: 'session', includeOut: false }), selected: () => this.date(), pick: (d) => this.go(d.d),
      onView: (v) => { this.spanDays = Math.round((v[1] - v[0]) / DAY); lsSet(LS_SPAN, this.spanDays); },
    });
    root.querySelectorAll('[data-step]').forEach((b) => { b.onclick = () => this.step(+b.dataset.step); });
    this.chip.onclick = () => { const g = ['A', 'B', 'C', 'D'], i = g.indexOf(this.group); this.group = g[(i + 1) % g.length]; lsSet(LS_GROUP, this.group); this.sync(true); };
    const fromField = () => { const v = this.inp.value; if (/^\d{4}-\d{2}-\d{2}$/.test(v) && v >= '2000-01-01' && v !== this.date()) this.goNear(v); };
    this.inp.addEventListener('change', () => { if (this.inp.min && this.inp.value >= this.inp.min && this.inp.value <= this.inp.max) fromField(); });
    this.inp.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); fromField(); this.inp.blur(); } else if (e.key === 'Escape') { this.inp.value = this.date() || ''; this.inp.blur(); } });
    this.inp.addEventListener('blur', () => { if (this.inp.value !== (this.date() || '')) fromField(); });
    for (const ev of ['ctx', 'mode']) bus.on(ev, () => this.sync());
    bus.on('sealed-changed', () => this.load(true));
    this._last = null; setInterval(() => { if (this.date() !== this._last) this.sync(); }, 700);      // a group changed by something that emits nothing
    this.load();
  }
  date() { return (App.groups[this.group] || {}).date || null; }
  days() { return App.days || []; }

  async load(fresh) {
    const days = await loadCalendar(fresh);
    this.strip.setDays(days); this.strip.view = null;
    const ev = this.days(); if (ev.length) { this.inp.min = ev[0]; this.inp.max = ev[ev.length - 1]; }
    this.sync(true);
  }
  /** Redraw for the group's current day, re-centring the strip on it when it left the view. */
  sync(recentre) {
    const d = this.date(); this._last = d;
    if (!this.strip.full) return;
    if (recentre && d) this.strip.view = null;
    if (!this.strip.view) { if (d) this.strip.follow(d, this.spanDays); else this.strip.fitAll(); }
    else this.strip.follow(d, this.spanDays);
    this.chip.textContent = this.group; this.chip.style.background = GROUP_COLOR[this.group]; this.chip.style.borderColor = GROUP_COLOR[this.group];
    if (document.activeElement !== this.inp) this.inp.value = d || '';
    const row = d && this.strip.days.find((x) => x.d === d), g = App.groups[this.group] || {};
    this.info.textContent = d ? `${WEEKDAYS[new Date(dayMs(d)).getUTCDay()]}${row ? ` · ${row.n_in} event${row.n_in === 1 ? '' : 's'}` : ''}${g.ticker ? ` · ${g.ticker}` : ''}` : `group ${this.group}: no day yet`;
    const ev = this.days(), i = d ? ev.indexOf(d) : -1;
    this.root.querySelector('[data-step="-1"]').disabled = !!d && i === 0; this.root.querySelector('[data-step="-7"]').disabled = !!d && ev[0] >= d;
    this.root.querySelector('[data-step="1"]').disabled = !!d && i === ev.length - 1; this.root.querySelector('[data-step="7"]').disabled = !!d && ev[ev.length - 1] <= d;
    this.strip.draw();
  }
  /** Move the group to `date` (an event day). Panels linked to the group follow, as on a Timeline click. */
  async go(date) {
    if (!date || date === this.date()) return;
    const member = [...App.panels.values()].find((p) => p.state.link === this.group) || { state: { link: this.group } };
    await setCtx(member, { date });
    this.sync();
  }
  step(dir) { const t = stepTarget(this.days(), this.date(), dir); if (t) this.go(t); }
  goNear(date) {
    const ev = this.days(); if (!ev.length) return;
    const t = ev.includes(date) ? date : nearestDay(ev, date);
    if (t !== date) {
      const why = sealedDate(date) && !(App.settings || {}).show_sealed_2025 ? `${date} is in sealed 2025 (D40; turn on "show sealed 2025" to open it)` : `No events on ${date} (${WEEKDAYS[new Date(dayMs(date)).getUTCDay()]})`;
      bus.emit('toast', `${why}; showing ${t}`);
    }
    if (t === this.date()) this.sync(); else this.go(t);
  }
}
