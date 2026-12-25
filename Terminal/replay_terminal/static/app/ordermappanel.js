// Order map: every displayed Nasdaq order as a line, from the moment it was placed to the moment it left, at its price. The heat map shows how many shares rest at a
// price; this shows whose shares: one order that sat for ten minutes and was eaten looks different from fifty that flickered.
//
//   line       one order. Teal = bid, red = ask; thicker = more shares. Bright: still resting, or it traded. Faint: it was pulled. Fainter and thin: moved (the same
//              trader took it off and placed another at the same nanosecond).
//   dot        the order's last fill (area = shares filled). Hollow diamond: a print that met no displayed order (hidden order or auction).
//   steps      the best bid and ask, one value per second.
//   top strip  leg up / pause / pullback, by the study's definition (legs.py), as known at the clock.
//   panes      near the touch (within 1%), per time bin: what happened on the ask side, the same on the bid side (up = placed; down = filled, moved, pulled), and
//              the dollars resting on each side with the part older than one minute dashed.
// In Replay the server clips at the clock before anything else, so an order that will be pulled in five seconds is drawn as resting (order_life.py).
import { decode } from '../engine/data.js';
import { fmtClock, fmtPrice, timeTicks } from '../engine/format.js';
import { Panel } from './panel.js';
import { App, bus, ctxOf, j } from './store.js';
import { AGES, AGE_COL, ageIdx } from './queuepanel.js';

const FONT = '11.5px "Source Sans 3", Segoe UI, sans-serif', AX = 62, STRIP = 20, TAX = 18, GAP = 3;
const RGB = { 0: '61,190,150', 1: '232,104,94' }, FILLC = '#f2d27a', MOVEC = '#a79bd8', PULLC = '#777c83', PLACEC = '#9fb8dd';
const PHASE = { leg: ['rgba(61,165,127,.34)', 'leg up'], pause: ['rgba(201,160,78,.34)', 'pause'], pullback: ['rgba(217,100,95,.34)', 'pullback'] };
const END = ['still resting', 'filled', 'moved', 'pulled'];
const usd = (v) => (v >= 1e6 ? `$${(v / 1e6).toFixed(1)}M` : v >= 1e3 ? `$${(v / 1e3).toFixed(v >= 1e4 ? 0 : 1)}k` : `$${Math.round(v)}`), int = (v) => Math.round(v).toLocaleString('en-US');
const dur = (ms) => (ms < 1000 ? `${ms.toFixed(ms < 10 ? 2 : 0)} ms` : ms < 60000 ? `${(ms / 1000).toFixed(1)} s` : ms < 3.6e6 ? `${(ms / 60000).toFixed(1)} min` : `${(ms / 3.6e6).toFixed(1)} h`);

