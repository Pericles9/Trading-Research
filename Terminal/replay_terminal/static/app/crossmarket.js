// Shared pieces of the cross-market panels (grid, overlay, leaderboard, activity strip): the watchlist, which names a panel
// shows, the per-second tick tracks they all read, and a canvas panel base that redraws on the shared clock.
//
// Universe ("source" setting):
//   alerts  every event of the day whose +30% crossing the clock has reached (all of them in Hindsight). In Replay the set grows
//           live as alerts fire and never contains a name that has not crossed yet.
//   watch   the names the user picked (event list "+", typing, "all events"); a pick is the user's own choice, so Replay does
//           not hide it, but every series is still clipped at the clock.
// Everything numeric comes from the tick tracks (tracks.js): last print, cumulative volume and print count per second. Replay
// reads the last COMPLETED second, so nothing after the clock enters any panel.
import { Panel } from './panel.js';
import { App, bus, ctxOf, eventsFor, setCtx, startFor } from './store.js';
import { TrackSet, loadTracks, trackSet } from './tracks.js';

export const DAY_S = 57600;                              // 04:00-20:00
export const DAY_MS = DAY_S * 1000;

// ------------------------------------------------------------------ watchlist (per date, saved with layouts)
App.watch = App.watch || {};
export const Watch = {
  list: (date) => App.watch[date] || [],
  add(date, tickers) {
    const cur = (App.watch[date] = App.watch[date] || []); let n = 0;
    for (const t of tickers) { const T = String(t).trim().toUpperCase(); if (T && !cur.includes(T)) { cur.push(T); n++; } }
    if (n) bus.emit('watch', { date });
    return n;
  },
  remove(date, t) { App.watch[date] = (App.watch[date] || []).filter((x) => x !== t); bus.emit('watch', { date }); },
  clear(date) { App.watch[date] = []; bus.emit('watch', { date }); },
};

// ------------------------------------------------------------------ small helpers
export const PALETTE = ['#4c8dff', '#2fbf8f', '#e0a526', '#ef5b57', '#b388ff', '#26c6da', '#ff8a65', '#9ccc65', '#f06292', '#ffd54f', '#7e8ce0', '#4db6ac', '#ba68c8', '#a1887f', '#90a4ae', '#dce775'];
export function colorOf(t) { let h = 0; for (let i = 0; i < t.length; i++) h = (h * 31 + t.charCodeAt(i)) >>> 0; return PALETTE[h % PALETTE.length]; }
export const fmtPct = (x) => (x == null || !isFinite(x) ? '–' : `${x >= 0 ? '+' : ''}${Math.abs(x) >= 100 ? x.toFixed(0) : x.toFixed(1)}%`);
export const pctOf = (r, price) => (price != null && r.prior_close_exact ? (price / r.prior_close_exact - 1) * 100 : null);
export const fmtUsd = (v) => (v == null || !isFinite(v) ? '–' : `$${fmtVol(v)}`);
export const fmtVol = (v) => (v == null ? '–' : v >= 1e9 ? `${(v / 1e9).toFixed(2)}B` : v >= 1e6 ? `${(v / 1e6).toFixed(2)}M` : v >= 1e3 ? `${(v / 1e3).toFixed(1)}K` : String(Math.round(v)));
export const hhmm = (ms) => { let t = Math.floor(ms / 60000); if (t < 0) t = ((t % 960) + 960) % 960; t += 240; return `${String(Math.floor(t / 60) % 24).padStart(2, '0')}:${String(t % 60).padStart(2, '0')}`; };

/** First second of the day for the panels' time windows: 16:00 yesterday (-14400) with the 'start at end of yesterday' setting on, else 0 (04:00). */
export function daySec(date) { const s = startFor(date); return s == null ? 0 : Math.round(s / 1000); }

/** The moment a reader may use at this clock: {sec, ms}. Replay = last completed second; Hindsight = the second holding the clock. */
export function clockSec() { const c = App.clock.t ?? 0; return { sec: TrackSet.secOf(c, App.replay), ms: c }; }

/** Per-second series of one ticker between seconds [a, b] reduced to `cols` pixel columns: {last, lo, hi, vol} Float32Arrays
 *  (NaN where the column holds no second with a print). Seconds after `clipSec` (Replay) are never read. */
