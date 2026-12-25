// Chart panel: toolbar + the custom canvas engine. Several can coexist (each with its own link group or ticker);
// all follow the one shared clock and the global Replay/Hindsight mode.
import { ChartEngine, DEFAULT_THEME } from '../engine/chart.js';
import { StatePoller } from '../engine/panels.js';
import { fmtNum } from '../engine/format.js';
import { Panel, showPopover, closePopover } from './panel.js';
import { icon, label as withIcon, svg, button as iconBtn } from './icons.js';
import { App, bus, ctxOf, j, setCtx, noteStart, startFor } from './store.js';
import { engineTheme } from './theme.js';
import { addBookmarkHere } from './bookmarks.js';
import { openCompositeDocs, loadDocs } from './compdocs.js';
import { parseQuery, rank, ranges } from './indsearch.js';
import { newForm, renderConditions, specFromForm, formText, ensureRegimeStyle } from './regimeui.js';

const DEFAULTS = {
  mode: 'dots', barSeconds: 60, yMode: 'price', log: false, quotes: true, volume: true, spread: false, qageLine: false, autoY: true,
  dotSize: 2, quoteWidth: 1, rawPerPx: 50, spreadUnit: 'bps',
  mbo: false,                  // Nasdaq MBO layer (engine/mbo.js): heat map + best round-lot lines + prints; only draws on event-days with a purchased MBO file
  mboHeat: true, mboLines: true, mboTrades: false, mboProfile: true, mboSide: true, mboAgg: 'peak', mboScale: 0,   // the MBO layout opens charts with mboTrades on (layouts.js)
  indicators: [],              // [{key, id, params, lagMs, color}] plug-ins from indicators/ (server computes them from data up to the clock)
  hideCodes: [],               // print filter: condition codes whose prints are hidden
  regimes: [],                 // [{key, name, color, on, lagMs, step_s, form}] stretches of the day where conditions on indicators hold, shaded on the chart (see regimeui.js)
};
// Colours are NOT in the saved state until the user picks one in the gear menu; until then the theme (theme.js) decides.
const COLOR_DEFAULTS = { buyColor: '#3da57f', sellColor: '#d9645f', upColor: '#3da57f', downColor: '#d9645f', bidColor: '#3da57f', askColor: '#d9645f' };

let specsP = null;                                        // /api/indicators, fetched once per page load (reload the page after adding a plug-in file... or use the menu's refresh)
let plotsMetaP = null;                                    // /api/plots/meta: which indicator outputs are discrete states (and their names), for the regime editor
const plotsMeta = () => { if (!plotsMetaP) plotsMetaP = j('/api/plots/meta').catch(() => ({ states: {}, functions: [], builtins: [] })); return plotsMetaP; };
const REGIME_COLORS = ['#4aae9b', '#c9a04e', '#c281ad', '#6aaec6', '#98c456', '#e38269'];
export const indicatorSpecs = (force = false) => { if (!specsP || force) specsP = j('/api/indicators').catch(() => ({ indicators: [], errors: {} })); return specsP; };

export class ChartPanel extends Panel {
  constructor() { super('chart', 'Chart'); this.state = { ...this.state, ...DEFAULTS }; this.cur = null; this._tok = 0; this.meta = null; }

  settingsSchema() {
    return [
      { key: 'dotSize', label: 'Dot size (px)', type: 'number', min: 1, max: 6, default: 2 },
      { key: 'quoteWidth', label: 'Bid/ask line width', type: 'number', min: 1, max: 4, default: 1 },
      { key: 'rawPerPx', label: 'Max dots per pixel column', type: 'number', min: 5, max: 400, default: 50 },
      { key: 'mboHeat', label: 'MBO heat map (resting size by price)', type: 'bool', default: true }, { key: 'mboLines', label: 'MBO best round-lot bid / ask lines', type: 'bool', default: true },
      { key: 'mboTrades', label: 'MBO Nasdaq prints (bubbles, exchange aggressor side)', type: 'bool', default: false }, { key: 'mboProfile', label: 'MBO book depth profile (right edge) and hover readout', type: 'bool', default: true },
      { key: 'mboSide', label: 'MBO heat tinted by side (bid green / ask red)', type: 'bool', default: true },
      { key: 'mboAgg', label: 'MBO heat per column', type: 'select', options: [['peak', 'peak size (flashes show)'], ['mean', 'time-weighted mean']], default: 'peak' },
      { key: 'mboScale', label: 'MBO heat colour scale (top of ramp)', type: 'select', options: [[0, 'auto (99.5th percentile)'], [1000, '1,000 sh'], [5000, '5,000 sh'], [20000, '20,000 sh'], [100000, '100,000 sh']], default: 0 },
      { key: 'spreadUnit', label: 'Spread pane unit', type: 'select', options: [['bps', 'bps of mid'], ['cents', 'cents']], default: 'bps' },
      { key: 'buyColor', label: 'Buy (at/above ask)', type: 'color', default: COLOR_DEFAULTS.buyColor }, { key: 'sellColor', label: 'Sell (at/below bid)', type: 'color', default: COLOR_DEFAULTS.sellColor },
      { key: 'upColor', label: 'Up candle / whisker', type: 'color', default: COLOR_DEFAULTS.upColor }, { key: 'downColor', label: 'Down candle / whisker', type: 'color', default: COLOR_DEFAULTS.downColor },
      { key: 'bidColor', label: 'Bid line', type: 'color', default: COLOR_DEFAULTS.bidColor }, { key: 'askColor', label: 'Ask line', type: 'color', default: COLOR_DEFAULTS.askColor },
    ];
  }

