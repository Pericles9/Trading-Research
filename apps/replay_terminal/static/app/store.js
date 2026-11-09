// Global application state: the ONE shared clock, replay/hindsight mode, link groups, panel registry, small helpers.
import { ClockStore } from '../engine/clock.js';

export const GROUPS = ['none', 'A', 'B', 'C', 'D'];
export const GROUP_COLOR = { none: '#586077', A: '#ef5b57', B: '#2fbf8f', C: '#4c8dff', D: '#e0a526' };

const handlers = {};
export const bus = {
  on(evt, fn) { (handlers[evt] ||= new Set()).add(fn); return () => handlers[evt].delete(fn); },
  emit(evt, data) { for (const fn of handlers[evt] || []) { try { fn(data); } catch (e) { console.error(evt, e); } } },
};

export const App = {
  clock: new ClockStore(),
  replay: false,                 // global: every chart follows it (the clock is shared, so the mode is too)
  follow: true,                  // keep the clock in view during replay
  cond: {},                      // trade-condition code -> name (partial dictionary, never inferred)
  days: [],                      // trading days that have events (respects the sealed-2025 setting)
  calendar: [],                  // per-day counts for the timeline
  settings: { show_sealed_2025: false },
  groups: { A: {}, B: {}, C: {}, D: {} },     // link group -> {ticker, date}
  panels: new Map(),             // panel id -> Panel
};

export async function j(url, opt) {
  const r = await fetch(url, opt);
  if (!r.ok) { const e = new Error(`${r.status} ${url}`); e.status = r.status; e.body = await r.text(); throw e; }
  return r.json();
}

const eventsCache = new Map();
/** Events of a date (cached for the session; cleared when the sealed setting changes). */
export async function eventsFor(date) {
  if (!date) return [];
  if (eventsCache.has(date)) return eventsCache.get(date);
  try { const r = await j(`/api/events?date=${date}`); eventsCache.set(date, r.events); return r.events; } catch (e) { return []; }
}
export function clearEventsCache() { eventsCache.clear(); }

/** The context (ticker, date) a panel is showing: its link group's, or its own when unlinked. */
export function ctxOf(panel) {
  const l = panel.state.link;
  if (l && l !== 'none') return App.groups[l] || {};
  return { ticker: panel.state.ticker, date: panel.state.date };
}

/** Change what a panel (and everything linked to it) shows. Setting only a date picks the best event of that day,
 *  keeping the current ticker when it also has an event that day. */
export async function setCtx(panel, patch) {
  const cur = ctxOf(panel);
  let next = { ...cur, ...patch };
  if (patch.date && patch.date !== cur.date && !('ticker' in patch)) {
    const evs = await eventsFor(patch.date);
    const keep = evs.find((e) => e.ticker === cur.ticker);
    const best = keep || evs.find((e) => e.in_scope) || evs[0];
    next.ticker = best ? best.ticker : null;
  }
  const l = panel.state.link;
  if (!l || l === 'none') { Object.assign(panel.state, next); panel.saveState(); panel.onContext(next); }
  else {
    App.groups[l] = { ticker: next.ticker, date: next.date };
    for (const p of App.panels.values()) if (p.state.link === l) p.onContext(App.groups[l]);
  }
  bus.emit('ctx', { panel, ctx: next });
}

/** A panel that joins a group whose context is still empty seeds it from its own (so linking never blanks a chart). */
export function adoptIfEmpty(panel) {
  const l = panel.state.link;
  if (l && l !== 'none' && !(App.groups[l] && App.groups[l].ticker) && panel.state.ticker) App.groups[l] = { ticker: panel.state.ticker, date: panel.state.date };
}

export function panelsOfType(type) { return [...App.panels.values()].filter((p) => p.type === type); }
/** The chart a transport/scrub should read markers and profile from: same link group first, then any chart. */
export function primaryChart(link) {
  const charts = panelsOfType('chart');
  return charts.find((c) => c.state.link === link && link !== 'none') || charts.find((c) => c.engine && c.engine.meta) || charts[0] || null;
}
export const sealedDate = (d) => !!d && d >= '2025-01-01';

export const DAY_MS = 16 * 3600 * 1000;      // 04:00-20:00 ET
App.scanRanges = new Map();      // scanner panel id -> {date, lo, hi}
App.clockDate = null;            // the date the shared clock currently belongs to

