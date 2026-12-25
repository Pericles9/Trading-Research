// Global application state: the ONE shared clock, replay/hindsight mode, link groups, panel registry, small helpers.
import { ClockStore } from '../engine/clock.js';

export const GROUPS = ['none', 'A', 'B', 'C', 'D'];
export const GROUP_COLOR = { none: '#63676c', A: '#d9645f', B: '#3da57f', C: '#5b8fd0', D: '#c9a04e' };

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
  tickDays: [],                  // the ones among them with at least one event whose ticks are on this machine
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
  try { const r = await j(`/api/events?date=${date}`); noteStart(date, r.start_ms); eventsCache.set(date, r.events); return r.events; } catch (e) { return []; }
}
export function clearEventsCache() { eventsCache.clear(); }

/** The context (ticker, date) a panel is showing: its link group's, or its own when unlinked. */
export function ctxOf(panel) {
  const l = panel.state.link;
  if (l && l !== 'none') return App.groups[l] || {};
  return { ticker: panel.state.ticker, date: panel.state.date };
}

/** The event to open on a day: the biggest in-scope one whose ticks are on this machine (without ticks a chart is blank). */
export const bestEvent = (evs) => evs.find((e) => e.in_scope && e.has_ticks) || evs.find((e) => e.has_ticks) || evs.find((e) => e.in_scope) || evs[0] || null;

/** Change what a panel (and everything linked to it) shows. Setting only a date picks the best event of that day,
 *  keeping the current ticker when it also has an event that day. */
export async function setCtx(panel, patch) {
  const cur = ctxOf(panel);
  let next = { ...cur, ...patch };
  if (patch.date && patch.date !== cur.date && !('ticker' in patch)) {
    const evs = await eventsFor(patch.date);
    const keep = evs.find((e) => e.ticker === cur.ticker);
    const best = keep || bestEvent(evs);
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
  const lead = startFor(date);                                 // 'start at end of yesterday': every day's range begins at the prior regular close, in either mode
  if (lead != null) lo = Math.min(lo, lead);
  return { lo, hi, whole, scans: scans.length, lead };
}

/** Setting `start_prior_close` ("start at end of yesterday"), SYSTEM-WIDE: when on, every day starts at the PRIOR regular session's close
 *  (16:00 ET; 13:00 on an early close) instead of 04:00 of the calendar day. On the chart axis (ms since 04:00 of the event day; sessions
 *  are laid end to end, so the prior session's 20:00 end sits at 0) that is -4 h (-7 h after an early close). It is a property of the DAY,
 *  not of a ticker: it does not depend on which charts are open or on whether a name traded yesterday (the server supplies the real close
 *  time per date; -4 h until it has). Used by the clock range, the replay start, every chart's axis and default view. null when off. */
App.startByDate = {};
export function noteStart(date, startMs) { if (date && Number.isFinite(startMs)) App.startByDate[date] = startMs; }
export function startFor(date) {
  if (!date || !(App.settings || {}).start_prior_close) return null;
  const v = App.startByDate[date]; return Number.isFinite(v) ? v : -4 * 3600 * 1000;
}
export const startEnabled = () => !!(App.settings || {}).start_prior_close;

/** `date`: the day being opened. `force`: a scanner starting a day (rewind to the top of the session even if the clock is on it).
 *  Whole-session mode: a chart opening another ticker of the same day KEEPS the clock (and playback). Otherwise `reset`
 *  rewinds the clock to this chart's first print. */
App.setClockRange = function (d, reset, date, force) {
  const { lo, hi, whole, scans, lead } = clockRangeFor(d, date);
  const keep = !force && whole && App.clockDate === date && App.clock.t != null;
  if (!keep) App.clock.pause();                                   // keeping the clock also keeps playback running
  const atStart = App.clock.t != null && !App.clock.playing && App.clock.t === App.clock.lo;
  App.clock.setRange(lo, hi);
  if (keep && atStart && lead != null && lead < App.clock.t) App.clock.set(lead, { jump: true });   // a clock parked at the start follows the start
  else if (keep) App.clock.set(App.clock.t, { jump: true });     // resync the newly opened chart to the clock
  else if (reset || App.clock.t == null) {                       // with the setting on every chart and scanner starts at the prior close
    const t = lead != null ? lead : scans ? lo : d[0];
    App.clock.t = t; App.clock.set(t, { jump: true });
  }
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
