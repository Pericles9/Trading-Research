// MBO layer: Nasdaq's own displayed book, rebuilt from the purchased order-by-order feed (mbo_store.py). Display only. NOT the consolidated market.
//
//   heat    : a Bookmap-style map of resting size by (time, price) at full resolution: one canvas pixel per device pixel, one row per price tick (or per
//             pixel row when ticks are smaller than a pixel). The server sends a dense byte raster (2 * q + side; q = log-quantised size, side 1 = ask) whose
//             time columns sit on the fixed 1-2-5 ladder at most one pixel wide, so panning never re-bins. Gzip makes it ~10-100 kB. The client keeps
//             that raster (HeatStore), max-decimates it to pixels, colours it through a 256-entry LUT into ONE ImageData / offscreen canvas, and
//             drawImage()s that onto the chart: pan and zoom re-project the canvas in memory, a pan fetches only the missing strip, and in Replay only the
//             tail strip since the last paint is fetched. Recolouring (side tint, scale, gain) never touches the network.
//   lines   : the best round-lot bid / ask as dashed step lines (round lots are what the consolidated NBBO is built from).
//   trades  : Nasdaq prints (MBO action T) as bubbles (area = shares) coloured by the exchange's own aggressor side. Raw up to a budget, else summed per cell.
//   profile : the book at the cursor (or the right edge / the clock) as a thin depth profile on the right edge, plus the hover readout (exact size and orders).
// Replay: every request is clipped at the clock on the server BEFORE aggregation; a canvas built from a later clock is trimmed to the clock before it is drawn.
import { decode } from './data.js';
import { fmtClock, fmtPrice } from './format.js';

const SMAXL = Math.log1p(1e6), QMAX = 127, DEC_Q = 126 / (SMAXL / Math.LN10);          // q steps per decade of size (about 21)
const CONTRAST_DEC = 2.7;                                                              // decades of size between the faintest and the brightest colour
const MAX_CANVAS_W = 6144, MAX_CANVAS_H = 3000;
const sizeOfQ = (q) => Math.expm1((q - 1) / 126 * SMAXL);                              // inverse of the server's q (the lower edge of the step)
const qOfSize = (s) => Math.min(QMAX, Math.max(1, 1 + Math.floor(126 * Math.log1p(s) / SMAXL)));
const fmtSh = (v) => (v >= 1e6 ? (v / 1e6).toFixed(v >= 1e7 ? 0 : 1) + 'M' : v >= 1e4 ? Math.round(v / 1e3) + 'k' : v >= 1e3 ? (v / 1e3).toFixed(1) + 'k' : String(Math.round(v)));
const fmtInt = (v) => Math.round(v).toLocaleString('en-US');

function lowerBound(a, v) { let lo = 0, hi = a.length; while (lo < hi) { const m = (lo + hi) >> 1; if (a[m] < v) lo = m + 1; else hi = m; } return lo; }
/** Largest 1-2-5 x 10^k that is <= x (the server's mbo_store.nice_floor_ns). */
export function niceFloor(x) {
  if (!(x >= 1)) return 1;
  const k = Math.floor(Math.log10(x));
  for (const e of [k, k - 1]) for (const m of [5, 2, 1]) { const w = m * 10 ** e; if (w <= x) return w; }
  return 1;
}
/** Smallest 1-2-5 x 10^k that is >= x. */
export function niceCeil(x) {
  if (!(x > 1)) return 1;
  const k = Math.floor(Math.log10(x));
  for (const e of [k, k + 1]) for (const m of [1, 2, 5]) { const w = m * 10 ** e; if (w >= x) return w; }
  return 10 ** (k + 1);
}

// ---------------------------------------------------------------------------- colour
// ramps: [t, r, g, b, alpha]; t = 0 is the faintest colour drawn at full strength, t = 1 the brightest. bids cool (teal-green), asks warm (red-orange).
const RAMPS = {
  bid: [[0, 16, 60, 72, 0.26], [0.35, 22, 112, 126, 0.60], [0.68, 52, 196, 164, 0.88], [1, 206, 255, 232, 1]],
  ask: [[0, 84, 30, 54, 0.26], [0.35, 150, 48, 68, 0.60], [0.68, 236, 104, 72, 0.88], [1, 255, 228, 190, 1]],
  size: [[0, 24, 34, 96, 0.28], [0.25, 32, 84, 168, 0.58], [0.5, 38, 170, 190, 0.74], [0.75, 238, 198, 62, 0.88], [1, 255, 248, 226, 0.97]],
};
function ramp(name, t) {
  const S = RAMPS[name];
  for (let i = 1; i < S.length; i++) if (t <= S[i][0]) { const a = S[i - 1], b = S[i], u = (t - a[0]) / (b[0] - a[0]); return [0, 1, 2, 3].map((k) => a[k + 1] + (b[k + 1] - a[k + 1]) * u); }
  return S[S.length - 1].slice(1);
}
/** 256-entry byte -> little-endian ABGR. Byte 0 is nothing (transparent). `side` false = one palette by size only. */
export function makeLut(qlo, qhi, side) {
  const lut = new Uint32Array(256), span = Math.max(1, qhi - qlo);
  for (let b = 2; b < 256; b++) {
    const q = b >> 1, t = (q - qlo) / span;
    const [r, g, bl, a] = ramp(side ? ((b & 1) ? 'ask' : 'bid') : 'size', Math.min(1, Math.max(0, t)));
    const alpha = Math.round(255 * a * (t < 0 ? 0.55 : 1));                              // below the floor: still visible, just faint
    lut[b] = ((alpha << 24) | (Math.round(bl) << 16) | (Math.round(g) << 8) | Math.round(r)) >>> 0;
  }
  return lut;
}
/** The same LUT with the alpha pulled down: the thin line drawn at the top edge of every price row when rows are tall enough to read as rows. */
export function dimLut(lut) { const o = new Uint32Array(256); for (let b = 0; b < 256; b++) { const v = lut[b]; o[b] = v ? ((((v >>> 24) * 0.5) << 24) | (v & 0xffffff)) >>> 0 : 0; } return o; }
const rgba = (c, a = 1) => `rgba(${Math.round(c[0])},${Math.round(c[1])},${Math.round(c[2])},${a})`;

