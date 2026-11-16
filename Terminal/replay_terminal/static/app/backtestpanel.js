// Backtest panel: pick a strategy (strategies/*.py), set its parameters and the engine's settings, and run it on the linked chart's event. The trades are drawn on the chart
// (entry / exit arrows, holding bands, hover cards) and listed here with the summary. With "Follow the Replay clock" the strategy is re-run as of the clock, so you see what it
// would have done up to now and nothing after: the same causal engine, cut at the clock (the load-time self-test proves the cut run equals the full run).
import { fmtClock } from '../engine/format.js';
import { Panel } from './panel.js';
import { App, bus, ctxOf, panelsOfType } from './store.js';

const mk = (tag, props, ...kids) => { const e = Object.assign(document.createElement(tag), props || {}); for (const k of kids) e.append(k); return e; };
const sgn = (v, d = 1) => (v == null || !Number.isFinite(v) ? '–' : `${v >= 0 ? '+' : ''}${v.toFixed(d)}`);
const cls = (v) => (v == null ? '' : v > 0 ? 'pos' : v < 0 ? 'neg' : '');
const usd = (v) => (v == null ? '–' : `${v >= 0 ? '+' : '-'}$${Math.abs(v).toFixed(2)}`);
const FILL_LABEL = { touch: 'at the touch: ask in, bid out (default)', next_print: 'the next print after the order', eff_spread: 'mid ± half the trailing effective spread' };
const SESSION_LABEL = { rth: 'regular hours (09:30-16:00)', all: 'all day (04:00-20:00)', pre: 'pre-market', post: 'after-hours' };

export class BacktestPanel extends Panel {
  constructor() {
    super('backtest', 'Backtest');
    Object.assign(this.state, { strategy: null, params: {}, settings: {}, follow: false });
    this.meta = null; this.result = null; this._seq = 0; this._busy = false; this._again = false; this._lastRun = 0; this._liveTimer = null;
  }

  build() {
    const b = this.body; b.classList.add('btp');
    this.top = mk('div', { className: 'btrow' });
    this.sel = mk('select', { title: 'the strategy (strategies/*.py; python -m Terminal.replay_terminal.backtest new my_id writes a starting point)' });
    this.sel.onchange = () => { this.state.strategy = this.sel.value; this.saveState(); this.drawForm(); };
    this.runBtn = mk('button', { className: 'addind', textContent: '▶ Run', title: 'run on the linked chart\'s event (hindsight: the whole day)' });
    this.runBtn.onclick = () => this.run({ clock: null });
    const fl = mk('label', { className: 'dim small', title: 'in Replay, re-run as of the clock: what the strategy would have done by now, and nothing after' });
    this.followCb = mk('input', { type: 'checkbox', checked: !!this.state.follow });
    this.followCb.onchange = () => { this.state.follow = this.followCb.checked; this.saveState(); if (this.state.follow) this._live(true); else if (this.result && this.result.clock_ms != null) this.run({ clock: null }); };
    fl.append(this.followCb, ' follow the Replay clock');
    this.status = mk('span', { className: 'dim small', textContent: '' });
    this.top.append(this.sel, this.runBtn, fl, this.status);
    this.banner = mk('div', { className: 'btbanner', textContent: 'Research tool, long only. Fills are at the touch after the order latency (the spread is crossed both ways); depth, queue position and partial fills are not modelled, so costs are a lower bound (D11). A backtest here does not reopen D24 / D25. 2025 is sealed (D40).' });
    this.form = mk('div', { className: 'btform' });
    this.res = mk('div', { className: 'btres' });
    b.append(this.top, this.banner, this.form, this.res);
    this.offClock = App.clock.on((kind, c, extra) => { if (this.state.follow && App.replay && App.clock.t != null) this._live(kind === 'set' && !!(extra && extra.jump)); });
    this.offMode = bus.on('mode', () => { if (this.state.follow && this.result) { if (App.replay) this._live(true); else this.run({ clock: null }); } });
    this.load();
  }
  onDispose() { this.offClock && this.offClock(); this.offMode && this.offMode(); clearTimeout(this._liveTimer); }