  build() {
    const tools = this.tools = document.createElement('div'); tools.className = 'ctools';
    const mk = (txt, title, fn, cls = '') => { const b = document.createElement('button'); b.replaceChildren(...[].concat(txt)); b.title = title; if (!b.textContent.trim()) b.setAttribute('aria-label', title); b.className = cls; b.onclick = fn; return b; };
    this.tickerInput = Object.assign(document.createElement('input'), { size: 6, placeholder: 'ticker', spellcheck: false, title: 'type a ticker and press Enter (same date)' });
    this.tickerInput.onkeydown = (e) => { if (e.key === 'Enter') { const t = this.tickerInput.value.trim().toUpperCase(); if (t) setCtx(this, { ticker: t }); } };
    tools.appendChild(this.tickerInput);
    this.modeSel = document.createElement('select'); this.modeSel.title = 'what to draw';
    for (const [v, t] of [['dots', 'Prints'], ['1', '1s'], ['10', '10s'], ['60', '1m'], ['300', '5m']]) this.modeSel.add(new Option(t, v));
    this.modeSel.onchange = () => { const v = this.modeSel.value; if (v === 'dots') this.setSetting('mode', 'dots'); else { this.state.barSeconds = +v; this.setSetting('mode', 'candles'); } };
    tools.appendChild(this.modeSel);
    this.toggles = {};
    const tg = (key, txt, title) => { const b = mk(txt, title, () => this.setSetting(key, !this.state[key])); this.toggles[key] = b; tools.appendChild(b); };
    tg('yMode', '%', 'y-axis as % from prior close'); this.toggles.yMode.onclick = () => this.setSetting('yMode', this.state.yMode === 'pct' ? 'price' : 'pct');
    tg('log', 'Log', 'log price scale'); tg('autoY', 'Auto-Y', 'auto-scale price to the visible data');       // bid/ask, volume, spread and quote age live in the Indicators menu (Chart layers)
    this.indBtn = mk('Indicators ▾', 'indicator plug-ins (files in Terminal/replay_terminal/indicators/); they only see data up to the clock', () => this.indicatorMenu(this.indBtn)); this.indBtn.setAttribute('data-keep-popover', '');
    this.filtBtn = mk('Filter ▾', 'hide prints by condition code', () => this.filterMenu(this.filtBtn)); this.filtBtn.setAttribute('data-keep-popover', '');
    this.annBtn = mk('Annotate ▾', 'draw notes and lines on the chart', () => this.annotateMenu(this.annBtn)); this.annBtn.setAttribute('data-keep-popover', '');
    this.relBtn = mk(['Relate', icon('external', 'after')], 'open relationship plots for this chart in a new tab: regressions, binned distributions, lead / lag, matrices; it uses this chart\'s indicators and, in Replay, only data up to the clock', () => this.openPlots());
    this.regBtn = mk('Regimes ▾', 'regimes: pick an indicator, set a range (or states, or a rolling z-score / percentile) and shade where it holds on the chart; in Replay only what is known at the clock', () => this.regimeMenu(this.regBtn)); this.regBtn.setAttribute('data-keep-popover', '');
    tools.append(this.indBtn, this.regBtn, this.filtBtn, this.annBtn, this.relBtn, mk([icon('star')], 'bookmark this place at the clock (B)', () => addBookmarkHere()));
    tools.appendChild(mk(icon('maximize', '', 'Fit'), 'fit the data', () => this.engine.fitData())); tools.appendChild(mk(icon('clock', '', 'Session'), 'whole 04:00-20:00 session', () => this.engine.fitSession()));
    this.allBtn = mk(icon('all-days', '', 'All days'), 'show every session we have for this name (up to T-3 .. T+3; nights and weekends are skipped)', () => this.engine.fitAll()); tools.appendChild(this.allBtn);
    tools.appendChild(mk(icon('png', '', 'PNG'), 'save the chart as PNG', () => { const a = document.createElement('a'); a.href = this.engine.toPNG(); a.download = `${this.cur?.ticker || 'chart'}_${this.cur?.date || ''}.png`; a.click(); }));
    // MBO switch, top-right corner of the chart's toolbar: a binary slider; greyed out (and says why) on event-days with no MBO file
    const sw = this.mboSw = document.createElement('label'); sw.className = 'mbo-switch';
    const cb = this.mboCb = Object.assign(document.createElement('input'), { type: 'checkbox' });
    cb.onchange = () => this.setSetting('mbo', cb.checked);
    const trk = document.createElement('span'); trk.className = 'mbo-track';
    const txt = document.createElement('span'); txt.className = 'mbo-txt'; txt.textContent = 'MBO';
    sw.append(cb, trk, txt); tools.appendChild(sw);
    this.banners = document.createElement('div'); this.banners.className = 'pbanners';
    this.hostWrap = document.createElement('div'); this.hostWrap.className = 'chostwrap';
    this.host = document.createElement('div'); this.host.className = 'chost'; this.hostWrap.appendChild(this.host);
    this.status = document.createElement('div'); this.status.className = 'pstatus'; this.status.textContent = '–';
    this.body.append(tools, this.banners, this.hostWrap, this.status);

    this.engine = new ChartEngine(this.host, {
      condName: (c) => App.cond[c] || '',
      onStatus: (s) => {
        const f = (x) => x.toFixed(1);
        this.status.textContent = `${this.cur ? this.cur.ticker + ' ' + this.cur.date : ''} | ${s.replay ? 'REPLAY' : 'hindsight'} | ${s.mode} ${fmtNum(s.drawn, 0)} marks | frame ${f(s.frameMedian)}/${f(s.frameP95)} ms (med/p95) | coarse ${s.staleWidthPct.toFixed(1)}% | fetch ${f(s.fetchMs.trades)} ms${s.inflight ? ' …' : ''}`;
      },
    });
    if (!window.__engine) window.__engine = this.engine;
    this.engine.follow = App.follow !== false;
    this.engine.x.onTool = (ev) => this._onTool(ev);
    this.offTheme = bus.on('theme', () => this.applyAll());
    this.offStart = bus.on('start-setting', () => this.engine.setStart(startFor(this.cur ? this.cur.date : null)));
    this.offHalts = bus.on('halts-setting', () => this.engine.x.reset());                      // the halt setting changes every indicator's values
    this.poller = new StatePoller(() => (this.cur && App.clock.t != null ? { ticker: this.cur.ticker, date: this.cur.date, clock: App.clock.t, n: 1 } : null),
      (st) => { this.engine.clockQuote = st.quote; this.engine.invalidate(); });
    this.offBt = bus.on('bt-trades', (p) => { this._bt = p; this._applyBt(); });                       // backtest trades from the Backtest panel
    this.offBtFocus = bus.on('bt-focus', (p) => this._btFocus(p));
    this.offClock = App.clock.on((kind, c, extra) => {
      if (kind === 'tick' || kind === 'set') { this.engine.setClock(c.t, { jump: kind === 'set' && extra.jump }); this.poller.poke(kind === 'set'); }
    });
    this.offMode = bus.on('mode', () => { this.engine.setReplay(App.replay); if (App.replay && App.clock.t != null) this.engine.setClock(App.clock.t, { jump: true }); });
    this.offFollow = bus.on('follow', () => { this.engine.follow = App.follow; });
    if (App.replay) this.engine.setReplay(true);
    this.applyAll();
  }

  onDispose() {
    clearTimeout(this._specT);
    this.offBt && this.offBt(); this.offBtFocus && this.offBtFocus();
    this.offClock && this.offClock(); this.offMode && this.offMode(); this.offFollow && this.offFollow(); this.offTheme && this.offTheme(); this.offStart && this.offStart(); this.offHalts && this.offHalts();
    this.engine && this.engine.destroy();
    if (window.__engine === this.engine) window.__engine = null;
  }

  /** The chart's context for the relationship-plots page (opened in a new tab): its event, its indicators exactly as they are set, how it draws, and the Replay clock. */
  async openPlots() {
    const e = this.engine, m = e && e.meta; if (!m) return;
    const st = this.state, replay = !!(e.replay && e.clockMs != null);
    const ctx = { events: [[m.ticker, m.date]], ind_state: (st.indicators || []).map((a) => ({ key: a.key, id: a.id, params: a.params, lagMs: a.lagMs || 0, color: a.color })), mode: st.mode === 'dots' ? 'dots' : String(st.barSeconds || 60), clock: replay ? e.clockMs : null, replay };
    if (replay) { const s = Math.floor(e.clockMs / 1000) + 4 * 3600; ctx.clockText = `(${String(Math.floor(s / 3600)).padStart(2, '0')}:${String(Math.floor(s % 3600 / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')} ET)`; }
    window.open(`/plots?ctx=${encodeURIComponent(btoa(unescape(encodeURIComponent(JSON.stringify(ctx)))))}`, '_blank');
  }

  /** Backtest trades are drawn only on the event they were run on. */
  _applyBt() {
    const p = this._bt || App.btOverlay, ok = p && this.cur && p.ticker === this.cur.ticker && p.date === this.cur.date;
    if (this.engine) this.engine.x.setTrades(ok ? p.trades : [], ok ? p.label : '');
  }
  _btFocus(p) {
    const e = this.engine, ok = e && this.cur && p && p.ticker === this.cur.ticker && p.date === this.cur.date;
    if (!ok) return;
    e.x.focusTrade(p.i);
    if (p.t_ms != null) { const v = e.view, span = v.x1 - v.x0; if (p.t_ms < v.x0 + span * 0.05 || p.t_ms > v.x1 - span * 0.05) e.setView(p.t_ms - span * 0.4, p.t_ms + span * 0.6); }
  }

