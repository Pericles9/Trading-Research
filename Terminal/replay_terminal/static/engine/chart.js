// ChartEngine: a purpose-built Canvas2D price/volume chart with dynamic level of detail.
//
//  * Zoomed in  -> every print is a dot (written straight into an ImageData buffer, so 250k dots cost ~ms).
//  * Zoomed out -> per-time-bin aggregates (high-low whiskers + volume), 1-2-5 bins on a fixed grid.
//  * The view changes the instant you wheel/drag: the picture is re-projected from the buffers already in memory
//    (a whole-session `coarse` buffer is always available), while a debounced fetch swaps in finer data.
//    Nothing ever waits on the network to paint, and nothing blanks while it loads.
//
// Time axis unit: float64 ms since 04:00 ET. Price axis: price | % from prior close, linear | log.
import { DAY_START_MS, fmtClock, fmtNum, fmtPrice, linearTicks, logTicks, timeTicks, toEpochNs } from './format.js';
import { LodSource } from './data.js';
import { Extras } from './extras.js';
import { MboLayer } from './mbo.js';

export const DEFAULT_THEME = {
  bg: '#111213', grid: '#222528', axis: '#35383d', text: '#9a9ea3', textStrong: '#d1d3d7',
  buy: '#3da57f', sell: '#d9645f', neutral: '#93979c', up: '#3da57f', down: '#d9645f',
  bid: '#3da57f', ask: '#d9645f', pre: 'rgba(82,106,188,0.10)', post: 'rgba(196,139,74,0.09)',
  prior: '#c9a04e', cross: '#d4a64a', close: '#a79bd8', gap: 'rgba(238,240,243,0.07)', halt: 'rgba(221,94,94,0.20)', halt2: 'rgba(221,94,94,0.11)', haltText: '#f5a39e',
  crosshair: '#7c8187', dotSize: 2, quoteWidth: 1, font: '11px "Source Sans 3", Segoe UI, system-ui, sans-serif',
};

const AXIS_R = 68, AXIS_B = 22, RAW_COL_PX = 3;

function css2abgr(hex, a = 255) {           // '#rrggbb' -> little-endian ABGR for Uint32 ImageData writes
  const n = parseInt(hex.slice(1), 16);
  return ((a << 24) | (((n) & 255) << 16) | (((n >> 8) & 255) << 8) | ((n >> 16) & 255)) >>> 0;
}
function lowerBound(arr, v, lo = 0, hi = arr.length) {
  while (lo < hi) { const m = (lo + hi) >>> 1; if (arr[m] < v) lo = m + 1; else hi = m; }
  return lo;
}

export class ChartEngine {
  constructor(host, opts = {}) {
    this.host = host;
    this.theme = { ...DEFAULT_THEME, ...(opts.theme || {}) };
    this.onStatus = opts.onStatus || (() => {});
    this.condName = opts.condName || (() => '');
    this.cfg = { mode: 'dots', barSeconds: 60, yMode: 'price', log: false, quotes: true, volume: true, autoY: true,
      rawPerPx: 50, rawBudget: null, spread: false, qageLine: false, spreadUnit: 'bps', quoteAge: { warnS: 1, badS: 10 }, ...(opts.cfg || {}) };
    host.style.overflow = 'hidden';          // the host must be positioned (relative/absolute) by the page CSS
    this.cv = document.createElement('canvas'); this.ov = document.createElement('canvas');
    for (const c of [this.cv, this.ov]) { c.style.cssText = 'position:absolute;left:0;top:0;width:100%;height:100%'; host.appendChild(c); }
    this.ov.style.cursor = 'crosshair';
    this.tip = document.createElement('div');
    this.tip.style.cssText = 'position:absolute;display:none;pointer-events:none;z-index:5;background:#1c1e20ee;border:1px solid #35383d;' +
      'border-radius:3px;padding:6px 8px;font:12px "Source Sans 3", Segoe UI,system-ui,sans-serif;color:#d1d3d7;white-space:pre;line-height:1.45';
    host.appendChild(this.tip);
    this.dotCv = document.createElement('canvas');
    const urlFor = (kind, p) => this._url(kind, p);
    this.trades = new LodSource('trades', urlFor); this.bars = new LodSource('bars', urlFor); this.quotes = new LodSource('quotes', urlFor);
    this.meta = null; this.dayMs = 57600000; this.view = { x0: 0, x1: this.dayMs, y0: 0, y1: 1 };
    this.axisLo = 0; this.axisHi = this.dayMs; this.sessions = [];       // multi-day: sessions laid end to end, event day at 0
    this.startMs = null;                                                  // 'start at end of yesterday': ms (negative) where the day starts, or null (see store.js startFor)
    this._axisLoMeta = 0;
    this.prior = null; this.markers = []; this.mouse = null; this.hover = null;
    this.clockMs = null; this.replay = false; this.follow = true; this.clockQuote = null; this._hoverQ = null; this._hoverQAt = 0;
    this.frameTimes = []; this.staleFrames = 0; this.staleWidthSum = 0; this.framesDrawn = 0; this.drawn = { n: 0, mode: '-' };
    this.x = new Extras(this);                                  // indicators + annotations (extras.js)
    this.mbo = new MboLayer(this);                              // Nasdaq MBO top of book, off unless cfg.mbo and the day has it (mbo.js)
    this._dirty = true; this._fetchTimer = null; this._lastStatus = 0; this._w = 0; this._h = 0; this._dpr = 1;
    this._bind();
    this._ro = new ResizeObserver(() => { this._resize(); this.invalidate(); this._scheduleFetch(0); });
    this._ro.observe(host);
    this._resize();
    const loop = () => { if (this._dirty) { this._dirty = false; this.render(); } this._raf = requestAnimationFrame(loop); };
    this._raf = requestAnimationFrame(loop);
  }

  destroy() { cancelAnimationFrame(this._raf); clearTimeout(this._statusT); this._ro.disconnect(); for (const s of [this.trades, this.bars, this.quotes]) s.abort(); this.mbo.abort(); }
  invalidate() { this._dirty = true; }

  // ------------------------------------------------------------------ data / day
  _url(kind, p) {
    const m = this.meta;
    const q = new URLSearchParams({ ticker: m.ticker, date: m.date, t0: p.t0, t1: p.t1, nbins: p.nbins || 2048, seq: p.seq });
    if (p.margin) q.set('margin', p.margin);
    if (this.cfg.cx && kind !== 'quotes') q.set('cx', this.cfg.cx);                // print filter: condition codes whose prints are hidden
    if (kind === 'bars') q.set('seconds', p.seconds || this.cfg.barSeconds);
    if (this.replay && this.clockMs != null) q.set('clock', this.clockMs);
    if (p.force) q.set('force', p.force);
    // dots are only individually distinguishable up to a few dozen per pixel column; past that, whiskers say the same thing
    q.set('raw_budget', this.cfg.rawBudget || Math.max(5000, Math.round(this.cfg.rawPerPx * this._pw())));
    return `/api/lod/${kind}?${q}`;
  }

  async setDay(meta) {
    this.meta = meta; this.dayMs = meta.day_ms;
    this.t0400 = meta.t0400_ns_s;
    this.sessions = meta.sessions || [];
    this._axisLoMeta = meta.axis_ms ? meta.axis_ms[0] : 0; this.axisHi = meta.axis_ms ? meta.axis_ms[1] : this.dayMs;
    this.axisLo = Math.min(this._axisLoMeta, this.startMs != null ? this.startMs : Infinity);
    this.prior = meta.prior_close && meta.prior_close.price != null ? meta.prior_close.price : null;
    this.markers = meta.markers || [];
    for (const s of [this.trades, this.bars, this.quotes]) s.reset();
    this.mbo.reset();
    this.x.reset(); this.x.setAnnotations([]);
    this.hover = null; this.tip.style.display = 'none';
    this.fitData(false);
    this.invalidate();
    await this._fetchCoarse();
    this.invalidate();
    this._scheduleFetch(0);
  }

  async _fetchCoarse() {
    const full = { t0: 0, t1: this.dayMs, nbins: 3000 };
    const jobs = [];
    if (this.cfg.mode === 'dots') jobs.push(this.trades.fetch(full, 'coarse').then(d => { if (d) this.trades.coarse = d; }));
    else jobs.push(this.bars.fetch({ ...full }, 'coarse').then(d => { if (d) this.bars.coarse = d; }));
    jobs.push(this.quotes.fetch(full, 'coarse').then(d => { if (d) this.quotes.coarse = d; }));
    await Promise.all(jobs.map(j => j.catch(e => console.error(e))));
  }

