// Event list: every event on the group's date, sortable and filterable. Click a row to open that ticker in the linked
// chart(s). "% @ clock" is the price at the shared clock vs the tick-derived prior close, from the minute bars (minute
// resolution; in Replay mode only the last COMPLETED minute is used so nothing after the clock enters).
import { fmtClock, fmtNum } from '../engine/format.js';
import { Panel } from './panel.js';
import { App, bus, ctxOf, j, setCtx } from './store.js';

const COLS = [
  ['ticker', 'Ticker'], ['momentum_pct', '+% (label)'], ['cross_ms', 'Cross (ET)'], ['seg', 'Sess'], ['tau_price', 'Det. price'],
  ['move_pct', '% @ clock'], ['shares', 'Shares out'], ['form', 'Last filing'], ['flags', 'Flags'],
];
const SESS = { premarket: 'pre', rth: 'rth', post: 'post' };

export class EventsPanel extends Panel {
  constructor(type = 'events', label = 'Events') { super(type, label); this.state = { ...this.state, filter: '', inScopeOnly: true, session: 'all', sortKey: 'momentum_pct', sortDir: -1 }; this.rows = []; this.moves = {}; this._tok = 0; }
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
    tools.append(this.dateLabel, this.filterInput, this.count);
    this.tableWrap = document.createElement('div'); this.tableWrap.className = 'etable';
    this.body.append(tools, this.tableWrap);
    this.offClock = App.clock.on((kind) => { if (kind === 'set' || kind === 'tick' || kind === 'pause') { this.pokeMoves(kind !== 'tick'); if (this.type === 'events' && kind !== 'pause') this.watchCrossings(); } });
    this.offMode = bus.on('mode', () => { this._nCrossed = null; this.pokeMoves(true); this.render(); });
    this.offDay = bus.on('day-opened', () => this.pokeMoves(true));
  }
  _crossed(r) { return r.tau_ms != null && r.tau_ms <= (App.clock.t ?? 0); }
  /** Replay: re-render the moment the clock lets a new event cross (or takes one away on a step back). */
  watchCrossings() {
    if (!App.replay || !this.rows.length) { this._nCrossed = null; return; }
    let n = 0; for (const r of this.rows) if (this._crossed(r)) n++;
    if (n !== this._nCrossed) { this._nCrossed = n; this.render(); }
  }
  onDispose() { this.offClock && this.offClock(); this.offMode && this.offMode(); this.offDay && this.offDay(); }
  onSetting() { this.render(); }

  async onContext(ctx) {
    if (!this.tableWrap) return;
    const date = ctx && ctx.date; this.dateLabel.textContent = date || '';
    if (!date) return;
    if (this._date !== date) {
      const tok = ++this._tok; this._date = date;
      let evs = [];
      try { evs = (await j(`/api/events?date=${date}`)).events; } catch (e) { this.rows = []; this.tableWrap.innerHTML = `<div class="dim pad">${e.status === 403 ? 'Sealed (D40): 2025 is hidden.' : 'Could not load events.'}</div>`; return; }
      if (tok !== this._tok) return;
      this.rows = evs;
      this.moves = {}; this._movesFor = null;
      this.t0400 = null;
      if (this.onRows) this.onRows();                 // hook for the scanner subclass
      this.pokeMoves(true);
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

  visibleRows() {
    const s = this.state, f = s.filter.trim().toUpperCase();
    let rows = this.rows.filter((r) => (!s.inScopeOnly || r.in_scope) && (!f || r.ticker.includes(f)) && (s.session === 'all' || r.tau_session_segment === s.session));
    if (App.replay) rows = rows.filter((r) => this._crossed(r));             // Replay: an event that has not crossed yet is not listed at all
    const key = s.sortKey, dir = s.sortDir;
    const val = (r) => {
      switch (key) {
        case 'cross_ms': return r.tau_ms; case 'seg': return r.tau_session_segment || ''; case 'move_pct': return (this.moves[r.ticker] || {}).pct;
        case 'shares': return r.shs_shares_outstanding; case 'form': return r.flg_last_form || ''; case 'flags': return (r.spl_reverse_split_365d ? 2 : 0) + (r.flag_eth_dominant_t0 ? 1 : 0);
        default: return r[key];
      }
    };
    rows = [...rows].sort((a, b) => { const x = val(a), y = val(b); if (x == null && y == null) return 0; if (x == null) return 1; if (y == null) return -1; return (x < y ? -1 : x > y ? 1 : 0) * dir; });
    return rows;
  }

  render() {
    if (!this.tableWrap) return;
    const rows = this.visibleRows(), cur = (ctxOf(this) || {}).ticker, s = this.state;
    this.count.textContent = App.replay ? `${rows.length} crossed so far` : `${rows.length} of ${this.rows.length}`;   // Replay never reveals the total
    const head = COLS.map(([k, t]) => `<th data-k="${k}">${t}${s.sortKey === k ? (s.sortDir > 0 ? ' ▲' : ' ▼') : ''}</th>`).join('');
    const body = rows.map((r) => {
      const mv = this.moves[r.ticker], pct = mv && mv.pct != null ? `${mv.pct >= 0 ? '+' : ''}${mv.pct.toFixed(1)}%` : '–';
      // Replay: an event that has not crossed yet at the clock must not reveal when, at what price, or how big the day gets
      const rp = App.replay, crossed = r.tau_ms != null && (!rp || r.tau_ms <= App.clock.t);
      const cross = r.tau_ms == null ? '–' : crossed ? fmtClock(r.tau_ms, 0) : 'not yet';
      const det = crossed && r.tau_price != null ? r.tau_price.toFixed(2) : '–', lab = rp ? '·' : `+${Math.round(r.momentum_pct)}%`;
      const flags = [r.spl_reverse_split_365d ? 'RS' : '', r.flag_eth_dominant_t0 ? 'ETH' : '', r.in_scope ? '' : 'out', r.quotes_ingested ? '' : 'noQ'].filter(Boolean).join(' ');
      return `<tr data-t="${r.ticker}" class="${r.ticker === cur ? 'sel' : ''}${r.in_scope ? '' : ' out'}"><td><b>${r.ticker}</b></td><td>${lab}</td><td>${cross}</td><td>${SESS[r.tau_session_segment] || '–'}</td>
        <td>${det}</td><td class="${mv && mv.pct != null ? (mv.pct >= 0 ? 'pos' : 'neg') : ''}">${pct}</td><td>${r.shs_shares_outstanding ? fmtNum(r.shs_shares_outstanding, 0) : '–'}</td><td>${r.flg_last_form || '–'}</td><td class="dim">${flags}</td></tr>`;
    }).join('');
    const empty = !rows.length && App.replay ? '<div class="dim pad">No event has crossed yet at this clock.</div>' : '';
    const st = this.tableWrap.scrollTop;
    this.tableWrap.innerHTML = `<table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>${empty}`;
    this.tableWrap.scrollTop = st;
    this.tableWrap.querySelectorAll('th').forEach((th) => { th.onclick = () => { const k = th.dataset.k; if (s.sortKey === k) s.sortDir = -s.sortDir; else { s.sortKey = k; s.sortDir = (k === 'ticker' || k === 'seg' || k === 'form') ? 1 : -1; } this.saveState(); this.render(); }; });
    this.tableWrap.querySelectorAll('tbody tr').forEach((tr) => { tr.onclick = () => setCtx(this, { ticker: tr.dataset.t }); });
  }

  /** tau_ns is epoch ns (lossy in JS, fine to the second): show ET clock time. */
  crossText(ns) {
    const d = new Date(ns / 1e6);
    return d.toLocaleTimeString('en-GB', { timeZone: 'America/New_York', hour12: false });
  }
}