// ---------------------------------------------------------------------------- the picture: server raster -> pixels (no DOM except through makeCanvas)
/** Holds the server raster as it arrived (rows x time columns, on the server's grid) and a canvas of device pixels painted from it.
 *  Canvas x <-> time T0 + x * pxMs; canvas y <-> u = Utop - (y + 0.5) / Hc * (Utop - Ubot) (u = price, or ln price on a log axis). */
export class HeatStore {
  constructor(o) {
    Object.assign(this, { T0: o.T0, pxMs: o.pxMs, W: o.W, Hc: o.Hc, Utop: o.Utop, Ubot: o.Ubot, uinv: o.uinv, rp: o.rp, agg: o.agg, log: o.log, dpr: o.dpr || 1 });
    this.makeCanvas = o.makeCanvas; this.cv = null;                                         // the canvas and ImageData are made when the first bytes arrive (setGrid), so the old picture stays intact until then
    this.ready = false; this.qlo = 1; this.qhi = 60; this.hist = new Uint32Array(QMAX + 1); this.gained = false;
    this.vlo = 0; this.vhi = 0; this.partial = false; this.clockAt = null;                // complete columns [vlo, vhi) in absolute column indices; a partial column may sit at vhi
    this.dirtyA = Infinity; this.dirtyB = -1;
  }
  /** First response fixes the grid (the server may have stepped the ladder up, so everything derives from its header). */
  setGrid(h, reuse = null) {
    if (reuse && reuse.cv && reuse.W === this.W && reuse.Hc === this.Hc) { this.cv = reuse.cv; this.img = reuse.img; this.cv.width = this.W; this.img.data.fill(0); }      // same size as the picture it replaces: reuse the 17 MB buffers
    else { this.cv = this.makeCanvas(); this.cv.width = this.W; this.cv.height = this.Hc; this.img = new ImageData(this.W, this.Hc); }
    this.ctx = this.cv.getContext('2d'); this.img32 = new Uint32Array(this.img.data.buffer);
    this.bin_ns = h.bin_ns; this.bin_ms = h.bin_ms; this.h = h.h; this.p0 = h.p0; this.ny = h.ny;
    this.baseCol = Math.floor(this.T0 * 1e6 / h.bin_ns);
    const W = this.W, colLo = new Int32Array(W), colHi = new Int32Array(W);
    for (let x = 0; x < W; x++) {
      colLo[x] = Math.floor((this.T0 + x * this.pxMs) * 1e6 / h.bin_ns) - this.baseCol;
      colHi[x] = Math.max(colLo[x], Math.ceil((this.T0 + (x + 1) * this.pxMs) * 1e6 / h.bin_ns - 1e-9) - 1 - this.baseCol);
    }
    this.colLo = colLo; this.colHi = colHi; this.capCols = colHi[W - 1] + 2;
    this.cells = new Uint8Array(this.ny * this.capCols);
    const rmap = new Int32Array(this.Hc);
    for (let y = 0; y < this.Hc; y++) {
      const u = this.Utop - (y + 0.5) / this.Hc * (this.Utop - this.Ubot), price = this.uinv(u), r = Math.floor((price - this.p0) / this.h + 1e-9);
      rmap[y] = r >= 0 && r < this.ny ? r : -1;
    }
    this.rmap = rmap; this.ready = true;
  }
  colOfMs(ms) { return Math.floor(ms * 1e6 / this.bin_ns); }
  msOfCol(c) { return c * this.bin_ns / 1e6; }
  validLoMs() { return this.msOfCol(this.vlo); }
  validHiMs() { return this.msOfCol(this.vhi); }
  extentMs() { return [this.T0, this.T0 + this.W * this.pxMs]; }
  /** Write a response's columns into the store. `fresh` = the first strip of this picture. */
  ingest(h, c, fresh) {
    const nx = h.nx, ny = h.ny, c0 = h.col0 - this.baseCol;
    if (ny !== this.ny || h.bin_ns !== this.bin_ns || h.p0 !== this.p0 || h.h !== this.h) return false;       // a strip on another grid is never mixed in
    const ja = Math.max(0, -c0), jb = Math.min(nx, this.capCols - c0);                                        // the part of the response that lies inside the store
    if (jb <= ja) return false;
    for (let r = 0; r < ny; r++) {
      const row = c.subarray(r * nx + ja, r * nx + jb);
      this.cells.set(row, r * this.capCols + c0 + ja);
      if (fresh) for (let i = 0; i < row.length; i++) this.hist[row[i] >> 1]++;
    }
    const colDone = h.col0 + h.n_cols_done;
    if (fresh) { this.vlo = h.col0; this.vhi = colDone; }
    else if (h.col0 <= this.vhi + 1 && h.col0 + nx >= this.vhi) this.vhi = Math.max(colDone, this.vhi);        // a strip on the right (or the Replay tail)
    else if (h.col0 < this.vlo && h.col0 + nx >= this.vlo) this.vlo = h.col0;                                  // a strip on the left
    this.partial = nx > h.n_cols_done && h.col0 + nx > this.vhi; this.clockAt = h.clock_ms;
    const x0 = Math.floor((this.msOfCol(h.col0) - this.T0) / this.pxMs) - 1, x1 = Math.ceil((this.msOfCol(h.col0 + nx) - this.T0) / this.pxMs) + 1;
    this.dirtyA = Math.min(this.dirtyA, Math.max(0, x0)); this.dirtyB = Math.max(this.dirtyB, Math.min(this.W - 1, x1));
    return true;
  }
  /** Replay stepped back: forget every column at or after the clock (a column that straddles it is refetched). */
  trimTo(ms) {
    if (!this.ready) return;
    const cc = this.colOfMs(ms) - this.baseCol;
    if (cc >= this.capCols) return;
    const c = Math.max(0, cc);
    for (let r = 0; r < this.ny; r++) this.cells.fill(0, r * this.capCols + c, (r + 1) * this.capCols);
    this.vhi = Math.min(this.vhi, c + this.baseCol); this.vlo = Math.min(this.vlo, this.vhi); this.partial = false; this.clockAt = ms;
    const x = Math.max(0, Math.floor((this.msOfCol(c + this.baseCol) - this.T0) / this.pxMs) - 1);
    this.dirtyA = Math.min(this.dirtyA, x); this.dirtyB = this.W - 1;
  }
  /** Auto-gain: the 99.5th percentile of the occupied cells maps to the top of the colour ramp. Fixed scale: the given share count does. */
  setGain(shares) {
    if (shares > 0) this.qhi = qOfSize(shares);
    else {
      let n = 0; for (let k = 1; k <= QMAX; k++) n += this.hist[k];
      let acc = 0, qhi = QMAX; const cut = n * 0.995;
      for (let k = 1; k <= QMAX; k++) { acc += this.hist[k]; if (acc >= cut && n > 0) { qhi = k; break; } }
      this.qhi = Math.max(qhi, 12);
    }
    this.qlo = Math.max(1, this.qhi - Math.round(CONTRAST_DEC * DEC_Q));
  }
  /** Repaint the dirty pixel columns (or all) through the LUT: max-decimate columns to pixels per server row, then expand rows to canvas rows. */
  paint(lut, all = false, dim = null) {
    if (!this.ready) return;
    let xa = all ? 0 : this.dirtyA, xb = all ? this.W - 1 : this.dirtyB;
    this.dirtyA = Infinity; this.dirtyB = -1;
    xa = Math.max(0, xa); xb = Math.min(this.W - 1, xb);
    if (xb < xa) return;
    const { ny, capCols, cells, colLo, colHi, rmap, Hc, W, img32 } = this, Wr = xb - xa + 1;
    if (!this._dec || this._dec.length < ny * Wr) this._dec = new Uint8Array(ny * Wr);
    const dec = this._dec;
    for (let r = 0; r < ny; r++) {
      const base = r * capCols, o = r * Wr;
      for (let x = xa; x <= xb; x++) {
        let m = 0, lo = colLo[x], hi = colHi[x];
        if (lo < 0) lo = 0; if (hi >= capCols) hi = capCols - 1;
        for (let c = lo; c <= hi; c++) { const v = cells[base + c]; if (v > m) m = v; }
        dec[o + x - xa] = m;
      }
    }
    const rowPx = Hc / Math.max(1, this.ny), sep = dim && rowPx >= 5;                       // rows tall enough to read as rows get a faint line at their top edge
    for (let y = 0; y < Hc; y++) {
      const r = rmap[y], o = y * W + xa;
      if (r < 0) { img32.fill(0, o, o + Wr); continue; }
      const d = r * Wr, L = sep && y > 0 && rmap[y - 1] !== r ? dim : lut;
      for (let i = 0; i < Wr; i++) img32[o + i] = L[dec[d + i]];
    }
    this.ctx.putImageData(this.img, 0, 0, xa, 0, Wr, Hc);
  }
  /** The server byte under (ms, price) (0 = nothing resting in the heat), or -1 when that spot is not in the store. */
  cellAt(ms, price) {
    if (!this.ready) return -1;
    const col = this.colOfMs(ms) - this.baseCol, r = Math.floor((price - this.p0) / this.h + 1e-9);
    if (col < 0 || col >= this.capCols || r < 0 || r >= this.ny) return -1;
    return this.cells[r * this.capCols + col];
  }
}