  /** Push every saved setting into the engine and the toolbar. */
  applyAll() {
    const s = this.state, e = this.engine;
    const T = App.theme || {};
    e.theme = { ...DEFAULT_THEME, ...engineTheme(), buy: s.buyColor || T.buy || COLOR_DEFAULTS.buyColor, sell: s.sellColor || T.sell || COLOR_DEFAULTS.sellColor,
      up: s.upColor || T.buy || COLOR_DEFAULTS.upColor, down: s.downColor || T.sell || COLOR_DEFAULTS.downColor, bid: s.bidColor || T.buy || COLOR_DEFAULTS.bidColor,
      ask: s.askColor || T.sell || COLOR_DEFAULTS.askColor, dotSize: s.dotSize, quoteWidth: s.quoteWidth };
    e.setConfig({ mode: s.mode, barSeconds: s.barSeconds, yMode: s.yMode, log: s.log, quotes: s.quotes, volume: s.volume, spread: s.spread, qageLine: s.qageLine, spreadUnit: s.spreadUnit, rawPerPx: s.rawPerPx, autoY: s.autoY, cx: (s.hideCodes || []).join(','), mbo: this._mboOn(), mboHeat: s.mboHeat !== false, mboLines: s.mboLines !== false, mboTrades: !!s.mboTrades, mboProfile: s.mboProfile !== false, mboSide: s.mboSide !== false, mboAgg: s.mboAgg === 'mean' ? 'mean' : 'peak', mboScale: +s.mboScale || 0 });
    this._syncMbo();
    this.filtBtn.textContent = (s.hideCodes || []).length ? `Filter (${s.hideCodes.length}) ▾` : 'Filter ▾';
    this.filtBtn.classList.toggle('on', (s.hideCodes || []).length > 0);
    this._applyIndicators();
    this._applyRegimes();
    this.modeSel.value = s.mode === 'dots' ? 'dots' : String(s.barSeconds);
    for (const k of Object.keys(this.toggles)) this.toggles[k].classList.toggle('on', k === 'yMode' ? s.yMode === 'pct' : !!s[k]);
    e.invalidate();
  }
  onSetting() { this.applyAll(); }
  /** MBO is drawn only when switched on AND this event-day has a purchased file (the day's /api/day says so). */
  _mboAvail() { const m = this.engine && this.engine.meta; return !!(m && m.mbo && m.mbo.available); }
  _mboOn() { return !!this.state.mbo && this._mboAvail(); }
  _syncMbo() {
    if (!this.mboCb) return;
    const av = this._mboAvail(), m = this.engine.meta && this.engine.meta.mbo;
    this.mboCb.checked = !!this.state.mbo; this.mboCb.disabled = !av; this.mboSw.classList.toggle('na', !av); this.mboSw.classList.toggle('on', av && !!this.state.mbo);
    this.mboSw.title = !this.engine.meta ? 'Nasdaq order-by-order (MBO) book layer' : av
      ? `Nasdaq MBO layer: Nasdaq's own displayed book (heat of resting size, best round-lot bid / ask, Nasdaq prints), rebuilt from the order-by-order feed (${m.records.toLocaleString()} messages). Not the consolidated market. Options in the gear menu.`
      : 'No Nasdaq MBO was bought for this event-day (the Events panel can filter to days that have it)';
  }
  serialize() { this.state.autoY = this.engine ? this.engine.cfg.autoY : this.state.autoY; return { ...this.state }; }

