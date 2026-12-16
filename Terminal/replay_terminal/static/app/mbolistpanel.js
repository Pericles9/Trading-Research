// MBO events: every event-day whose Nasdaq order-by-order (MBO) file was bought, across ALL dates (the Events panel lists one date at a time).
// Click a row (or move with Up / Down) to open it in the linked chart(s). It lists what was bought, never how the day goes: in Replay the
// "+%" label (which embeds the day's high) is hidden, like in the Events panel. 2025 rows appear only when the sealed-2025 setting shows them.
import { Panel } from './panel.js';
import { App, bus, ctxOf, j, setCtx } from './store.js';

const COLS = [['ticker', 'Ticker'], ['date', 'Date'], ['momentum_pct', '+% (label)'], ['seg', 'Sess'], ['records', 'MBO msgs'], ['mb', 'MB'], ['cost_usd', 'Cost $']];
const SESS = { premarket: 'pre', rth: 'rth', post: 'post' };
const fmtN = (n) => (n == null ? '–' : n >= 1e6 ? `${(n / 1e6).toFixed(2)}M` : n >= 1e3 ? `${(n / 1e3).toFixed(1)}K` : String(n));

export class MboListPanel extends Panel {
  constructor() { super('mbolist', 'MBO events'); this.state = { ...this.state, filter: '', year: 'all', seg: 'all', sortKey: 'date', sortDir: -1 }; this.rows = []; this.meta = null; }
  build() {
    const tools = document.createElement('div'); tools.className = 'etools';
    this.filterInput = Object.assign(document.createElement('input'), { placeholder: 'filter ticker…', size: 11, spellcheck: false });
    this.filterInput.value = this.state.filter; this.filterInput.oninput = () => { this.state.filter = this.filterInput.value; this.saveState(); this.render(); };
    this.yearSel = document.createElement('select'); this.yearSel.title = 'year';
    this.segSel = document.createElement('select'); this.segSel.title = 'session of the +30% crossing';
    for (const [v, t] of [['all', 'all sessions'], ['premarket', 'premarket'], ['rth', 'regular'], ['post', 'after hours']]) this.segSel.add(new Option(t, v));
    this.segSel.value = this.state.seg; this.segSel.onchange = () => { this.state.seg = this.segSel.value; this.saveState(); this.render(); };
    this.yearSel.onchange = () => { this.state.year = this.yearSel.value; this.saveState(); this.render(); };
    const refresh = Object.assign(document.createElement('button'), { textContent: '↻', title: 'reload the list (after buying more MBO days)' }); refresh.onclick = () => this.load();
    this.count = document.createElement('span'); this.count.className = 'dim small';
    tools.append(this.filterInput, this.yearSel, this.segSel, refresh, this.count);
    this.sum = document.createElement('div'); this.sum.className = 'dim small'; this.sum.style.padding = '2px 8px';
    this.tableWrap = document.createElement('div'); this.tableWrap.className = 'etable'; this.tableWrap.tabIndex = 0;
    this.tableWrap.addEventListener('keydown', (e) => {
      if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
      e.preventDefault(); const rows = this.visible(), c = ctxOf(this) || {};
      let i = rows.findIndex((r) => r.ticker === c.ticker && r.date === c.date); i = i < 0 ? 0 : Math.min(rows.length - 1, Math.max(0, i + (e.key === 'ArrowDown' ? 1 : -1)));
      if (rows[i]) setCtx(this, { ticker: rows[i].ticker, date: rows[i].date });
    });
    this.body.append(tools, this.sum, this.tableWrap);
    this.offSealed = bus.on('sealed-changed', () => this.load());
    this.offCtx = bus.on('ctx', () => this.markSelected());
    this.offMode = bus.on('mode', () => this.render());
    this.load();
  }
  onDispose() { this.offSealed && this.offSealed(); this.offCtx && this.offCtx(); this.offMode && this.offMode(); }
  onContext() { this.markSelected(); }