class Slot { constructor() { this.buf = null; this.ctrl = null; this.seq = 0; this.next = 0; this.pending = false; this.err = null; this.t = null; } }

export class MboLayer {
  constructor(engine) {
    this.e = engine; this.ln = new Slot(); this.ht = new Slot(); this.tr = new Slot(); this.bk = new Slot();
    this.hs = null; this.hsNew = null; this.lut = null; this.lutKey = ''; this.stats = { lastHeatMs: 0, lastPaintMs: 0, heatBytes: 0, heatFetches: 0, rebuilds: 0, strips: 0 };
  }
  reset() { this.abort(); for (const s of [this.ln, this.ht, this.tr, this.bk]) { s.buf = null; s.err = null; } this.hs = this.hsNew = null; this.lut = null; this.dim = null; this.lutKey = ''; }
  abort() { for (const s of [this.ln, this.ht, this.tr, this.bk]) { if (s.ctrl) s.ctrl.abort(); s.ctrl = null; s.seq++; s.pending = false; } this.hsNew = null; }
  available() { const m = this.e.meta; return !!(m && m.mbo && m.mbo.available); }
  _agg() { return this.e.cfg.mboAgg === 'mean' ? 'mean' : 'peak'; }
  _side() { return this.e.cfg.mboSide !== false; }
  _scale() { return +this.e.cfg.mboScale > 0 ? +this.e.cfg.mboScale : 0; }
  refetch() {
    const e = this.e; if (!e.cfg.mbo || !this.available() || !e.meta) return;
    if (e.cfg.mboLines !== false) this._lines();
    if (e.cfg.mboHeat !== false) this._heat();
    if (e.cfg.mboTrades) this._trades();
    if (e.cfg.mboProfile !== false || e.cfg.mboHeat !== false) this._book();
  }
  /** Pointer moved over the chart: the hover readout / profile follow the cursor time (one small request, throttled). */
  pointer() { const e = this.e; if (e.cfg.mbo && this.available() && e.meta) this._book(); }

  _get(slot, path, q, onBuf, tag) {
    const e = this.e; if (slot.ctrl) slot.ctrl.abort();
    slot.ctrl = new AbortController(); const seq = ++slot.seq; slot.pending = true; const t0 = performance.now();
    fetch(`${path}?${q}`, { signal: slot.ctrl.signal })
      .then((r) => { if (!r.ok) throw new Error(`${path} ${r.status}`); return r.arrayBuffer(); })
      .then((buf) => { if (seq !== slot.seq) return; const d = decode(buf); slot.err = null; slot.pending = false; slot.lastMs = performance.now() - t0; onBuf(d, buf.byteLength); e.invalidate(); e._scheduleFetch(0); })
      .catch((err) => { if (seq === slot.seq) slot.pending = false; if (err.name !== 'AbortError') { slot.err = String(err); console.error(err); } });
  }
  _base(extra) {
    const e = this.e, m = e.meta, q = new URLSearchParams({ ticker: m.ticker, date: m.date, ...extra });
    if (e.replay && e.clockMs != null) q.set('clock', e.clockMs);
    return q;
  }