export function columns(ts, ticker, a, b, cols, clipSec) {
  const t = ts.m.get(ticker), last = new Float32Array(cols).fill(NaN), lo = new Float32Array(cols).fill(NaN), hi = new Float32Array(cols).fill(NaN), vol = new Float32Array(cols);
  const dol = new Float64Array(cols), cd = new Float64Array(cols).fill(NaN), sc = new Float32Array(cols);   // $ traded in the column, cumulative $ at its end, seconds it covers
  if (!t || !t.n || b <= a) return { last, lo, hi, vol, dol, cd, sc, any: false };
  const span = b - a, end = Math.min(b, clipSec == null ? Infinity : clipSec); let any = false;
  const kf = ts.firstSec(ticker) - t.s0, bv = ts.baseOf(ticker, 'v'), bd = ts.baseOf(ticker, 'd');      // nothing before the first readable second; totals from the day's start
  if (!(kf < t.n)) return { last, lo, hi, vol, dol, cd, sc, any: false };
  for (let c = 0; c < cols; c++) {
    const s0 = Math.floor(a + (c * span) / cols), s1 = Math.max(s0, Math.min(Math.floor(a + ((c + 1) * span) / cols) - 1, end));
    if (s0 > end) break;
    const k0 = Math.max(kf, s0 - t.s0), k1 = Math.min(s1 - t.s0, t.n - 1);
    if (k1 < kf) continue;
    let mn = Infinity, mx = -Infinity;
    for (let k = k0; k <= k1; k++) { const p = t.p[k]; if (p < mn) mn = p; if (p > mx) mx = p; }
    if (k1 >= k0 && mn <= mx) { last[c] = t.p[k1]; lo[c] = mn; hi[c] = mx; any = true; }
    const vPrev = k0 > kf ? t.v[k0 - 1] : bv; vol[c] = Math.max(0, t.v[k1] - vPrev);
    if (t.d && k1 >= k0) { dol[c] = Math.max(0, t.d[k1] - (k0 > kf ? t.d[k0 - 1] : bd)); cd[c] = t.d[k1] - bd; sc[c] = k1 - k0 + 1; }
  }
  return { last, lo, hi, vol, dol, cd, sc, any };
}

// ------------------------------------------------------------------ canvas panel base
export class MarketPanel extends Panel {
  constructor(type, label) {
    super(type, label);
    this.state = { ...this.state, source: 'alerts', inScopeOnly: true };
    this.rows = []; this.date = null; this.hits = []; this.hover = null; this.minInterval = 120; this._last = 0;
  }
  /** Subclasses add controls here (called from build). */
  toolbar(tools) { void tools; }
  /** Subclasses draw into ctx (CSS pixels, W x H). */
  paint(ctx, W, H) { void ctx; void W; void H; }
  tip(hit) { void hit; return null; }
  onPointer(kind, hit, e) { void kind; void hit; void e; }

  build() {
    this.tools = document.createElement('div'); this.tools.className = 'etools mtools';
    this.cvWrap = document.createElement('div'); this.cvWrap.className = 'mwrap';
    this.cv = document.createElement('canvas'); this.cv.className = 'mcanvas';
    this.tipEl = document.createElement('div'); this.tipEl.className = 'mtip';
    this.cvWrap.append(this.cv, this.tipEl); this.body.append(this.tools, this.cvWrap);
    this.prog = document.createElement('span'); this.prog.className = 'dim small';
    this.toolbar(this.tools); this.tools.appendChild(this.prog);
    new ResizeObserver(() => this.draw()).observe(this.cvWrap);
    this.offClock = App.clock.on((kind) => { if (!this.date) return; if (kind === 'tick') this.requestDraw(); else if (kind === 'set' || kind === 'pause') this.draw(); });
    this.offMode = bus.on('mode', () => this.draw());
    this.offWatch = bus.on('watch', (d) => { if (d && d.date === this.date) this.refresh(); });
    this.cv.addEventListener('pointermove', (e) => { const h = this.hitAt(e); this.hover = h; this.showTip(e, h); this.onPointer('move', h, e); });
    this.cv.addEventListener('pointerleave', () => { this.hover = null; this.tipEl.style.display = 'none'; this.onPointer('leave', null); });
    this.cv.addEventListener('click', (e) => this.onPointer('click', this.hitAt(e), e));
  }
  onDispose() { this.offClock && this.offClock(); this.offMode && this.offMode(); this.offWatch && this.offWatch(); clearTimeout(this._t); }
  onSetting() { if (this.srcSel) this.srcSel.value = this.state.source; this.refresh(); }