export class OrderMapPanel extends Panel {
  constructor() {
    super('ordermap', 'Order map');
    Object.assign(this.state, { show: 'all', minSz: 0, minLife: 0, color: 'fate', panes: true, hidden: true });
    this.v = null; this.o = null; this.f = null; this.g = null; this.autoY = true; this.seq = 0; this.busy = {}; this.lastAt = {};
  }
  settingsSchema() {
    return [
      { key: 'show', label: 'Orders shown', type: 'select', options: [['all', 'all'], ['filled', 'only those that traded'], ['pulled', 'only pulled'], ['moved', 'only moved'], ['resting', 'only still resting']], default: 'all' },
      { key: 'minSz', label: 'Smallest order', type: 'select', options: [[0, 'any size'], [100, '100 sh'], [500, '500 sh'], [1000, '1,000 sh'], [5000, '5,000 sh'], [10000, '10,000 sh']], default: 0 },
      { key: 'minLife', label: 'Hide flickers shorter than', type: 'select', options: [[0, 'show all'], [100, '0.1 s'], [1000, '1 s'], [10000, '10 s'], [60000, '1 min']], default: 0 },
      { key: 'color', label: 'Colour by', type: 'select', options: [['fate', 'side, faint when pulled'], ['age', 'side, darker the longer it lived']], default: 'fate' },
      { key: 'hidden', label: 'Hidden prints (diamonds)', type: 'bool', default: true }, { key: 'panes', label: 'Flow and depth panes', type: 'bool', default: true },
    ];
  }
  extraBar(bar) {
    this.quick = {};
    for (const [k, t] of [['all', 'All'], ['filled', 'Traded'], ['pulled', 'Pulled'], ['resting', 'Resting']]) {
      const b = Object.assign(document.createElement('button'), { className: 'pbtn', textContent: t }); b.onclick = () => this.setSetting('show', k); this.quick[k] = b; bar.append(b);
    }
  }
  build() {
    this.cv = Object.assign(document.createElement('canvas'), { className: 'omcanvas' }); this.tip = Object.assign(document.createElement('div'), { className: 'omtip' });
    this.wrap = Object.assign(document.createElement('div'), { className: 'chostwrap' }); this.wrap.append(this.cv, this.tip); this.body.append(this.wrap);
    this.ro = new ResizeObserver(() => this.kick()); this.ro.observe(this.wrap);
    this.offs = [
      App.clock.on((k, c, x) => { if (k === 'set' && x.jump && !this.own) this.center(); this.follow(); this.kick(); }),
      bus.on('mode', () => { this.drop(); this.kick(); }), bus.on('sealed-changed', () => { this.drop(); this.kick(); }),
      bus.on('order-map-span', (s) => { if (this.state.link !== 'none') { const d = s.t1 - s.t0; this.v = { x0: s.t0, x1: s.t0 + d / 0.86 }; this.autoY = true; this.kick(); } }),
    ];
    const cv = this.cv; cv.onpointerdown = (e) => { cv.setPointerCapture(e.pointerId); this.drag = { x: e.offsetX, y: e.offsetY, ...this.v, y0: this.y0, y1: this.y1, free: !this.autoY }; };
    cv.onpointermove = (e) => { this.mouse = [e.offsetX, e.offsetY]; if (this.drag) this.pan(e); else this.hover(); };
    cv.onpointerup = () => { this.drag = null; }; cv.onpointerleave = () => { this.mouse = null; this.tip.style.display = 'none'; };
    cv.ondblclick = () => { this.autoY = true; this.center(true); this.kick(); };
    cv.addEventListener('wheel', (e) => { e.preventDefault(); this.zoom(e); }, { passive: false });
    this.paintQuick(); this.kick();
  }
  onDispose() { for (const f of this.offs || []) f(); this.ro && this.ro.disconnect(); this.dead = true; if (this.ctrl) this.ctrl.abort(); }
  onContext() { if (!this.wrap) return; this.v = null; this.autoY = true; this.note = null; this.drop(); this.start(); }
  onSetting(k) { this.paintQuick(); if (['show', 'minSz', 'minLife'].includes(k)) this.lastAt.o = 0, this.stale = true; this.kick(); }
  paintQuick() { for (const [k, b] of Object.entries(this.quick || {})) b.classList.toggle('on', this.state.show === k); }
  drop() { this.o = this.f = this.g = null; this.lastAt = {}; this.seq++; if (this.ctrl) this.ctrl.abort(); this.ctrl = new AbortController(); this.busy = {}; }