  // ------------------------------------------------------------------ best round-lot bid / ask
  _lines() {
    const e = this.e, S = this.ln, { x0, x1 } = e.view, span = x1 - x0, pxPerMs = e._pw() / span;
    const rp = e.replay && e.clockMs != null, lim = rp ? e.clockMs : Infinity;
    const need0 = Math.max(0, x0), need1 = Math.min(e.dayMs, x1, lim);
    if (need1 < need0) return;
    const b = S.buf, h = b && b.hdr;
    if (b && h.has === false) return;                                                  // the server has no track for this day: nothing to ask again
    let ok = !!(b && h.has && h.t0_ms <= need0 + 1e-6 && h.t1_ms >= need1 - 1e-6);
    if (ok && h.mode === 'sampled') ok = h.bin_ms * pxPerMs <= 2.0 && !(rp && h.clock_ms != null && h.clock_ms > e.clockMs + 1e-6);   // a bin built at a later clock may hold a row after this one
    if (ok && rp && h.clock_ms != null && h.clock_ms < e.clockMs - 250) ok = false;      // the clock has moved on past what it holds
    if (ok || S.pending) { if (!ok && S.pending) e._scheduleFetch(120); return; }
    const now = performance.now();
    if (now < S.next) { e._scheduleFetch(S.next - now); return; }
    S.next = now + 120;
    const t0 = Math.max(0, x0 - span), t1 = Math.min(e.dayMs, Math.min(x1 + span, lim));
    this._get(S, '/api/mbo', this._base({ t0, t1, nbins: Math.ceil(e._pw() * 1.5 * 3) }), (d) => { S.buf = d; });
  }