  fitData(redraw = true) {
    const d = this.meta && this.meta.data_ms;
    const lo0 = this.startMs != null ? this.startMs : null;                // with the start setting on every default view begins at the prior close
    if (d && d[1] > d[0]) { const pad = Math.max((d[1] - d[0]) * 0.03, 1); this.view.x0 = lo0 != null ? lo0 : Math.max(0, d[0] - pad); this.view.x1 = Math.min(this.dayMs, d[1] + pad); }
    else { this.view.x0 = lo0 != null ? lo0 : 0; this.view.x1 = this.dayMs; }
    this.cfg.autoY = true;
    if (redraw) { this.invalidate(); this._scheduleFetch(0); }
  }
  fitSession() { this.view.x0 = this.startMs != null ? this.startMs : 0; this.view.x1 = this.dayMs; this.invalidate(); this._scheduleFetch(0); }
  /** Every session we have for this name (T-3 .. T+3), nights and weekends skipped. */
  fitAll() { const pad = (this.axisHi - this.axisLo) * 0.01; this.view.x0 = this.axisLo - pad; this.view.x1 = this.axisHi + pad; this.cfg.autoY = true; this.invalidate(); this._scheduleFetch(0); }
  get multi() { return this.sessions.length > 1; }
  /** The setting changed (or the day's start became known): move the axis and re-fit the default view. */
  setStart(ms) {
    this.startMs = ms;
    this.axisLo = Math.min(this._axisLoMeta, ms != null ? ms : Infinity);
    if (this.meta) { this.fitData(false); this.invalidate(); this._scheduleFetch(0); }
  }
  _sessAt(ms) { const ss = this.sessions; for (const s of ss) if (ms >= s.off_ms && ms < s.off_ms + this.dayMs) return s; return ms < 0 ? ss[0] : ss[ss.length - 1]; }
  /** Time label: in a multi-session chart prefixed by the session's date (MM-DD). */
  _stamp(ms, digits) { if (!this.multi) return fmtClock(ms, digits); const s = this._sessAt(ms); return `${s.date.slice(5)} ${fmtClock(ms - s.off_ms, digits)}`; }

  setConfig(patch) {
    const modeChanged = patch.mode && patch.mode !== this.cfg.mode;
    const barsChanged = patch.barSeconds && patch.barSeconds !== this.cfg.barSeconds;
    const cxChanged = 'cx' in patch && (patch.cx || '') !== (this.cfg.cx || '');
    const oldSide = this.cfg.mboSide, oldScale = this.cfg.mboScale;
    Object.assign(this.cfg, patch);
    if ('yMode' in patch || 'log' in patch) this.cfg.autoY = true;
    if (this.meta && (modeChanged || barsChanged)) {
      this.bars.reset(); this.trades.detail = null;
      if (modeChanged || barsChanged) this._fetchCoarse().then(() => { this.invalidate(); this._scheduleFetch(0); });
    }
    if (this.meta && cxChanged) {                                                // buffers built with another filter must never be reused
      this.trades.reset(); this.bars.reset(); this.x.reset();
      this._fetchCoarse().then(() => { this.invalidate(); this._scheduleFetch(0); });
    }
    this.invalidate();
    if (patch.mbo === false) this.mbo.reset();                                          // switched off: free the held picture
    if (('mboSide' in patch && patch.mboSide !== oldSide) || ('mboScale' in patch && patch.mboScale !== oldScale)) this.mbo.recolor();                  // colours only: repaint the held picture, no request
    if ('quotes' in patch || 'spread' in patch || 'qageLine' in patch || 'mbo' in patch || 'mboHeat' in patch || 'mboLines' in patch || 'mboTrades' in patch || 'mboProfile' in patch || 'mboAgg' in patch) this._scheduleFetch(0);
  }

  setView(x0, x1) {
    const span = Math.min(Math.max(x1 - x0, 0.02), (this.axisHi - this.axisLo) * 1.04);
    this.view.x0 = x0; this.view.x1 = x0 + span;
    this._clampView(); this.invalidate(); this._scheduleFetch();
  }
  _clampView() {
    const v = this.view, span = v.x1 - v.x0, aw = this.axisHi - this.axisLo, lo = this.axisLo - 0.02 * aw, hi = this.axisHi + 0.02 * aw;
    if (v.x0 < lo) { v.x0 = lo; v.x1 = lo + span; }
    if (v.x1 > hi) { v.x1 = hi; v.x0 = hi - span; }
  }

  /** Throttle, not debounce: while the user is still zooming/panning a fetch fires every `delay` ms with the CURRENT
   *  view, so finer data arrives during the motion instead of only after it stops. A pending timer always fires after
   *  the latest view change, so the final view is always served. */
  _scheduleFetch(delay = 60) {
    if (this._fetchTimer) return;
    this._fetchTimer = setTimeout(() => { this._fetchTimer = null; this._ensureData(); this.x.refetch(); this.mbo.refetch(); }, delay);
  }

  _active() { return this.cfg.mode === 'dots' ? [this.trades] : [this.bars]; }

  _ensureData() {
    if (!this.meta) return;
    const { x0, x1 } = this.view, span = x1 - x0, pxPerMs = this._pw() / span;
    const rp = this.replay && this.clockMs != null, lim = rp ? this.clockMs : Infinity;
    const dataLo = this.multi ? this.axisLo : 0;                               // a lone session has no data before 04:00 (the pre-04:00 stretch is only the start setting's empty lead-in)
    const need0 = Math.max(dataLo, x0), need1 = Math.min(this.axisHi, x1, lim);       // replay: never ask for anything past the clock
    const now = performance.now();
    const needQ = this.cfg.quotes || this.cfg.spread || this.cfg.qageLine;
    const list = [...this._active(), ...(needQ ? [this.quotes] : [])];
    const refetchCoarse = (src) => src.fetch({ t0: 0, t1: this.dayMs, nbins: 3000 }, 'coarse').then(d => { if (d) { src.coarse = d; this.invalidate(); } }).catch(e => console.error(e));
    for (const src of list) {
      const c = src.coarse, gap = Math.max(60, 2 * src.lastFetchMs);            // adaptive spacing: never queue faster than the server answers
      if (c && c.hdr.mode === 'raw' && c.hdr.n_in_view === c.hdr.n && need0 >= -1e-6 && need1 <= this.dayMs + 1e-6) {          // the whole (clipped) event session is one raw buffer and the view is inside it
        src.detail = null;
        if (!(c.hdr.t1_ms >= Math.min(this.dayMs, lim) - 1e-6)) {              // replay: the clock has moved past what it holds
          if (now >= (src._next || 0)) { src._next = now + gap; refetchCoarse(src); } else this._scheduleFetch(src._next - now);
        }
        continue;
      }
      if (need1 < need0) continue;                                              // the whole view lies after the clock
      const d = src.detail;
      let ok = d && d.hdr.t0_ms <= need0 + 1e-6 && d.hdr.t1_ms >= need1 - 1e-6;
      if (ok && d.hdr.mode !== 'raw' && this._tainted(d)) ok = false;           // aggregate fetched at a later clock than now (stepped back)
      if (ok && src.kind !== 'bars' && d.hdr.mode === 'agg') ok = d.hdr.bin_ms * pxPerMs <= 2.0;
      if (ok && src.kind === 'bars') ok = d.hdr.seconds === this.cfg.barSeconds && (d.hdr.effective_seconds === d.hdr.seconds || span / (1000 * d.hdr.seconds) > 6000);
      if (!ok) {
        if (now < (src._next || 0)) this._scheduleFetch(src._next - now);
        else {
          src._next = now + gap;
          const p = { t0: need0, t1: need1, margin: 1.0, nbins: Math.ceil(this._pw() * 1.5 * 3) };
          if (src.kind === 'bars') p.seconds = this.cfg.barSeconds;
          src.fetch(p).then(d2 => { if (d2) { src.detail = d2; this.invalidate(); } }).catch(e => console.error(e));
        }
      }
      // the overview is only used where detail is missing; refresh it in replay when it is stale or from a later clock
      if (rp && c && (this._tainted(c) || c.hdr.t1_ms < lim - 2000) && now >= (src._cnext || 0)) { src._cnext = now + 500; refetchCoarse(src); }
    }
  }

  // ------------------------------------------------------------------ replay clock
  /** Replay mode: every response is clipped at the clock on the server BEFORE aggregation; drawing clips again here. */
  setReplay(on) {
    if (on === this.replay) return;
    this.replay = on;
    for (const x of [this.trades, this.bars, this.quotes]) x.reset();           // buffers from the other mode must never be reused
    this.x.reset(); this.mbo.reset();
    this.cfg.autoY = true; this.hover = null; this.tip.style.display = 'none';
    this.invalidate();
    if (this.meta) this._fetchCoarse().then(() => { this.invalidate(); this._scheduleFetch(0); });
  }

  setClock(ms, { jump = false } = {}) {
    const back = this.clockMs != null && ms < this.clockMs;
    this.clockMs = ms;
    if (this.replay && this.follow) this._followClock();
    if (this.replay) this._scheduleFetch(back || jump ? 0 : 60);
    this.invalidate();
  }

  _followClock() {
    const v = this.view, span = v.x1 - v.x0;
    if (this.clockMs > v.x0 + span * 0.92 || this.clockMs < v.x0) { v.x0 = this.clockMs - span * 0.8; v.x1 = v.x0 + span; this._clampView(); }
  }

  /** An aggregate fetched at a later clock than the current one (the user stepped back) may hold future prints in
   *  the bin that straddles the clock; such bins are not drawn and the buffer is refetched. Hindsight buffers have no clock. */
  _tainted(buf) {
    return this.replay && this.clockMs != null && !(buf.hdr.clock_ms != null && buf.hdr.clock_ms <= this.clockMs + 1e-9);
  }