  // ---------------------------------------------------------------- where to look
  get clock() { return App.replay && App.clock.t != null ? App.clock.t : null; }
  /** Opening a day: around the clock in Replay, around the day's first leg up in Hindsight. */
  async start() {
    const seq = this.seq, c = ctxOf(this); if (!c.ticker || !c.date) return;
    if (this.clock != null) this.center(true);
    else {
      try { const g = await j(`/api/mbo/legs?ticker=${c.ticker}&date=${c.date}`); if (seq !== this.seq) return; const s = g.segments.find((x) => x.kind === 'leg'); this.v = this.v || (s ? { x0: s.t0 - 120000, x1: s.t0 + 600000 } : { x0: 5.5 * 3.6e6, x1: 5.5 * 3.6e6 + 600000 }); }
      catch (e) { if (seq === this.seq) this.v = this.v || { x0: 5.5 * 3.6e6, x1: 5.5 * 3.6e6 + 600000 }; }
    }
    this.kick();
  }
  center(force) {
    const t = App.clock.t; if (t == null) return; const w = this.v ? this.v.x1 - this.v.x0 : 480000;
    if (!force && this.v && t > this.v.x0 + 0.05 * w && t < this.v.x0 + 0.95 * w) return;
    if (this.clock == null && !force) return;
    this.v = { x0: t - 0.85 * w, x1: t + 0.15 * w };
  }
  follow() { if (this.clock == null || !this.v || !App.clock.playing) return; const w = this.v.x1 - this.v.x0; if (this.clock > this.v.x0 + 0.92 * w || this.clock < this.v.x0) this.v = { x0: this.clock - 0.85 * w, x1: this.clock + 0.15 * w }; }
  pan(e) {
    const D = this.drag, L = this.L; if (!L || !this.v) return; const k = (D.x1 - D.x0) / L.w, dy = e.offsetY - D.y;
    this.v = { x0: D.x0 - (e.offsetX - D.x) * k, x1: D.x1 - (e.offsetX - D.x) * k };
    if (D.free || Math.abs(dy) > 12) { this.autoY = false; const s = (D.y1 - D.y0) / L.ph; this.y0 = D.y0 + dy * s; this.y1 = D.y1 + dy * s; }
    this.kick();
  }
  zoom(e) {
    const L = this.L; if (!L || !this.v) return; const f = Math.exp((e.deltaY || e.deltaX) * 0.0015);
    if (e.shiftKey) { const p = this.y1 - (e.offsetY - L.top) / L.ph * (this.y1 - this.y0); this.autoY = false; this.y0 = p - (p - this.y0) * f; this.y1 = p + (this.y1 - p) * f; }
    else { const x = this.v.x0 + e.offsetX / L.w * (this.v.x1 - this.v.x0), w = Math.min(5.76e7, Math.max(500, (this.v.x1 - this.v.x0) * f)), r = (x - this.v.x0) / (this.v.x1 - this.v.x0); this.v = { x0: x - r * w, x1: x + (1 - r) * w }; }
    this.kick();
  }

