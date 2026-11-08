// Chart panel: toolbar + the custom canvas engine. Several can coexist (each with its own link group or ticker);
// all follow the one shared clock and the global Replay/Hindsight mode.
import { ChartEngine } from '../engine/chart.js';
import { StatePoller } from '../engine/panels.js';
import { fmtNum } from '../engine/format.js';
import { Panel } from './panel.js';
import { App, bus, ctxOf, j, setCtx } from './store.js';

const DEFAULTS = {
  mode: 'dots', barSeconds: 60, yMode: 'price', log: false, quotes: true, volume: true, spread: false, qageLine: false, autoY: true,
  dotSize: 2, quoteWidth: 1, rawPerPx: 50, spreadUnit: 'bps',
  buyColor: '#2fbf8f', sellColor: '#ef5b57', upColor: '#2fbf8f', downColor: '#ef5b57', bidColor: '#2fbf8f', askColor: '#ef5b57',
};

export class ChartPanel extends Panel {
  constructor() { super('chart', 'Chart'); this.state = { ...this.state, ...DEFAULTS }; this.cur = null; this._tok = 0; this.meta = null; }

  settingsSchema() {
    return [
      { key: 'dotSize', label: 'Dot size (px)', type: 'number', min: 1, max: 6, default: 2 },
      { key: 'quoteWidth', label: 'Bid/ask line width', type: 'number', min: 1, max: 4, default: 1 },
      { key: 'rawPerPx', label: 'Max dots per pixel column', type: 'number', min: 5, max: 400, default: 50 },
      { key: 'spreadUnit', label: 'Spread pane unit', type: 'select', options: [['bps', 'bps of mid'], ['cents', 'cents']], default: 'bps' },
      { key: 'buyColor', label: 'Buy (at/above ask)', type: 'color', default: DEFAULTS.buyColor }, { key: 'sellColor', label: 'Sell (at/below bid)', type: 'color', default: DEFAULTS.sellColor },
      { key: 'upColor', label: 'Up candle / whisker', type: 'color', default: DEFAULTS.upColor }, { key: 'downColor', label: 'Down candle / whisker', type: 'color', default: DEFAULTS.downColor },
      { key: 'bidColor', label: 'Bid line', type: 'color', default: DEFAULTS.bidColor }, { key: 'askColor', label: 'Ask line', type: 'color', default: DEFAULTS.askColor },
    ];
  }

  build() {
    const tools = this.tools = document.createElement('div'); tools.className = 'ctools';
    const mk = (txt, title, fn, cls = '') => { const b = document.createElement('button'); b.textContent = txt; b.title = title; b.className = cls; b.onclick = fn; return b; };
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
    tg('log', 'Log', 'log price scale'); tg('quotes', 'Bid/ask', 'bid and ask lines'); tg('volume', 'Vol', 'volume pane'); tg('spread', 'Spread', 'spread pane');
    tg('qageLine', 'Q age', 'quote age line (log scale)'); tg('autoY', 'Auto-Y', 'auto-scale price to the visible data');
    tools.appendChild(mk('Fit', 'fit the data', () => this.engine.fitData())); tools.appendChild(mk('Session', 'whole 04:00-20:00 session', () => this.engine.fitSession()));
    this.allBtn = mk('All days', 'show every session we have for this name (up to T-3 .. T+3; nights and weekends are skipped)', () => this.engine.fitAll()); tools.appendChild(this.allBtn);
    tools.appendChild(mk('PNG', 'save the chart as PNG', () => { const a = document.createElement('a'); a.href = this.engine.toPNG(); a.download = `${this.cur?.ticker || 'chart'}_${this.cur?.date || ''}.png`; a.click(); }));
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
    this.poller = new StatePoller(() => (this.cur && App.clock.t != null ? { ticker: this.cur.ticker, date: this.cur.date, clock: App.clock.t, n: 1 } : null),
      (st) => { this.engine.clockQuote = st.quote; this.engine.invalidate(); });
    this.offClock = App.clock.on((kind, c, extra) => {
      if (kind === 'tick' || kind === 'set') { this.engine.setClock(c.t, { jump: kind === 'set' && extra.jump }); this.poller.poke(kind === 'set'); }
    });
    this.offMode = bus.on('mode', () => { this.engine.setReplay(App.replay); if (App.replay && App.clock.t != null) this.engine.setClock(App.clock.t, { jump: true }); });
    this.offFollow = bus.on('follow', () => { this.engine.follow = App.follow; });
    if (App.replay) this.engine.setReplay(true);
    this.applyAll();
  }

  onDispose() {
    this.offClock && this.offClock(); this.offMode && this.offMode(); this.offFollow && this.offFollow();
    this.engine && this.engine.destroy();
    if (window.__engine === this.engine) window.__engine = null;
  }

  /** Push every saved setting into the engine and the toolbar. */
  applyAll() {
    const s = this.state, e = this.engine;
    e.theme = { ...e.theme, buy: s.buyColor, sell: s.sellColor, up: s.upColor, down: s.downColor, bid: s.bidColor, ask: s.askColor, dotSize: s.dotSize, quoteWidth: s.quoteWidth };
    e.setConfig({ mode: s.mode, barSeconds: s.barSeconds, yMode: s.yMode, log: s.log, quotes: s.quotes, volume: s.volume, spread: s.spread, qageLine: s.qageLine, spreadUnit: s.spreadUnit, rawPerPx: s.rawPerPx, autoY: s.autoY });
    this.modeSel.value = s.mode === 'dots' ? 'dots' : String(s.barSeconds);
    for (const k of Object.keys(this.toggles)) this.toggles[k].classList.toggle('on', k === 'yMode' ? s.yMode === 'pct' : !!s[k]);
    e.invalidate();
  }
  onSetting() { this.applyAll(); }
  serialize() { this.state.autoY = this.engine ? this.engine.cfg.autoY : this.state.autoY; return { ...this.state }; }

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
    await this.engine.setDay(meta);
    if (tok !== this._tok) return;
    const d = meta.data_ms || [0, meta.day_ms];
    App.setClockRange(d, true, date);
    bus.emit('day-opened', { panel: this, meta });
  }
}