  /** Markers as the clock sees them: in replay a future crossing / close / gap end must not be drawn. */
  _visibleMarkers() {
    if (!(this.replay && this.clockMs != null)) return this.markers;
    const c = this.clockMs, out = [];
    for (const m of this.markers) {
      if (m.t_ms > c) continue;
      if (m.kind === 'halt' && m.known_ms != null && m.known_ms > c) continue;         // a halt is only drawn once it is knowable (its first pause-state quote, or the reopen)
      if (m.kind === 'halt' && m.t_end_ms > c) { out.push({ ...m, t_end_ms: c, label: 'halted', detail: 'a halt that is still running at the replay clock (' + m.tier + ')' }); continue; }
      if (m.kind === 'gap' && m.t_end_ms > c) { out.push({ ...m, t_end_ms: c, label: 'no prints', detail: 'a gap that is still open at the replay clock' }); continue; }
      out.push(m);
    }
    return out;
  }

  // ------------------------------------------------------------------ quote age
  _ageColor(ageMs) {
    const s = ageMs / 1000, q = this.cfg.quoteAge;
    return s < q.warnS ? '#3da57f' : s < q.badS ? '#c9a04e' : '#d9645f';
  }
  static fmtAge(ms) {
    if (ms == null || !isFinite(ms)) return '–';
    if (ms < 1000) return ms.toFixed(ms < 10 ? 2 : 0) + ' ms';
    const s = ms / 1000;
    return s < 60 ? s.toFixed(2) + ' s' : `${Math.floor(s / 60)}m ${String(Math.floor(s % 60)).padStart(2, '0')}s`;
  }
  /** Prevailing quote at `ms` from the resident raw quote buffer; undefined when only aggregates are resident. */
  _quoteLocal(ms) {
    for (const sg of this._segments(this.quotes)) {
      if (ms < sg.a || ms > sg.b || sg.buf.hdr.mode !== 'raw' || sg.buf.hdr.n === 0) continue;
      const A = sg.buf.a, i = lowerBound(A.t, ms + 1e-9) - 1;
      if (i < 0) return null;
      const bid = A.bid[i], ask = A.ask[i];
      return { bid, ask, bsz: A.bsz[i], asz: A.asz[i], bex: A.bex[i], aex: A.aex[i], ageMs: ms - A.t[i], valid: bid > 0 && ask >= bid };
    }
    return undefined;
  }
  _requestHoverQuote(ms) {                                                     // aggregated view: ask the server, throttled
    const now = performance.now();
    if (now - this._hoverQAt < 120 || !this.meta) return;
    this._hoverQAt = now;
    fetch(`/api/quote?ticker=${this.meta.ticker}&date=${this.meta.date}&t=${ms}`).then(r => r.json()).then(j => {
      if (j.quote) { this._hoverQ = { q: { ...j.quote, ageMs: j.quote.age_ms }, ms }; this.invalidate(); }
    }).catch(() => {});
  }
  _drawQuoteHud(ctx) {
    const { L, theme: T } = this, m = this.mouse;
    let ref = null, src = '';
    if (m && m.x <= L.pw && m.y <= L.bottom) { ref = this._msAt(m.x); src = 'cursor'; }
    else if (this.clockMs != null) { ref = this.clockMs; src = 'clock'; }
    if (ref == null || ref < 0 || (this.replay && this.clockMs != null && ref > this.clockMs)) return;
    let q = this._quoteLocal(ref);
    if (q === undefined) {
      if (src === 'clock') q = this.clockQuote ? { ...this.clockQuote, ageMs: this.clockQuote.age_ms } : null;
      else { this._requestHoverQuote(ref); q = this._hoverQ && Math.abs(this._hoverQ.ms - ref) < Math.max(1000, (this.view.x1 - this.view.x0) / 20) ? this._hoverQ.q : null; }
    }
    ctx.font = T.font; ctx.textBaseline = 'middle'; ctx.textAlign = 'right';
    const age = q ? ChartEngine.fmtAge(q.ageMs) : '–';
    const txt = q ? `quote @${src}  ${fmtPrice(q.bid)} × ${fmtPrice(q.ask)}  (${q.bsz}×${q.asz})${q.valid ? '' : '  [invalid]'}   age ${age}` : `quote @${src}  none yet`;
    const w = ctx.measureText(txt).width + 16, x = L.pw - 8, y = 10;
    ctx.fillStyle = '#151618d9'; ctx.fillRect(x - w, y - 9, w, 20);
    ctx.fillStyle = q ? this._ageColor(q.ageMs) : T.text; ctx.fillRect(x - w, y - 9, 3, 20);       // age colour bar: green fresh, amber, red stale
    ctx.fillStyle = T.textStrong; ctx.fillText(txt, x - 6, y + 1);
  }

  // ------------------------------------------------------------------ layout / mapping
  _resize() {
    const dpr = window.devicePixelRatio || 1, w = this.host.clientWidth, h = this.host.clientHeight;
    this._w = w; this._h = h; this._dpr = dpr;
    for (const c of [this.cv, this.ov]) { c.width = Math.max(1, Math.round(w * dpr)); c.height = Math.max(1, Math.round(h * dpr)); }
    this._layout();
  }
  _layout() {
    const w = this._w, h = this._h, usable = h - AXIS_B;
    const volH = this.cfg.volume ? Math.round(usable * 0.2) : 0, sprH = this.cfg.spread ? Math.round(usable * 0.14) : 0;
    const ageH = this.cfg.qageLine ? Math.round(usable * 0.14) : 0;
    const all = this.x.subs(), fixedGaps = 6 * ((volH ? 1 : 0) + (sprH ? 1 : 0) + (ageH ? 1 : 0));
    // one pane per sub-pane indicator (a heat map counts for several: its spec weight); together they never take the price pane below 40% of
    // the height. Each pane shrinks (to 22 px per unit, then to a 16 px legend strip); when even that does not fit the rest are left out, and the last pane says how many
    const wts = all.map((x) => (x.spec && x.spec.heatmap && x.spec.heatmap.weight) || 1), wsum = wts.reduce((u, v) => u + v, 0);
    const avail = Math.max(0, usable - volH - sprH - ageH - fixedGaps - Math.round(usable * 0.4));
    const fit = all.length ? Math.floor((avail - 6 * all.length) / wsum) : 0;                // height of one unit with every gap paid
    let unit = 0, shown = all.length;
    if (all.length) {
      if (fit >= 22) unit = Math.min(Math.max(40, Math.round(usable * 0.14)), fit);
      else if (fit >= 16) unit = fit;
      else {
        unit = 16; let used = 0; shown = 0;
        for (let i = 0; i < all.length; i++) { const need = Math.round(unit * wts[i]) + 6; if (shown > 0 && used + need > avail) break; used += need; shown++; }
      }
    }
    const subs = all.slice(0, shown), hs = subs.map((_, i) => Math.round(unit * wts[i])), gaps = fixedGaps + 6 * subs.length;
    const ph = Math.max(10, usable - volH - sprH - ageH - hs.reduce((u, v) => u + v, 0) - gaps);
    const L = { pw: Math.max(10, w - AXIS_R), ph, vh: volH, sh: sprH, ah: ageH, W: w, H: h, hiddenSubs: all.length - shown };
    L.vy = ph + (volH ? 6 : 0); L.sy = L.vy + volH + (sprH ? 6 : 0); L.ay = L.sy + sprH + (ageH ? 6 : 0);
    L.bottom = ageH ? L.ay + ageH : sprH ? L.sy + sprH : volH ? L.vy + volH : ph;
    L.subs = []; let sy = L.bottom;
    subs.forEach((ind, i) => { sy += 6; L.subs.push({ ind, y: sy, h: hs[i] }); sy += hs[i]; });
    L.bottom = sy;
    this.L = L;
  }
  _pw() { return this.L ? this.L.pw : 1000; }

  // price -> y space ("u"), then pixel
  _u(p) { return this.cfg.log ? Math.log(p) : p; }
  _uinv(u) { return this.cfg.log ? Math.exp(u) : u; }
  _X(ms) { return (ms - this.view.x0) * (this.L.pw / (this.view.x1 - this.view.x0)); }
  _msAt(px) { return this.view.x0 + px * (this.view.x1 - this.view.x0) / this.L.pw; }
  _Y(p) { const v = this.view; return this.L.ph - (this._u(p) - v.y0) / (v.y1 - v.y0) * this.L.ph; }
  _priceAt(py) { const v = this.view; return this._uinv(v.y0 + (this.L.ph - py) / this.L.ph * (v.y1 - v.y0)); }