  // ------------------------------------------------------------------ indicators
  async _applyIndicators() {
    const sp = await indicatorSpecs(); if (!this.engine) return;
    if (sp.loading && !this._specT) this._specT = setTimeout(() => { this._specT = null; if (this.engine) { indicatorSpecs(true); this._applyIndicators(); } }, 4000);      // the server is still self-testing some: pick them up when they pass
    this.engine.x.setIndicators(this.state.indicators || [], new Map(sp.indicators.map((i) => [i.id, i])));
    this.indBtn.textContent = (this.state.indicators || []).length ? `Indicators (${this.state.indicators.length}) ▾` : 'Indicators ▾';
    this.indBtn.classList.toggle('on', (this.state.indicators || []).length > 0);
  }
  _setInds(list) { this.setSetting('indicators', list); }
  async indicatorMenu(anchor) {
    let sp = await indicatorSpecs(true), byId = new Map(sp.indicators.map((i) => [i.id, i]));
    let fnDocs = {}; try { fnDocs = (await j('/api/composites')).functions || {}; } catch (e) { /* the editor then offers no function list */ }
    this._applyIndicators();                                      // a plug-in file that changed since the chart fetched its values is re-fetched
    const mk = (tag, props, ...kids) => { const e = Object.assign(document.createElement(tag), props || {}); for (const k of kids) e.append(k); return e; };
    let editing = null;                                         // a composite being written: {def} (null = the menu itself)
    const refresh = async (el) => { sp = await indicatorSpecs(true); byId = new Map(sp.indicators.map((i) => [i.id, i])); this._applyIndicators(); build(el); };
    const api = async (method, url, body) => { const r = await fetch(url, { method, headers: { 'Content-Type': 'application/json' }, body: body ? JSON.stringify(body) : undefined }); let b = {}; try { b = await r.json(); } catch (e) { /* no body */ } return { ok: r.ok, status: r.status, body: b }; };
    // the composite editor: an expression over other indicators (same language as the plot page); Check validates and self-tests it without saving
    const editor = (el) => {
      el.textContent = ''; el.style.minWidth = '420px'; el.style.maxWidth = '560px'; el.style.maxHeight = '80vh'; el.style.overflow = 'auto';
      const d = editing.def || {};
      const head = mk('div', { className: 'pophead', textContent: d.id ? `Composite: ${d.name}` : 'New composite indicator' });
      const dbtn = iconBtn(mk('button', { className: 'pbtn', title: 'the documentation: functions, windows in seconds or ticks, examples, every indicator you can use' }), 'docs', 'Docs ?');
      head.appendChild(dbtn); el.appendChild(head);
      const field = (label, node, title) => { const l = mk('label', { className: 'setrow', title: title || '' }); l.append(mk('span', { textContent: label })); l.appendChild(node); el.appendChild(l); return node; };
      const name = field('Name', mk('input', { type: 'text', value: d.name || '', style: 'width:260px' }));
      const expr = mk('textarea', { value: d.expr || '', rows: 4, spellcheck: false, placeholder: 'e.g.  gt(rz(kalman_intensity, 1800), 1.5) * touch_share', style: 'width:100%;box-sizing:border-box;font-family:monospace;font-size:12px;margin:2px 0' });
      el.appendChild(mk('div', { className: 'dim small', style: 'padding:2px 8px', textContent: 'Expression over indicators (id, id.output, id{param=value}), price, mid, spread_bps, tod, + - * /, and the functions below. It only ever sees data up to the clock.' }));
      const box = mk('div', { style: 'padding:0 8px' }); box.appendChild(expr); el.appendChild(box);
      const msg = mk('div', { className: 'dim small', style: 'padding:4px 8px;white-space:pre-wrap' });
      const insert = (txt) => { const a = expr.selectionStart ?? expr.value.length, b = expr.selectionEnd ?? a; expr.setRangeText(txt, a, b, 'end'); expr.focus(); msg.textContent = ''; };
      const pick = (label, opts, title) => {
        const sel = mk('select', { title }); sel.add(new Option(label, ''));
        for (const [grp, items] of opts) { const og = mk('optgroup', { label: grp }); for (const [v, t] of items) og.appendChild(new Option(t, v)); sel.appendChild(og); }
        sel.onchange = () => { if (sel.value) insert(sel.value); sel.value = ''; };
        return sel;
      };
      const byCat = new Map();
      for (const sx of sp.indicators) {
        if (editing.def && sx.id === editing.def.id) continue;
        const cat = sx.category || 'Other';
        if (!byCat.has(cat)) byCat.set(cat, []);
        const outs = sx.outputs || [];
        if (outs.length <= 1) byCat.get(cat).push([sx.id, sx.name]);
        else for (const o of outs) byCat.get(cat).push([`${sx.id}.${o.key}`, `${sx.name} · ${o.key}`]);
      }
      const tools = mk('div', { className: 'setrow' });
      tools.appendChild(pick('+ indicator ▾', [...byCat.entries()], 'insert an indicator at the cursor'));
      tools.appendChild(pick('+ builtin ▾', [['Builtins', [['price', 'price (last print)'], ['mid', 'mid (quote midpoint)'], ['spread_bps', 'spread_bps'], ['tod', 'tod (hours since 04:00)']]]], 'insert a builtin'));
      tools.appendChild(pick('+ function ▾', [['Functions (causal)', Object.entries(fnDocs).map(([k, v]) => [`${k}(`, `${v.sig} - ${v.doc}`.slice(0, 90)])]], 'insert a function'));
      el.appendChild(tools);
      const pane = field('Pane', mk('select'), 'over the price (price units) or in its own pane'); pane.add(new Option('own pane', 'sub')); pane.add(new Option('over the price', 'price')); pane.value = d.pane || 'sub';
      const unit = field('Unit', mk('input', { type: 'text', value: d.unit || '', style: 'width:80px' }), 'shown next to the value');
      const step = field('Step (s)', mk('input', { type: 'number', value: d.step_s ?? 5, min: 1, max: 60, step: 1, style: 'width:80px' }), 'only for expressions with a window (roll, rz, ema, lag...): they run on a fixed grid of this many seconds, and a value can be up to this stale');
      const lev = field('Levels', mk('input', { type: 'text', value: (d.levels || []).join(', '), placeholder: 'e.g. 0, 1.5', style: 'width:120px' }), 'faint reference lines');
      const col = field('Colour', mk('input', { type: 'color', value: d.color || '#c9a04e' }));
      el.appendChild(msg);
      dbtn.onclick = () => openCompositeDocs({ tab: 'functions', onInsert: (txt) => insert(txt), onUse: (e, title) => { expr.value = e; if (!name.value.trim()) name.value = title; msg.textContent = ''; expr.focus(); } });
      const body = () => ({ id: d.id || undefined, name: name.value, expr: expr.value, pane: pane.value, unit: unit.value, step_s: +step.value || 5, color: col.value, levels: lev.value.split(/[ ,;]+/).filter(Boolean).map(Number) });
      const go = async (check, btn) => {
        btn.disabled = true; msg.className = 'dim small'; msg.textContent = check ? 'checking (the look-ahead self-test runs)…' : 'saving…';
        const r = await api('POST', '/api/composites', { ...body(), check });
        btn.disabled = false;
        if (!r.ok) { msg.className = 'warnbox'; msg.textContent = r.body.error || `error ${r.status}`; return false; }
        msg.className = 'dim small';
        msg.textContent = `${check ? 'OK' : 'Saved'}: ${r.body.windowed ? `windowed, runs on a ${r.body.definition.step_s} s grid` : 'point by point'}; uses ${r.body.deps.join(', ') || 'price only'}${r.body.sessions_back ? `; reads ${r.body.sessions_back} earlier session(s)` : ''}`;
        return true;
      };
      const bar = mk('div', { className: 'setrow' });
      const chk = iconBtn(mk('button', { className: 'pbtn' }), 'check', 'Check', 'check the expression (the look-ahead self-test runs)'), sv = iconBtn(mk('button', { className: 'addind' }), 'save', 'Save'), cx = iconBtn(mk('button', { className: 'pbtn' }), 'x', 'Cancel', 'cancel: discard the edit');
      chk.onclick = () => go(true, chk);
      sv.onclick = async () => { if (await go(false, sv)) { editing = null; await refresh(el); } };
      cx.onclick = () => { editing = null; build(el); };
      bar.append(chk, sv, cx); el.appendChild(bar);
    };
    // ---- the menu: a pinned search box over collapsible groups (on the chart, chart layers, composites, then one group per category)
    let q = '', sel = 0, bodyEl = null, metaEl = null, menuEl = null, items = [];
    const openSet = (this._indOpen = this._indOpen || (() => { try { return new Set(JSON.parse(localStorage.getItem('rt.indmenu.open') || '["sec:active"]')); } catch (e) { return new Set(['sec:active']); } })());
    const saveOpen = () => { try { localStorage.setItem('rt.indmenu.open', JSON.stringify([...openSet])); } catch (e) { /* private window: the state just is not remembered */ } };
    const rowsOpen = (this._indRows = this._indRows || new Set());                           // active-indicator rows that are expanded
    let longById = new Map();
    loadDocs().then((d) => { longById = new Map(d.indicators.map((i) => [i.id, i.long || ''])); if (q && bodyEl && bodyEl.isConnected) renderBody(); }).catch(() => { /* the search then uses names and short descriptions only */ });
    const frag = (text, query) => {                                                           // text with the searched words marked
      const f = document.createDocumentFragment(); let at = 0;
      for (const [a, b] of ranges(text, query)) { if (a > at) f.append(text.slice(at, a)); f.append(mk('mark', { textContent: text.slice(a, b) })); at = b; }
      if (at < text.length) f.append(text.slice(at));
      return f;
    };
    const addInd = (sx) => {
      const params = {}; for (const p of sx.params || []) params[p.key] = p.default;
      this._setInds([...(this.state.indicators || []), { key: `${sx.id}-${Date.now().toString(36)}`, id: sx.id, params, lagMs: 0, color: sx.color }]);
      const top = menuEl ? menuEl.scrollTop : 0; renderBody(); if (menuEl) menuEl.scrollTop = top;
    };
    const group = (key, title, count, forceOpen) => {                                         // one dropdown; its open state is remembered unless a search forces it open
      const d = mk('details', { className: 'catbox' });
      d.open = forceOpen != null ? forceOpen : openSet.has(key);
      d.append(mk('summary', {}, mk('span', { className: 'ttl', textContent: title }), mk('span', { className: 'n', textContent: count })));
      d.ontoggle = () => { if (forceOpen == null) { if (d.open) openSet.add(key); else openSet.delete(key); saveOpen(); } };
      return d;
    };
    const itemRow = (sx, terms, i0) => {
      const n = (this.state.indicators || []).filter((a) => a.id === sx.id).length, row = mk('div', { className: 'indit', title: `${sx.doc || ''}\n(${sx.composite ? 'composite' : `${sx.file}.py`} · ${sx.pane === 'price' ? 'over the price' : 'own pane'})` });
      const nm = mk('span', { className: 'nm' }); nm.append(frag(sx.name, q));
      const id = mk('span', { className: 'id' }); id.append(frag(sx.id, q));
      row.append(mk('span', { className: 'plus', textContent: '+' }), nm, id);
      if (sx.unit) row.append(mk('span', { className: 'tag', textContent: sx.unit }));
      if (sx.pane === 'price') row.append(mk('span', { className: 'tag', textContent: 'on price', title: 'drawn over the price chart' }));
      if (n) row.append(mk('span', { className: 'tag on', textContent: `on chart${n > 1 ? ` ×${n}` : ''}` }));
      const info = iconBtn(mk('button', { className: 'pbtn q', title: 'what it computes: parameters, ranges, documentation' }), 'info', '?');
      info.onclick = (ev) => { ev.stopPropagation(); openCompositeDocs({ tab: 'indicators', search: sx.id }); };
      row.append(info);
      row.onclick = () => addInd(sx);
      if (i0 != null) { items.push(row); row.dataset.i = String(i0); }
      return row;
    };
    const activeRow = (a) => {
      const sx = byId.get(a.id), det = mk('details', { className: 'indrow act' }), err = this.engine && this.engine.x.errors.get(a.key);
      det.open = rowsOpen.has(a.key); det.ontoggle = () => { if (det.open) rowsOpen.add(a.key); else rowsOpen.delete(a.key); };
      const nm = mk('b', { textContent: sx ? sx.name : `${a.id} (not available)` }); nm.style.color = a.color || (sx && sx.color) || '';
      const rm = mk('button', { className: 'pbtn', title: 'remove from the chart' }, icon('x'));
      rm.onclick = (ev) => { ev.preventDefault(); ev.stopPropagation(); this._setInds(this.state.indicators.filter((x) => x.key !== a.key)); renderBody(); };
      det.append(mk('summary', {}, nm, mk('span', { className: 'dim small', textContent: a.lagMs ? `  lag ${a.lagMs} ms` : '' }), ...(err ? [mk('span', { className: 'bad', title: err }, ' ', icon('warning'))] : []), rm));
      if (err) det.append(mk('div', { className: 'warnbox', textContent: err }));
      if (!sx) { const why = Object.entries(sp.errors || {}).find(([k]) => k.endsWith(':' + a.id)); det.append(mk('div', { className: 'dim small', textContent: why ? 'not offered: it fails its self-test (below)' : 'no plug-in with this id is loaded' })); }
      const upd = (patch) => this._setInds(this.state.indicators.map((x) => (x.key === a.key ? { ...x, ...patch, params: { ...x.params, ...(patch.params || {}) } } : x)));
      if (sx && (sx.overlays || []).length) {                      // what it marks on the price chart (see indicators/base.py Overlay)
        const oc = mk('label', { className: 'setrow', title: 'draw this indicator\'s marks on the price chart: shaded stretches and crossing triangles' });
        oc.append(mk('span', { textContent: 'Mark on chart' }));
        const ob = mk('input', { type: 'checkbox', checked: a.overlay !== false }); ob.onchange = () => upd({ overlay: ob.checked }); oc.appendChild(ob); det.append(oc);
        sx.overlays.forEach((ov, oi) => {
          const l = mk('label', { className: 'setrow', title: `${ov.op === 'above' ? 'shades while above' : ov.op === 'below' ? 'shades while below' : ov.op === 'up' ? 'marks each upward crossing of' : 'marks each downward crossing of'} this level (a display threshold)` });
          l.append(mk('span', { textContent: `  ${ov.label || ov.output} at` }));
          const cur = a.ovl && a.ovl[oi] != null ? a.ovl[oi] : ov.level;
          const li2 = mk('input', { type: 'number', value: cur, step: 'any', style: 'width:80px' });
          li2.onchange = () => { const v = +li2.value; if (!Number.isFinite(v)) { li2.value = ov.level; return; } const fresh = this.state.indicators.find((x) => x.key === a.key) || a; upd({ ovl: { ...(fresh.ovl || {}), [oi]: v } }); };
          l.appendChild(li2); det.append(l);
        });
      }
      if (sx) {
        for (const p of sx.params) {
          const l = mk('label', { className: 'setrow', title: p.doc || '' }); l.append(mk('span', { textContent: p.label }));
          const cur = a.params[p.key] ?? p.default;
          let inp;
          if (p.kind === 'select') { inp = mk('select'); for (const [v, tx] of p.options) inp.add(new Option(tx, v)); inp.value = String(cur); inp.onchange = () => upd({ params: { [p.key]: inp.value } }); }
          else if (p.kind === 'bool') { inp = mk('input', { type: 'checkbox', checked: !!cur }); inp.onchange = () => upd({ params: { [p.key]: inp.checked } }); }
          else {
            inp = mk('input', { type: 'number', value: cur, min: p.min ?? '', max: p.max ?? '', step: p.kind === 'int' ? 1 : (p.step ?? 'any'), style: 'width:80px' });
            inp.onchange = () => { let v = +inp.value; if (!Number.isFinite(v)) v = p.default; if (p.min != null) v = Math.max(p.min, v); if (p.max != null) v = Math.min(p.max, v); if (p.kind === 'int') v = Math.round(v); inp.value = v; upd({ params: { [p.key]: v } }); };
          }
          l.appendChild(inp); det.append(l);
        }
        const lg = mk('label', { className: 'setrow', title: 'pipeline latency: every value is computed from data stamped at least this long before its time' });
        lg.append(mk('span', { textContent: 'Lag (ms)' }));
        const li = mk('input', { type: 'number', value: a.lagMs || 0, min: 0, max: 600000, step: 50, style: 'width:80px' }); li.onchange = () => upd({ lagMs: Math.max(0, +li.value || 0) });
        lg.appendChild(li); det.append(lg);
        const cl = mk('label', { className: 'setrow' }); cl.append(mk('span', { textContent: 'Colour' }));
        const ci = mk('input', { type: 'color', value: a.color || sx.color }); ci.oninput = () => upd({ color: ci.value }); cl.appendChild(ci); det.append(cl);
      }
      return det;
    };
    const renderBody = () => {
      if (!bodyEl) return;
      const terms = parseQuery(q), searching = terms.length > 0, ranked = rank(sp.indicators, q, longById), shown = new Map(ranked.map((r) => [r.sx.id, r]));
      bodyEl.textContent = ''; items = [];
      const acts = this.state.indicators || [], nErr = Object.keys(sp.errors || {}).length;
      // on the chart
      const ga = group('sec:active', 'On the chart', String(acts.length), null);
      if (!acts.length) ga.append(mk('div', { className: 'dim small', style: 'padding:2px 10px 6px', textContent: 'Nothing yet: search below, or open a group and click an indicator.' }));
      for (const a of acts) ga.append(activeRow(a));
      bodyEl.append(ga);
      // the chart's own layers (they were toolbar buttons): same settings, so saved layouts keep working
      const gl = group('sec:layers', 'Chart layers', 'bid/ask · volume · spread · quote age', null);
      for (const [key, txt, title] of [['quotes', 'Bid/ask', 'bid and ask lines'], ['volume', 'Vol', 'volume pane'], ['spread', 'Spread', 'spread pane'], ['qageLine', 'Q age', 'quote age line (log scale)']]) {
        const l = mk('label', { className: 'setrow', title }); l.append(mk('span', { textContent: txt }));
        const cb = mk('input', { type: 'checkbox', checked: !!this.state[key] }); cb.onchange = () => this.setSetting(key, cb.checked);
        l.appendChild(cb); gl.append(l);
      }
      if (!searching) bodyEl.append(gl);                                                    // the layers are not searchable: out of the way while searching
      // composite indicators: expressions over other indicators (indicators/_composite.py); the new / edit / delete controls live here
      const comps = sp.indicators.filter((x) => x.composite), cshown = comps.filter((x) => shown.has(x.id));
      const gc = group('sec:comp', 'Composite indicators', searching ? `${cshown.length} of ${comps.length}` : String(comps.length), searching ? cshown.length > 0 : null);
      const bar = mk('div', { className: 'indcat' });
      const nb = mk('button', { className: 'addind', title: 'build an indicator from other indicators: arithmetic, rolling z-score / percentile, EMA, gates' }, withIcon('plus', 'New composite…'));
      nb.onclick = () => { editing = { def: null }; build(el0); };
      const dg = iconBtn(mk('button', { className: 'addind', title: 'documentation for composite indicators: the language, windows in seconds or ticks, examples, every indicator' }), 'docs', 'Docs ?');
      dg.onclick = () => openCompositeDocs({ tab: 'guide' });
      bar.append(nb, dg); gc.append(bar);
      for (const sx of (searching ? cshown.sort((a, b) => shown.get(b.id).score - shown.get(a.id).score) : comps)) {
        const row = mk('div', { className: 'indcrow' });
        row.append(itemRow(sx, terms, searching || gc.open ? items.length : null));
        const ed = mk('button', { className: 'pbtn', title: 'edit the expression' }, icon('edit'));
        ed.onclick = () => { editing = { def: { id: sx.id, name: sx.name, expr: sx.composite.expr, pane: sx.pane, unit: sx.unit, step_s: sx.composite.step_s, color: sx.color, levels: sx.levels } }; build(el0); };
        const rm = mk('button', { className: 'pbtn', title: 'delete this composite (refused while another composite uses it)' }, icon('x'));
        rm.onclick = async () => {
          if (!confirm(`Delete the composite "${sx.name}"?`)) return;
          const r = await api('DELETE', `/api/composites/${sx.id}`);
          if (!r.ok) { alert(r.body.error || `error ${r.status}`); return; }
          this._setInds((this.state.indicators || []).filter((x) => x.id !== sx.id)); await refresh(el0);
        };
        row.append(ed, rm); gc.append(row);
      }
      if (!searching || cshown.length) bodyEl.append(gc);                                    // while searching, only when a composite matches
      // one dropdown per category (best matches first while searching)
      const cats = new Map();
      for (const sx of sp.indicators) { if (sx.composite) continue; if (searching && !shown.has(sx.id)) continue; const c = sx.category || 'Other'; if (!cats.has(c)) cats.set(c, []); cats.get(c).push(sx); }
      const total = new Map(); for (const sx of sp.indicators) if (!sx.composite) total.set(sx.category || 'Other', (total.get(sx.category || 'Other') || 0) + 1);
      let order = [...cats.keys()];
      if (searching) order.sort((a, b) => Math.max(...cats.get(b).map((x) => shown.get(x.id).score)) - Math.max(...cats.get(a).map((x) => shown.get(x.id).score)));
      for (const c of order) {
        const list = searching ? cats.get(c).sort((a, b) => shown.get(b.id).score - shown.get(a.id).score) : cats.get(c);
        const gcat = group(`cat:${c}`, c, searching ? `${list.length} of ${total.get(c)}` : String(total.get(c)), searching ? true : null);
        for (const sx of list) gcat.append(itemRow(sx, terms, searching || gcat.open ? items.length : null));
        bodyEl.append(gcat);
      }
      if (searching) {
        const n = ranked.length;
        metaEl.textContent = n ? `${n} of ${sp.indicators.length} match${sel >= 0 && items.length ? '  ·  ↑↓ choose, Enter adds, Esc clears' : ''}` : '';
        if (!n) bodyEl.append(mk('div', { className: 'dim small', style: 'padding:8px 10px', textContent: `Nothing matches "${q}". Try fewer words, part of a name, or a category (cat:book). Every word has to match.` }));
        sel = Math.min(Math.max(sel, 0), Math.max(items.length - 1, 0)); items.forEach((r, i) => r.classList.toggle('sel', i === sel));
      } else {
        metaEl.textContent = '';
        const ex = mk('span', { className: 'lnk', textContent: 'expand all', onclick: () => { for (const c of total.keys()) openSet.add(`cat:${c}`); saveOpen(); renderBody(); } });
        const co = mk('span', { className: 'lnk', textContent: 'collapse all', onclick: () => { for (const k of [...openSet]) if (k.startsWith('cat:')) openSet.delete(k); saveOpen(); renderBody(); } });
        metaEl.append(`${sp.indicators.length} indicators in ${total.size} groups  ·  `, ex, ' · ', co);
      }
      // plug-ins that are not offered, with the reason (import failure or a failed self-test)
      if (nErr) {
        const ge = group('sec:errors', 'Not offered', String(nErr), null);
        for (const [k, msg] of Object.entries(sp.errors || {})) { const d = mk('div', { className: 'warnbox' }); d.textContent = `${k.startsWith('composites:') ? `composite · ${k.split(':')[1]}` : `indicators/${k.split(':')[0]}.py${k.includes(':') ? ` · ${k.split(':')[1]}` : ''}`}\n${msg.split('\n').slice(0, 8).join('\n')}`; ge.append(d); }
        bodyEl.append(ge);
      }
      bodyEl.append(mk('div', { className: 'dim small', style: 'padding:4px 8px 8px', textContent: 'New indicator: python -m Terminal.replay_terminal.indicators new my_id (a ready file in Terminal/replay_terminal/indicators/), edit it, reopen this menu. Each file is self-tested for look-ahead when it loads. Indicators cover every session on the chart.' }));
    };
    let el0 = null;
    const build = (el) => {
      if (editing) return editor(el);
      el0 = menuEl = el;
      el.textContent = ''; el.classList.add('indmenu'); el.style.minWidth = '440px'; el.style.maxWidth = '600px'; el.style.maxHeight = '78vh'; el.style.overflow = 'auto';
      const head = mk('div', { className: 'indhead' });
      const top = mk('div', { className: 'pophead', style: 'padding:0 0 4px', textContent: 'Indicators (they only see data up to the clock)' });
      const rl = mk('button', { className: 'pbtn', title: 'reload the plug-in folder (files are also re-read whenever this menu opens)' }, icon('refresh'));
      rl.onclick = async () => { await refresh(el); };
      top.appendChild(rl);
      const box = mk('input', { type: 'search', className: 'indsearch', value: q, spellcheck: false, placeholder: `Search ${sp.indicators.length} indicators: name, id, category, what it does…`, title: 'every word must match; "exact phrase"; -word leaves matches out; cat:book, id:, unit:, pane:price, is:composite' });
      metaEl = mk('div', { className: 'indmeta dim small' });
      head.append(top, box, metaEl); bodyEl = mk('div'); el.append(head, bodyEl);
      box.oninput = () => { q = box.value; sel = 0; renderBody(); };
      box.onkeydown = (ev) => {
        if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp') { if (!items.length) return; ev.preventDefault(); sel = (sel + (ev.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length; items.forEach((r, i) => r.classList.toggle('sel', i === sel)); items[sel].scrollIntoView({ block: 'nearest' }); }
        else if (ev.key === 'Enter') { if (q.trim() && items[sel]) { ev.preventDefault(); items[sel].click(); } }
        else if (ev.key === 'Escape') { ev.preventDefault(); if (q) { q = ''; box.value = ''; sel = 0; renderBody(); } else closePopover(); }
      };
      renderBody();
    };
    const pop = showPopover(anchor, build);
    const sb = pop && pop.querySelector('.indsearch'); if (sb) sb.focus();
  }