  // ---------------------------------------------------------------- data: one request of each kind at a time, asked again when the view or the clock has moved past what is held
  kick() { if (this._raf || this.dead) return; this._raf = requestAnimationFrame(() => { this._raf = 0; if (this.dead) return; this.fetchAll(); this.draw(); }); }
  async get(kind, path, params, ms) {
    if (this.busy[kind]) return; const now = performance.now(), wait = (this.lastAt[kind] || 0) + ms - now;
    if (wait > 0) { clearTimeout(this['_t' + kind]); this['_t' + kind] = setTimeout(() => this.kick(), wait); return; }
    this.busy[kind] = true; this.lastAt[kind] = now; const seq = this.seq, c = ctxOf(this), clk = this.clock;
    const q = new URLSearchParams({ ticker: c.ticker, date: c.date, ...params }); if (clk != null) q.set('clock', clk);
    try {
      const r = await fetch(`${path}?${q}`, { signal: this.ctrl.signal }); if (seq !== this.seq) return;
      if (r.status === 403) this.note = 'Sealed year: turn on "show sealed 2025" to see this day.';
      else if (!r.ok) throw new Error(`${path} ${r.status}`);
      else {
        const d = kind === 'g' ? await r.json() : decode(await r.arrayBuffer()); if (seq !== this.seq) return;
        d.q = params; d.clk = clk; if ((d.hdr ? d.hdr.has : d.has) === false) this.note = `No Nasdaq order file for ${c.ticker} ${c.date}. Pick a day from MBO events.`;
        this[kind] = d; if (kind === 'o') this.lanes = null;
      }
    } catch (e) { if (e.name !== 'AbortError') { console.error(e); this.err = String(e.message || e); } }
    finally { if (seq === this.seq) { this.busy[kind] = false; this.kick(); } }
  }
  fetchAll() {
    const c = ctxOf(this), v = this.v; if (!c.ticker || !c.date || !v || this.note || !this.wrap.clientWidth) return;
    const w = v.x1 - v.x0, clk = this.clock, play = App.clock.playing, lim = clk == null ? Infinity : clk;
    // held data serves the view if it covers it, was asked at a similar zoom, and (Replay) was read at this clock. A clock that moved back always asks again.
    const old = (d) => !d || (clk == null) !== (d.clk == null) || (clk != null && clk !== d.clk);
    const covers = (d) => d && d.q.t0 <= v.x0 + 1 && (d.q.t1 >= Math.min(v.x1, lim) - 1) && (d.q.t1 - d.q.t0) < 5 * w;
    if (old(this.f) || !covers(this.f)) this.get('f', '/api/mbo/flow', { t0: v.x0 - 0.6 * w, t1: v.x1 + 0.6 * w, bins: 2.2 * Math.max(60, Math.min(500, Math.round(this.wrap.clientWidth / 5))) | 0 }, play ? 250 : 40);
    if (old(this.g)) this.get('g', '/api/mbo/legs', {}, play ? 1000 : 40);
    this.fitY(); if (this.y0 == null) return;
    const h = this.y1 - this.y0, q = this.o && this.o.q;
    if (this.stale || old(this.o) || !covers(this.o) || q.p0 > this.y0 + 1e-9 || q.p1 < this.y1 - 1e-9 || q.p1 - q.p0 > 6 * h) {
      if (!this.busy.o) this.stale = false;
      this.get('o', '/api/mbo/orders', { t0: v.x0 - 0.6 * w, t1: v.x1 + 0.6 * w, p0: Math.max(0, this.y0 - 0.5 * h), p1: this.y1 + 0.5 * h, show: this.state.show, min_sz: this.state.minSz, min_life: this.state.minLife, budget: play ? 9000 : 24000 }, play ? 250 : 60);
    }
  }
  /** Price range: the best bid and ask in view (seconds with a spread over 10% ignored), with room above and below for the resting orders. */
  fitY() {
    if (!this.autoY || !this.f || !this.v) return; const A = this.f.a; let lo = Infinity, hi = -Infinity, pb = 0, pa = 0;
    for (let i = 0; i < A.t.length && A.t[i] <= this.v.x1; i++) { if (A.ask[i] > A.bid[i] && (A.ask[i] - A.bid[i]) / A.ask[i] < 0.1) { pb = A.bid[i]; pa = A.ask[i]; } if (A.t[i] >= this.v.x0 && pb) { lo = Math.min(lo, pb); hi = Math.max(hi, pa); } }
    if (!isFinite(lo) && pb) { lo = pb; hi = pa; } if (!isFinite(lo)) return;
    const tick = lo >= 1 ? 0.01 : 0.0001, pad = Math.max(0.35 * (hi - lo), 6 * tick, 0.008 * hi); this.y0 = Math.max(0, lo - pad); this.y1 = hi + pad;
  }