  // ------------------------------------------------------------------ segments (detail over coarse)
  _segments(src) {
    const x0 = this.view.x0, c = src.coarse, d = src.detail;
    let x1 = this.view.x1;
    if (this.replay && this.clockMs != null) x1 = Math.min(x1, this.clockMs);      // nothing right of the clock is ever drawn or scaled
    if (!c && !d) return [];
    if (x1 <= x0) return [];
    if (!d || (c && c.hdr.mode === 'raw' && c.hdr.n_in_view === c.hdr.n && (x0 >= -1e-6 || !this.multi) && x1 <= this.dayMs + 1e-6)) return c ? [{ buf: c, a: x0, b: x1 }] : [];
    if (!c) return [{ buf: d, a: x0, b: x1 }];
    const d0 = Math.max(x0, d.hdr.t0_ms), d1 = Math.min(x1, d.hdr.t1_ms);
    if (d1 <= d0) return [{ buf: c, a: x0, b: x1 }];
    const segs = [];
    if (d0 > x0) segs.push({ buf: c, a: x0, b: d0 });
    segs.push({ buf: d, a: d0, b: d1 });
    if (d1 < x1) segs.push({ buf: c, a: d1, b: x1 });
    return segs;
  }

  // ------------------------------------------------------------------ auto-Y
  _autoY() {
    let lo = Infinity, hi = -Infinity;
    const src = this.cfg.mode === 'dots' ? this.trades : this.bars;
    for (const s of this._segments(src)) {
      const { buf, a, b } = s, A = buf.a, h = buf.hdr;
      if (h.n === 0) continue;
      if (src.kind === 'trades' && h.mode === 'raw') {
        const i0 = lowerBound(A.t, a), i1 = lowerBound(A.t, b + 1e-9);
        for (let i = i0; i < i1; i++) { const p = A.price[i]; if (p < lo) lo = p; if (p > hi) hi = p; }
      } else {
        const w = h.bin_ms || h.bar_ms, idx = A.bin || A.bar, L = A.lo || A.l, H = A.hi || A.h, tn = this._tainted(buf);
        const i0 = lowerBound(idx, Math.floor(a / w) - 1), i1 = lowerBound(idx, Math.ceil(b / w) + 1);
        for (let i = i0; i < i1; i++) { if (tn && (idx[i] + 1) * w > this.clockMs) continue; if (L[i] < lo) lo = L[i]; if (H[i] > hi) hi = H[i]; }
      }
    }
    if (!isFinite(lo)) return false;
    let u0 = this._u(lo), u1 = this._u(hi);
    if (u1 - u0 < 1e-9) { const pad = Math.abs(u0) * 0.002 + 1e-4; u0 -= pad; u1 += pad; }
    const pad = (u1 - u0) * 0.07;
    this.view.y0 = u0 - pad; this.view.y1 = u1 + pad;
    return true;
  }

  // ------------------------------------------------------------------ render
  render() {
    if (!this.L || !this.meta) { this._clear(); return; }
    const t0 = performance.now();
    this._layout();
    const { L, theme: T, view: v } = this, ctx = this.cv.getContext('2d'), dpr = this._dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.fillStyle = T.bg; ctx.fillRect(0, 0, L.W, L.H);
    if (this.cfg.autoY) { if (!this._autoY() && !(v.y1 > v.y0)) { v.y0 = 0; v.y1 = 1; } }
    else if (!(v.y1 > v.y0)) { v.y0 = 0; v.y1 = 1; }

    this._drawShading(ctx);
    this._drawGrid(ctx);
    let drawn = 0, mode = '-';
    if (this.cfg.mbo) this.mbo.drawHeat(ctx);                   // Bookmap-style heat sits behind the quotes and the trades
    if (this.cfg.quotes) this._drawQuotes(ctx);
    if (this.cfg.mbo) this.mbo.draw(ctx);
    if (this.cfg.mode === 'dots') { const r = this._drawTrades(ctx); drawn = r.n; mode = r.mode; }
    else { const r = this._drawBars(ctx); drawn = r.n; mode = r.mode; }
    if (this.cfg.spread) this._drawSpread(ctx);
    if (this.cfg.qageLine) this._drawQuoteAgePane(ctx);
    this.x.drawRegions(ctx); this.x.drawProfiles(ctx); this.x.drawOverlays(ctx); this.x.drawPrice(ctx); this.x.drawSubs(ctx); this.x.drawBand(ctx); this.x.drawBusy(ctx);
    this._drawMarkers(ctx);
    this.x.drawTrades(ctx);
    this.x.drawAnnotations(ctx);
    this._drawPrior(ctx);
    this._drawAxes(ctx);
    this._drawOverlay();
    this.drawn = { n: drawn, mode };

    // stale frame: part of the view was drawn from the whole-session overview because the finer buffer had not arrived yet
    const srcNow = this.cfg.mode === 'dots' ? this.trades : this.bars;
    if (srcNow.coarse) {
      let cw = 0, tw = 0;
      for (const sg of this._segments(srcNow)) {
        const wd = sg.b - sg.a; tw += wd;
        if (sg.buf === srcNow.coarse && !(sg.buf.hdr.mode === 'raw' && sg.buf.hdr.n_in_view === sg.buf.hdr.n)) cw += wd;
      }
      if (cw > 0) this.staleFrames++;
      this.staleWidthSum += tw > 0 ? cw / tw : 0;           // share of the view drawn from the coarse overview this frame
    }
    const dt = performance.now() - t0;
    this.frameTimes.push(dt); if (this.frameTimes.length > 600) this.frameTimes.shift();
    this.framesDrawn++;
    const now = performance.now();
    if (now - this._lastStatus > 200) { this._lastStatus = now; this.onStatus(this.status()); }
    else if (!this._statusT) this._statusT = setTimeout(() => { this._statusT = null; this._lastStatus = performance.now(); this.onStatus(this.status()); }, 220);      // the last frame of a burst is the one to report
  }

  status() {
    const ft = [...this.frameTimes].sort((a, b) => a - b), n = ft.length;
    return { mode: this.drawn.mode, drawn: this.drawn.n, frameMedian: n ? ft[n >> 1] : 0, frameP95: n ? ft[Math.floor(n * 0.95)] : 0,
      frameMax: n ? ft[n - 1] : 0, stale: this.staleFrames, staleWidthPct: n ? 100 * this.staleWidthSum / Math.max(1, this.framesDrawn) : 0, frames: this.framesDrawn,
      fetchMs: { trades: this.trades.lastFetchMs, bars: this.bars.lastFetchMs, quotes: this.quotes.lastFetchMs },
      fetches: this.trades.nFetch + this.bars.nFetch + this.quotes.nFetch,
      bytes: { trades: this.trades.lastBytes, quotes: this.quotes.lastBytes },
      inflight: this.trades.inflight || this.bars.inflight || this.quotes.inflight, replay: this.replay, clockMs: this.clockMs,
      view: { x0: v0(this.view.x0), x1: v0(this.view.x1) }, span: this.view.x1 - this.view.x0 };
  }
  resetPerf() { this.frameTimes = []; this.staleFrames = 0; this.staleWidthSum = 0; this.framesDrawn = 0; }

  _clear() { const ctx = this.cv.getContext('2d'); ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.fillStyle = this.theme.bg; ctx.fillRect(0, 0, this.cv.width, this.cv.height); }

  _drawShading(ctx) {
    const { L, theme: T } = this, rth = this.meta.rth_ms;
    const band = (a, b, col) => { const x0 = Math.max(0, this._X(a)), x1 = Math.min(L.pw, this._X(b)); if (x1 > x0) { ctx.fillStyle = col; ctx.fillRect(x0, 0, x1 - x0, L.bottom); } };
    if (this.multi) {
      for (const s of this.sessions) if (s.rth_ms) { band(s.off_ms, s.rth_ms[0], T.pre); band(s.rth_ms[1], s.off_ms + this.dayMs, T.post); }
      ctx.strokeStyle = T.axis; ctx.lineWidth = 1; ctx.beginPath();                                  // a line where one session ends and the next begins
      for (const s of this.sessions.slice(1)) { const x = Math.round(this._X(s.off_ms)) + 0.5; if (x > 0 && x < L.pw) { ctx.moveTo(x, 0); ctx.lineTo(x, L.bottom); } }
      ctx.stroke();
    } else if (rth) { band(0, rth[0], T.pre); band(rth[1], this.dayMs, T.post); }
    if (this.startMs != null && this.startMs < 0 && !this.sessions.some((s) => s.off_ms < 0)) {        // the lead-in before 04:00 when this name has no prior session on disk
      band(this.startMs, 0, 'rgba(238,240,243,0.035)');
      const x = this._X(this.startMs), xe = this._X(0);
      if (xe > 60) { ctx.save(); ctx.fillStyle = T.text; ctx.font = T.font; ctx.textAlign = 'left'; ctx.textBaseline = 'top'; ctx.fillText('prior session: no data for this name', Math.max(6, x + 6), 32); ctx.restore(); }
    }
    for (const m of this._visibleMarkers()) if (m.kind === 'gap') band(m.t_ms, m.t_end_ms, T.gap); else if (m.kind === 'halt') band(m.t_ms, m.t_end_ms, m.tier === 'certain' ? T.halt : T.halt2);
  }

  _drawGrid(ctx) {
    const { L, theme: T, view: v } = this;
    ctx.strokeStyle = T.grid; ctx.lineWidth = 1; ctx.beginPath();
    const { ticks } = timeTicks(v.x0, v.x1, L.pw / (v.x1 - v.x0));
    for (const t of ticks) { const x = Math.round(this._X(t.ms)) + 0.5; ctx.moveTo(x, 0); ctx.lineTo(x, L.bottom); }
    for (const p of this._priceTicks()) { const y = Math.round(this._Y(p)) + 0.5; ctx.moveTo(0, y); ctx.lineTo(L.pw, y); }
    ctx.stroke();
  }

