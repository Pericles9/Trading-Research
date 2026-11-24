// Leaderboard: the names ranked live on the shared clock by % from the prior close, % since the alert, volume or trades in the
// last N minutes, or the day's volume so far. Tick tracks only; Replay reads the last completed second and lists only names
// whose alert the clock has reached (or your watchlist). Click a row to open that name in the linked chart.
import { fmtClock } from '../engine/format.js';
import { App } from './store.js';
import { MarketPanel, clockSec, colorOf, fmtPct, fmtVol, pctOf, watchControls } from './crossmarket.js';

const SORTS = [['pct', '% from prior close'], ['since', '% since alert'], ['vol', 'volume, last N min'], ['rate', 'trades per min, last N min'], ['dayvol', 'volume today'], ['age', 'newest alert']];
const ageText = (ms) => { const s = Math.max(0, Math.floor(ms / 1000)); return s >= 3600 ? `${Math.floor(s / 3600)}h${String(Math.floor((s % 3600) / 60)).padStart(2, '0')}` : `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; };

export class LeaderboardPanel extends MarketPanel {
  constructor() { super('leaderboard', 'Leaderboard'); Object.assign(this.state, { sortKey: 'pct', windowMin: 5, top: 50 }); this.minInterval = 250; }
  settingsSchema() {
    return [
      { key: 'source', label: 'Names', type: 'select', options: [['alerts', 'alerts so far'], ['watch', 'watchlist']], default: 'alerts' },
      { key: 'inScopeOnly', label: 'In-scope events only', type: 'bool', default: true },
      { key: 'sortKey', label: 'Rank by', type: 'select', options: SORTS, default: 'pct' },
      { key: 'windowMin', label: 'N minutes', type: 'select', options: [[1, '1'], [5, '5'], [15, '15'], [30, '30'], [60, '60']], default: 5 },
      { key: 'top', label: 'Rows', type: 'number', min: 5, max: 200, default: 50 },
    ];
  }
  toolbar(tools) {
    watchControls(this, tools);
    const rank = document.createElement('select'); rank.title = 'rank by'; for (const [v, t] of SORTS) rank.add(new Option(t, v)); rank.value = this.state.sortKey; rank.onchange = () => this.setSetting('sortKey', rank.value); this.rankSel = rank;
    const win = document.createElement('select'); win.title = 'N minutes for the volume / trades columns'; for (const n of [1, 5, 15, 30, 60]) win.add(new Option(`${n} min`, n)); win.value = this.state.windowMin; win.onchange = () => this.setSetting('windowMin', +win.value); this.winSel = win;
    tools.append(rank, win);
  }
  onSetting() { if (this.rankSel) this.rankSel.value = this.state.sortKey; if (this.winSel) this.winSel.value = this.state.windowMin; super.onSetting(); }

  build() {
    super.build();
    this.cvWrap.textContent = ''; this.cvWrap.classList.remove('mwrap'); this.cvWrap.classList.add('etable');            // a scrolling table, not a canvas
    this.cvWrap.addEventListener('pointerdown', () => { this._down = true; });                 // do not reshuffle rows under a click
    this._up = () => { if (this._down) { this._down = false; this.requestDraw(); } };
    window.addEventListener('pointerup', this._up);
  }
  onDispose() { window.removeEventListener('pointerup', this._up); super.onDispose(); }

  rowsNow() {
    const s = this.state, ts = this.tracks(), { sec, ms } = clockSec(), N = s.windowMin * 60;
    const out = this.universe().filter((r) => ts.has(r.ticker)).map((r) => {
      const price = ts.price(r.ticker, sec), pct = pctOf(r, price), alerted = r.tau_ms != null && r.tau_ms <= ms;
      const since = alerted && price != null && r.tau_price ? (price / r.tau_price - 1) * 100 : null;
      const vol = ts.cumVol(r.ticker, sec) - ts.cumVol(r.ticker, sec - N), cnt = ts.cumCnt(r.ticker, sec) - ts.cumCnt(r.ticker, sec - N);
      return { r, price, pct, since, vol, rate: cnt / s.windowMin, dayvol: ts.cumVol(r.ticker, sec), age: alerted ? ms - r.tau_ms : null };
    });
    const k = s.sortKey, val = (x) => (k === 'age' ? (x.age == null ? Infinity : x.age) : x[k] == null ? -Infinity : x[k]);
    out.sort((p, q) => (k === 'age' ? val(p) - val(q) : val(q) - val(p)));
    return out.slice(0, s.top);
  }

  draw() {
    if (!this.cv || !this.cvWrap || this._down) return;
    this._last = performance.now();
    if (!this.date) return;
    const rows = this.rowsNow(), N = this.state.windowMin, uni = this.universe().length;
    if (this.prog && !this.prog.textContent) this.prog.textContent = '';
    const head = ['#', 'Ticker', 'Price', '% prior close', '% since alert', `Vol ${N}m`, `Trades/min ${N}m`, 'Vol today', 'Alert', 'Age'];
    const keyCol = { pct: 3, since: 4, vol: 5, rate: 6, dayvol: 7, age: 9 }[this.state.sortKey];
    const cls = (x) => (x == null ? '' : x >= 0 ? 'pos' : 'neg'), cur = this.current();
    const body = rows.map((x, i) => {
      const r = x.r;
      return `<tr data-t="${r.ticker}" class="${r.ticker === cur ? 'sel' : ''}${r.in_scope ? '' : ' out'}"><td class="dim">${i + 1}</td><td><b style="color:${colorOf(r.ticker)}">${r.ticker}</b></td>
        <td>${x.price == null ? '–' : x.price.toFixed(x.price >= 100 ? 2 : 3)}</td><td class="${cls(x.pct)}">${fmtPct(x.pct)}</td><td class="${cls(x.since)}">${fmtPct(x.since)}</td>
        <td>${fmtVol(x.vol)}</td><td>${x.rate >= 10 ? x.rate.toFixed(0) : x.rate.toFixed(1)}</td><td>${fmtVol(x.dayvol)}</td>
        <td>${r.tau_ms != null && (!App.replay || x.age != null) ? fmtClock(r.tau_ms, 0) : '–'}</td><td class="dim">${x.age == null ? '' : ageText(x.age)}</td></tr>`;
    }).join('');
    const empty = !rows.length ? `<div class="dim pad">${this.source() === 'watch' ? 'Watchlist is empty: type a ticker above, press + in the event list, or All events.' : (App.replay ? 'No alert yet at this clock. Press play, or A to jump to the first alert.' : 'No events match.')}</div>` : '';
    const st = this.cvWrap.scrollTop;
    this.cvWrap.innerHTML = `<table><thead><tr>${head.map((h, i) => `<th>${h}${i === keyCol ? (this.state.sortKey === 'age' ? ' ▲' : ' ▼') : ''}</th>`).join('')}</tr></thead><tbody>${body}</tbody></table>${empty}`;
    this.cvWrap.scrollTop = st;
    this.cvWrap.querySelectorAll('tbody tr').forEach((tr) => { tr.onclick = () => this.open(tr.dataset.t); });
    if (this.prog) this.prog.title = `${uni} name${uni === 1 ? '' : 's'}`;
    this._n = rows.length; this._uni = uni;
  }
}
