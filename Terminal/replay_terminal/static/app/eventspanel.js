// Event list: every event on the group's date, sortable and filterable. Click a row to open that ticker in the linked
// chart(s). Price, % @ clock and volume follow the shared clock LIVE from per-second tick tracks (tracks.js; in Replay the last
// COMPLETED second, so nothing after the clock enters). Until a name's track has loaded, the minute bars are the fallback.
import { fmtClock, fmtNum } from '../engine/format.js';
import { Panel } from './panel.js';
import { label as withIcon, svg } from './icons.js';
import { App, bus, ctxOf, j, setCtx, noteStart } from './store.js';
import { loadTracks, trackSet } from './tracks.js';
import { Watch } from './crossmarket.js';

const COLS = [
  ['ticker', 'Ticker'], ['momentum_pct', '+% (label)'], ['cross_ms', 'Cross (ET)'], ['seg', 'Sess'], ['tau_price', 'Det. price'],
  ['price', 'Price'], ['move_pct', '% @ clock'], ['vol', 'Vol'], ['shares', 'Shares out'], ['form', 'Last filing'], ['flags', 'Flags'],
];
const SESS = { premarket: 'pre', rth: 'rth', post: 'post' };
export const fmtVol = (v) => (v == null ? '–' : v >= 1e9 ? `${(v / 1e9).toFixed(2)}B` : v >= 1e6 ? `${(v / 1e6).toFixed(2)}M` : v >= 1e3 ? `${(v / 1e3).toFixed(1)}K` : String(Math.round(v)));