  _priceTicks() {
    const v = this.view, lo = this._uinv(v.y0), hi = this._uinv(v.y1), ph = this.L.ph;
    if (this.cfg.yMode === 'pct' && this.prior) {
      const a = (lo / this.prior - 1) * 100, b = (hi / this.prior - 1) * 100;
      const t = this.cfg.log && lo > 0 ? linearTicks(a, b, ph) : linearTicks(a, b, ph);
      return t.map(x => this.prior * (1 + x / 100));
    }
    return this.cfg.log ? logTicks(lo, hi, ph) : linearTicks(lo, hi, ph);
  }
  _priceLabel(p) {
    if (this.cfg.yMode === 'pct' && this.prior) { const x = (p / this.prior - 1) * 100; return (x >= 0 ? '+' : '') + (Math.abs(x) >= 100 ? x.toFixed(0) : x.toFixed(1)) + '%'; }
    return fmtPrice(p);
  }

  headerText() { return this.multi ? `${this.meta.ticker}  ${this.sessions.length} sessions  ET` : `${this.meta.ticker}  ${this.meta.date}  ET`; }

  _drawAxes(ctx) {
    const { L, theme: T, view: v } = this;
    ctx.fillStyle = T.bg; ctx.fillRect(L.pw, 0, AXIS_R, L.H); ctx.fillRect(0, L.H - AXIS_B, L.W, AXIS_B);
    ctx.strokeStyle = T.axis; ctx.lineWidth = 1; ctx.beginPath();
    ctx.moveTo(L.pw + 0.5, 0); ctx.lineTo(L.pw + 0.5, L.H); ctx.moveTo(0, L.H - AXIS_B + 0.5); ctx.lineTo(L.W, L.H - AXIS_B + 0.5); ctx.stroke();
    ctx.font = T.font; ctx.fillStyle = T.text; ctx.textBaseline = 'middle'; ctx.textAlign = 'left';
    for (const p of this._priceTicks()) { const y = this._Y(p); if (y > 6 && y < L.ph - 6) ctx.fillText(this._priceLabel(p), L.pw + 6, y); }
    if (L.vh) { ctx.fillText(this._volMaxLabel || '', L.pw + 6, L.vy + 8); }
    if (L.sh) { ctx.fillText(this._sprLabel || '', L.pw + 6, L.sy + 8); ctx.fillText(this._sprMaxLabel || '', L.pw + 6, L.sy + 22); }
    if (L.ah) {
      ctx.fillText('age (max)', L.pw + 6, L.ay + 8);
      for (const tk of this._ageTicks || []) if (tk.y > L.ay + 14 && tk.y < L.ay + L.ah - 3) ctx.fillText(tk.label, L.pw + 6, tk.y);
    }
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    const { ticks, step } = timeTicks(v.x0, v.x1, L.pw / (v.x1 - v.x0));
    for (const t of ticks) {
      const x = this._X(t.ms);
      const lab = this.multi && step >= this.dayMs ? this._sessAt(t.ms + 1).date.slice(5) : t.label;       // zoomed out to whole sessions: the date, not "04:00" over and over
      if (x > 28 && x < L.pw - 28) ctx.fillText(lab, x, L.H - AXIS_B / 2);
    }
    ctx.textAlign = 'left'; ctx.fillStyle = T.text;
    ctx.fillText(this.headerText(), 6, 10);
    if (this.multi) {                                                                              // one date label per visible session
      for (const s of this.sessions) {
        const xa = this._X(s.off_ms), xb = this._X(s.off_ms + this.dayMs); if (xb < 0 || xa > L.pw - 40 || xb - xa < 70) continue;
        const wd = new Date(s.date + 'T12:00:00Z').toLocaleDateString('en-US', { weekday: 'short', timeZone: 'UTC' });
        ctx.fillStyle = s.k === 0 ? T.textStrong : T.text; ctx.fillText(`${wd} ${s.date}${s.k === 0 ? '  (event)' : `  T${s.k > 0 ? '+' : ''}${s.k}`}`, Math.max(xa, 0) + 6, 24);
      }
    }
    ctx.fillStyle = T.text;
  }

  _drawPrior(ctx) {
    if (!this.prior) return;
    const y = this._Y(this.prior), { L, theme: T } = this;
    if (y < 0 || y > L.ph) return;
    const xa = this.multi ? Math.max(0, this._X(0)) : 0, xb = this.multi ? Math.min(L.pw, this._X(this.dayMs)) : L.pw;      // the prior close belongs to the event session
    if (xb <= xa) return;
    ctx.save(); ctx.strokeStyle = T.prior; ctx.setLineDash([5, 4]); ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(xa, y + 0.5); ctx.lineTo(xb, y + 0.5); ctx.stroke(); ctx.restore();
    ctx.fillStyle = T.prior; ctx.font = T.font; ctx.textAlign = 'left'; ctx.textBaseline = 'bottom';
    ctx.fillText(`prior close ${fmtPrice(this.prior)} (${this.meta.prior_close.source})`, xa + 6, y - 2);
  }

  _drawMarkers(ctx) {
    const { L, theme: T } = this; ctx.font = T.font; ctx.textAlign = 'left'; ctx.textBaseline = 'top';
    for (const m of this._visibleMarkers()) {
      if (m.kind === 'gap' || m.kind === 'halt') continue;
      const x = this._X(m.t_ms); if (x < -4 || x > L.pw + 4) continue;
      const col = m.kind === 'cross30' ? T.cross : T.close;
      ctx.strokeStyle = col; ctx.fillStyle = col; ctx.lineWidth = 1;
      ctx.setLineDash(m.kind === 'cross30' ? [] : [2, 3]);
      ctx.beginPath(); ctx.moveTo(Math.round(x) + 0.5, 0); ctx.lineTo(Math.round(x) + 0.5, L.ph); ctx.stroke(); ctx.setLineDash([]);
      if (m.kind === 'cross30' || (this.view.x1 - this.view.x0) < 120000) ctx.fillText(m.label, x + 3, (this.multi ? 38 : 24) + (m.kind === 'cross30' ? 0 : 12));      // under the header and the session dates
    }
    for (const m of this._visibleMarkers()) if (m.kind === 'gap' || m.kind === 'halt') {
      const x = this._X(m.t_ms), x2 = this._X(m.t_end_ms);
      if (x2 - x > 40 && x2 > 0 && x < L.pw) { ctx.fillStyle = m.kind === 'halt' ? T.haltText : T.text; ctx.fillText(m.label, Math.max(x, 0) + 3, m.kind === 'halt' ? L.ph - 28 : L.ph - 14); }
    }
    if (this.clockMs != null) {
      const x = this._X(this.clockMs);
      ctx.strokeStyle = this.replay ? '#c9a04e' : '#eef0f3'; ctx.lineWidth = 1; ctx.setLineDash(this.replay ? [] : [4, 3]);
      ctx.beginPath(); ctx.moveTo(Math.round(x) + 0.5, 0); ctx.lineTo(Math.round(x) + 0.5, L.bottom); ctx.stroke(); ctx.setLineDash([]);
    }
  }