  // ------------------------------------------------------------------ heat
  _geom() {
    const e = this.e, L = e.L, v = e.view, dpr = e._dpr || 1, span = v.x1 - v.x0, pw = e._pw(), ph = L.ph;
    const rp = e.replay && e.clockMs != null, lim = rp ? e.clockMs : Infinity;
    return { v, dpr, span, pw, ph, rp, lim, n0: Math.max(0, v.x0), n1: Math.min(e.dayMs, v.x1, lim), pTop: e._priceAt(0), pBot: e._priceAt(ph), log: !!e.cfg.log };
  }
  /** Can the picture in hand serve this view as it is (or after a strip)? false = build a new one. */
  _fits(H, g) {
    const e = this.e;
    if (H.rp !== g.rp || H.agg !== this._agg() || H.log !== g.log) return false;
    const [ea, eb] = H.extentMs(); if (g.n0 < ea - 1e-6 || g.n1 > eb + 1e-6) return false;
    const eps = 1e-9 * Math.max(1, Math.abs(g.v.y1)); if (g.v.y0 < H.Ubot - eps || g.v.y1 > H.Utop + eps) return false;
    const curPx = g.span / (g.pw * g.dpr), rx = H.pxMs / (curPx * H.pitch); if (rx > 1.5 || rx < 0.55) return false;          // canvas pixels now much coarser / finer than the screen's
    const uPer = (H.Utop - H.Ubot) / H.Hc, curU = (g.v.y1 - g.v.y0) / (g.ph * g.dpr), ry = uPer / (curU * H.pitchY);
    if (ry > 1.5 && !H.atTick) return false;                                                                        // price zoomed in past the rows we hold (unless they are already one per tick)
    void e; return true;
  }
  _heat() {
    const e = this.e, S = this.ht, L = e.L; if (!L) return;
    const g = this._geom();
    if (g.n1 <= g.n0 || !(g.pTop > g.pBot && g.pBot > 0)) return;
    if (this.hs && this.hs.nodata) return;
    let H = this.hs;
    // Replay stepped back: columns from a later clock must go before anything is drawn again
    if (H && H.ready && g.rp && H.rp && H.clockAt != null && e.clockMs < H.clockAt - 1e-6) { H.trimTo(e.clockMs); this._regain(true); }
    if (S.pending && S.build) { e._scheduleFetch(120); return; }                          // a rebuild is on its way; one request at a time
    if (H && H.ready && this._fits(H, g)) {
      const bin = H.bin_ms, lo = H.validLoMs(), hi = H.validHiMs(), [ea, eb] = H.extentMs();
      let s0 = null, s1 = null;
      if (g.n0 < lo - 1e-6) { s0 = Math.max(ea, g.n0 - 0.5 * g.span); s1 = lo; }
      else if (g.n1 > hi + (g.rp ? Math.max(bin, 30) : 1e-6) || (g.rp && H.partial && e.clockMs - (H.clockAt || 0) > 40)) {
        s0 = hi; s1 = g.rp ? g.lim : Math.min(eb, g.n1 + 0.5 * g.span, e.dayMs);
        if (g.rp && H.clockAt != null && e.clockMs - H.clockAt < Math.max(bin, 30)) return;   // not enough new clock to be worth a request
      }
      if (s0 == null || s1 <= s0) return;
      if (S.pending) { e._scheduleFetch(60); return; }
      const now = performance.now(); if (now < S.next) { e._scheduleFetch(S.next - now); return; }
      S.next = now + (g.rp ? 50 : 80); this.stats.strips++;
      const q = this._base({ t0: s0 + (s0 > 0 ? 0.25 * bin : 0), t1: s1, p0: H.p0, p1: H.p0 + H.ny * H.h, bin_ns: H.bin_ns, h: H.h, ny: H.ny, agg: H.agg });
      S.build = false;
      this._get(S, '/api/mbo/heat', q, (d, nb) => { if (this.hs !== H) return; this._noteHeat(nb); if (H.ingest(d.hdr, d.a.c, false)) this._paint(H); });
      return;
    }
    // build a new picture; the old one stays on screen until the first bytes of the new one are in
    if (S.pending) { e._scheduleFetch(120); return; }
    const now = performance.now(); if (now < S.next) { e._scheduleFetch(S.next - now); return; }
    S.next = now + 120; this.stats.rebuilds++;
    const { v, dpr, span, pw, ph } = g;
    const pitch = Math.max(1, Math.ceil(3 * pw * dpr / MAX_CANVAS_W)), pxMs = span / (pw * dpr) * pitch;
    const W = Math.max(8, Math.ceil(3 * span / pxMs));
    const T0 = Math.max(0, g.n0 - span), u0 = v.y0, u1 = v.y1, du = u1 - u0;
    const Utop = u1 + 0.4 * du; let Ubot = u0 - 0.4 * du; if (!g.log && e._uinv(Ubot) < 1e-4) Ubot = e._u(1e-4);
    const pitchY = Math.max(1, (Utop - Ubot) / du * ph * dpr / MAX_CANVAS_H), Hc = Math.max(8, Math.round((Utop - Ubot) / du * ph * dpr / pitchY));
    const pHi = e._uinv(Utop), pLo = e._uinv(Ubot), tick = pLo >= 1 ? 0.01 : 0.0001, ticks = (pHi - pLo) / tick;
    const pxPerTickTop = g.log ? (Hc / (Utop - Ubot)) * tick / pHi : Hc / (pHi - pLo) * tick;      // device rows one tick spans at the densest end
    const k = Math.max(1, Math.ceil(1 / Math.max(pxPerTickTop, 1e-9))), rowsPx = Math.max(8, Math.ceil(ticks / k));
    const bin_ns = niceFloor(pxMs * 1e6);
    const hs = new HeatStore({ T0, pxMs, W, Hc, Utop, Ubot, uinv: (u) => e._uinv(u), rp: g.rp, agg: this._agg(), log: g.log, dpr, makeCanvas: () => document.createElement('canvas') });
    hs.pitch = pitch; hs.pitchY = pitchY; hs.atTick = pxPerTickTop >= 1;                                                          // already one row per tick: zooming in cannot sharpen it
    const t0 = Math.max(0, g.n0 - 0.5 * span), t1 = Math.min(e.dayMs, g.n1 + (g.rp ? 0 : 0.5 * span), g.lim);
    S.build = true; this.hsNew = hs;
    this._get(S, '/api/mbo/heat', this._base({ t0, t1, p0: pLo, p1: pHi, rows_px: rowsPx, bin_ns, agg: hs.agg }), (d, nb) => {
      S.build = false; this.hsNew = null; this._noteHeat(nb);
      const h = d.hdr; if (!h.has) { this.hs = { nodata: true }; return; }
      const ti = performance.now(); hs.setGrid(h); hs.ingest(h, d.a.c, true); hs.setGain(this._scale()); this.hs = hs; this._paint(hs, true); this.stats.lastBuildMs = performance.now() - ti;
    });
  }
  _noteHeat(nb) { this.stats.heatBytes = nb; this.stats.heatFetches++; this.stats.lastHeatMs = this.ht.lastMs || 0; }
  _lutKey() { const H = this.hs; return `${this._side()}|${H.qlo}|${H.qhi}`; }
  _paint(H, all = false) {
    const t = performance.now();
    if (!this.lut || this.lutKey !== this._lutKey()) { this.lut = makeLut(H.qlo, H.qhi, this._side()); this.dim = dimLut(this.lut); this.lutKey = this._lutKey(); all = true; }
    H.paint(this.lut, all, this.dim); this.stats.lastPaintMs = performance.now() - t;
  }
  /** A setting that only changes colours (side tint, fixed scale): repaint from the store, no request. */
  _regain(force = false) {
    const H = this.hs; if (!H || !H.ready) return;
    const sc = this._scale(); if (force || H.scaleSet !== sc) { H.setGain(sc); H.scaleSet = sc; this.lut = null; }
    this._paint(H, true);
  }
  recolor() { if (this.hs && this.hs.ready) this._regain(); this.e.invalidate(); }

  /** Behind the quotes and the trades: the canvas, cut to what is valid (and, in Replay, to the clock). */
  drawHeat(ctx) {
    const e = this.e, H = this.hs; if (e.cfg.mboHeat === false || !H || !H.ready) return;
    const { L, view: v } = e, dpr = e._dpr || 1, rp = e.replay && e.clockMs != null;
    if (H.rp !== rp) return;                                                              // built for the other mode: never shown
    const a = Math.max(H.validLoMs(), H.T0, v.x0), b = Math.min(H.validHiMs() + (H.partial ? H.bin_ms : 0), H.T0 + H.W * H.pxMs, v.x1);
    if (!(b > a)) return;
    const sx0 = Math.max(0, Math.floor((a - H.T0) / H.pxMs)), sx1 = Math.min(H.W, Math.ceil((b - H.T0) / H.pxMs));
    if (sx1 <= sx0) return;
    const kx = L.pw / (v.x1 - v.x0), px = (sx) => (H.T0 + sx * H.pxMs - v.x0) * kx;
    const kyU = L.ph / (v.y1 - v.y0), ya = L.ph - (H.Utop - v.y0) * kyU, yb = L.ph - (H.Ubot - v.y0) * kyU;
    const snap = (z) => Math.round(z * dpr) / dpr;
    const dx = snap(px(sx0)), dw = Math.max(1 / dpr, snap(px(sx1)) - dx), dy = snap(ya), dh = Math.max(1 / dpr, snap(yb) - dy);
    ctx.save(); ctx.beginPath(); ctx.rect(0, 0, rp ? Math.min(L.pw, Math.max(0, (e.clockMs - v.x0) * kx)) : L.pw, L.ph); ctx.clip();   // nothing right of the Replay clock, even from a picture built at a later one
    ctx.imageSmoothingEnabled = true; if ('imageSmoothingQuality' in ctx) ctx.imageSmoothingQuality = 'medium';
    ctx.drawImage(H.cv, sx0, 0, sx1 - sx0, H.Hc, dx, dy, dw, dh);
    ctx.restore();
  }