  async onContext(ctx) {
    const date = ctx && ctx.date; if (!this.cv || !date) return;
    if (date !== this.date) { this.date = date; this.rows = []; await this.refresh(true); } else this.draw();
  }
  /** (Re)load the day's events and the tick tracks for the names this panel can show. */
  async refresh(newDate) {
    const date = this.date; if (!date) return;
    if (newDate || !this.rows.length) this.rows = await eventsFor(date);
    if (date !== this.date) return;
    const names = this.source() === 'watch' ? Watch.list(date) : this.rows.filter((r) => r.trades_ingested !== false && (!this.state.inScopeOnly || r.in_scope)).map((r) => r.ticker);
    this.prog.textContent = names.length ? 'loading tick data…' : '';
    loadTracks(date, names, (ts) => { if (date === this.date) { this.prog.textContent = ts.complete ? '' : `tick data ${ts.done}/${ts.total}`; this.requestDraw(); } })
      .then(() => { if (date === this.date) { this.prog.textContent = ''; this.draw(); } });
    this.draw();
  }
  source() { return this.state.source === 'watch' ? 'watch' : 'alerts'; }
  tracks() { return trackSet(this.date); }

  /** The rows this panel shows right now. */
  universe() {
    const s = this.state, clock = App.clock.t ?? 0;
    if (this.source() === 'watch') {
      return Watch.list(this.date).map((t) => this.rows.find((r) => r.ticker === t) || { ticker: t, in_scope: true, pseudo: true, tau_ms: null });
    }
    return this.rows.filter((r) => (!s.inScopeOnly || r.in_scope) && r.tau_ms != null && (!App.replay || r.tau_ms <= clock));
  }

  // ---- drawing
  requestDraw() {
    const wait = this.minInterval - (performance.now() - this._last);
    if (wait <= 0) { this.draw(); return; }
    if (!this._t) this._t = setTimeout(() => { this._t = null; this.draw(); }, wait);
  }
  draw() {
    if (!this.cv || !this.cvWrap.clientWidth) return;
    this._last = performance.now();
    const dpr = window.devicePixelRatio || 1, W = this.cvWrap.clientWidth, H = this.cvWrap.clientHeight;
    if (this.cv.width !== Math.round(W * dpr) || this.cv.height !== Math.round(H * dpr)) { this.cv.width = Math.round(W * dpr); this.cv.height = Math.round(H * dpr); }
    const ctx = this.cv.getContext('2d'); ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.fillStyle = '#0d1017'; ctx.fillRect(0, 0, W, H);
    this.hits = []; this.W = W; this.H = H;
    if (!this.date) return;
    this.paint(ctx, W, H);
  }
  hitAt(e) {
    const r = this.cv.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
    const h = this.hits.find((k) => x >= k.x && x <= k.x + k.w && y >= k.y && y <= k.y + k.h);
    return h ? { ...h, px: x, py: y } : null;
  }
  showTip(e, hit) {
    const txt = hit && this.tip(hit);
    if (!txt) { this.tipEl.style.display = 'none'; return; }
    this.tipEl.textContent = txt; this.tipEl.style.display = 'block';
    const r = this.cvWrap.getBoundingClientRect();
    this.tipEl.style.left = Math.min(e.clientX - r.left + 12, this.W - this.tipEl.offsetWidth - 4) + 'px'; this.tipEl.style.top = Math.min(e.clientY - r.top + 12, this.H - this.tipEl.offsetHeight - 4) + 'px';
  }
  open(ticker) { setCtx(this, { ticker }); }
  current() { return (ctxOf(this) || {}).ticker; }
}

/** The shared "add tickers" controls: type a ticker, all events of the day, clear. */
export function watchControls(panel, tools) {
  const input = Object.assign(document.createElement('input'), { placeholder: '+ ticker', size: 7, spellcheck: false, title: 'type a ticker and press Enter to add it to the watchlist' });
  input.onkeydown = (e) => { if (e.key === 'Enter' && input.value.trim()) { Watch.add(panel.date, input.value.split(/[ ,]+/)); input.value = ''; if (panel.state.source !== 'watch') panel.setSetting('source', 'watch'); } };
  const btn = (txt, title, fn) => { const b = document.createElement('button'); b.textContent = txt; b.title = title; b.onclick = fn; return b; };
  const all = btn('All events', 'add every in-scope event of the day to the watchlist (in Replay: only those that have crossed so far)', async () => {
    const rows = panel.rows.filter((r) => r.in_scope && r.tau_ms != null && (!App.replay || r.tau_ms <= (App.clock.t ?? 0)));
    Watch.add(panel.date, rows.map((r) => r.ticker)); if (panel.state.source !== 'watch') panel.setSetting('source', 'watch');
  });
  const clear = btn('Clear', 'empty the watchlist for this date', () => Watch.clear(panel.date));
  const src = document.createElement('select'); src.title = 'which names: every alert the clock has reached, or your watchlist';
  for (const [v, t] of [['alerts', 'Alerts so far'], ['watch', 'Watchlist']]) src.add(new Option(t, v));
  src.value = panel.state.source; src.onchange = () => panel.setSetting('source', src.value);
  panel.srcSel = src;
  tools.append(src, input, all, clear);
}