  // ---- trades as dots (raw) or whiskers (agg)
  _drawTrades(ctx) {
    const { L, theme: T, view: v } = this, dpr = this._dpr, segs = this._segments(this.trades);
    const pwD = Math.round(L.pw * dpr), phD = Math.round(L.ph * dpr);
    if (this.dotCv.width !== pwD || this.dotCv.height !== phD) { this.dotCv.width = pwD; this.dotCv.height = phD; this._img = null; }
    if (!this._img) { this._img = new ImageData(pwD, phD); this._img32 = new Uint32Array(this._img.data.buffer); }
    const img32 = this._img32; img32.fill(0);
    const cols = [css2abgr(T.neutral), css2abgr(T.buy), css2abgr(T.sell)];   // side 0, +1, -1
    const ds = Math.max(1, Math.round(T.dotSize * dpr)), sx = L.pw / (v.x1 - v.x0), sxD = sx * dpr;
    const y0 = v.y0, ky = phD / (v.y1 - v.y0), log = this.cfg.log;
    let drawn = 0, mode = '-';
    const vol = { cols: [], max: 0 };
    ctx.save(); ctx.beginPath(); ctx.rect(0, 0, L.pw, L.ph); ctx.clip();
    for (const s of segs) {
      const { buf, a, b } = s, A = buf.a, h = buf.hdr; if (h.n === 0) continue;
      mode = h.mode;
      if (h.mode === 'raw') {
        const i0 = lowerBound(A.t, a), i1 = lowerBound(A.t, b + 1e-9);
        const nc = Math.ceil(L.pw / RAW_COL_PX), vb = new Float64Array(nc), vs = new Float64Array(nc), vn = new Float64Array(nc);
        for (let i = i0; i < i1; i++) {
          const x = ((A.t[i] - v.x0) * sxD) | 0, p = log ? Math.log(A.price[i]) : A.price[i], y = (phD - (p - y0) * ky) | 0;
          const side = A.side[i], c = cols[side === 1 ? 1 : side === -1 ? 2 : 0];
          for (let dy = 0; dy < ds; dy++) { const yy = y + dy - (ds >> 1); if (yy < 0 || yy >= phD) continue; const row = yy * pwD; for (let dx = 0; dx < ds; dx++) { const xx = x + dx - (ds >> 1); if (xx >= 0 && xx < pwD) img32[row + xx] = c; } }
          const col = (((A.t[i] - v.x0) * sx) / RAW_COL_PX) | 0;
          if (col >= 0 && col < nc) { const z = A.size[i]; if (side === 1) vb[col] += z; else if (side === -1) vs[col] += z; else vn[col] += z; }
        }
        drawn += i1 - i0;
        for (let k = 0; k < nc; k++) { const tot = vb[k] + vs[k] + vn[k]; if (tot > 0) { vol.cols.push({ x: k * RAW_COL_PX, w: RAW_COL_PX - 0.5, vb: vb[k], vs: vs[k], vn: vn[k] }); if (tot > vol.max) vol.max = tot; } }
      } else {   // aggregate: one whisker per bin
        const w = h.bin_ms, i0 = lowerBound(A.bin, Math.floor(a / w) - 1), i1 = lowerBound(A.bin, Math.ceil(b / w) + 1), tn = this._tainted(buf);
        const wpx = Math.max(1, w * sx - 0.5);
        for (let i = i0; i < i1; i++) {
          const xs = A.bin[i] * w; if (xs + w < a || xs > b || (tn && xs + w > this.clockMs)) continue;
          const x = (xs - v.x0) * sx;
          const yH = this._Y(A.hi[i]), yL = this._Y(A.lo[i]);
          ctx.fillStyle = A.last[i] >= A.first[i] ? T.up : T.down;
          ctx.fillRect(x, yH, wpx, Math.max(1, yL - yH));
          const tot = A.vol[i]; vol.cols.push({ x, w: wpx, vb: A.vbuy[i], vs: A.vsell[i], vn: tot - A.vbuy[i] - A.vsell[i] }); if (tot > vol.max) vol.max = tot;
          drawn++;
        }
      }
    }
    ctx.restore();
    if (drawn && segs.some(s => s.buf.hdr.mode === 'raw')) {
      this.dotCv.getContext('2d').putImageData(this._img, 0, 0);
      ctx.drawImage(this.dotCv, 0, 0, L.pw, L.ph);
    }
    this._drawVolume(ctx, vol);
    return { n: drawn, mode };
  }

  _drawVolume(ctx, vol) {
    const { L, theme: T } = this; if (!L.vh) return;
    this._volMaxLabel = vol.max ? 'vol ' + fmtNum(vol.max, 0) : '';
    ctx.save(); ctx.beginPath(); ctx.rect(0, L.vy, L.pw, L.vh); ctx.clip();
    const base = L.vy + L.vh, k = vol.max ? (L.vh - 4) / vol.max : 0;
    for (const c of vol.cols) {
      let y = base;
      const part = (val, col) => { if (val <= 0) return; const h = Math.max(0.5, val * k); ctx.fillStyle = col; ctx.fillRect(c.x, y - h, Math.max(1, c.w), h); y -= h; };
      part(c.vn, T.neutral + 'aa'); part(c.vb, T.buy + 'cc'); part(c.vs, T.sell + 'cc');
    }
    ctx.restore();
  }

  // ---- candles
  _drawBars(ctx) {
    const { L, theme: T, view: v } = this, segs = this._segments(this.bars), sx = L.pw / (v.x1 - v.x0);
    let drawn = 0, mode = '-'; const vol = { cols: [], max: 0 };
    ctx.save(); ctx.beginPath(); ctx.rect(0, 0, L.pw, L.ph); ctx.clip();
    for (const s of segs) {
      const { buf, a, b } = s, A = buf.a, h = buf.hdr; if (h.n === 0) continue;
      mode = `bars ${h.effective_seconds}s`;
      const w = h.bar_ms, i0 = lowerBound(A.bar, Math.floor(a / w) - 1), i1 = lowerBound(A.bar, Math.ceil(b / w) + 1), tn = this._tainted(buf);
      const bw = Math.max(1, w * sx * 0.72);
      for (let i = i0; i < i1; i++) {
        const xs = A.bar[i] * w; if (xs + w < a || xs > b || (tn && xs + w > this.clockMs)) continue;
        const xc = (xs + w / 2 - v.x0) * sx, up = A.c[i] >= A.o[i], col = up ? T.up : T.down;
        const yH = this._Y(A.h[i]), yL = this._Y(A.l[i]), yO = this._Y(A.o[i]), yC = this._Y(A.c[i]);
        ctx.fillStyle = col; ctx.fillRect(Math.round(xc) - 0.5, yH, 1, Math.max(1, yL - yH));
        ctx.fillRect(xc - bw / 2, Math.min(yO, yC), bw, Math.max(1, Math.abs(yO - yC)));
        vol.cols.push({ x: xc - bw / 2, w: bw, vb: up ? A.v[i] : 0, vs: up ? 0 : A.v[i], vn: 0 }); if (A.v[i] > vol.max) vol.max = A.v[i];
        drawn++;
      }
    }
    ctx.restore();
    this._drawVolume(ctx, vol);
    return { n: drawn, mode };
  }

  // ---- spread pane (optional): per-quote step line when raw, per-bin min..max band when aggregated
  _drawSpread(ctx) {
    const { L, theme: T, view: v } = this, sx = L.pw / (v.x1 - v.x0), bps = this.cfg.spreadUnit === 'bps';
    const conv = (spr, mid) => bps ? (mid > 0 ? spr / mid * 1e4 : NaN) : spr * 100;
    this._sprLabel = bps ? 'spread bps' : 'spread cents';
    const items = [];       // {x0,x1,lo,hi} for agg or {x, val} for raw
    let max = 0;
    for (const sg of this._segments(this.quotes)) {
      const { buf, a, b } = sg, A = buf.a, h = buf.hdr; if (h.n === 0) continue;
      if (h.mode === 'raw') {
        const i0 = Math.max(0, lowerBound(A.t, a) - 1), i1 = Math.min(A.t.length, lowerBound(A.t, b + 1e-9) + 1);
        for (let i = i0; i < i1; i++) {
          const ok = A.bid[i] > 0 && A.ask[i] >= A.bid[i];
          const val = ok ? conv(A.ask[i] - A.bid[i], (A.ask[i] + A.bid[i]) / 2) : NaN;
          items.push({ raw: true, x: (A.t[i] - v.x0) * sx, val }); if (val > max) max = val;
        }
      } else {
        const w = h.bin_ms, i0 = Math.max(0, lowerBound(A.bin, Math.floor(a / w) - 1)), i1 = Math.min(A.bin.length, lowerBound(A.bin, Math.ceil(b / w) + 1));
        for (let i = i0; i < i1; i++) {
          if (this._tainted(buf) && (A.bin[i] + 1) * w > this.clockMs) continue;
          const lo = conv(A.spr_lo[i], A.mid_last[i]), hi = conv(A.spr_hi[i], A.mid_last[i]);
          items.push({ raw: false, x: (A.bin[i] * w - v.x0) * sx, w: Math.max(1, w * sx), lo, hi }); if (hi > max) max = hi;
        }
      }
    }
    if (!(max > 0)) max = 1;
    max *= 1.1; this._sprMaxLabel = 'max ' + fmtNum(max, 1);
    const base = L.sy + L.sh - 2, k = (L.sh - 6) / max, Y = (val) => base - val * k;
    ctx.save(); ctx.beginPath(); ctx.rect(0, L.sy, L.pw, L.sh); ctx.clip();
    ctx.strokeStyle = T.ask; ctx.fillStyle = T.ask + '88'; ctx.lineWidth = 1; ctx.beginPath();
    let started = false, prevY = 0;
    for (const it of items) {
      if (it.raw) {
        if (!(it.val >= 0)) { started = false; continue; }
        const x = Math.round(it.x), y = Math.round(Y(it.val));
        if (!started) { ctx.moveTo(x, y); started = true; } else { ctx.lineTo(x, prevY); ctx.lineTo(x, y); }
        prevY = y;
      } else if (it.hi >= 0) ctx.fillRect(it.x, Y(it.hi), it.w, Math.max(1, Y(it.lo) - Y(it.hi)));
    }
    ctx.stroke(); ctx.restore();
  }

