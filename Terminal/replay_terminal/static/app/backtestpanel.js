// Backtest panel: pick a strategy (strategies/*.py), set its parameters and the engine's settings, and run it on the linked chart's event. The trades are drawn on the chart
// (entry / exit arrows, holding bands, hover cards) and listed here with the summary. With "Follow the Replay clock" the strategy is re-run as of the clock, so you see what it
// would have done up to now and nothing after: the same causal engine, cut at the clock (the load-time self-test proves the cut run equals the full run).
import { fmtClock } from '../engine/format.js';
import { openStrategyDocs } from './btdocs.js';
import { Panel } from './panel.js';
import { icon, label as withIcon, svg, button as iconBtn } from './icons.js';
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
    this.runBtn = mk('button', { className: 'addind', title: 'run on the linked chart\'s event (hindsight: the whole day)' }, withIcon('play', 'Run'));
    this.runBtn.onclick = () => this.run({ clock: null });
    const fl = mk('label', { className: 'dim small', title: 'in Replay, re-run as of the clock: what the strategy would have done by now, and nothing after' });
    this.followCb = mk('input', { type: 'checkbox', checked: !!this.state.follow });
    this.followCb.onchange = () => { this.state.follow = this.followCb.checked; this.saveState(); if (this.state.follow) this._live(true); else if (this.result && this.result.clock_ms != null) this.run({ clock: null }); };
    fl.append(this.followCb, ' follow the Replay clock');
    this.status = mk('span', { className: 'dim small', textContent: '' });
    const docBtn = iconBtn(mk('button', { className: 'addind', title: 'documentation: the strategy contract, how a trade happens, what the numbers mean, examples' }), 'docs', 'Docs ?');
    docBtn.onclick = () => openStrategyDocs({ tab: 'guide' });
    const libBtn = mk('button', { className: 'addind libLink', title: 'the strategy library: this strategy\'s saved runs, your notes and log, and every other strategy\'s latest result (opens in a new tab)' }, withIcon('library', 'Library'), icon('external', 'after'));
    libBtn.onclick = () => { const sid = this.sel.value || this.state.strategy; window.open(sid ? `/backtest#library/${sid}` : '/backtest#library', '_blank'); };       // this strategy's page; the overview before the list has loaded
    this.top.append(this.sel, this.runBtn, fl, libBtn, docBtn, this.status);
    this.banner = mk('div', { className: 'btbanner', textContent: 'Research tool, long only. Fills are at the touch after the order latency (the spread is crossed both ways); depth, queue position and partial fills are not modelled, so costs are a lower bound (D11). A backtest here does not reopen D24 / D25. 2025 is sealed (D40).' });
    this.form = mk('div', { className: 'btform' });
    this.res = mk('div', { className: 'btres' });
    this.batch = mk('details', { className: 'btbatch' });
    b.append(this.top, this.banner, this.form, this.batch, this.res);
    this.drawBatch();
    this.offClock = App.clock.on((kind, c, extra) => { if (this.state.follow && App.replay && App.clock.t != null) this._live(kind === 'set' && !!(extra && extra.jump)); });
    this.offMode = bus.on('mode', () => { if (this.state.follow && this.result) { if (App.replay) this._live(true); else this.run({ clock: null }); } });
    this.load();
  }
  onDispose() { this.offClock && this.offClock(); this.offMode && this.offMode(); clearTimeout(this._liveTimer); clearTimeout(this._poll); }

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

  // ------------------------------------------------------------------ batch: the same strategy and settings on many events, in worker processes; the results open on their own page
  batchSpec() {
    const b = this.state.batch;
    if (b.kind === 'dev') return { kind: 'dev' };
    if (b.kind === 'list') return { kind: 'list', events: (b.list || '').split(/[\s,;]+/).filter(Boolean) };
    const f = b.f;
    return { kind: 'filter', date_from: f.date_from || null, date_to: f.date_to || null, min_momentum: f.min_momentum || null, max_momentum: f.max_momentum || null, segments: f.segments || [], sample: f.sample ? +f.sample : null, seed: 42, exclude_eth_dominant: !!f.eth };
  }
  drawBatch() {
    const d = this.batch; d.textContent = '';
    const b = (this.state.batch = this.state.batch || { kind: 'dev', list: '', f: { segments: [] }, workers: '', label: '', frozen: false });
    b.f = b.f || { segments: [] };
    d.append(mk('summary', { textContent: 'Batch: run on many events' }));
    const row = (label, node, title) => d.append(mk('label', { className: 'setrow', title: title || '' }, mk('span', { textContent: label }), node));
    const kind = mk('select');
    for (const [v, t] of [['dev', 'Dev sample v3 (50 events, seed 42)'], ['list', 'A list of events'], ['filter', 'A filter on the catalog (full tier)']]) kind.add(new Option(t, v));
    kind.value = b.kind; kind.onchange = () => { b.kind = kind.value; this.saveState(); this.drawBatch(); };
    row('Events', kind, 'all development runs on the dev sample; a filter is a full-tier run and needs a finished dev run of this configuration plus the freeze');
    const inp = (key, ph, w = 100, type = 'text') => { const i = mk('input', { type, value: b.f[key] ?? '', placeholder: ph, style: `width:${w}px` }); i.onchange = () => { b.f[key] = i.value; this.saveState(); this.checkSet(); }; return i; };
    if (b.kind === 'list') {
      const ta = mk('textarea', { value: b.list || '', placeholder: 'TICKER:YYYY-MM-DD, one per line or comma separated', spellcheck: false });
      ta.onchange = () => { b.list = ta.value; this.saveState(); this.checkSet(); };
      d.append(ta);
      d.append(mk('button', { className: 'addind', textContent: "+ the chart's event", onclick: () => { const c = this.ctx(); if (!c) return; ta.value = `${ta.value.trim()}${ta.value.trim() ? '\n' : ''}${c.ticker}:${c.date}`; ta.onchange(); } }));
    } else if (b.kind === 'filter') {
      row('Dates', mk('span', {}, inp('date_from', 'from YYYY-MM-DD', 110), ' – ', inp('date_to', 'to YYYY-MM-DD', 110)), '2025 is sealed: a filter never reaches it');
      row('Momentum %', mk('span', {}, inp('min_momentum', 'min', 60, 'number'), ' – ', inp('max_momentum', 'max', 60, 'number')));
      const seg = mk('span');
      for (const sname of ['premarket', 'rth', 'post', 'none']) {
        const cb = mk('input', { type: 'checkbox', checked: (b.f.segments || []).includes(sname) });
        cb.onchange = () => { b.f.segments = ['premarket', 'rth', 'post', 'none'].filter((x) => (x === sname ? cb.checked : (b.f.segments || []).includes(x))); this.saveState(); this.checkSet(); };
        seg.append(mk('label', { className: 'dim small', style: 'margin-right:8px' }, cb, ` ${sname}`));
      }
      row('+30% crossing in', seg, 'the session of the first +30% crossing; none ticked = all');
      row('Random sample', inp('sample', 'all', 70, 'number'), 'n events, seed 42 (deterministic); empty = every event the filter keeps');
      const eth = mk('input', { type: 'checkbox', checked: !!b.f.eth }); eth.onchange = () => { b.f.eth = eth.checked; this.saveState(); this.checkSet(); };
      row('Skip ETH-dominant', eth, 'drop events whose T=0 ticks are mostly outside the regular session');
    }
    this.setBox = mk('div', { className: 'bset dim small', textContent: 'counting…' }); d.append(this.setBox);
    const wk = mk('input', { type: 'number', min: 0, max: 8, value: b.workers, placeholder: 'auto', style: 'width:70px' }); wk.onchange = () => { b.workers = wk.value; this.saveState(); };
    row('Worker processes', wk, '0 runs inside the server process (slow, but no extra memory); auto = up to 4');
    const lb = mk('input', { type: 'text', value: b.label || '', placeholder: 'optional note', style: 'width:180px' }); lb.onchange = () => { b.label = lb.value; this.saveState(); };
    row('Label', lb, "a note shown in the runs list; not part of the run's hash");
    const cr = mk('input', { type: 'number', min: 0, max: 1000, value: b.control || '', placeholder: 'off', style: 'width:70px' }); cr.onchange = () => { b.control = cr.value; this.saveState(); };
    row('Random-entry control', cr, 'replicates (10-1000; 0 = off): the same exits and costs, the same number of entries per event, entry times drawn at random. The negative control: does the strategy beat entering at random?');
    this.drawSweep(d, row);
    this.frozenRow = mk('label', { className: 'setrow', hidden: true, title: 'the configuration (strategy source, parameters, settings) is committed and will not change before this run' });
    const fz = mk('input', { type: 'checkbox', checked: !!b.frozen }); fz.onchange = () => { b.frozen = fz.checked; this.saveState(); };
    this.frozenRow.append(mk('span', { textContent: 'Config is frozen' }), fz);
    d.append(this.frozenRow);
    this.batchBtn = mk('button', { className: 'addind', onclick: () => this.startBatch() }, withIcon('play', 'Run batch'));
    this.gridBtn = mk('button', { className: 'addind', title: 'every combination of the two axes above, everything else equal', onclick: () => this.startGrid() }, withIcon('play', 'Run grid'));
    this.sweepBtn = mk('button', { className: 'addind', title: 'one run per value above, everything else equal', onclick: () => this.startSweep() }, withIcon('play', 'Run sweep'));
    this.cancelBtn = iconBtn(mk('button', { className: 'addind', hidden: true, onclick: () => this.cancelBatch() }), 'stop', 'Cancel', 'cancel the running batch (finished events are kept)');
    d.append(mk('div', { className: 'btrow' }, this.batchBtn, this.sweepBtn, this.gridBtn, this.cancelBtn, mk('a', { href: '/backtest', target: '_blank', className: 'small' }, 'Results page', icon('external', 'after')), mk('a', { href: '/backtest#library', target: '_blank', className: 'small', style: 'margin-left:10px' }, 'Strategy library', icon('external', 'after'))));
    this.jobBox = mk('div', { className: 'small btjob' }); d.append(this.jobBox);
    d.open = !!b.open; d.ontoggle = () => { b.open = d.open; this.saveState(); };
    this.checkSet();
    if (b.jobId && !this._poll) this.poll(b.jobId);
  }
  async checkSet() {
    const tok = (this._setTok = (this._setTok || 0) + 1), box = this.setBox; if (!box) return;
    box.className = 'bset dim small'; box.textContent = 'counting…';
    let r, j;
    try { r = await fetch('/api/backtest/events', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(this.batchSpec()) }); j = await r.json(); } catch (e) { return; }
    if (tok !== this._setTok) return;
    box.textContent = '';
    if (!r.ok) { box.className = 'bset small'; box.style.color = '#e59a96'; box.textContent = j.detail ? `${j.error}: ${j.detail}` : j.error; this.frozenRow.hidden = true; this._set = null; return; }
    box.style.color = ''; this._set = j;
    const yrs = Object.entries(j.years).sort().map(([y, n]) => `${y}: ${n}`).join('  ');
    box.append(mk('span', { className: `badge ${j.tier}`, textContent: `${j.tier} tier` }), `${j.n} events · ${j.n_tickers} tickers · ${j.n_first_seen} first-seen`, mk('br'), mk('span', { className: 'dim', textContent: yrs }));
    if (j.n_excluded) box.append(mk('br'), mk('span', { style: 'color:#c9a04e', textContent: `${j.n_excluded} left out: ${Object.entries(j.excluded).map(([k, v]) => `${v} ${k}`).join('; ')}` }));
    if (j.tier === 'full') box.append(mk('br'), mk('span', { style: 'color:#c9a04e', textContent: 'Full tier: needs a finished dev-sample run of this exact configuration, and the config frozen.' }));
    if (j.tier === 'adhoc') box.append(mk('br'), mk('span', { style: 'color:#a79bd8', textContent: 'Ad hoc: exploration. Not the dev sample, not comparable with a dev or full run.' }));
    this.frozenRow.hidden = j.tier !== 'full';
  }
  async startBatch() {
    const s = this.spec(); if (!s) return;
    const b = this.state.batch;
    this.jobBox.textContent = ''; this.batchBtn.disabled = true;
    const body = { strategy: s.id, params: this.state.params[s.id] || {}, settings: this.state.settings, events: this.batchSpec(), workers: b.workers === '' ? null : +b.workers, label: b.label || '', ack_frozen: !!b.frozen, control_reps: +b.control || 0 };
    try {
      const r = await fetch('/api/backtest/jobs', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
      const j = await r.json();
      if (!r.ok) { this.batchBtn.disabled = false; this.jobBox.append(mk('div', { className: 'warnbox', textContent: j.detail || j.error })); return; }
      b.jobId = j.id; this.saveState(); this.poll(j.id);
    } catch (e) { this.batchBtn.disabled = false; this.jobBox.append(mk('div', { className: 'warnbox', textContent: String(e.message || e) })); }
  }
  drawSweep(d, row) {
    const b = this.state.batch, s = this.spec();
    b.sweep = b.sweep || { var: '', values: '' };
    const vars = [];
    if (s) for (const q of s.params) if (!['select', 'bool'].includes(q.kind)) vars.push([`param:${q.key}`, `parameter: ${q.label}`]);
    for (const [k, t] of [['order_latency_ms', 'order latency (ms)'], ['signal_lag_ms', 'signal lag (ms)'], ['step_s', 'decision step (s)'], ['fill_model', 'fill model'], ['session', 'trade during']]) vars.push([`setting:${k}`, `setting: ${t}`]);
    const sel = mk('select', { style: 'max-width:230px' }); sel.add(new Option('(no sweep)', ''));
    for (const [v, t] of vars) sel.add(new Option(t, v));
    sel.value = vars.some(([v]) => v === b.sweep.var) ? b.sweep.var : '';
    const vals = mk('input', { type: 'text', value: b.sweep.values || '', placeholder: 'e.g. 250, 500, 1000, 2000', style: 'width:100%;box-sizing:border-box' });
    sel.onchange = () => { b.sweep.var = sel.value; this.saveState(); };
    vals.onchange = () => { b.sweep.values = vals.value; this.saveState(); };
    row('Sweep', sel, 'one saved run per value, every other parameter and setting equal; the results page draws every point and chooses none');
    d.append(mk('label', { className: 'setrow', title: 'two to twelve values, comma separated' }, mk('span', { textContent: 'values' }), vals));
    b.sweep2 = b.sweep2 || { var: '', values: '' };
    const sel2 = mk('select', { style: 'max-width:230px' }); sel2.add(new Option('(no second axis)', ''));
    for (const [v, t] of vars) sel2.add(new Option(t, v));
    sel2.value = vars.some(([v]) => v === b.sweep2.var) ? b.sweep2.var : '';
    const vals2 = mk('input', { type: 'text', value: b.sweep2.values || '', placeholder: 'e.g. 0.5, 1, 1.5, 2', style: 'width:100%;box-sizing:border-box' });
    sel2.onchange = () => { b.sweep2.var = sel2.value; this.saveState(); }; vals2.onchange = () => { b.sweep2.values = vals2.value; this.saveState(); };
    row('Grid: 2nd axis', sel2, 'with both axes set, Run grid runs every combination (up to 64 cells, 2 to 8 values per axis) on the same events; the results page draws the heatmap, the neighbourhood check and a walk-forward');
    d.append(mk('label', { className: 'setrow', title: 'two to eight values, comma separated' }, mk('span', { textContent: 'values' }), vals2));
  }
  async startSweep() {
    const s = this.spec(), b = this.state.batch;
    if (!s) return;
    const [kind, key] = (b.sweep.var || '').split(':');
    if (!key) { this.jobBox.textContent = ''; this.jobBox.append(mk('div', { className: 'warnbox', textContent: 'choose what to sweep, and its values' })); return; }
    const raw = (b.sweep.values || '').split(/[\s,;]+/).filter(Boolean);
    const values = raw.map((x) => (['fill_model', 'session'].includes(key) ? x : Number(x)));
    if (values.some((v) => typeof v === 'number' && !Number.isFinite(v))) { this.jobBox.textContent = ''; this.jobBox.append(mk('div', { className: 'warnbox', textContent: 'the sweep values must be numbers (or fill-model / session names)' })); return; }
    this.jobBox.textContent = ''; this.batchBtn.disabled = this.sweepBtn.disabled = true;
    const body = { strategy: s.id, params: this.state.params[s.id] || {}, settings: this.state.settings, events: this.batchSpec(), workers: b.workers === '' ? null : +b.workers, label: b.label || '', ack_frozen: !!b.frozen,
                   control_reps: +b.control || 0, vary: { kind, key, values } };
    try {
      const r = await fetch('/api/backtest/sweeps', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
      const j = await r.json();
      this.batchBtn.disabled = this.sweepBtn.disabled = false;
      if (!r.ok) { this.jobBox.append(mk('div', { className: 'warnbox', textContent: j.detail || j.error })); return; }
      this.pollSweep(j.jobs.map((x) => x.id), j.jobs[0].run_hash, j.key);
    } catch (e) { this.batchBtn.disabled = this.sweepBtn.disabled = false; this.jobBox.append(mk('div', { className: 'warnbox', textContent: String(e.message || e) })); }
  }
  axisOf(sw) {
    const [kind, key] = (sw.var || '').split(':');
    if (!key) return null;
    const raw = (sw.values || '').split(/[\s,;]+/).filter(Boolean), values = raw.map((x) => (['fill_model', 'session'].includes(key) ? x : Number(x)));
    return values.some((v) => typeof v === 'number' && !Number.isFinite(v)) ? 'bad' : { kind, key, values };
  }
  async startGrid() {
    const s = this.spec(), b = this.state.batch;
    if (!s) return;
    const a1 = this.axisOf(b.sweep), a2 = this.axisOf(b.sweep2), warn = (t) => { this.jobBox.textContent = ''; this.jobBox.append(mk('div', { className: 'warnbox', textContent: t })); };
    if (!a1 || !a2) return warn('a grid needs both axes: choose what to vary on each and give its values');
    if (a1 === 'bad' || a2 === 'bad') return warn('the grid values must be numbers (or fill-model / session names)');
    this.jobBox.textContent = ''; this.batchBtn.disabled = this.sweepBtn.disabled = this.gridBtn.disabled = true;
    const body = { strategy: s.id, params: this.state.params[s.id] || {}, settings: this.state.settings, events: this.batchSpec(), workers: b.workers === '' ? null : +b.workers, label: b.label || '', ack_frozen: !!b.frozen, axes: [a1, a2] };
    try {
      const r = await fetch('/api/backtest/grids', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
      const j = await r.json();
      this.batchBtn.disabled = this.sweepBtn.disabled = this.gridBtn.disabled = false;
      if (!r.ok) return warn(j.detail || j.error);
      this.pollSweep(j.jobs.map((x) => x.id), j.jobs[0].run_hash, `${a1.key} x ${a2.key} (${j.cells} cells)`);
    } catch (e) { this.batchBtn.disabled = this.sweepBtn.disabled = this.gridBtn.disabled = false; warn(String(e.message || e)); }
  }
  async pollSweep(ids, firstHash, key) {
    clearTimeout(this._poll); this._poll = null;
    let js;
    try { js = (await (await fetch('/api/backtest/jobs')).json()).jobs.filter((x) => ids.includes(x.id)); } catch (e) { this._poll = setTimeout(() => this.pollSweep(ids, firstHash, key), 2000); return; }
    const done = js.filter((x) => ['done', 'error', 'cancelled'].includes(x.status)), cur = js.find((x) => x.status === 'running');
    const live = done.length < ids.length;
    this.cancelBtn.hidden = true;
    const jb = this.jobBox; jb.textContent = '';
    jb.append(mk('div', { className: `btprog ${live ? '' : 'done'}` }, mk('i', { style: `width:${100 * (done.length + (cur && cur.n_total ? cur.n_done / cur.n_total : 0)) / ids.length}%` })));
    jb.append(mk('div', { className: 'dim', textContent: `${key.includes(' x ') ? 'grid' : 'sweep'} of ${key}: ${done.length} of ${ids.length} runs finished${cur ? ` · now ${cur.n_done} of ${cur.n_total} events` : ''}${done.some((x) => x.status !== 'done') ? ' · some runs did not finish' : ''}` }));
    this.batchBtn.disabled = this.sweepBtn.disabled = this.gridBtn.disabled = live;
    if (!live) jb.append(mk('div', {}, mk('a', { href: `/backtest#${firstHash}`, target: '_blank', }, 'Open the results', icon('external', 'after'))));
    else this._poll = setTimeout(() => this.pollSweep(ids, firstHash, key), 1000);
  }
  async cancelBatch() { const id = this.state.batch.jobId; if (id) { try { await fetch(`/api/backtest/jobs/${id}`, { method: 'DELETE' }); } catch (e) { /* the poll shows the state */ } } }
  async poll(id) {
    clearTimeout(this._poll); this._poll = null;
    let j;
    try {
      const r = await fetch(`/api/backtest/jobs/${id}`);
      if (!r.ok) { this.state.batch.jobId = null; this.saveState(); this.batchBtn.disabled = false; this.cancelBtn.hidden = true; return; }
      j = await r.json();
    } catch (e) { this._poll = setTimeout(() => this.poll(id), 2000); return; }
    const live = j.status === 'queued' || j.status === 'running';
    this.batchBtn.disabled = live; this.cancelBtn.hidden = !live;
    const jb = this.jobBox; jb.textContent = '';
    const pct = j.n_total ? 100 * j.n_done / j.n_total : 0, mm = (x) => (x == null ? '' : x >= 90 ? `${Math.round(x / 60)} min` : `${Math.round(x)} s`);
    jb.append(mk('div', { className: `btprog ${j.status === 'done' ? 'done' : j.status === 'error' || j.status === 'cancelled' ? 'err' : ''}` }, mk('i', { style: `width:${pct}%` })));
    jb.append(mk('div', { className: 'dim', textContent: `${j.status}${j.reused ? ' (already saved)' : ''}: ${j.n_done} of ${j.n_total} events · ${j.n_trades} trades${j.n_err ? ` · ${j.n_err} failed` : ''} · ${mm(j.elapsed_s)}${j.eta_s != null ? ` · about ${mm(j.eta_s)} left` : ''} · ${j.workers} worker${j.workers === 1 ? '' : 's'}` }));
    if (j.message && !live) jb.append(mk('div', { className: j.status === 'done' ? 'dim' : '', style: j.status === 'done' ? '' : 'color:#e59a96', textContent: j.message }));
    for (const e of j.errors || []) jb.append(mk('div', { className: 'warnbox', textContent: `${e.ticker} ${e.date}: ${e.error}` }));
    if (j.status === 'done') jb.append(mk('div', {}, mk('a', { href: `/backtest#${j.run_hash}`, target: '_blank', }, `Open the results (run ${j.run_hash})`, icon('external', 'after'))));
    if (live) this._poll = setTimeout(() => this.poll(id), 800);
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
      this.result = j; this.status.textContent = `${j.trades.length} trade${j.trades.length === 1 ? '' : 's'} · ${j.cached ? 'saved run, not recomputed' : `${Math.round(j.compute_ms)} ms`}${clock != null ? ` · as of ${fmtClock(clock, 0)} ET` : j.run_hash ? ` · saved as run ${j.run_hash}` : ''}`;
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
    const x = s.execution;
    if (x) {
      const pc = (v) => (v == null ? '–' : `${(100 * v).toFixed(1)}%`), parts = [];
      if (x.limit) parts.push(`resting entry (${j.settings.limit_fill || 'through'} fills): ${x.limit.filled} of ${x.limit.posted} postings filled (${pc(x.limit.fill_rate)})${x.limit.fill_frac && x.limit.fill_frac.n ? `, mean size filled ${pc(x.limit.fill_frac.mean)}` : ''}`);
      if (x.take) parts.push(`take-profit sold passively: ${pc(x.take.mean_passive_frac)} of the position on average (n ${x.take.n})`);
      if (x.fees) parts.push(`fees (${j.settings.fees}): ${sgn(-(x.fees.fees_bp || {}).mean)} bp a trade, inside net`);
      r.append(mk('div', { className: 'small', style: 'padding:2px 2px 4px', textContent: parts.join(' · ') }));
    }
    r.append(mk('div', { className: 'dim small', textContent: `${j.n_grid.toLocaleString()} decision points; skipped entries: ${Object.entries(j.diag).filter(([k, v]) => k !== 'candidates' && v).map(([k, v]) => `${k.replace(/_/g, ' ')} ${v}`).join(', ') || 'none'} (of ${j.diag.candidates} candidates). Settings: lag ${j.settings.signal_lag_ms} ms, order ${j.settings.order_latency_ms} ms, ${j.settings.fill_model} fills, step ${j.settings.step_s} s.` }));
    if (!j.trades.length) { r.append(mk('div', { className: 'dim small', style: 'padding:6px 2px', textContent: 'No trades: the strategy never entered with these parameters (or every entry was skipped, above).' })); return; }
    const t = mk('table', { className: 'bttable' });
    t.append(mk('tr', {}, ...['#', 'bought', 'px', 'sold', 'px', 'why', 'held s', 'gross bp', 'net bp', 'stack bp', 'net ¢', 'P&L'].map((h) => mk('th', { textContent: h }))));
    for (const tr of j.trades) {
      const open = tr.status !== 'closed', row = mk('tr', { className: open ? 'open' : '' });
      const cell = (txt, c, title) => row.append(mk('td', { textContent: txt, className: c || '', title: title || '' }));
      cell(String(tr.i)); cell(fmtClock(tr.entry_t, 1)); cell(tr.entry_px.toFixed(tr.entry_px < 1 ? 4 : 2), '', `ask ${tr.entry_ask}, bid ${tr.entry_bid}${tr.entry_stale_ms ? `, quote ${Math.round(tr.entry_stale_ms)} ms old` : ''}`);
      cell(open ? 'open' : fmtClock(tr.exit_t, 1)); cell(open ? (tr.mark_px ?? 0).toFixed(2) : tr.exit_px.toFixed(tr.exit_px < 1 ? 4 : 2)); cell(open ? (tr.exit_pending || '') : tr.exit_reason + (tr.spans_halt ? ' · halt' : ''), '', tr.spans_halt ? 'spans a trading halt' : '');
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