  // ---------------------------------------------------------------- drawing
  draw() {
    const W = this.wrap.clientWidth, H = this.wrap.clientHeight, dpr = window.devicePixelRatio || 1; if (!W || !H) return;
    if (this.cv.width !== Math.round(W * dpr) || this.cv.height !== Math.round(H * dpr)) { this.cv.width = Math.round(W * dpr); this.cv.height = Math.round(H * dpr); }
    const c = this.cv.getContext('2d'); c.setTransform(dpr, 0, 0, dpr, 0, 0); c.fillStyle = '#0e0f11'; c.fillRect(0, 0, W, H); c.font = FONT; c.textBaseline = 'middle';
    if (this.note || !this.v || this.y0 == null) { c.fillStyle = '#8b8f94'; c.textAlign = 'center'; c.fillText(this.note || (this.err ? 'Could not load the orders: ' + this.err : this.f && !this.busy.f ? 'Nothing rests in the book yet at the clock. Press play, or jump ahead.' : 'Loading the orders. A busy day takes a few seconds the first time.'), W / 2, H / 2); return; }
    const pane = this.state.panes && H > 260 ? Math.min(72, Math.floor(H * 0.13)) : 0, L = this.L = { w: W - AX, top: STRIP + 2, ph: H - STRIP - 2 - TAX - 3 * (pane ? pane + GAP : 0), pane, W, H };
    const v = this.v, kx = L.w / (v.x1 - v.x0), X = (t) => (t - v.x0) * kx, Y = (p) => L.top + (this.y1 - p) / (this.y1 - this.y0) * L.ph;
    this.X = X; this.Y = Y; const end = this.clock == null ? L.w : Math.min(L.w, Math.max(0, X(this.clock)));
    // grid: prices on the right, times at the bottom
    const steps = [1, 2, 5], raw = (this.y1 - this.y0) / Math.max(2, L.ph / 42), m = 10 ** Math.floor(Math.log10(raw)), st = (steps.find((s) => s * m >= raw) || 10) * m;
    c.textAlign = 'left'; for (let p = Math.ceil(this.y0 / st) * st; p <= this.y1; p += st) { c.fillStyle = '#1a1c1f'; c.fillRect(0, Math.round(Y(p)), L.w, 1); c.fillStyle = '#8b8f94'; c.fillText(fmtPrice(p), L.w + 6, Y(p)); }
    c.textAlign = 'center'; for (const k of timeTicks(v.x0, v.x1, kx, 90).ticks) { const x = X(k.ms); c.fillStyle = '#1a1c1f'; c.fillRect(Math.round(x), L.top, 1, H - TAX - L.top); if (x > 24 && x < L.w - 24) { c.fillStyle = '#8b8f94'; c.fillText(k.label, x, H - TAX / 2); } }
    this.drawOrders(c, L, X, Y, end); this.drawTouch(c, L, X, Y, end); this.drawPhases(c, L, X, end); if (pane) this.drawPanes(c, L, X, end);
    if (this.clock != null) { c.fillStyle = '#c9a04e'; c.fillRect(Math.round(end), 0, 1, H - TAX); }
    if (this.mouse && !this.drag) this.hover();
  }
  /** Orders at one price that overlap in time sit in their own lanes inside the price row, as many as the row's height can hold (the rest share the last one). */
  layLanes(rowPx) {
    const A = this.o.a, n = A.px.length, max = Math.max(1, Math.floor(rowPx / 3)), key = max; if (this.lanes && this.lanes.key === key) return this.lanes;
    const idx = Array.from({ length: n }, (_, i) => i).sort((a, b) => A.px[a] - A.px[b] || A.t0[a] - A.t0[b]), lane = new Int16Array(n), cnt = new Int16Array(n);
    for (let i = 0; i < n;) { let e = i; const free = []; while (e < n && A.px[idx[e]] === A.px[idx[i]]) { const o = idx[e]; let l = free.findIndex((t) => t <= A.t0[o]); if (l < 0) l = free.length < max ? free.length : max - 1; free[l] = Math.max(free[l] || -Infinity, A.end[o] ? A.t1[o] : Infinity); lane[o] = l; e++; } for (let q = i; q < e; q++) cnt[idx[q]] = free.length; i = e; }
    return this.lanes = { key, lane, cnt };
  }
  drawOrders(c, L, X, Y, end) {
    if (!this.o || !this.o.a || !this.o.a.px) return; const A = this.o.a, n = A.px.length, tick = this.y0 >= 1 ? 0.01 : 0.0001, rowPx = Math.min(26, Math.max(1.5, L.ph * tick / (this.y1 - this.y0) * 0.92));
    const Z = this.layLanes(rowPx), age = this.state.color === 'age', back = this.o.clk != null && this.clock != null && this.o.clk > this.clock; this.hit = [];
    if (back) return;                                                                 // read at a later clock: never drawn
    c.save(); c.beginPath(); c.rect(0, L.top, end, L.ph); c.clip();
    const box = (i) => { const lh = rowPx / Z.cnt[i], th = Math.max(1, lh * Math.min(0.92, 0.3 + 0.62 * Math.log10(1 + A.sz[i]) / 4.5)), y = Y(A.px[i]) - rowPx / 2 + (Z.lane[i] + 0.5) * lh; return [y - th / 2, th]; };
    for (const pass of [3, 2, 0, 1]) for (let i = 0; i < n; i++) {                    // faint ones first, so what rested or traded stays on top
      const e = A.end[i] === 0 && A.fill[i] > 0 ? 1 : A.end[i], traded = A.fill[i] > 0; if ((traded ? 1 : e) !== pass) continue;
      const x0 = X(A.t0[i]), x1 = A.end[i] === 0 ? end : X(A.t1[i]); if (x1 < 0 || x0 > end) continue; const [y, h] = box(i); if (y > L.top + L.ph || y + h < L.top) continue;
      const a = Math.max(0, x0), w = Math.max(1, Math.min(end, x1) - a), s = Math.min(1, Math.log10(1 + A.sz[i]) / 4);
      if (age) c.fillStyle = AGE_COL[A.ask[i]][ageIdx((A.end[i] ? A.t1[i] : this.clock ?? A.t1[i]) - A.t0[i])];
      else c.fillStyle = `rgba(${RGB[A.ask[i]]},${(pass === 3 ? 0.13 + 0.17 * s : pass === 2 ? 0.10 + 0.12 * s : 0.45 + 0.5 * s).toFixed(2)})`;
      c.fillRect(a, y, w, pass === 2 ? Math.max(1, h * 0.6) : h); this.hit.push([a, y, w, h, i]);
    }
    for (let i = 0; i < n; i++) if (A.fill[i] > 0 && A.end[i] !== 0) { const x = X(A.t1[i]); if (x < -8 || x > end + 8) continue; const [y, h] = box(i), r = Math.min(9, Math.max(1.2, 0.16 * Math.sqrt(A.fill[i]))); c.globalAlpha = 0.85; c.fillStyle = FILLC; c.beginPath(); c.arc(x, y + h / 2, r, 0, 7); c.fill(); }
    c.globalAlpha = 1;
    if (this.state.hidden) { c.strokeStyle = 'rgba(222,226,235,.75)'; c.lineWidth = 1; for (let i = 0; i < A.ht.length; i++) { const x = X(A.ht[i]); if (x < -8 || x > end) continue; const y = Y(A.hpx[i]), r = Math.min(9, Math.max(1.8, 0.16 * Math.sqrt(A.hs[i]))); c.beginPath(); c.moveTo(x, y - r); c.lineTo(x + r, y); c.lineTo(x, y + r); c.lineTo(x - r, y); c.closePath(); c.stroke(); } }
    c.restore();
    const H = this.o.hdr; c.textAlign = 'right'; c.fillStyle = 'rgba(14,15,17,.8)'; const t = H.n < H.n_match ? `largest ${int(H.n)} of ${int(H.n_match)} orders loaded` : `${int(H.n)} orders loaded`; c.fillRect(L.w - c.measureText(t).width - 12, L.top + 2, c.measureText(t).width + 10, 16); c.fillStyle = '#8b8f94'; c.fillText(t, L.w - 6, L.top + 10);
  }
  drawTouch(c, L, X, Y, end) {
    if (!this.f || !this.f.a.t || (this.f.clk != null && this.clock != null && this.f.clk > this.clock)) return; const A = this.f.a; c.save(); c.beginPath(); c.rect(0, L.top, end, L.ph); c.clip(); c.lineWidth = 1.3;
    for (const [k, col] of [['bid', '#b6f2da'], ['ask', '#ffc9c0']]) { c.strokeStyle = col; c.beginPath(); let py = null; for (let i = 0; i < A.t.length; i++) { const p = A[k][i]; if (!(p > 0)) { py = null; continue; } const x = X(A.t[i]), y = Y(p); if (py == null) c.moveTo(x, y); else { c.lineTo(x, py); c.lineTo(x, y); } py = y; } if (py != null) c.lineTo(end, py); c.stroke(); }
    c.restore();
  }
  drawPhases(c, L, X, end) {
    c.fillStyle = '#131517'; c.fillRect(0, 0, L.w, STRIP); const g = this.g; if (!g || !g.segments || (g.clk != null && this.clock != null && g.clk > this.clock)) return;
    c.save(); c.beginPath(); c.rect(0, 0, end, L.H); c.clip();
    for (const s of g.segments) { const a = Math.max(0, X(s.t0)), b = Math.min(end, X(s.t1)); if (b <= 0 || a >= end || b - a < 0.5) continue; const [col, nm] = PHASE[s.kind]; c.fillStyle = col; c.fillRect(a, 0, b - a, STRIP); c.fillStyle = col.replace('.34', '.35'); c.fillRect(Math.round(a), STRIP, 1, L.ph + 2);
      const r = (s.p1 / s.p0 - 1) * 100, t = `${nm} ${r >= 0 ? '+' : ''}${r.toFixed(1)}%  ${dur(s.t1 - s.t0)}`; c.textAlign = 'left'; c.fillStyle = '#eceef1'; if (c.measureText(t).width < b - a - 8) c.fillText(t, a + 5, STRIP / 2); else if (c.measureText(nm).width < b - a - 6) c.fillText(nm, a + 4, STRIP / 2); }
    c.restore();
  }
  drawPanes(c, L, X, end) {
    if (!this.f || !this.f.a.t || (this.f.clk != null && this.clock != null && this.f.clk > this.clock)) return; const A = this.f.a, bin = this.f.hdr.bin_ms, n = A.t.length, vis = []; for (let i = 0; i < n; i++) if (A.t[i] > this.v.x0 && A.t[i] - bin < this.v.x1) vis.push(i);
    const top0 = L.top + L.ph + GAP; let mx = 1, md = 1;
    for (const i of vis) { for (const s of ['a', 'b']) { mx = Math.max(mx, A['add_' + s][i], A['fill_' + s][i] + A['move_' + s][i] + A['pull_' + s][i]); md = Math.max(md, A['dep_' + s][i]); } }
    [['a', 'asks'], ['b', 'bids']].forEach(([s, nm], z) => {
      const y0 = top0 + z * (L.pane + GAP), mid = y0 + L.pane / 2, k = (L.pane / 2 - 1) / mx; c.fillStyle = '#121416'; c.fillRect(0, y0, L.w, L.pane); c.save(); c.beginPath(); c.rect(0, y0, end, L.pane); c.clip();
      for (const i of vis) { const x = X(A.t[i] - bin), w = Math.max(1, X(A.t[i]) - x - 0.5); c.fillStyle = PLACEC; const a = A['add_' + s][i] * k; c.fillRect(x, mid - a, w, a); let y = mid; for (const [f, col] of [['fill_', FILLC], ['move_', MOVEC], ['pull_', PULLC]]) { const h = A[f + s][i] * k; c.fillStyle = col; c.fillRect(x, y, w, h); y += h; } }
      c.restore(); c.fillStyle = '#3a3d42'; c.fillRect(0, mid, L.w, 1); this.lab(c, 6, y0 + 9, [[`${nm} near the touch, per ${bin / 1000} s:`, z ? '#6fd0a8' : '#f09a92'], ['placed', PLACEC], ['filled', FILLC], ['moved', MOVEC], ['pulled', '#a4a8ae']]); c.textAlign = 'left'; c.fillStyle = '#8b8f94'; c.fillText(usd(mx), L.w + 6, y0 + 8);
    });
    const y0 = top0 + 2 * (L.pane + GAP), k = (L.pane - 12) / md; c.fillStyle = '#121416'; c.fillRect(0, y0, L.w, L.pane); c.save(); c.beginPath(); c.rect(0, y0, end, L.pane); c.clip(); c.lineWidth = 1.4;
    for (const [f, col, dash] of [['old_b', '#3da57f', [3, 3]], ['old_a', '#d9645f', [3, 3]], ['dep_b', '#6fd0a8', []], ['dep_a', '#f09a92', []]]) { c.strokeStyle = col; c.setLineDash(dash); c.beginPath(); let py = null; for (let i = 0; i < n; i++) { const x = X(A.t[i]), y = y0 + L.pane - 1 - A[f][i] * k; if (py == null) c.moveTo(x, y); else { c.lineTo(x, py); c.lineTo(x, y); } py = y; } if (py != null) c.lineTo(end, py); c.stroke(); }
    c.setLineDash([]); c.restore(); this.lab(c, 6, y0 + 9, [['resting near the touch:', '#d1d3d7'], ['bids', '#6fd0a8'], ['asks', '#f09a92'], ['dashed = there for over a minute', '#8b8f94']]); c.textAlign = 'left'; c.fillStyle = '#8b8f94'; c.fillText(usd(md), L.w + 6, y0 + 8);
    this.P = { top0, vis };
  }
  lab(c, x, y, parts) { c.textAlign = 'left'; const w = parts.reduce((s, p) => s + c.measureText(p[0]).width + 7, 0); c.fillStyle = 'rgba(14,15,17,.72)'; c.fillRect(x - 3, y - 8, w + 2, 16); for (const [t, col] of parts) { c.fillStyle = col; c.fillText(t, x, y); x += c.measureText(t).width + 7; } }