  // ------------------------------------------------------------------ regimes
  _regimeDefs() { return (this.state.regimes || []).map((r) => ({ key: r.key, name: r.name, color: r.color, on: r.on !== false, lagMs: r.lagMs || 0, step_s: r.step_s || 5, spec: specFromForm(r.form) })); }
  _applyRegimes() {
    const e = this.engine; if (!e) return;
    e.x.onRegime = () => { if (this._rgHook) this._rgHook(); };
    e.x.setRegimes(this._regimeDefs());
    const n = (this.state.regimes || []).filter((r) => r.on !== false).length;
    this.regBtn.textContent = n ? `Regimes (${n}) ▾` : 'Regimes ▾'; this.regBtn.classList.toggle('on', n > 0);
  }
  _setRegs(list) { this.setSetting('regimes', list); }

  /** The regimes menu: each regime is conditions on indicators (states, value bands, rolling z-score / percentile in minutes or prints, all / any, confirm / hold), shaded on the chart where it holds. */
  async regimeMenu(anchor) {
    const [sp, meta] = await Promise.all([indicatorSpecs(true), plotsMeta()]);
    const lookup = { indicators: sp.indicators, states: meta.states || {} };
    ensureRegimeStyle();
    if (!document.getElementById('rg-exprs')) document.body.append(Object.assign(document.createElement('datalist'), { id: 'rg-exprs' }));
    const dl = document.getElementById('rg-exprs'); dl.textContent = '';
    for (const t of [...(meta.builtins || ['price', 'mid', 'spread_bps', 'tod']), ...sp.indicators.flatMap((i) => [i.id, ...((i.outputs || []).length > 1 ? i.outputs.map((o) => `${i.id}.${o.key}`) : [])]),
      ...(meta.functions || []).filter((f) => f.causal).map((f) => f.sig)]) dl.append(new Option(t));
    const mk = (tag, props, ...kids) => { const e = Object.assign(document.createElement(tag), props || {}); for (const k of kids) e.append(k); return e; };
    const regs = () => this.state.regimes || [];
    const open = (this._rgOpen = this._rgOpen || new Set());
    const sums = new Map();
    const sumText = (r) => {
      const st = this.engine.x.regimeState(r.key), d = st.data;
      if (r.on === false) return { t: 'off', err: false };
      if (!specFromForm(r.form)) return { t: 'add a valid condition', err: false };
      if (d && d.error) return { t: d.error, err: true };
      if (!d) return { t: st.busy ? 'working out when it holds…' : 'waiting for the chart', err: false };
      const rp = this.engine.replay && this.engine.clockMs != null;
      return { t: `${(100 * d.coverage).toFixed(1)}% of ${d.n_window.toLocaleString()} points · ${d.episodes.length} episode${d.episodes.length === 1 ? '' : 's'}${d.n_blank ? ` · ${d.n_blank.toLocaleString()} could not be judged (warming up, or a halt)` : ''}${rp ? ' · up to the clock' : ''}${st.busy ? ' · updating…' : ''}  (${d.compute_ms} ms)`, err: false };
    };
    const paintSums = () => { for (const [k, [el, r]] of sums) { if (!el.isConnected) continue; const s = sumText(regs().find((x) => x.key === k) || r); el.textContent = s.t; el.className = s.err ? 'warnbox' : 'dim small'; } };
    const build = (el) => {
      el.textContent = ''; el.classList.add('rgui'); el.style.minWidth = '440px'; el.style.maxWidth = '560px'; el.style.maxHeight = '80vh'; el.style.overflow = 'auto'; sums.clear();
      const head = mk('div', { className: 'pophead', textContent: 'Regimes: shade where indicator conditions hold' });
      const dbtn = iconBtn(mk('button', { className: 'pbtn', title: 'the expression language the conditions use: functions, windows in seconds or ticks, indicators' }), 'docs', 'Docs ?'); dbtn.onclick = () => openCompositeDocs({ tab: 'functions' });
      head.appendChild(dbtn); el.appendChild(head);
      const nb = mk('button', { className: 'addind', title: 'pick an indicator and set a range for it' }, withIcon('plus', 'New regime'));
      nb.onclick = () => {
        const first = (this.state.indicators || [])[0], n = regs().length, key = `rg-${Date.now().toString(36)}`;
        const expr = first ? first.id : 'trades_per_min';
        open.add(key);
        this._setRegs([...regs(), { key, name: `Regime ${n + 1}`, color: REGIME_COLORS[n % REGIME_COLORS.length], on: true, lagMs: 0, step_s: 5, form: newForm(expr, lookup) }]); build(el);
      };
      el.appendChild(mk('div', { className: 'indcat' }, nb));
      if (!regs().length) el.appendChild(mk('div', { className: 'dim small', style: 'padding:4px 8px 8px', textContent: 'A regime is "this indicator is in this range": pick an indicator (or an expression such as rz(kalman_intensity, 1800)), set the range, and the stretches of the day where it holds are shaded here. In Replay it only knows what the clock has reached.' }));
      for (const r of regs()) {
        const upd = () => { this._setRegs([...regs()]); build(el); };
        const det = mk('details', { open: open.has(r.key), className: 'indrow' });
        det.ontoggle = () => { if (det.open) open.add(r.key); else open.delete(r.key); };
        const sw = mk('span', { className: 'swatch', style: `background:${r.color}` });
        const on = mk('input', { type: 'checkbox', checked: r.on !== false, title: 'show this regime' }); on.onchange = () => { r.on = on.checked; upd(); };
        const rm = mk('button', { className: 'pbtn', title: 'remove this regime' }, icon('x')); rm.onclick = (ev) => { ev.preventDefault(); this._setRegs(regs().filter((x) => x.key !== r.key)); build(el); };
        det.appendChild(mk('summary', { style: 'cursor:pointer' }, sw, mk('b', { textContent: r.name }), mk('span', { className: 'dim small', textContent: `  ${formText(r.form)}`.slice(0, 70) }), on, rm));
        const field = (label, node, title) => { const l = mk('label', { className: 'setrow', title: title || '' }); l.append(mk('span', { textContent: label })); l.appendChild(node); det.appendChild(l); return node; };
        const nm = field('Name', mk('input', { type: 'text', value: r.name, style: 'width:200px' })); nm.onchange = () => { r.name = nm.value.trim() || r.name; upd(); };
        const cl = field('Colour', mk('input', { type: 'color', value: r.color })); cl.onchange = () => { r.color = cl.value; upd(); };
        const box = mk('div'); det.appendChild(box);
        const redraw = () => renderConditions(box, r.form, { lookup, listId: 'rg-exprs', onChange: () => { this._setRegs([...regs()]); redraw(); paintSums(); } });
        redraw();
        const add = mk('button', { className: 'pbtn', title: 'another indicator or expression to combine' }, withIcon('plus', 'condition'));
        add.onclick = () => { r.form.conds.push({ expr: '', kind: 'range', states: [], text: '', window_min: 30, invert: false }); upd(); };
        const comb = mk('select', { title: 'all conditions must hold, or any one' }); comb.add(new Option('all must hold', 'all', false, r.form.combine !== 'any')); comb.add(new Option('any one holds', 'any', false, r.form.combine === 'any')); comb.onchange = () => { r.form.combine = comb.value; upd(); };
        det.appendChild(mk('div', { className: 'row' }, add, comb));
        const num = (label, key, title, store, w = 64) => { const i = mk('input', { type: 'number', value: store[key] || 0, min: 0, step: 'any', style: `width:${w}px`, title }); i.onchange = () => { store[key] = Math.max(0, +i.value || 0); upd(); }; return mk('label', { className: 'dim small', title }, `${label} `, i); };
        det.appendChild(mk('div', { className: 'row' }, num('confirm (s)', 'confirm_s', 'in only after the conditions have held this many seconds', r.form), num('hold (s)', 'hold_s', 'stay in for this long after they last held', r.form),
          num('lag (ms)', 'lagMs', 'pipeline latency: every value is as of this long before its time', r, 70), num('step (s)', 'step_s', 'the regime is evaluated on a fixed grid of this many seconds (1 to 60): an episode starts on a step', r)));
        const s = mk('div', { className: 'dim small', style: 'padding:2px 0' }); det.appendChild(s); sums.set(r.key, [s, r]);
        el.appendChild(det);
      }
      el.appendChild(mk('div', { className: 'dim small', style: 'padding:4px 8px 8px', textContent: 'Everything is causal: a moment is in or out from data up to it (minus the lag). The shading is a strip along the top of the chart (one row per regime) and a light fill behind every pane; the legend gives the share of the day and the episode count.' }));
      paintSums();
    };
    this._rgHook = () => paintSums();
    showPopover(anchor, build);
  }