  async load() {
    this.status.textContent = 'loading strategies (the first time, the indicators are checked too: up to a minute)…';
    try { this.meta = await (await fetch('/api/strategies')).json(); } catch (e) { this.status.textContent = `could not load strategies: ${e.message}`; return; }
    this.status.textContent = this.ctx() ? '' : 'open an event in the linked chart';
    this.sel.textContent = '';
    for (const s of this.meta.strategies) this.sel.add(new Option(`${s.category ? s.category + ' · ' : ''}${s.name}`, s.id));
    if (!this.meta.strategies.length) this.sel.add(new Option('(no strategy is offered: see below)', ''));
    if (!this.meta.strategies.some((s) => s.id === this.state.strategy)) this.state.strategy = (this.meta.strategies[0] || {}).id || null;
    this.sel.value = this.state.strategy || '';
    this.drawForm();
    this.drawResult();
  }

  spec() { return this.meta && this.meta.strategies.find((s) => s.id === this.state.strategy); }
  ctx() { const c = ctxOf(this); return c && c.ticker && c.date ? c : null; }
  onContext() {
    this.result = null; this.drawResult();
    bus.emit('bt-trades', { ticker: null, date: null, label: '', trades: [] });
    this.status.textContent = this.ctx() ? '' : 'open an event in the linked chart';
  }

  // ------------------------------------------------------------------ parameters and engine settings
  paramInput(q, cur, set) {
    if (q.kind === 'select') { const i = mk('select'); for (const [v, t] of q.options) i.add(new Option(t, v)); i.value = String(cur); i.onchange = () => set(i.value); return i; }
    if (q.kind === 'bool') { const i = mk('input', { type: 'checkbox', checked: !!cur }); i.onchange = () => set(i.checked); return i; }
    const i = mk('input', { type: 'number', value: cur, min: q.min ?? '', max: q.max ?? '', step: q.kind === 'int' ? 1 : (q.step ?? 'any'), style: 'width:90px' });
    i.onchange = () => { let v = +i.value; if (!Number.isFinite(v)) v = q.default; if (q.min != null) v = Math.max(q.min, v); if (q.max != null) v = Math.min(q.max, v); if (q.kind === 'int') v = Math.round(v); i.value = v; set(v); };
    return i;
  }
  drawForm() {
    const f = this.form; f.textContent = '';
    const s = this.spec();
    if (!this.meta) return;
    if (!s) {
      for (const [k, m] of Object.entries(this.meta.errors || {})) f.append(mk('div', { className: 'warnbox', textContent: `strategies/${k.split(':')[0]}.py${k.includes(':') ? ` · ${k.split(':')[1]}` : ''}\n${m.split('\n').slice(0, 8).join('\n')}` }));
      return;
    }
    if (s.doc) f.append(mk('div', { className: 'dim small', style: 'padding:2px 0 4px', textContent: s.doc }));
    if (s.anchors && s.anchors.length) f.append(mk('div', { className: 'dim small', textContent: `Anchors: ${s.anchors.join(', ')} (D5: a session / day anchor is named, never implicit)` }));
    const saved = (this.state.params[s.id] = this.state.params[s.id] || {});
    const pd = mk('details', { open: true, className: 'btdet' }, mk('summary', { textContent: `Parameters (${s.params.length})` }));
    for (const q of s.params) {
      const l = mk('label', { className: 'setrow', title: q.doc || '' }, mk('span', { textContent: q.label }));
      l.append(this.paramInput(q, saved[q.key] ?? q.default, (v) => { saved[q.key] = v; this.saveState(); }));
      pd.append(l);
    }
    f.append(pd);
    const d = this.meta.defaults, ov = this.state.settings, st = (k) => ov[k] ?? s.settings[k] ?? d[k];
    const ed = mk('details', { className: 'btdet' }, mk('summary', { textContent: 'Engine settings (latency, fills, session)' }));
    const row = (label, node, title) => { ed.append(mk('label', { className: 'setrow', title: title || '' }, mk('span', { textContent: label }), node)); };
    const num = (k, w = 90, min = 0) => { const i = mk('input', { type: 'number', value: st(k), min, step: 'any', style: `width:${w}px` }); i.onchange = () => { ov[k] = Math.max(min, +i.value || 0); this.saveState(); }; return i; };
    const sel = (k, opts, label) => { const i = mk('select'); for (const o of opts) i.add(new Option(label ? label[o] : o, o)); i.value = st(k); i.onchange = () => { ov[k] = i.value; this.saveState(); }; return i; };
    row('Signal lag (ms)', num('signal_lag_ms'), 'indicators see data stamped at least this long before the decision (the pipeline latency: every feature is lagged)');
    row('Order latency (ms)', num('order_latency_ms'), 'from the decision to the order reaching the market; fills use the quote in force then');
    row('Decision step (s)', sel('step_s', ['1', '2', '5', '10', '30', '60']), 'the decision grid: strategies see the world every this many seconds (stops, targets and trailing stops are checked on every quote regardless)');
    ed.querySelector('select').onchange = (ev) => { ov.step_s = +ev.target.value; this.saveState(); };
    row('Fills', sel('fill_model', this.meta.fill_models, FILL_LABEL));
    row('Trade during', sel('session', this.meta.sessions, SESSION_LABEL));
    ed.append(mk('div', { className: 'dim small', textContent: `Cost stack of record: ${d.round_trip_bp} bp / ${d.round_trip_cents} ¢ round trip (${this.meta.cost_stack.source}); shown beside what the fills actually paid, never mixed with it.` }));
    f.append(ed);
  }