  // ---- quote-age pane (optional): age of the standing quote over time, MAX per 2 px column, log scale.
  // Raw quotes: just before every quote the age equals the gap since the previous one (the sawtooth peak), and each
  // column also takes the age at its right edge, so quiet stretches keep climbing. Aggregated: the server sends a dense
  // per-bin max (empty bins included, where the age is largest). Replay: nothing past the clock is used.
  _drawQuoteAgePane(ctx) {
    const { L, theme: T, view: v } = this, sx = L.pw / (v.x1 - v.x0), CW = 2, nc = Math.ceil(L.pw / CW), qa = this.cfg.quoteAge;
    const arr = new Float64Array(nc).fill(NaN);
    const colOf = (ms) => Math.floor((ms - v.x0) * sx / CW);
    const put = (c, val) => { if (c >= 0 && c < nc && val != null && !Number.isNaN(val) && !(val <= arr[c])) arr[c] = val; };
    for (const sg of this._segments(this.quotes)) {
      const { buf, a, b } = sg, A = buf.a, h = buf.hdr; if (h.n === 0) continue;
      if (h.mode === 'raw') {
        const tt = A.t, n = tt.length, i0 = lowerBound(tt, a), i1 = lowerBound(tt, b + 1e-9);
        for (let k = Math.max(i0, 1); k < i1; k++) put(colOf(tt[k]), tt[k] - tt[k - 1]);
        let j = i0 - 1;
        const c0 = Math.max(0, colOf(a)), c1 = Math.min(nc - 1, colOf(b));
        for (let c = c0; c <= c1; c++) {
          const tEnd = Math.min(v.x0 + (c + 1) * CW / sx, b);
          while (j + 1 < n && tt[j + 1] <= tEnd) j++;
          if (j >= 0) put(c, tEnd - tt[j]);
        }
      } else if (A.age_max) {
        const w = h.bin_ms, b0 = h.bin0, tn = this._tainted(buf);
        for (let j = 0; j < A.age_max.length; j++) {
          const s0 = (b0 + j) * w, s1 = s0 + w; if (s1 < a || s0 > b) continue;
          if (tn && s1 > this.clockMs) continue;
          const ce = colOf(Math.min(s1, b));
          for (let c = colOf(Math.max(s0, a)); c <= ce; c++) put(c, A.age_max[j]);
        }
      }
    }
    let mx = 1; for (const x of arr) if (x > mx) mx = x;
    const topLog = Math.max(Math.log10(60000), Math.ceil(Math.log10(mx)));
    const base = L.ay + L.ah - 2, k = (L.ah - 6) / topLog, Y = (ms) => base - Math.log10(Math.max(ms, 1)) * k;
    ctx.save(); ctx.beginPath(); ctx.rect(0, L.ay, L.pw, L.ah); ctx.clip();
    const yw = Y(qa.warnS * 1000), yb = Y(qa.badS * 1000);                       // bands: fresh / aging / stale, same thresholds as the HUD
    ctx.fillStyle = 'rgba(61,165,127,0.07)'; ctx.fillRect(0, yw, L.pw, base + 2 - yw);
    ctx.fillStyle = 'rgba(201,160,78,0.07)'; ctx.fillRect(0, yb, L.pw, yw - yb);
    ctx.fillStyle = 'rgba(217,100,95,0.08)'; ctx.fillRect(0, L.ay, L.pw, Math.max(0, yb - L.ay));
    ctx.lineWidth = 1; ctx.setLineDash([3, 3]); ctx.strokeStyle = '#484c52'; ctx.beginPath();
    for (const y of [yw, yb]) { ctx.moveTo(0, Math.round(y) + 0.5); ctx.lineTo(L.pw, Math.round(y) + 0.5); }
    ctx.stroke(); ctx.setLineDash([]);
    this._ageTicks = [[1, '1 ms'], [10, '10 ms'], [100, '100 ms'], [1000, '1 s'], [10000, '10 s'], [60000, '1 min'], [600000, '10 min']]
      .filter(([ms]) => Math.log10(ms) <= topLog + 1e-9).map(([ms, label]) => ({ y: Y(ms), label }));
    let lastY = Infinity;                                                          // keep labels at least 14 px apart (smallest value first)
    this._ageTicks = this._ageTicks.filter((tk) => { if (lastY - tk.y >= 14) { lastY = tk.y; return true; } return false; });
    const paths = [new Path2D(), new Path2D(), new Path2D()], cls = (ms) => (ms < qa.warnS * 1000 ? 0 : ms < qa.badS * 1000 ? 1 : 2);
    const xs = (c) => c * CW + CW / 2;
    for (let c = 0; c < nc; c++) {
      const val = arr[c]; if (Number.isNaN(val)) continue;
      const prev = c > 0 ? arr[c - 1] : NaN, y = Y(val);
      if (Number.isNaN(prev)) paths[cls(val)].rect(xs(c) - 1, y - 1, 2, 2);          // an isolated column still shows
      else { const P = paths[cls(Math.max(val, prev))]; P.moveTo(xs(c - 1), Y(prev)); P.lineTo(xs(c), y); }
    }
    ctx.lineWidth = 1.2;
    [['#3da57f', 0], ['#c9a04e', 1], ['#d9645f', 2]].forEach(([col, i]) => { ctx.strokeStyle = col; ctx.fillStyle = col; ctx.stroke(paths[i]); ctx.fill(paths[i]); });
    ctx.restore();
  }

  // ---- bid/ask
  _drawQuotes(ctx) {
    const { L, theme: T, view: v } = this, sx = L.pw / (v.x1 - v.x0);
    ctx.save(); ctx.beginPath(); ctx.rect(0, 0, L.pw, L.ph); ctx.clip(); ctx.lineWidth = T.quoteWidth;
    const line = (name, col) => {
      ctx.strokeStyle = col; ctx.beginPath(); let started = false, lpx = NaN, lpy = NaN, prevY = 0;
      for (const s of this._segments(this.quotes)) {
        const { buf, a, b } = s, A = buf.a, h = buf.hdr; if (h.n === 0) continue;
        if (h.mode === 'raw') {
          const i0 = Math.max(0, lowerBound(A.t, a) - 1), i1 = Math.min(A.t.length, lowerBound(A.t, b + 1e-9) + 1);
          for (let i = i0; i < i1; i++) {
            const bid = A.bid[i], ask = A.ask[i], val = A[name][i];
            if (!(bid > 0 && ask > 0 && ask >= bid)) { started = false; continue; }
            const x = Math.round((A.t[i] - v.x0) * sx), y = Math.round(this._Y(val));
            if (x === lpx && y === lpy) continue;
            if (!started) { ctx.moveTo(x, y); started = true; } else { ctx.lineTo(x, prevY); ctx.lineTo(x, y); }
            lpx = x; lpy = y; prevY = y;
          }
        } else {
          const w = h.bin_ms, key = name === 'bid' ? 'bid_last' : 'ask_last', i0 = Math.max(0, lowerBound(A.bin, Math.floor(a / w) - 1)), i1 = Math.min(A.bin.length, lowerBound(A.bin, Math.ceil(b / w) + 1));
          for (let i = i0; i < i1; i++) {
            if (this._tainted(buf) && (A.bin[i] + 1) * w > this.clockMs) { started = false; continue; }
            const val = A[key][i]; if (!(val > 0)) { started = false; continue; }
            const x = Math.round((A.bin[i] * w + w / 2 - v.x0) * sx), y = Math.round(this._Y(val));
            if (!started) { ctx.moveTo(x, y); started = true; } else { ctx.lineTo(x, prevY); ctx.lineTo(x, y); }
            prevY = y;
          }
        }
      }
      ctx.stroke();
    };
    line('bid', T.bid + '99'); line('ask', T.ask + '99');
    ctx.restore();
  }