  // ------------------------------------------------------------------ print filter
  filterMenu(anchor) {
    showPopover(anchor, (el) => {
      el.style.minWidth = '280px'; el.style.maxHeight = '70vh'; el.style.overflow = 'auto';
      const h = document.createElement('div'); h.className = 'pophead'; h.textContent = 'Hide prints carrying these condition codes'; el.appendChild(h);
      const cur = new Set(this.state.hideCodes || []);
      const commit = () => this.setSetting('hideCodes', [...cur].sort((a, b) => a - b));
      for (const code of Object.keys(App.cond).map(Number).sort((a, b) => a - b)) {
        const row = document.createElement('label'); row.className = 'setrow'; row.append(Object.assign(document.createElement('span'), { textContent: `${code}  ${App.cond[code]}` }));
        const cb = Object.assign(document.createElement('input'), { type: 'checkbox', checked: cur.has(code) }); cb.onchange = () => { if (cb.checked) cur.add(code); else cur.delete(code); commit(); }; row.appendChild(cb); el.appendChild(row);
      }
      const other = document.createElement('label'); other.className = 'setrow'; other.append(Object.assign(document.createElement('span'), { textContent: 'Other codes (comma list)' }));
      const known = new Set(Object.keys(App.cond).map(Number));
      const oi = Object.assign(document.createElement('input'), { size: 10, value: [...cur].filter((c) => !known.has(c)).join(','), placeholder: 'e.g. 53,55' });
      oi.onchange = () => { for (const c of [...cur]) if (!known.has(c)) cur.delete(c); for (const x of oi.value.split(',')) { const n = parseInt(x, 10); if (Number.isFinite(n) && n >= 0 && n < 1000) cur.add(n); } commit(); };
      other.appendChild(oi); el.appendChild(other);
      const clr = document.createElement('button'); clr.textContent = 'Show all prints'; clr.style.margin = '4px 8px'; clr.onclick = () => { cur.clear(); commit(); closePopover(); }; el.appendChild(clr);
      const note = document.createElement('div'); note.className = 'dim small'; note.style.padding = '2px 8px 8px';
      note.textContent = 'Applies to this chart, its candles and its indicators. Names come from docs/massive_trade_conditions.json (partial); a code without a name still filters. The Tape, quote and cross-market panels still count every print.'; el.appendChild(note);
    });
  }