  // ------------------------------------------------------------------ Nasdaq prints
  _trades() {
    const e = this.e, S = this.tr, L = e.L; if (!L) return;
    const g = this._geom(); if (g.n1 <= g.n0 || !(g.pTop > g.pBot && g.pBot > 0)) return;
    const b = S.buf, h = b && b.hdr;
    if (b && h.has === false) return;
    const pxMs = g.span / (g.pw * g.dpr);
    let ok = !!(b && h.has && S.rp === g.rp && h.t0_ms <= g.n0 + 1e-6 && h.t1_ms >= g.n1 - (g.rp ? Math.max(100, pxMs * 40) : 1e-6));
    if (ok && h.mode === 'agg') ok = S.pxMs / pxMs < 2 && S.pxMs / pxMs > 0.5;
    if (ok && h.mode === 'raw' && S.pxMs / pxMs > 8) ok = false;                          // zoomed way in on an aggregate-sized window: ask for a tighter one
    if (ok && g.rp && h.clock_ms != null && h.clock_ms > e.clockMs + 1e-6) ok = false;
    if (ok || S.pending) { if (!ok && S.pending) e._scheduleFetch(120); return; }
    const now = performance.now(); if (now < S.next) { e._scheduleFetch(S.next - now); return; }
    S.next = now + (g.rp ? 150 : 100);
    const pm = (g.pTop + g.pBot) / 2, tick = pm >= 1 ? 0.01 : 0.0001, pxPerTick = g.ph * g.dpr / ((g.pTop - g.pBot) / tick);
    const cell = 6, rowH = tick * Math.max(1, Math.ceil(cell * g.dpr / Math.max(pxPerTick, 1e-9)));
    const t0 = Math.max(0, g.n0 - 0.5 * g.span), t1 = Math.min(e.dayMs, g.n1 + (g.rp ? 0 : 0.5 * g.span), g.lim);
    const rp = g.rp;
    this._get(S, '/api/mbo/trades', this._base({ t0, t1, budget: 6000, bin_ns: niceCeil(pxMs * cell * g.dpr * 1e6), row_h: Math.round(rowH * 1e6) / 1e6 }), (d) => { S.buf = d; S.pxMs = pxMs; S.rp = rp; });
  }
  /** Bubbles: area is proportional to shares (sqrt law), colour is the exchange-reported aggressor side. */
  drawTrades(ctx) {
    const e = this.e, b = this.tr.buf; if (!e.cfg.mboTrades || !b || !b.hdr.has || !b.hdr.n || this.tr.rp !== (e.replay && e.clockMs != null)) return;
    const { L, view: v } = e, A = b.a, kx = L.pw / (v.x1 - v.x0), lim = e.replay && e.clockMs != null ? e.clockMs : Infinity, agg = b.hdr.mode === 'agg';
    const i0 = Math.max(0, lowerBound(A.t, v.x0 - 40 / kx)), K = 0.36, RMAX = 16;
    ctx.save(); ctx.beginPath(); ctx.rect(0, 0, L.pw, L.ph); ctx.clip(); ctx.lineWidth = 1;
    const colsAgg = { 1: ['rgba(70,215,150,0.38)', 'rgba(150,255,205,0.70)'], '-1': ['rgba(238,92,84,0.38)', 'rgba(255,170,160,0.70)'], 0: ['rgba(170,175,185,0.30)', 'rgba(215,218,225,0.55)'] };
    const cols = { 1: ['rgba(70,215,150,0.50)', 'rgba(150,255,205,0.95)'], '-1': ['rgba(238,92,84,0.50)', 'rgba(255,170,160,0.95)'], 0: ['rgba(170,175,185,0.42)', 'rgba(215,218,225,0.85)'] };
    for (let i = i0; i < A.t.length; i++) {
      const t = A.t[i]; if (t > lim) break;
      const x = (t - v.x0) * kx; if (x > L.pw + RMAX) break;
      const y = e._Y(A.price[i]); if (y < -RMAX || y > L.ph + RMAX) continue;
      const r = agg ? Math.min(6, Math.max(1.5, 0.9 * Math.log10(A.size[i] + 1) + 0.6)) : Math.min(RMAX, Math.max(2, K * Math.sqrt(A.size[i])));      // summed cells: size by log volume, small; single prints: area = shares
      const c = (agg ? colsAgg : cols)[A.side[i]] || cols[0];
      ctx.beginPath(); ctx.arc(x, y, r, 0, 6.2832); ctx.fillStyle = c[0]; ctx.fill(); ctx.strokeStyle = c[1]; ctx.stroke();
    }
    void agg; ctx.restore();
  }
  /** The print under the cursor, for the tooltip. */
  _tradeAt(m) {
    const e = this.e, b = this.tr.buf; if (!e.cfg.mboTrades || !b || !b.hdr.has || !b.hdr.n) return null;
    const { L, view: v } = e, A = b.a, kx = L.pw / (v.x1 - v.x0), ms = e._msAt(m.x), i0 = lowerBound(A.t, ms - 24 / kx), i1 = lowerBound(A.t, ms + 24 / kx);
    let best = -1, bd = 1e9;
    for (let i = i0; i < i1; i++) {
      const r = (b.hdr.mode === 'agg' ? 6 : Math.min(16, Math.max(2, 0.36 * Math.sqrt(A.size[i])))) + 3, dx = (A.t[i] - ms) * kx, dy = e._Y(A.price[i]) - m.y, d = dx * dx + dy * dy;
      if (d <= r * r && d < bd) { bd = d; best = i; }
    }
    if (best < 0) return null;
    const sd = A.side[best] === 1 ? 'buyer aggressed' : A.side[best] === -1 ? 'seller aggressed' : 'no side given';
    return b.hdr.mode === 'agg'
      ? `Nasdaq prints (summed in a ${b.hdr.bin_ms >= 1 ? b.hdr.bin_ms.toFixed(0) + ' ms' : (b.hdr.bin_ms * 1000).toFixed(0) + ' us'} cell): ${A.n[best]} prints, ${fmtInt(A.size[best])} sh near ${fmtPrice(A.price[best])}  (${sd})`
      : `Nasdaq print  ${fmtClock(A.t[best], 6)}  ${fmtInt(A.size[best])} sh @ ${fmtPrice(A.price[best])}  (${sd}, exchange field)`;
  }