  // ------------------------------------------------------------------ run
  async run({ clock = null } = {}) {
    const c = this.ctx(), s = this.spec();
    if (!c) { this.status.textContent = 'open an event in the linked chart first'; return; }
    if (!s) return;
    const seq = ++this._seq; this._busy = true; this.runBtn.disabled = true; this._lastRun = performance.now();
    this.status.textContent = clock == null ? 'running…' : `running as of ${fmtClock(clock, 0)} ET…`;
    const chart = panelsOfType('chart')[0], cx = chart ? chart.state.hideCodes || [] : [];
    const body = { strategy: s.id, params: this.state.params[s.id] || {}, settings: this.state.settings, ticker: c.ticker, date: c.date, clock, cx };
    try {
      const r = await fetch('/api/backtest/event', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
      const j = await r.json().catch(() => ({ error: `HTTP ${r.status}` }));
      if (seq !== this._seq) return;
      if (!r.ok) { this.result = null; this.status.textContent = ''; this.drawResult(j.error || `error ${r.status}`); bus.emit('bt-trades', { ticker: c.ticker, date: c.date, label: '', trades: [] }); return; }
      this.result = j; this.status.textContent = `${j.trades.length} trade${j.trades.length === 1 ? '' : 's'} · ${Math.round(j.compute_ms)} ms${clock != null ? ` · as of ${fmtClock(clock, 0)} ET` : ''}`;
      this.drawResult();
      bus.emit('bt-trades', { ticker: c.ticker, date: c.date, label: `${s.name}${clock != null ? '' : ''}`, trades: j.trades });
    } catch (e) { if (seq === this._seq) { this.status.textContent = ''; this.drawResult(String(e.message || e)); } }
    finally { if (seq === this._seq) { this._busy = false; this.runBtn.disabled = false; if (this._again) { this._again = false; this._live(true); } } }
  }
  _live(force) {
    if (!this.state.follow || !App.replay || App.clock.t == null) return;
    if (this._busy) { this._again = true; return; }
    const wait = 1500 - (performance.now() - this._lastRun);
    if (!force && wait > 0) { if (!this._liveTimer) this._liveTimer = setTimeout(() => { this._liveTimer = null; this._live(true); }, wait); return; }
    this.run({ clock: App.clock.t });
  }

  // ------------------------------------------------------------------ results
  drawResult(error) {
    const r = this.res; r.textContent = '';
    if (error) { r.append(mk('div', { className: 'warnbox', textContent: error })); return; }
    const j = this.result;
    if (!j) { r.append(mk('div', { className: 'dim small', style: 'padding:6px 2px', textContent: 'Pick a strategy and press Run. The trades appear on the chart and here.' })); return; }
    const s = j.summary || {}, nb = s.net_bp || {}, nc = s.net_cents || {}, ns = s.net_stack_bp || {}, w = s.win_rate, pf = s.profit_factor;
    const box = mk('div', { className: 'btsum' });
    const kv = (k, v, c) => mk('div', { className: 'kv' }, mk('span', { className: 'k', textContent: k }), mk('span', { className: `v ${c || ''}`, textContent: v }));
    box.append(kv('trades', `${s.n || 0}${s.n_open ? ` (${s.n_open} open)` : ''}`),
      kv('mean net', `${sgn(nb.mean)} bp (${sgn(nc.mean, 2)} ¢)`, cls(nb.mean)), kv('median net', `${sgn(nb.median)} bp`, cls(nb.median)),
      kv('stack of record', `${sgn(ns.mean)} bp`, cls(ns.mean)),
      kv('win rate', w ? `${(100 * w.share).toFixed(0)}% of ${w.n}${w.ci95 ? ` [${(100 * w.ci95[0]).toFixed(0)}–${(100 * w.ci95[1]).toFixed(0)}]` : ''}` : '–'),
      kv('P&L', usd(s.total_pnl_usd), cls(s.total_pnl_usd)), kv('profit factor', pf && pf.value != null ? pf.value.toFixed(2) : '–'), kv('max drawdown', usd(s.max_drawdown_usd), cls(s.max_drawdown_usd)));
    r.append(box);
    r.append(mk('div', { className: 'dim small', textContent: `${j.n_grid.toLocaleString()} decision points; skipped entries: ${Object.entries(j.diag).filter(([k, v]) => k !== 'candidates' && v).map(([k, v]) => `${k.replace(/_/g, ' ')} ${v}`).join(', ') || 'none'} (of ${j.diag.candidates} candidates). Settings: lag ${j.settings.signal_lag_ms} ms, order ${j.settings.order_latency_ms} ms, ${j.settings.fill_model} fills, step ${j.settings.step_s} s.` }));
    if (!j.trades.length) { r.append(mk('div', { className: 'dim small', style: 'padding:6px 2px', textContent: 'No trades: the strategy never entered with these parameters (or every entry was skipped, above).' })); return; }
    const t = mk('table', { className: 'bttable' });
    t.append(mk('tr', {}, ...['#', 'bought', 'px', 'sold', 'px', 'why', 'held s', 'gross bp', 'net bp', 'stack bp', 'net ¢', 'P&L'].map((h) => mk('th', { textContent: h }))));
    for (const tr of j.trades) {
      const open = tr.status !== 'closed', row = mk('tr', { className: open ? 'open' : '' });
      const cell = (txt, c, title) => row.append(mk('td', { textContent: txt, className: c || '', title: title || '' }));
      cell(String(tr.i)); cell(fmtClock(tr.entry_t, 1)); cell(tr.entry_px.toFixed(tr.entry_px < 1 ? 4 : 2), '', `ask ${tr.entry_ask}, bid ${tr.entry_bid}${tr.entry_stale_ms ? `, quote ${Math.round(tr.entry_stale_ms)} ms old` : ''}`);
      cell(open ? 'open' : fmtClock(tr.exit_t, 1)); cell(open ? (tr.mark_px ?? 0).toFixed(2) : tr.exit_px.toFixed(tr.exit_px < 1 ? 4 : 2)); cell(open ? (tr.exit_pending || '') : tr.exit_reason + (tr.spans_halt ? ' ⏸' : ''), '', tr.spans_halt ? 'spans a trading halt' : '');
      cell(tr.hold_s.toFixed(1)); cell(sgn(tr.gross_bp, 0), cls(tr.gross_bp)); cell(sgn(tr.net_bp, 0), cls(tr.net_bp)); cell(sgn(tr.net_stack_bp, 0), cls(tr.net_stack_bp)); cell(sgn(tr.net_cents, 1), cls(tr.net_cents)); cell(usd(tr.pnl_usd), cls(tr.pnl_usd));
      row.onclick = () => {
        for (const x of t.querySelectorAll('tr.sel')) x.classList.remove('sel');
        row.classList.add('sel');
        bus.emit('bt-focus', { ticker: j.ticker, date: j.date, t_ms: tr.entry_t, i: tr.i });
        if (App.replay && App.clock.t != null) App.clock.set(Math.max(0, tr.entry_t - 20000), { jump: true });
      };
      t.append(row);
    }
    r.append(mk('div', { className: 'bttwrap' }, t));
  }
}