/** The clock belongs to the DAY, not to one ticker. In Replay (or with a scanner open) its range is the whole 04:00-20:00
 *  session, so switching ticker never rewinds or clamps it; in Hindsight it is the union of the open charts' data. */
function clockRangeFor(d, date) {
  let lo = d ? d[0] : Infinity, hi = d ? d[1] : -Infinity;
  for (const c of panelsOfType('chart')) { const m = c.engine && c.engine.meta && c.engine.meta.data_ms; if (m) { lo = Math.min(lo, m[0]); hi = Math.max(hi, m[1]); } }
  const scans = [...App.scanRanges.values()].filter((r) => date && r.date === date);
  for (const r of scans) { lo = Math.min(lo, r.lo); hi = Math.max(hi, r.hi); }
  const whole = !!date && (App.replay || scans.length > 0);
  if (whole) { lo = Math.min(lo, 0); hi = Math.max(hi, DAY_MS); }
  const lead = whole ? leadInStart(date) : null;               // 'start at end of yesterday': the range reaches back into the prior session
  if (lead != null) lo = Math.min(lo, lead);
  return { lo, hi, whole, scans: scans.length, lead };
}

/** Setting `start_prior_close`: where Replay begins when it starts at the end of yesterday instead of 04:00 of the calendar day.
 *  = the prior session's REGULAR-session close (16:00 ET; 13:00 on an early close) minus `lead_in_min` minutes, on the multi-day axis (prior session = slot k=-1; its 20:00 end is
 *  axis 0, so the clock runs from there straight into 04:00). The earliest start over the open charts of that date; null when the
 *  setting is off or no open chart has a prior session on disk (nothing to lead in with). */
export function leadInStart(date) {
  const s = App.settings || {};
  if (!s.start_prior_close || !date) return null;
  const back = Math.max(0, Number.isFinite(+s.lead_in_min) ? +s.lead_in_min : 30) * 60000;
  let best = null;
  for (const c of panelsOfType('chart')) {
    const m = c.engine && c.engine.meta; if (!m || m.date !== date || !m.sessions) continue;
    const ps = m.sessions.find((x) => x.k === -1 && x.data_ms);
    if (ps) {
      const close = ps.rth_ms ? ps.rth_ms[1] : ps.data_ms[1];                      // the regular close, not the last (after-hours) print
      const t = Math.max(ps.off_ms, close - back); best = best == null ? t : Math.min(best, t);
    }
  }
  return best;
}

/** `date`: the day being opened. `force`: a scanner starting a day (rewind to the top of the session even if the clock is on it).
 *  Whole-session mode: a chart opening another ticker of the same day KEEPS the clock (and playback). Otherwise `reset`
 *  rewinds the clock to this chart's first print. */
App.setClockRange = function (d, reset, date, force) {
  const { lo, hi, whole, scans, lead } = clockRangeFor(d, date);
  const keep = !force && whole && App.clockDate === date && App.clock.t != null;
  if (!keep) App.clock.pause();                                   // keeping the clock also keeps playback running
  const atStart = App.clock.t != null && !App.clock.playing && App.clock.t === App.clock.lo;
  App.clock.setRange(lo, hi);
  if (keep && atStart && lead != null && lead < App.clock.t) App.clock.set(lead, { jump: true });   // a clock parked at the start follows the start back to yesterday
  else if (keep) App.clock.set(App.clock.t, { jump: true });     // resync the newly opened chart to the clock
  else if (reset || App.clock.t == null) { const t = lead != null ? lead : scans ? lo : d[0]; App.clock.t = t; App.clock.set(t, { jump: true }); }
  if (date) App.clockDate = date;
};

/** The mode changed (Replay <-> Hindsight): re-derive the range without moving or pausing the clock unless it must be clamped. */
App.refreshClockRange = function () {
  const { lo, hi } = clockRangeFor(null, App.clockDate);
  if (!isFinite(lo) || !isFinite(hi)) return;
  const before = App.clock.t; App.clock.setRange(lo, hi);
  if (App.clock.t !== before) App.clock.set(App.clock.t, { jump: true });
};

/** Prior close of whatever chart is showing (ticker, date), for panels that print % vs prior close. */
export function priorFor(ctx) {
  const c = panelsOfType('chart').find((p) => p.cur && p.cur.ticker === ctx.ticker && p.cur.date === ctx.date);
  return c ? c.engine.prior : null;
}