  async load() {
    try { this.meta = await j('/api/mbo/events'); this.rows = this.meta.events; }
    catch (e) { this.rows = []; this.meta = null; this.tableWrap.innerHTML = '<div class="dim pad">Could not load the MBO list.</div>'; return; }
    const years = [...new Set(this.rows.map((r) => r.year))].sort();
    this.yearSel.replaceChildren(new Option('all years', 'all'), ...years.map((y) => new Option(String(y), String(y))));
    this.yearSel.value = years.map(String).includes(this.state.year) ? this.state.year : 'all';
    this.render();
  }
  visible() {
    const s = this.state, f = s.filter.trim().toUpperCase();
    let rows = this.rows.filter((r) => (!f || r.ticker.includes(f)) && (s.year === 'all' || String(r.year) === s.year) && (s.seg === 'all' || r.seg === s.seg));
    const k = s.sortKey, dir = s.sortDir, val = (r) => (k === 'mb' ? (r.file_bytes == null ? null : r.file_bytes / 1e6) : r[k]);
    rows = [...rows].sort((a, b) => { const x = val(a), y = val(b); if (x == null && y == null) return 0; if (x == null) return 1; if (y == null) return -1; return (x < y ? -1 : x > y ? 1 : 0) * dir || (a.ticker < b.ticker ? -1 : 1); });
    return rows;
  }
  markSelected() {
    if (!this.tableWrap) return;
    const c = ctxOf(this) || {};
    this.tableWrap.querySelectorAll('tbody tr').forEach((tr) => {
      const on = tr.dataset.t === c.ticker && tr.dataset.d === c.date; tr.classList.toggle('sel', on);
      if (on && !this._noScroll) tr.scrollIntoView({ block: 'nearest' });
    });
  }
  render() {
    if (!this.tableWrap) return;
    const rows = this.visible(), s = this.state, m = this.meta, rp = App.replay;
    this.count.textContent = `${rows.length} of ${this.rows.length}`;
    this.sum.textContent = m ? `${m.n} bought event-days · ${fmtN(m.total_records)} messages · $${m.total_cost_usd.toFixed(2)} spent${m.n_hidden_sealed ? ` · ${m.n_hidden_sealed} sealed 2025 hidden` : ''}` : '';
    const head = COLS.map(([k, t]) => `<th data-k="${k}">${t}${s.sortKey === k ? (s.sortDir > 0 ? ' ▲' : ' ▼') : ''}</th>`).join('');
    const c = ctxOf(this) || {};
    const body = rows.map((r) => `<tr data-t="${r.ticker}" data-d="${r.date}" class="${r.ticker === c.ticker && r.date === c.date ? 'sel' : ''}${r.in_scope === false ? ' out' : ''}"><td><b>${r.ticker}</b></td><td>${r.date}</td>`
      + `<td>${rp ? '·' : r.momentum_pct == null ? '–' : '+' + Math.round(r.momentum_pct) + '%'}</td><td>${SESS[r.seg] || '–'}</td><td>${fmtN(r.records)}</td>`
      + `<td>${r.file_bytes == null ? '–' : (r.file_bytes / 1e6).toFixed(r.file_bytes < 1e7 ? 2 : 1)}</td><td>${r.cost_usd == null ? '–' : r.cost_usd.toFixed(4)}</td></tr>`).join('');
    const st = this.tableWrap.scrollTop;
    this.tableWrap.innerHTML = `<table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>${rows.length ? '' : '<div class="dim pad">No MBO event-days match.</div>'}`;
    this.tableWrap.scrollTop = st;
    this.tableWrap.querySelectorAll('th').forEach((th) => { th.onclick = () => { const k = th.dataset.k; if (s.sortKey === k) s.sortDir = -s.sortDir; else { s.sortKey = k; s.sortDir = (k === 'ticker' || k === 'seg') ? 1 : -1; } this.saveState(); this.render(); }; });
    this.tableWrap.querySelectorAll('tbody tr').forEach((tr) => { tr.onclick = () => { this._noScroll = true; setCtx(this, { ticker: tr.dataset.t, date: tr.dataset.d }); this._noScroll = false; this.tableWrap.focus(); }; });
  }
}