  // ------------------------------------------------------------------ annotations
  async _loadAnns() {
    if (!this.cur) return; const { ticker, date } = this.cur;
    try { const r = await j(`/api/annotations?ticker=${ticker}&date=${date}`); if (this.cur && this.cur.ticker === ticker && this.cur.date === date) this.engine.x.setAnnotations(r.annotations); } catch (e) { /* none */ }
  }
  annotateMenu(anchor) {
    showPopover(anchor, (el) => {
      const h = document.createElement('div'); h.className = 'pophead'; h.textContent = 'Annotate: pick a tool, then click the chart'; el.appendChild(h);
      for (const [v, t] of [[null, 'Off (pan / zoom)'], ['note', 'Note at a point'], ['hline', 'Price line'], ['vline', 'Time line'], ['erase', 'Erase (click one)']]) {
        const b = document.createElement('button'); b.className = 'menuitem'; b.replaceChildren(withIcon(this.engine.x.tool === v ? 'radio-on' : 'radio-off', t));
        b.onclick = () => { this.setTool(v); closePopover(); }; el.appendChild(b);
      }
      const n = this.engine.x.anns.length, d = document.createElement('div'); d.className = 'dim small'; d.style.padding = '4px 8px 8px';
      d.textContent = `${n} annotation${n === 1 ? '' : 's'} on ${this.cur ? this.cur.ticker + ' ' + this.cur.date : 'this chart'}. In Replay an annotation is hidden until the clock reaches its time, and nothing can be placed right of the clock. Saved in user/annotations.json.`; el.appendChild(d);
    });
  }
  setTool(v) { this.engine.x.tool = v; this.engine.ov.style.cursor = v ? 'cell' : 'crosshair'; this.annBtn.classList.toggle('on', !!v); this.annBtn.textContent = v ? `Annotate: ${v} ▾` : 'Annotate ▾'; }
  _ask(x, y, title, cb) {
    const box = document.createElement('div'); box.className = 'askbox'; box.style.left = Math.min(x, this.hostWrap.clientWidth - 260) + 'px'; box.style.top = Math.max(4, y - 10) + 'px';
    const inp = Object.assign(document.createElement('input'), { placeholder: title, size: 28, maxLength: 500 }); box.appendChild(inp); this.hostWrap.appendChild(box); inp.focus();
    let done = false; const fin = (v) => { if (done) return; done = true; box.remove(); cb(v); };
    inp.onkeydown = (e) => { e.stopPropagation(); if (e.key === 'Enter') fin(inp.value.trim()); else if (e.key === 'Escape') fin(null); };
    inp.onblur = () => fin(null);
  }
  async _onTool(ev) {
    if (!this.cur) return; const { ticker, date } = this.cur;
    const post = async (text) => { await j(`/api/annotations?ticker=${ticker}&date=${date}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ kind: ev.tool, t_ms: ev.t_ms, price: ev.price, text }) }); await this._loadAnns(); };
    if (ev.tool === 'erase') { await j(`/api/annotations/${ev.hit.id}?ticker=${ticker}&date=${date}`, { method: 'DELETE' }); await this._loadAnns(); return; }
    this._ask(ev.x, ev.y, ev.tool === 'note' ? 'note text, Enter to save' : 'label (optional), Enter to save', (v) => { if (v !== null) post(v).catch((e) => console.error(e)); });
  }

  _banner(kind, text) { const d = document.createElement('div'); d.className = 'banner ' + kind; d.textContent = text; this.banners.appendChild(d); }

  async onContext(ctx) {
    if (!this.engine) return;
    const { ticker, date } = ctx || {};
    this.tickerInput.value = ticker || '';
    if (!ticker || !date) { return; }
    if (this.cur && this.cur.ticker === ticker && this.cur.date === date) return;
    const tok = ++this._tok; this.cur = { ticker, date };
    this.banners.textContent = '';
    this.api.setTitle(`${ticker} ${date}`);
    let meta;
    try { meta = await j(`/api/day?ticker=${ticker}&date=${date}`); }
    catch (e) { if (tok === this._tok) this._banner('warn', e.status === 403 ? 'That day is in sealed 2025 (D40). Turn on "show sealed 2025" to open it.' : `Could not open ${ticker} ${date}: ${e.body || e}`); return; }
    if (tok !== this._tok) return;
    this.meta = meta;
    const t = meta.trades || {}, q = meta.quotes || {};
    if (meta.sealed_day) this._banner('seal', 'SEALED YEAR (D40): 2025 is reserved for the strategy book.');
    if (t.possible_row_cap) this._banner('warn', `Trades may be row-capped: ${t.n.toLocaleString()} rows; first print ${t.first_print_min_after_0400} min after 04:00 ET. The start of the session may be missing.`);
    if (!t.n) this._banner('warn', 'No trades for this ticker on this date.');
    if (t.n && !q.n) this._banner('warn', 'No quotes for this event (trades-only): no bid/ask, side colouring or quote age.');
    if (meta.prior_close && meta.prior_close.price == null) this._banner('warn', `No prior close (${meta.prior_close.note || meta.prior_close.source}); % mode unavailable.`);
    this.engine.clockMs = null;
    if (meta.start) noteStart(date, meta.start.start_ms);
    this.engine.startMs = startFor(date);                                  // 'start at end of yesterday': set before the day so the axis and default view begin there
    await this.engine.setDay(meta);
    if (tok !== this._tok) return;
    this.engine.setConfig({ mbo: this._mboOn() }); this._syncMbo();          // this day's meta says whether it has MBO
    this._applyBt();
    this._loadAnns();
    const d = meta.data_ms || [0, meta.day_ms];
    App.setClockRange(d, true, date);
    bus.emit('day-opened', { panel: this, meta });
  }
}