export class EventsPanel extends Panel {
  constructor(type = 'events', label = 'Events') { super(type, label); this.state = { ...this.state, filter: '', inScopeOnly: true, session: 'all', mboOnly: false, sortKey: 'momentum_pct', sortDir: -1 }; this.rows = []; this.moves = {}; this._tok = 0; }
  settingsSchema() {
    return [{ key: 'inScopeOnly', label: 'In-scope events only', type: 'bool', default: true },
      { key: 'session', label: 'Crossing session', type: 'select', options: [['all', 'all'], ['premarket', 'premarket'], ['rth', 'regular hours'], ['post', 'after hours']], default: 'all' }];
  }
  build() {
    const tools = document.createElement('div'); tools.className = 'etools';
    this.filterInput = Object.assign(document.createElement('input'), { placeholder: 'filter ticker…', size: 12, spellcheck: false });
    this.filterInput.value = this.state.filter; this.filterInput.oninput = () => { this.state.filter = this.filterInput.value; this.saveState(); this.render(); };
    this.count = document.createElement('span'); this.count.className = 'dim small';
    this.dateLabel = document.createElement('b');
    this.prog = document.createElement('span'); this.prog.className = 'dim small';
    const addAll = Object.assign(document.createElement('button'), { title: 'add every listed name to the watchlist used by the Grid, Overlay, Leaderboard and Activity panels (in Replay: only those that have crossed)' }); addAll.append(withIcon('plus', 'all'));
    addAll.onclick = () => { Watch.add(this._date, this.visibleRows().map((r) => r.ticker)); };
    this.mboBtn = Object.assign(document.createElement('button'), { textContent: 'MBO only', title: 'show only events whose Nasdaq order-by-order (MBO) day was bought; turn the MBO layer on in a chart to draw it' });
    this.mboBtn.onclick = () => { this.state.mboOnly = !this.state.mboOnly; this.saveState(); this.render(); };
    tools.append(this.dateLabel, this.filterInput, this.mboBtn, addAll, this.count, this.prog);
    this.tableWrap = document.createElement('div'); this.tableWrap.className = 'etable';
    this.body.append(tools, this.tableWrap);
    this.offClock = App.clock.on((kind) => {
      if (!this._date) return;
      const live = this.ticksComplete();                                       // tick tracks loaded: no server poll at all
      if (kind === 'tick') { if (!live) this.pokeMoves(false); this.onTick(); }
      else if (kind === 'set' || kind === 'pause') { if (!live) this.pokeMoves(true); this.onClockSet(); }
    });
    this.offMode = bus.on('mode', () => { this._nCrossed = null; if (!this.ticksComplete()) this.pokeMoves(true); this.render(); });
    this.tableWrap.addEventListener('pointerdown', () => { this._down = true; });          // do not reshuffle rows under a click
    this._up = () => { if (this._down) { this._down = false; this.requestRender(); } };
    window.addEventListener('pointerup', this._up);
    this.offDay = bus.on('day-opened', () => this.pokeMoves(true));
  }
  _crossed(r) { return r.tau_ms != null && r.tau_ms <= (App.clock.t ?? 0); }
  /** Replay: re-render the moment the clock lets a new event cross (or takes one away on a step back). Returns true if it did. */
  watchCrossings() {
    if (!App.replay || !this.rows.length) { this._nCrossed = null; return false; }
    let n = 0; for (const r of this.rows) if (this._crossed(r)) n++;
    if (n !== this._nCrossed) { this._nCrossed = n; this.render(); return true; }
    return false;
  }
  /** Playback tick: re-render at most ~4 times a second (prices, %, volume, age and the sort order move with the clock). */
  onTick() { if (!this.watchCrossings()) this.requestRender(); }
  onClockSet() { this.watchCrossings(); this.render(); }
  requestRender() {
    if (this._down || !this.tableWrap) return;
    const wait = 250 - (performance.now() - (this._lastRender || 0));
    if (wait <= 0) { this.render(); return; }
    if (!this._rt) this._rt = setTimeout(() => { this._rt = null; this.requestRender(); }, wait);
  }
  ticksComplete() { return !!this._date && trackSet(this._date).complete; }
  /** {price, pct, vol, tick, endMs|minute} for an event at the clock: tick track if loaded, else the minute bars. */
  moveOf(r) {
    const ts = this._date ? trackSet(this._date) : null, tr = ts && ts.has(r.ticker) ? ts.at(r.ticker, App.clock.t ?? 0, App.replay) : null;
    if (tr) {
      const pc = r.prior_close_exact;
      return { price: tr.price, pct: pc ? (tr.price / pc - 1) * 100 : null, vol: tr.vol, tick: true, endMs: tr.endMs };
    }
    const m = this.moves[r.ticker];
    return m ? { price: m.price, pct: m.pct, vol: m.volume, tick: false, minute: m.minute } : null;
  }
  loadTicks() {
    const date = this._date, names = [...this.rows].sort((a, b) => (b.in_scope ? 1 : 0) - (a.in_scope ? 1 : 0)).filter((r) => r.trades_ingested !== false).map((r) => r.ticker);
    this.prog.textContent = names.length ? 'loading tick data…' : '';
    loadTracks(date, names, (ts) => { if (date !== this._date) return; this.prog.textContent = ts.complete ? '' : `tick data ${ts.done}/${ts.total}`; this.requestRender(); })
      .then(() => { if (date === this._date) { this.prog.textContent = ''; this.render(); } });
  }
  onDispose() { window.removeEventListener('pointerup', this._up); clearTimeout(this._rt); this.offClock && this.offClock(); this.offMode && this.offMode(); this.offDay && this.offDay(); }
  onSetting() { this.render(); }

  async onContext(ctx) {
    if (!this.tableWrap) return;
    const date = ctx && ctx.date; this.dateLabel.textContent = date || '';
    if (!date) return;
    if (this._date !== date) {
      const tok = ++this._tok; this._date = date;
      let evs = [];
      try { const r = await j(`/api/events?date=${date}`); noteStart(date, r.start_ms); evs = r.events; } catch (e) { this.rows = []; this.tableWrap.innerHTML = `<div class="dim pad">${e.status === 403 ? 'Sealed (D40): 2025 is hidden.' : 'Could not load events.'}</div>`; return; }
      if (tok !== this._tok) return;
      this.rows = evs;
      this.moves = {}; this._movesFor = null;
      this.t0400 = null;
      if (this.onRows) this.onRows();                 // hook for the scanner subclass
      this.pokeMoves(true);
      this.loadTicks();
    }
    this.render();
  }