  // ------------------------------------------------------------------ the book at one instant: depth profile + hover
  _bookTime() {
    const e = this.e, m = e.mouse, L = e.L; if (!L) return null;
    const rp = e.replay && e.clockMs != null, lim = rp ? e.clockMs : Infinity;
    let t, hov = false;
    if (m && m.x >= 0 && m.x <= L.pw && m.y >= 0 && m.y <= L.ph) { t = e._msAt(m.x); hov = true; } else t = Math.min(e.view.x1, rp ? e.clockMs : e.view.x1);
    t = Math.min(Math.max(t, 0), lim, e.dayMs);
    return { t, hov };
  }
  _book() {
    const e = this.e, S = this.bk, L = e.L; if (!L || !e.meta) return;
    const tt = this._bookTime(); if (!tt) return;
    const g = this._geom(), pad = 0.35 * (g.pTop - g.pBot), p0 = Math.max(1e-4, g.pBot - pad), p1 = g.pTop + pad;
    const kx = L.pw / (g.v.x1 - g.v.x0), b = S.buf, h = b && b.hdr;
    if (b && h.has === false) return;
    if (b && h.has && Math.abs(h.t_ms - tt.t) * kx < 0.6 && h.p0 <= g.pBot && h.p1 >= g.pTop && !(g.rp && h.clock_ms != null && h.clock_ms > e.clockMs + 1e-6)) return;
    if (S.pending) { e._scheduleFetch(60); return; }
    const now = performance.now(); if (now < S.next) { e._scheduleFetch(S.next - now); return; }
    S.next = now + 70;
    this._get(S, '/api/mbo/book', this._base({ t: tt.t, p0, p1 }), (d) => { d.hdr.p0 = p0; d.hdr.p1 = p1; S.buf = d; if (e.mouse) e._updateHover(); });
  }

  // ------------------------------------------------------------------ foreground: lines, legend, profile, label
  draw(ctx) {
    const e = this.e, b = this.ln.buf, { L, theme: T, view: v } = e;
    ctx.save(); ctx.beginPath(); ctx.rect(0, 0, L.pw, L.ph); ctx.clip();
    if (e.cfg.mboLines !== false && b && b.hdr.has && b.hdr.n) {
      const sx = L.pw / (v.x1 - v.x0), A = b.a, lim = e.replay && e.clockMs != null ? e.clockMs : Infinity, xEnd = Math.min(v.x1, lim);
      ctx.lineWidth = Math.max(1.5, T.quoteWidth + 0.5); ctx.setLineDash([6, 3]);
      const i0 = Math.max(0, lowerBound(A.t, v.x0) - 1);
      const line = (key, col) => {
        ctx.strokeStyle = col; ctx.beginPath(); let started = false, prevY = 0;
        for (let i = i0; i < A.t.length && A.t[i] <= xEnd; i++) {
          const val = A[key][i];
          if (!(val > 0)) { started = false; continue; }
          const x = Math.round((A.t[i] - v.x0) * sx), y = Math.round(e._Y(val));
          if (!started) { ctx.moveTo(x, y); started = true; } else { ctx.lineTo(x, prevY); ctx.lineTo(x, y); }
          prevY = y;
        }
        if (started) ctx.lineTo(Math.round((xEnd - v.x0) * sx), prevY);                  // the value holds until the next change (or the clock)
        ctx.stroke();
      };
      line('rbid', T.bid); line('rask', T.ask);
      ctx.setLineDash([]);
    }
    if (e.cfg.mboTrades) this.drawTrades(ctx);
    if (e.cfg.mboProfile !== false) this._drawProfile(ctx);
    ctx.restore();
    ctx.save(); ctx.beginPath(); ctx.rect(0, 0, L.pw, L.ph); ctx.clip();
    this._drawLabel(ctx);
    if (e.cfg.mboHeat !== false) this._drawLegend(ctx);
    ctx.restore();
  }
  _drawLabel(ctx) {
    const e = this.e, { theme: T } = e, H = this.hs, parts = ['Nasdaq MBO'];
    if (e.cfg.mboHeat !== false) {
      if (H && H.ready) {
        const b = H.bin_ms, bs = b >= 1000 ? (b / 1000) + ' s' : b >= 1 ? b + ' ms' : (b * 1000) + ' us';
        parts.push(`heat: ${H.agg === 'peak' ? 'peak' : 'time-weighted mean'} resting shares per ${bs} column x ${+(H.h).toFixed(4)} row${this._side() ? ', bid green / ask red' : ''}`);
      } else parts.push(this.ht.err ? 'heat: error (see console)' : 'heat loading...');
    }
    if (e.cfg.mboLines !== false) parts.push('dashed: best round-lot bid / ask');
    const tb = this.tr.buf;
    if (e.cfg.mboTrades && tb && tb.hdr.has) parts.push(`bubbles: ${fmtInt(tb.hdr.n_window)} Nasdaq prints in view, area = shares${tb.hdr.mode === 'agg' ? ' (summed per cell)' : ''}`);
    const txt = parts.join(' · ');
    ctx.font = T.font; ctx.textBaseline = 'top'; ctx.textAlign = 'left';
    const x = 6 + ctx.measureText(e.headerText()).width + 14, w = Math.min(ctx.measureText(txt).width + 8, e.L.pw - x - 4); if (w < 60) return;        // to the right of "TICKER sessions ET", cut at the pane's edge
    ctx.fillStyle = 'rgba(17,18,19,0.72)'; ctx.fillRect(x, 1, w, 17);
    ctx.save(); ctx.beginPath(); ctx.rect(x, 0, w, 20); ctx.clip(); ctx.fillStyle = T.text; ctx.fillText(txt, x + 4, 4); ctx.restore();
  }
  /** A small colour key in real shares (bottom left of the price pane). */
  _drawLegend(ctx) {
    const e = this.e, H = this.hs, { L, theme: T } = e; if (!H || !H.ready || L.ph < 90) return;
    const w = 150, h = 7, x = 10, y = L.ph - 22, title = `shares at the level, log${this._scale() ? ` (top fixed at ${fmtSh(this._scale())})` : ' (auto: top = 99.5th pct)'}`;
    ctx.font = T.font; ctx.fillStyle = 'rgba(17,18,19,0.80)'; ctx.fillRect(x - 6, y - 17, Math.max(w, ctx.measureText(title).width) + 12, 41);
    const rows = this._side() ? ['bid', 'ask'] : ['size'], rh = h / rows.length;
    rows.forEach((nm, ri) => { for (let i = 0; i < w; i++) { const t = i / (w - 1), c = ramp(nm, t); ctx.fillStyle = rgba(c, c[3]); ctx.fillRect(x + i, y + ri * rh, 1, Math.ceil(rh)); } });
    ctx.font = T.font; ctx.textBaseline = 'top'; ctx.fillStyle = T.text; ctx.textAlign = 'left';
    const ticks = [0, 1 / 3, 2 / 3, 1];
    ticks.forEach((t, i) => { const q = H.qlo + t * (H.qhi - H.qlo), s = sizeOfQ(q), xx = x + t * (w - 1); ctx.textAlign = i === 0 ? 'left' : i === ticks.length - 1 ? 'right' : 'center'; ctx.fillText(fmtSh(s) + (i === ticks.length - 1 ? '+' : ''), xx, y + h + 2); });
    ctx.textAlign = 'left'; ctx.fillStyle = T.textStrong || T.text;
    ctx.fillText(title, x, y - 14);
  }
  /** The book as horizontal bars on the right edge of the pane: bid and ask size per tick, length on a log scale. */
  _drawProfile(ctx) {
    const e = this.e, S = this.bk, b = S.buf, { L, theme: T, view: v } = e; if (!b || !b.hdr.has || !b.hdr.n) return;
    const A = b.a, n = A.px.length, W = Math.min(90, L.pw * 0.12);
    let mx = 1; for (let i = 0; i < n; i++) { if (A.px[i] < e._priceAt(L.ph) || A.px[i] > e._priceAt(0)) continue; const z = Math.max(A.bsz[i], A.asz[i]); if (z > mx) mx = z; }
    const pm = e._priceAt(L.ph / 2), tick = pm >= 1 ? 0.01 : 0.0001, rowPx = Math.max(1, Math.abs(e._Y(pm + tick) - e._Y(pm)) - 0.5), lm = Math.log1p(mx);
    ctx.fillStyle = 'rgba(17,18,19,0.45)'; ctx.fillRect(L.pw - W - 2, 0, W + 2, L.ph);
    for (let i = 0; i < n; i++) {
      const y = e._Y(A.px[i]); if (y < -4 || y > L.ph + 4) continue;
      for (const [sz, col] of [[A.bsz[i], 'rgba(60,200,160,0.85)'], [A.asz[i], 'rgba(236,100,80,0.85)']]) {
        if (sz <= 0) continue;
        const len = W * Math.log1p(sz) / lm; ctx.fillStyle = col; ctx.fillRect(L.pw - len, y - rowPx / 2, len, rowPx);
      }
    }
    ctx.font = T.font; ctx.textAlign = 'right'; ctx.textBaseline = 'bottom'; ctx.fillStyle = T.text;
    ctx.fillText(`book ${fmtClock(b.hdr.t_ms, 3)}  (max ${fmtSh(mx)} sh, log)`, L.pw - 4, L.ph - 3);
    void v;
  }