  // ------------------------------------------------------------------ overlay: crosshair + hover
  _drawOverlay() {
    const ctx = this.ov.getContext('2d'), dpr = this._dpr, { L, theme: T } = this;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, L.W, L.H);
    this._drawQuoteHud(ctx);
    const m = this.mouse; if (!m || m.x > L.pw || m.y > L.H - AXIS_B) return;
    ctx.strokeStyle = T.crosshair; ctx.lineWidth = 1; ctx.setLineDash([3, 3]); ctx.beginPath();
    ctx.moveTo(Math.round(m.x) + 0.5, 0); ctx.lineTo(Math.round(m.x) + 0.5, L.H - AXIS_B);
    if (m.y <= L.ph) { ctx.moveTo(0, Math.round(m.y) + 0.5); ctx.lineTo(L.pw, Math.round(m.y) + 0.5); }
    ctx.stroke(); ctx.setLineDash([]);
    ctx.font = T.font; ctx.textBaseline = 'middle';
    const ms = this._msAt(m.x), span = this.view.x1 - this.view.x0;
    const lab = this._stamp(ms, span < 2 ? 6 : 3), tw = ctx.measureText(lab).width + 10;
    ctx.fillStyle = '#35383d'; ctx.fillRect(Math.min(Math.max(m.x - tw / 2, 0), L.pw - tw), L.H - AXIS_B + 1, tw, AXIS_B - 2);
    ctx.fillStyle = '#e5eaf3'; ctx.textAlign = 'center'; ctx.fillText(lab, Math.min(Math.max(m.x, tw / 2), L.pw - tw / 2), L.H - AXIS_B / 2);
    if (m.y <= L.ph) {
      const p = this._priceAt(m.y);
      ctx.fillStyle = '#35383d'; ctx.fillRect(L.pw + 1, m.y - 9, AXIS_R - 2, 18);
      ctx.fillStyle = '#e5eaf3'; ctx.textAlign = 'left'; ctx.fillText(this._priceLabel(p), L.pw + 6, m.y);
    }
    if (this.hover && this.hover.kind === 'print') {
      ctx.strokeStyle = '#eef0f3'; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.arc(this.hover.x, this.hover.y, 5, 0, 6.2832); ctx.stroke();
    }
  }

  _updateHover() {
    const m = this.mouse, L = this.L; this.hover = null;
    if (!m || m.x > L.pw || m.y > L.ph || !this.meta) { this.tip.style.display = 'none'; return; }
    const sx = L.pw / (this.view.x1 - this.view.x0), ms = this._msAt(m.x);
    let html = null;
    if (this.cfg.mode === 'dots') {
      const seg = this._segments(this.trades).find(s => ms >= s.a && ms <= s.b);
      if (seg && seg.buf.hdr.mode === 'raw') {
        const A = seg.buf.a, i0 = lowerBound(A.t, ms - 8 / sx), i1 = lowerBound(A.t, ms + 8 / sx);
        let best = -1, bd = 1e9;
        for (let i = i0; i < i1; i++) { const dx = (A.t[i] - ms) * sx, dy = this._Y(A.price[i]) - m.y, d = dx * dx + dy * dy; if (d < bd) { bd = d; best = i; } }
        if (best >= 0 && bd <= 64) {
          const t = A.t[best], p = A.price[best], codes = [];
          for (let k = 0; k < 32; k++) { if ((A.cond_lo[best] >>> k) & 1) codes.push(k); if ((A.cond_hi[best] >>> k) & 1) codes.push(k + 32); }
          const side = A.side[best] === 1 ? 'at/above ask' : A.side[best] === -1 ? 'at/below bid' : 'between / no quote';
          const sx0 = this.multi ? this._sessAt(t) : null, ns = sx0 ? toEpochNs(t - sx0.off_ms, sx0.t0400_ns_s) : toEpochNs(t, this.t0400);
          const qa = A.qage[best], ql = this._quoteLocal(t);
          const qline = (qa != null && !isNaN(qa) ? `\nquote age ${ChartEngine.fmtAge(qa)}` : '\nquote age –') +
            (ql ? `  (${fmtPrice(ql.bid)} × ${fmtPrice(ql.ask)}, ${ql.bsz}×${ql.asz})` : '');
          const pc = this.prior ? `  (${((p / this.prior - 1) * 100).toFixed(2)}% vs prior close)` : '';
          html = `${this._stamp(t, 6)} ET\nns ${ns}\nprice ${fmtPrice(p)}${pc}\nsize ${A.size[best]}   exch ${A.exch[best]}\n${side}${qline}\nconditions ${codes.length ? codes.map(c => this.condName(c) ? `${c} ${this.condName(c)}` : c).join(', ') : '–'}`;
          this.hover = { kind: 'print', x: (t - this.view.x0) * sx, y: this._Y(p) };
        }
      } else if (seg && seg.buf.hdr.mode === 'agg') {
        const A = seg.buf.a, w = seg.buf.hdr.bin_ms, b = Math.floor(ms / w), i = lowerBound(A.bin, b);
        if (i < A.bin.length && A.bin[i] === b) {
          html = `${this._stamp(b * w, 3)} – ${fmtClock((b + 1) * w, 3)}\n${A.n[i]} prints   vol ${fmtNum(A.vol[i], 0)}\nopen ${fmtPrice(A.first[i])}  close ${fmtPrice(A.last[i])}\nlow ${fmtPrice(A.lo[i])}  high ${fmtPrice(A.hi[i])}\n(zoom in for individual prints)`;
        }
      }
    } else {
      const seg = this._segments(this.bars).find(s => ms >= s.a && ms <= s.b);
      if (seg) {
        const A = seg.buf.a, w = seg.buf.hdr.bar_ms, b = Math.floor(ms / w), i = lowerBound(A.bar, b);
        if (i < A.bar.length && A.bar[i] === b) html = `${this._stamp(b * w, 0)} bar ${seg.buf.hdr.effective_seconds}s\nO ${fmtPrice(A.o[i])}  H ${fmtPrice(A.h[i])}\nL ${fmtPrice(A.l[i])}  C ${fmtPrice(A.c[i])}\nvol ${fmtNum(A.v[i], 0)}   ${A.n[i]} prints`;
      }
    }
    for (const mk of this._visibleMarkers()) {      // marker tooltips win when the cursor sits on a marker line
      if (mk.kind !== 'gap' && mk.kind !== 'halt' && Math.abs(this._X(mk.t_ms) - m.x) < 4) { html = `${mk.label}\n${fmtClock(mk.t_ms, 6)} ET   ${fmtPrice(mk.price)}${mk.exchange != null ? '   exch ' + mk.exchange : ''}${mk.detail ? '\n' + mk.detail : ''}`; break; }
      if ((mk.kind === 'gap' || mk.kind === 'halt') && ms >= mk.t_ms && ms <= mk.t_end_ms) { html = `${mk.label}\n${fmtClock(mk.t_ms, 3)} → ${fmtClock(mk.t_end_ms, 3)}\n${mk.detail}`; }
    }
    const ah = this.x.hover(m); if (ah) html = ah;
    const mh = this.cfg.mbo ? this.mbo.hover(m) : null; if (mh) html = html ? html + '\n\n' + mh : mh;          // Nasdaq book at the cursor (exact size and orders, the print under it)
    if (html) {
      this.tip.textContent = html; this.tip.style.display = 'block';
      const tw = this.tip.offsetWidth, th = this.tip.offsetHeight;
      this.tip.style.left = Math.min(m.x + 14, this._w - tw - 4) + 'px'; this.tip.style.top = Math.max(2, Math.min(m.y + 14, this._h - th - 4)) + 'px';
    } else this.tip.style.display = 'none';
  }

  // ------------------------------------------------------------------ interaction
  _bind() {
    const ov = this.ov; let drag = null;
    ov.addEventListener('wheel', (e) => {
      e.preventDefault();
      const r = ov.getBoundingClientRect(), px = e.clientX - r.left, py = e.clientY - r.top;
      const f = Math.exp(Math.sign(e.deltaY) * Math.min(Math.abs(e.deltaY), 240) * 0.0016);
      if (e.shiftKey) {                              // price zoom about the cursor
        this.cfg.autoY = false; const v = this.view, u = v.y0 + (this.L.ph - py) / this.L.ph * (v.y1 - v.y0);
        v.y0 = u - (u - v.y0) * f; v.y1 = u + (v.y1 - u) * f;
      } else {
        const v = this.view, xm = this._msAt(px), span = v.x1 - v.x0, ns = Math.min(Math.max(span * f, 0.02), (this.axisHi - this.axisLo) * 1.04);
        v.x0 = xm - (xm - v.x0) * (ns / span); v.x1 = v.x0 + ns; this._clampView(); this._scheduleFetch();
      }
      this.invalidate();
    }, { passive: false });
    ov.addEventListener('pointerdown', (e) => { if (this.x.bandDown(e)) return; ov.setPointerCapture(e.pointerId); drag = { moved: false, x: e.clientX, y: e.clientY, x0: this.view.x0, y0: this.view.y0, y1: this.view.y1 }; ov.style.cursor = 'grabbing'; });
    ov.addEventListener('pointermove', (e) => {
      const r = ov.getBoundingClientRect(); this.mouse = { x: e.clientX - r.left, y: e.clientY - r.top };
      if (this.x.bandMove(e)) { this.invalidate(); return; }
      if (drag) {
        const dx = e.clientX - drag.x, dy = e.clientY - drag.y, v = this.view, span = v.x1 - v.x0;
        if (Math.abs(dx) + Math.abs(dy) > 4) drag.moved = true;
        if (this.x.tool && !drag.moved) return;                                          // an annotation tool is armed: a click must not nudge the view
        v.x0 = drag.x0 - dx * span / this.L.pw; v.x1 = v.x0 + span; this._clampView();
        if (!this.cfg.autoY || Math.abs(dy) > 6 && e.altKey) { this.cfg.autoY = false; const k = dy / this.L.ph * (drag.y1 - drag.y0); v.y0 = drag.y0 + k; v.y1 = drag.y1 + k; }
        this._scheduleFetch(); this.tip.style.display = 'none';
      } else { this._updateHover(); this.mbo.pointer(); }
      this.invalidate();
    });
    ov.addEventListener('pointerup', (e) => {
      if (this.x.bandUp(e)) return;
      const was = drag; drag = null; ov.style.cursor = this.x.tool ? 'cell' : 'crosshair';
      if (was && !was.moved && this.x.tool) { const r = ov.getBoundingClientRect(); this.x.click({ x: e.clientX - r.left, y: e.clientY - r.top }); }
    });
    ov.addEventListener('pointerleave', () => { this.mouse = null; this.hover = null; this.tip.style.display = 'none'; this.mbo.pointer(); this.invalidate(); });
    ov.addEventListener('dblclick', () => this.fitData());
  }

  toPNG() {
    const c = document.createElement('canvas'); c.width = this.cv.width; c.height = this.cv.height;
    const x = c.getContext('2d'); x.drawImage(this.cv, 0, 0); x.drawImage(this.ov, 0, 0);
    return c.toDataURL('image/png');
  }
}

function v0(x) { return Math.round(x * 1000) / 1000; }