  /** Refresh the minute-bar prices. A THROTTLE, not a debounce: during playback the clock ticks every frame, so a timer that
   *  restarts on every tick never fires and the list freezes. At most one request is in flight; a poke that arrives meanwhile
   *  schedules exactly one more, and playback refreshes about every 600 ms. */
  pokeMoves(immediate) {
    if (!this._date || App.clock.t == null) return;
    if (this._busy) { this._again = true; this._againNow = this._againNow || !!immediate; return; }
    if (immediate) { clearTimeout(this._mt); this._mt = null; this.fetchMoves(); return; }
    if (this._mt) return;
    this._mt = setTimeout(() => { this._mt = null; this.fetchMoves(); }, 600);
  }
  async fetchMoves() {
    const date = this._date, clock = App.clock.t;
    this._busy = true;
    try {
      const r = await j(`/api/moves?date=${date}&clock=${clock}&replay=${App.replay ? 1 : 0}`);
      if (date === this._date) { this.moves = r.moves; this.render(); }
    } catch (e) { /* sealed or not warmed yet */ }
    this._busy = false;
    if (this._again) { const now = this._againNow; this._again = false; this._againNow = false; this.pokeMoves(now); }
  }

  /** The default sort is the stored +% label, which embeds the day's high: in Replay that would order the list by the future,
   *  so Replay sorts by the live % @ clock instead. */
  sortKeyNow() { const k = this.state.sortKey; return App.replay && k === 'momentum_pct' ? 'move_pct' : k; }

  visibleRows() {
    const s = this.state, f = s.filter.trim().toUpperCase();
    let rows = this.rows.filter((r) => (!s.inScopeOnly || r.in_scope) && (!f || r.ticker.includes(f)) && (s.session === 'all' || r.tau_session_segment === s.session) && (!s.mboOnly || r.has_mbo));
    if (App.replay) rows = rows.filter((r) => this._crossed(r));             // Replay: an event that has not crossed yet is not listed at all
    const key = this.sortKeyNow(), dir = s.sortDir;
    const mvs = new Map(); const mv = (r) => { if (!mvs.has(r.ticker)) mvs.set(r.ticker, this.moveOf(r) || {}); return mvs.get(r.ticker); };
    const val = (r) => {
      switch (key) {
        case 'cross_ms': return r.tau_ms; case 'seg': return r.tau_session_segment || ''; case 'move_pct': return mv(r).pct; case 'price': return mv(r).price; case 'vol': return mv(r).vol;
        case 'shares': return r.shs_shares_outstanding; case 'form': return r.flg_last_form || ''; case 'flags': return (r.has_mbo ? 4 : 0) + (r.spl_reverse_split_365d ? 2 : 0) + (r.flag_eth_dominant_t0 ? 1 : 0);
        default: return r[key];
      }
    };
    rows = [...rows].sort((a, b) => { const x = val(a), y = val(b); if (x == null && y == null) return 0; if (x == null) return 1; if (y == null) return -1; return (x < y ? -1 : x > y ? 1 : 0) * dir; });
    return rows;
  }