  // ---------------------------------------------------------------- hover
  hover() {
    const m = this.mouse, L = this.L; let t = null; if (!m || !L || m[0] > L.w) { this.tip.style.display = 'none'; return; }
    if (m[1] >= L.top && m[1] <= L.top + L.ph && this.o && this.hit) {
      let b = null; for (let q = this.hit.length - 1; q >= 0; q--) { const [x, y, w, h] = this.hit[q]; if (m[0] >= x - 2 && m[0] <= x + w + 2 && m[1] >= y - 1.5 && m[1] <= y + h + 1.5) { b = this.hit[q][4]; break; } }
      if (b != null) { const A = this.o.a, e = A.end[b], rest = e === 0, now = rest ? this.clock ?? this.v.x1 : A.t1[b];
        t = `${int(A.sz[b])} sh ${A.ask[b] ? 'offered' : 'bid'} at ${fmtPrice(A.px[b])}\nplaced ${fmtClock(A.t0[b], 3)}, ${int(A.ahead[b])} sh ahead of it\n${rest ? 'still resting' : `${END[e]} ${fmtClock(A.t1[b], 3)}`} after ${dur(now - A.t0[b])}${A.fill[b] > 0 && !(e === 1 && A.fill[b] === A.sz[b]) ? `\n${int(A.fill[b])} sh of it traded` : ''}`; }
    } else if (this.P && m[1] > this.P.top0 && this.f) {
      const A = this.f.a, bin = this.f.hdr.bin_ms, i = this.P.vis.find((q) => m[0] >= this.X(A.t[q] - bin) && m[0] < this.X(A.t[q])), z = Math.floor((m[1] - this.P.top0) / (L.pane + GAP));
      if (i != null) { const s = z === 0 ? 'a' : 'b'; t = z > 1 ? `${fmtClock(A.t[i], 0)}\nbids ${usd(A.dep_b[i])} in ${A.n_b[i]} orders, ${usd(A.old_b[i])} over a minute old\nasks ${usd(A.dep_a[i])} in ${A.n_a[i]} orders, ${usd(A.old_a[i])} over a minute old` : `${z ? 'bids' : 'asks'}, ${bin / 1000} s to ${fmtClock(A.t[i], 0)}\nplaced ${usd(A['add_' + s][i])}\nfilled ${usd(A['fill_' + s][i])}\nmoved ${usd(A['move_' + s][i])}\npulled ${usd(A['pull_' + s][i])}`; }
    }
    if (!t) { this.tip.style.display = 'none'; return; }
    this.tip.textContent = t; this.tip.style.display = 'block'; const r = this.tip.getBoundingClientRect(); this.tip.style.left = Math.max(2, Math.min(m[0] + 14, L.W - r.width - 4)) + 'px'; this.tip.style.top = Math.max(2, Math.min(m[1] + 14, L.H - r.height - 4)) + 'px';
  }
}