  // ------------------------------------------------------------------ hover (the chart's tooltip appends this)
  hover(m) {
    const e = this.e; if (!e.cfg.mbo || !this.available() || !e.L || m.x > e.L.pw || m.y > e.L.ph) return null;
    const lines = [], tr = this._tradeAt(m); if (tr) lines.push(tr);
    const ms = e._msAt(m.x), price = e._priceAt(m.y), bk = this.bk.buf, H = this.hs;
    const tick = price >= 1 ? 0.01 : 0.0001, pr = Math.round(price / tick) * tick;
    lines.push(`MBO ${fmtClock(ms, 6)}  ${fmtPrice(pr)}`);
    if (bk && bk.hdr.has && Math.abs(bk.hdr.t_ms - ms) * e.L.pw / (e.view.x1 - e.view.x0) <= 8) {
      const A = bk.a, i = lowerBound(A.px, pr - tick / 2), j = i < A.px.length && Math.abs(A.px[i] - pr) < tick / 2 ? i : -1;
      const bs = j >= 0 ? A.bsz[j] : 0, as = j >= 0 ? A.asz[j] : 0;
      lines.push(bs || as ? `resting: ${bs ? `${fmtInt(bs)} sh bid in ${A.bn[j]} order${A.bn[j] === 1 ? '' : 's'}` : ''}${bs && as ? ' | ' : ''}${as ? `${fmtInt(as)} sh ask in ${A.an[j]} order${A.an[j] === 1 ? '' : 's'}` : ''}` : 'resting: nothing at this price');
      if (bk.hdr.best_bid != null || bk.hdr.best_ask != null) lines.push(`Nasdaq best bid ${bk.hdr.best_bid != null ? fmtPrice(bk.hdr.best_bid) : '-'} / ask ${bk.hdr.best_ask != null ? fmtPrice(bk.hdr.best_ask) : '-'}`);
    } else lines.push('resting: loading...');
    if (H && H.ready && e.cfg.mboHeat !== false) {
      const c = H.cellAt(ms, pr);
      if (c > 0) lines.push(`heat cell: ${H.agg === 'peak' ? 'peak' : 'mean'} ~${fmtInt(sizeOfQ(c >> 1))} sh (${c & 1 ? 'ask' : 'bid'}; log-quantised, ~9% steps)`);
    }
    return lines.join('\n');
  }
}
