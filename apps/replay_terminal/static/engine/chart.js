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

export const DEFAULT_THEME = {
  bg: '#0d1017', grid: '#1a2030', axis: '#2b3347', text: '#8e9aaf', textStrong: '#c8d1e0',
  buy: '#2fbf8f', sell: '#ef5b57', neutral: '#8793a8', up: '#2fbf8f', down: '#ef5b57',
  bid: '#2fbf8f', ask: '#ef5b57', pre: 'rgba(70,100,200,0.10)', post: 'rgba(210,140,60,0.09)',
  prior: '#d7b13a', cross: '#ffb300', close: '#b388ff', gap: 'rgba(255,255,255,0.07)',
  crosshair: '#6f7b94', dotSize: 2, quoteWidth: 1, font: '11px "Segoe UI", system-ui, sans-serif',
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
      rawPerPx: 50, rawBudget: null, spread: false, spreadUnit: 'bps', ...(opts.cfg || {}) };
    host.style.overflow = 'hidden';          // the host must be positioned (relative/absolute) by the page CSS
    this.cv = document.createElement('canvas'); this.ov = document.createElement('canvas');
    for (const c of [this.cv, this.ov]) { c.style.cssText = 'position:absolute;left:0;top:0;width:100%;height:100%'; host.appendChild(c); }
    this.ov.style.cursor = 'crosshair';
    this.tip = document.createElement('div');
    this.tip.style.cssText = 'position:absolute;display:none;pointer-events:none;z-index:5;background:#161b26ee;border:1px solid #2b3347;' +
      'border-radius:4px;padding:6px 8px;font:12px "Segoe UI",system-ui,sans-serif;color:#c8d1e0;white-space:pre;line-height:1.45';
    host.appendChild(this.tip);
    this.dotCv = document.createElement('canvas');
    const urlFor = (kind, p) => this._url(kind, p);
    this.trades = new LodSource('trades', urlFor); this.bars = new LodSource('bars', urlFor); this.quotes = new LodSource('quotes', urlFor);
    this.meta = null; this.dayMs = 57600000; this.view = { x0: 0, x1: this.dayMs, y0: 0, y1: 1 };
    this.prior = null; this.markers = []; this.mouse = null; this.hover = null;
    this.clockMs = null; this.replay = false;
    this.frameTimes = []; this.staleFrames = 0; this.framesDrawn = 0; this.drawn = { n: 0, mode: '-' };
    this._dirty = true; this._fetchTimer = null; this._lastStatus = 0; this._w = 0; this._h = 0; this._dpr = 1;
    this._bind();
    this._ro = new ResizeObserver(() => { this._resize(); this.invalidate(); this._scheduleFetch(0); });
    this._ro.observe(host);
    this._resize();
    const loop = () => { if (this._dirty) { this._dirty = false; this.render(); } this._raf = requestAnimationFrame(loop); };
    this._raf = requestAnimationFrame(loop);
  }

  destroy() { cancelAnimationFrame(this._raf); this._ro.disconnect(); for (const s of [this.trades, this.bars, this.quotes]) s.abort(); }
  invalidate() { this._dirty = true; }

  // ------------------------------------------------------------------ data / day
  _url(kind, p) {
    const m = this.meta;
    const q = new URLSearchParams({ ticker: m.ticker, date: m.date, t0: p.t0, t1: p.t1, nbins: p.nbins || 2048, seq: p.seq });
    if (p.margin) q.set('margin', p.margin);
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
    this.prior = meta.prior_close && meta.prior_close.price != null ? meta.prior_close.price : null;
    this.markers = meta.markers || [];
    for (const s of [this.trades, this.bars, this.quotes]) s.reset();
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
    if (d && d[1] > d[0]) { const pad = Math.max((d[1] - d[0]) * 0.03, 1); this.view.x0 = Math.max(0, d[0] - pad); this.view.x1 = Math.min(this.dayMs, d[1] + pad); }
    else { this.view.x0 = 0; this.view.x1 = this.dayMs; }
    this.cfg.autoY = true;
    if (redraw) { this.invalidate(); this._scheduleFetch(0); }
  }
  fitSession() { this.view.x0 = 0; this.view.x1 = this.dayMs; this.invalidate(); this._scheduleFetch(0); }

  setConfig(patch) {
    const modeChanged = patch.mode && patch.mode !== this.cfg.mode;
    const barsChanged = patch.barSeconds && patch.barSeconds !== this.cfg.barSeconds;
    Object.assign(this.cfg, patch);
    if ('yMode' in patch || 'log' in patch) this.cfg.autoY = true;
    if (this.meta && (modeChanged || barsChanged)) {
      this.bars.reset(); this.trades.detail = null;
      if (modeChanged || barsChanged) this._fetchCoarse().then(() => { this.invalidate(); this._scheduleFetch(0); });
    }
    this.invalidate();
    if ('quotes' in patch) this._scheduleFetch(0);
  }

  setView(x0, x1) {
    const span = Math.min(Math.max(x1 - x0, 0.02), this.dayMs * 1.04);
    this.view.x0 = x0; this.view.x1 = x0 + span;
    this._clampView(); this.invalidate(); this._scheduleFetch();
  }
  _clampView() {
    const v = this.view, span = v.x1 - v.x0, lo = -0.02 * this.dayMs, hi = 1.02 * this.dayMs;
    if (v.x0 < lo) { v.x0 = lo; v.x1 = lo + span; }
    if (v.x1 > hi) { v.x1 = hi; v.x0 = hi - span; }
  }

  /** Throttle, not debounce: while the user is still zooming/panning a fetch fires every `delay` ms with the CURRENT
   *  view, so finer data arrives during the motion instead of only after it stops. A pending timer always fires after
   *  the latest view change, so the final view is always served. */
  _scheduleFetch(delay = 60) {
    if (this._fetchTimer) return;
    this._fetchTimer = setTimeout(() => { this._fetchTimer = null; this._ensureData(); }, delay);
  }

  _active() { return this.cfg.mode === 'dots' ? [this.trades] : [this.bars]; }

  _ensureData() {
    if (!this.meta) return;
    const { x0, x1 } = this.view, span = x1 - x0, pxPerMs = this._pw() / span;
    const need0 = Math.max(0, x0), need1 = Math.min(this.dayMs, x1);
    const list = [...this._active(), ...(this.cfg.quotes ? [this.quotes] : [])];
    for (const src of list) {
      if (src.coarse && src.coarse.hdr.mode === 'raw' && src.coarse.hdr.n_in_view === src.coarse.hdr.n) { src.detail = null; continue; }   // whole session is already raw
      const d = src.detail;
      let ok = d && d.hdr.t0_ms <= need0 + 1e-6 && d.hdr.t1_ms >= need1 - 1e-6;
      if (ok && src.kind !== 'bars' && d.hdr.mode === 'agg') ok = d.hdr.bin_ms * pxPerMs <= 2.0;
      if (ok && src.kind === 'bars') ok = d.hdr.seconds === this.cfg.barSeconds && (d.hdr.effective_seconds === d.hdr.seconds || span / (1000 * d.hdr.seconds) > 6000);
      if (ok) continue;
      const p = { t0: need0, t1: need1, margin: 1.0, nbins: Math.ceil(this._pw() * 1.5 * 3) };
      if (src.kind === 'bars') p.seconds = this.cfg.barSeconds;
      src.fetch(p).then(d2 => { if (d2) { src.detail = d2; this.invalidate(); } }).catch(e => console.error(e));
    }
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
    const gaps = (volH ? 6 : 0) + (sprH ? 6 : 0);
    const ph = Math.max(10, usable - volH - sprH - gaps);
    const L = { pw: Math.max(10, w - AXIS_R), ph, vh: volH, sh: sprH, W: w, H: h };
    L.vy = ph + (volH ? 6 : 0); L.sy = L.vy + volH + (sprH ? 6 : 0);
    L.bottom = sprH ? L.sy + sprH : volH ? L.vy + volH : ph;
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
    const { x0, x1 } = this.view, c = src.coarse, d = src.detail;
    if (!c && !d) return [];
    if (!d || (c && c.hdr.mode === 'raw' && c.hdr.n_in_view === c.hdr.n)) return c ? [{ buf: c, a: x0, b: x1 }] : [];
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
        const w = h.bin_ms || h.bar_ms, idx = A.bin || A.bar, L = A.lo || A.l, H = A.hi || A.h;
        const i0 = lowerBound(idx, Math.floor(a / w) - 1), i1 = lowerBound(idx, Math.ceil(b / w) + 1);
        for (let i = i0; i < i1; i++) { if (L[i] < lo) lo = L[i]; if (H[i] > hi) hi = H[i]; }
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
    if (this.cfg.quotes) this._drawQuotes(ctx);
    if (this.cfg.mode === 'dots') { const r = this._drawTrades(ctx); drawn = r.n; mode = r.mode; }
    else { const r = this._drawBars(ctx); drawn = r.n; mode = r.mode; }
    if (this.cfg.spread) this._drawSpread(ctx);
    this._drawMarkers(ctx);
    this._drawPrior(ctx);
    this._drawAxes(ctx);
    this._drawOverlay();
    this.drawn = { n: drawn, mode };

    // stale frame: part of the view was drawn from the whole-session overview because the finer buffer had not arrived yet
    const srcNow = this.cfg.mode === 'dots' ? this.trades : this.bars;
    if (srcNow.coarse && this._segments(srcNow).some(sg => sg.buf === srcNow.coarse && !(sg.buf.hdr.mode === 'raw' && sg.buf.hdr.n_in_view === sg.buf.hdr.n))) this.staleFrames++;
    const dt = performance.now() - t0;
    this.frameTimes.push(dt); if (this.frameTimes.length > 600) this.frameTimes.shift();
    this.framesDrawn++;
    const now = performance.now();
    if (now - this._lastStatus > 200) { this._lastStatus = now; this.onStatus(this.status()); }
  }

  status() {
    const ft = [...this.frameTimes].sort((a, b) => a - b), n = ft.length;
    return { mode: this.drawn.mode, drawn: this.drawn.n, frameMedian: n ? ft[n >> 1] : 0, frameP95: n ? ft[Math.floor(n * 0.95)] : 0,
      frameMax: n ? ft[n - 1] : 0, stale: this.staleFrames, frames: this.framesDrawn,
      fetchMs: { trades: this.trades.lastFetchMs, bars: this.bars.lastFetchMs, quotes: this.quotes.lastFetchMs },
      fetches: this.trades.nFetch + this.bars.nFetch + this.quotes.nFetch,
      bytes: { trades: this.trades.lastBytes, quotes: this.quotes.lastBytes },
      inflight: this.trades.inflight || this.bars.inflight || this.quotes.inflight,
      view: { x0: v0(this.view.x0), x1: v0(this.view.x1) }, span: this.view.x1 - this.view.x0 };
  }
  resetPerf() { this.frameTimes = []; this.staleFrames = 0; this.framesDrawn = 0; }

  _clear() { const ctx = this.cv.getContext('2d'); ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.fillStyle = this.theme.bg; ctx.fillRect(0, 0, this.cv.width, this.cv.height); }

  _drawShading(ctx) {
    const { L, theme: T } = this, rth = this.meta.rth_ms;
    const band = (a, b, col) => { const x0 = Math.max(0, this._X(a)), x1 = Math.min(L.pw, this._X(b)); if (x1 > x0) { ctx.fillStyle = col; ctx.fillRect(x0, 0, x1 - x0, L.bottom); } };
    if (rth) { band(0, rth[0], T.pre); band(rth[1], this.dayMs, T.post); }
    for (const m of this.markers) if (m.kind === 'gap') band(m.t_ms, m.t_end_ms, T.gap);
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

  _drawAxes(ctx) {
    const { L, theme: T, view: v } = this;
    ctx.fillStyle = T.bg; ctx.fillRect(L.pw, 0, AXIS_R, L.H); ctx.fillRect(0, L.H - AXIS_B, L.W, AXIS_B);
    ctx.strokeStyle = T.axis; ctx.lineWidth = 1; ctx.beginPath();
    ctx.moveTo(L.pw + 0.5, 0); ctx.lineTo(L.pw + 0.5, L.H); ctx.moveTo(0, L.H - AXIS_B + 0.5); ctx.lineTo(L.W, L.H - AXIS_B + 0.5); ctx.stroke();
    ctx.font = T.font; ctx.fillStyle = T.text; ctx.textBaseline = 'middle'; ctx.textAlign = 'left';
    for (const p of this._priceTicks()) { const y = this._Y(p); if (y > 6 && y < L.ph - 6) ctx.fillText(this._priceLabel(p), L.pw + 6, y); }
    if (L.vh) { ctx.fillText(this._volMaxLabel || '', L.pw + 6, L.vy + 8); }
    if (L.sh) { ctx.fillText(this._sprLabel || '', L.pw + 6, L.sy + 8); ctx.fillText(this._sprMaxLabel || '', L.pw + 6, L.sy + 22); }
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    const { ticks, step } = timeTicks(v.x0, v.x1, L.pw / (v.x1 - v.x0));
    for (const t of ticks) { const x = this._X(t.ms); if (x > 28 && x < L.pw - 28) ctx.fillText(t.label, x, L.H - AXIS_B / 2); }
    ctx.textAlign = 'left'; ctx.fillStyle = T.text;
    ctx.fillText(`${this.meta.ticker}  ${this.meta.date}  ET`, 6, 10);
    ctx.fillStyle = T.text;
  }

  _drawPrior(ctx) {
    if (!this.prior) return;
    const y = this._Y(this.prior), { L, theme: T } = this;
    if (y < 0 || y > L.ph) return;
    ctx.save(); ctx.strokeStyle = T.prior; ctx.setLineDash([5, 4]); ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(0, y + 0.5); ctx.lineTo(L.pw, y + 0.5); ctx.stroke(); ctx.restore();
    ctx.fillStyle = T.prior; ctx.font = T.font; ctx.textAlign = 'left'; ctx.textBaseline = 'bottom';
    ctx.fillText(`prior close ${fmtPrice(this.prior)} (${this.meta.prior_close.source})`, 6, y - 2);
  }

  _drawMarkers(ctx) {
    const { L, theme: T } = this; ctx.font = T.font; ctx.textAlign = 'left'; ctx.textBaseline = 'top';
    for (const m of this.markers) {
      if (m.kind === 'gap') continue;
      const x = this._X(m.t_ms); if (x < -4 || x > L.pw + 4) continue;
      const col = m.kind === 'cross30' ? T.cross : T.close;
      ctx.strokeStyle = col; ctx.fillStyle = col; ctx.lineWidth = 1;
      ctx.setLineDash(m.kind === 'cross30' ? [] : [2, 3]);
      ctx.beginPath(); ctx.moveTo(Math.round(x) + 0.5, 0); ctx.lineTo(Math.round(x) + 0.5, L.ph); ctx.stroke(); ctx.setLineDash([]);
      if (m.kind === 'cross30' || (this.view.x1 - this.view.x0) < 120000) ctx.fillText(m.label, x + 3, 14 + (m.kind === 'cross30' ? 0 : 12));
    }
    for (const m of this.markers) if (m.kind === 'gap') {
      const x = this._X(m.t_ms), x2 = this._X(m.t_end_ms);
      if (x2 - x > 40 && x2 > 0 && x < L.pw) { ctx.fillStyle = T.text; ctx.fillText(m.label, Math.max(x, 0) + 3, L.ph - 14); }
    }
    if (this.clockMs != null && !this.replay) {
      const x = this._X(this.clockMs); ctx.strokeStyle = '#fff'; ctx.beginPath(); ctx.moveTo(x + 0.5, 0); ctx.lineTo(x + 0.5, L.ph); ctx.stroke();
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
        const w = h.bin_ms, i0 = lowerBound(A.bin, Math.floor(a / w) - 1), i1 = lowerBound(A.bin, Math.ceil(b / w) + 1);
        const wpx = Math.max(1, w * sx - 0.5);
        for (let i = i0; i < i1; i++) {
          const xs = A.bin[i] * w; if (xs + w < a || xs > b) continue;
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
      const w = h.bar_ms, i0 = lowerBound(A.bar, Math.floor(a / w) - 1), i1 = lowerBound(A.bar, Math.ceil(b / w) + 1);
      const bw = Math.max(1, w * sx * 0.72);
      for (let i = i0; i < i1; i++) {
        const xs = A.bar[i] * w; if (xs + w < a || xs > b) continue;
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
    const m = this.mouse; if (!m || m.x > L.pw || m.y > L.H - AXIS_B) return;
    ctx.strokeStyle = T.crosshair; ctx.lineWidth = 1; ctx.setLineDash([3, 3]); ctx.beginPath();
    ctx.moveTo(Math.round(m.x) + 0.5, 0); ctx.lineTo(Math.round(m.x) + 0.5, L.H - AXIS_B);
    if (m.y <= L.ph) { ctx.moveTo(0, Math.round(m.y) + 0.5); ctx.lineTo(L.pw, Math.round(m.y) + 0.5); }
    ctx.stroke(); ctx.setLineDash([]);
    ctx.font = T.font; ctx.textBaseline = 'middle';
    const ms = this._msAt(m.x), span = this.view.x1 - this.view.x0;
    const lab = fmtClock(ms, span < 2 ? 6 : 3), tw = ctx.measureText(lab).width + 10;
    ctx.fillStyle = '#2b3347'; ctx.fillRect(Math.min(Math.max(m.x - tw / 2, 0), L.pw - tw), L.H - AXIS_B + 1, tw, AXIS_B - 2);
    ctx.fillStyle = '#e3e9f5'; ctx.textAlign = 'center'; ctx.fillText(lab, Math.min(Math.max(m.x, tw / 2), L.pw - tw / 2), L.H - AXIS_B / 2);
    if (m.y <= L.ph) {
      const p = this._priceAt(m.y);
      ctx.fillStyle = '#2b3347'; ctx.fillRect(L.pw + 1, m.y - 9, AXIS_R - 2, 18);
      ctx.fillStyle = '#e3e9f5'; ctx.textAlign = 'left'; ctx.fillText(this._priceLabel(p), L.pw + 6, m.y);
    }
    if (this.hover && this.hover.kind === 'print') {
      ctx.strokeStyle = '#fff'; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.arc(this.hover.x, this.hover.y, 5, 0, 6.2832); ctx.stroke();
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
          const ns = toEpochNs(t, this.t0400);
          const pc = this.prior ? `  (${((p / this.prior - 1) * 100).toFixed(2)}% vs prior close)` : '';
          html = `${fmtClock(t, 6)} ET\nns ${ns}\nprice ${fmtPrice(p)}${pc}\nsize ${A.size[best]}   exch ${A.exch[best]}\n${side}\nconditions ${codes.length ? codes.map(c => this.condName(c) ? `${c} ${this.condName(c)}` : c).join(', ') : '–'}`;
          this.hover = { kind: 'print', x: (t - this.view.x0) * sx, y: this._Y(p) };
        }
      } else if (seg && seg.buf.hdr.mode === 'agg') {
        const A = seg.buf.a, w = seg.buf.hdr.bin_ms, b = Math.floor(ms / w), i = lowerBound(A.bin, b);
        if (i < A.bin.length && A.bin[i] === b) {
          html = `${fmtClock(b * w, 3)} – ${fmtClock((b + 1) * w, 3)}\n${A.n[i]} prints   vol ${fmtNum(A.vol[i], 0)}\nopen ${fmtPrice(A.first[i])}  close ${fmtPrice(A.last[i])}\nlow ${fmtPrice(A.lo[i])}  high ${fmtPrice(A.hi[i])}\n(zoom in for individual prints)`;
        }
      }
    } else {
      const seg = this._segments(this.bars).find(s => ms >= s.a && ms <= s.b);
      if (seg) {
        const A = seg.buf.a, w = seg.buf.hdr.bar_ms, b = Math.floor(ms / w), i = lowerBound(A.bar, b);
        if (i < A.bar.length && A.bar[i] === b) html = `${fmtClock(b * w, 0)} bar ${seg.buf.hdr.effective_seconds}s\nO ${fmtPrice(A.o[i])}  H ${fmtPrice(A.h[i])}\nL ${fmtPrice(A.l[i])}  C ${fmtPrice(A.c[i])}\nvol ${fmtNum(A.v[i], 0)}   ${A.n[i]} prints`;
      }
    }
    for (const mk of this.markers) {      // marker tooltips win when the cursor sits on a marker line
      if (mk.kind !== 'gap' && Math.abs(this._X(mk.t_ms) - m.x) < 4) { html = `${mk.label}\n${fmtClock(mk.t_ms, 6)} ET   ${fmtPrice(mk.price)}${mk.exchange != null ? '   exch ' + mk.exchange : ''}${mk.detail ? '\n' + mk.detail : ''}`; break; }
      if (mk.kind === 'gap' && ms >= mk.t_ms && ms <= mk.t_end_ms) { html = `${mk.label}\n${fmtClock(mk.t_ms, 3)} → ${fmtClock(mk.t_end_ms, 3)}\n${mk.detail}`; }
    }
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
        const v = this.view, xm = this._msAt(px), span = v.x1 - v.x0, ns = Math.min(Math.max(span * f, 0.02), this.dayMs * 1.04);
        v.x0 = xm - (xm - v.x0) * (ns / span); v.x1 = v.x0 + ns; this._clampView(); this._scheduleFetch();
      }
      this.invalidate();
    }, { passive: false });
    ov.addEventListener('pointerdown', (e) => { ov.setPointerCapture(e.pointerId); drag = { x: e.clientX, y: e.clientY, x0: this.view.x0, y0: this.view.y0, y1: this.view.y1 }; ov.style.cursor = 'grabbing'; });
    ov.addEventListener('pointermove', (e) => {
      const r = ov.getBoundingClientRect(); this.mouse = { x: e.clientX - r.left, y: e.clientY - r.top };
      if (drag) {
        const dx = e.clientX - drag.x, dy = e.clientY - drag.y, v = this.view, span = v.x1 - v.x0;
        v.x0 = drag.x0 - dx * span / this.L.pw; v.x1 = v.x0 + span; this._clampView();
        if (!this.cfg.autoY || Math.abs(dy) > 6 && e.altKey) { this.cfg.autoY = false; const k = dy / this.L.ph * (drag.y1 - drag.y0); v.y0 = drag.y0 + k; v.y1 = drag.y1 + k; }
        this._scheduleFetch(); this.tip.style.display = 'none';
      } else this._updateHover();
      this.invalidate();
    });
    ov.addEventListener('pointerup', () => { drag = null; ov.style.cursor = 'crosshair'; });
    ov.addEventListener('pointerleave', () => { this.mouse = null; this.hover = null; this.tip.style.display = 'none'; this.invalidate(); });
    ov.addEventListener('dblclick', () => this.fitData());
  }

  toPNG() {
    const c = document.createElement('canvas'); c.width = this.cv.width; c.height = this.cv.height;
    const x = c.getContext('2d'); x.drawImage(this.cv, 0, 0); x.drawImage(this.ov, 0, 0);
    return c.toDataURL('image/png');
  }
}

function v0(x) { return Math.round(x * 1000) / 1000; }