  render() {
    if (!this.tableWrap) return;
    this._lastRender = performance.now();
    const rows = this.visibleRows(), cur = (ctxOf(this) || {}).ticker, s = this.state, sk = this.sortKeyNow();
    this.count.textContent = App.replay ? `${rows.length} crossed so far` : `${rows.length} of ${this.rows.length}`;   // Replay never reveals the total
    const nMbo = this.rows.reduce((n, r) => n + (r.has_mbo ? 1 : 0), 0);                       // a purchase fact, not a market fact: safe to show in Replay
    this.mboBtn.textContent = s.mboOnly ? `MBO only (${nMbo})` : `MBO only`; this.mboBtn.classList.toggle('on', !!s.mboOnly);
    this.mboBtn.title = `show only events whose Nasdaq order-by-order (MBO) day was bought; ${nMbo} of this date's ${this.rows.length} have it`;
    const head = COLS.map(([k, t]) => `<th data-k="${k}">${t}${sk === k ? (s.sortDir > 0 ? ' ▲' : ' ▼') : ''}</th>`).join('');
    const body = rows.map((r) => {
      const mv = this.moveOf(r), pct = mv && mv.pct != null ? `${mv.pct >= 0 ? '+' : ''}${mv.pct.toFixed(1)}%` : '–';
      // Replay: an event that has not crossed yet at the clock must not reveal when, at what price, or how big the day gets
      const rp = App.replay, crossed = r.tau_ms != null && (!rp || r.tau_ms <= App.clock.t);
      const cross = r.tau_ms == null ? '–' : crossed ? fmtClock(r.tau_ms, 0) : 'not yet';
      const det = crossed && r.tau_price != null ? r.tau_price.toFixed(2) : '–', lab = rp ? '·' : `+${Math.round(r.momentum_pct)}%`;
      const flags = [r.has_ticks === false ? 'no ticks' : '', r.has_mbo ? 'MBO' : '', r.spl_reverse_split_365d ? 'RS' : '', r.flag_eth_dominant_t0 ? 'ETH' : '', r.in_scope ? '' : 'out', r.quotes_ingested ? '' : 'noQ'].filter(Boolean).join(' ');
      return `<tr data-t="${r.ticker}" class="${r.ticker === cur ? 'sel' : ''}${r.in_scope && r.has_ticks !== false ? '' : ' out'}"${r.has_ticks === false ? ' title="the tick files of this event are not on this machine: nothing to draw"' : ''}><td><b>${r.ticker}</b><span class="addw" title="add to the watchlist (Grid / Overlay / Leaderboard / Activity)">${svg('plus')}</span></td><td>${lab}</td><td>${cross}</td><td>${SESS[r.tau_session_segment] || '–'}</td>
        <td>${det}</td><td>${mv && mv.price != null ? mv.price.toFixed(2) : '–'}</td><td class="${mv && mv.pct != null ? (mv.pct >= 0 ? 'pos' : 'neg') : ''}">${pct}</td><td>${mv ? fmtVol(mv.vol) : '–'}</td><td>${r.shs_shares_outstanding ? fmtNum(r.shs_shares_outstanding, 0) : '–'}</td><td>${r.flg_last_form || '–'}</td><td class="dim">${flags}</td></tr>`;
    }).join('');
    const empty = !rows.length && App.replay ? '<div class="dim pad">No event has crossed yet at this clock.</div>'
      : !rows.length && s.mboOnly ? '<div class="dim pad">No event on this date has a purchased MBO day. Turn "MBO only" off, or pick a date from the calendar marked MBO.</div>' : '';
    const st = this.tableWrap.scrollTop;
    this.tableWrap.innerHTML = `<table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>${empty}`;
    this.tableWrap.scrollTop = st;
    this.tableWrap.querySelectorAll('th').forEach((th) => { th.onclick = () => { const k = th.dataset.k; if (s.sortKey === k) s.sortDir = -s.sortDir; else { s.sortKey = k; s.sortDir = (k === 'ticker' || k === 'seg' || k === 'form') ? 1 : -1; } this.saveState(); this.render(); }; });
    this.tableWrap.querySelectorAll('tbody tr').forEach((tr) => { tr.onclick = () => setCtx(this, { ticker: tr.dataset.t }); const w = tr.querySelector('.addw'); if (w) w.onclick = (e) => { e.stopPropagation(); Watch.add(this._date, [tr.dataset.t]); }; });
  }

  /** tau_ns is epoch ns (lossy in JS, fine to the second): show ET clock time. */
  crossText(ns) {
    const d = new Date(ns / 1e6);
    return d.toLocaleTimeString('en-GB', { timeZone: 'America/New_York', hour12: false });
  }
}
