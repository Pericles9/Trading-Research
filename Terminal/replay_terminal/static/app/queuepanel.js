// Order queue: the Nasdaq book at the clock with every order drawn as its own box, front of the queue on the left. The L2 ladder shows one number per price; this shows
// whether it is one big order or forty small ones, how long each has been there, and what was added, filled, moved and pulled at that price in the last few seconds.
import { StatePoller } from '../engine/panels.js';
import { decode } from '../engine/data.js';
import { fmtClock } from '../engine/format.js';
import { Panel } from './panel.js';
import { App, bus, ctxOf } from './store.js';

const ROW = 18, HEAD = 34, MID = 20, LEFT = 108, RIGHT = 150, FONT = '11.5px "Source Sans 3", Segoe UI, sans-serif';
export const AGES = [[1000, 'under 1 s'], [10000, '10 s'], [60000, '1 min'], [600000, '10 min'], [Infinity, 'older']];
export const AGE_COL = { 0: ['#d9fff0', '#7fe0ba', '#3da57f', '#2a7258', '#1c4a3b'], 1: ['#ffe9e2', '#f5aa9b', '#d9645f', '#944443', '#5e2e30'] };
export const ageIdx = (ms) => AGES.findIndex((a) => ms < a[0]);
const sh = (v) => (v >= 1e6 ? (v / 1e6).toFixed(1) + 'M' : v >= 1e4 ? Math.round(v / 1e3) + 'k' : v >= 1e3 ? (v / 1e3).toFixed(1) + 'k' : String(Math.round(v)));
const age = (ms) => (ms < 1000 ? `${Math.round(ms)} ms` : ms < 60000 ? `${(ms / 1000).toFixed(1)} s` : ms < 3.6e6 ? `${(ms / 60000).toFixed(1)} min` : `${(ms / 3.6e6).toFixed(1)} h`);

export class QueuePanel extends Panel {
  constructor() { super('orderqueue', 'Order queue'); Object.assign(this.state, { recent: 5000 }); }
  settingsSchema() { return [{ key: 'recent', label: 'Changes over the last', type: 'select', options: [[1000, '1 s'], [5000, '5 s'], [15000, '15 s'], [60000, '60 s']], default: 5000 }]; }
  build() {
    this.cv = document.createElement('canvas'); this.cv.className = 'omcanvas'; this.tip = Object.assign(document.createElement('div'), { className: 'omtip' });
    const w = document.createElement('div'); w.className = 'chostwrap'; w.append(this.cv, this.tip); this.body.append(w); this.wrap = w;
    this.ro = new ResizeObserver(() => { this.poller && this.poller.poke(); this.draw(); }); this.ro.observe(w);
    this.poller = new StatePoller(() => this.key(), (d) => { this.d = d; this.draw(); }, (k, s) => this.load(k, s));
    this.offs = [App.clock.on((k) => { if (k === 'tick' || k === 'set') this.poller.poke(k === 'set'); }), bus.on('day-opened', () => this.poller.poke(true)), bus.on('sealed-changed', () => this.poller.poke(true))];
    this.cv.onpointermove = (e) => this.hover(e); this.cv.onpointerleave = () => { this.tip.style.display = 'none'; };
    this.draw();
  }
  onDispose() { for (const f of this.offs || []) f(); this.ro && this.ro.disconnect(); this.poller && this.poller.reset(); }
  onContext() { if (!this.poller) return; this.d = null; this.poller.reset(); this.poller.poke(true); this.draw(); }
  onSetting() { this.poller.poke(true); }
  depth() { return Math.max(2, Math.floor((this.wrap.clientHeight - HEAD - MID) / 2 / ROW)); }
  key() { const c = ctxOf(this); return c.ticker && c.date && App.clock.t != null ? { ticker: c.ticker, date: c.date, clock: App.clock.t } : null; }
  async load(k, signal) {
    const r = await fetch(`/api/mbo/queue?${new URLSearchParams({ ticker: k.ticker, date: k.date, t: k.clock, clock: k.clock, depth: this.depth(), recent: this.state.recent })}`, { signal });
    if (r.status === 403) return { note: 'Sealed year: turn on "show sealed 2025" to see this day.' };
    if (!r.ok) throw new Error(`queue ${r.status}`);
    const d = decode(await r.arrayBuffer()); return d.hdr.has ? d : { note: `No Nasdaq order file for ${k.ticker} ${k.date}.` };
  }
  draw() {
    const W = this.wrap.clientWidth, H = this.wrap.clientHeight, dpr = window.devicePixelRatio || 1; if (!W || !H) return;
    this.cv.width = Math.round(W * dpr); this.cv.height = Math.round(H * dpr); const c = this.cv.getContext('2d'); c.setTransform(dpr, 0, 0, dpr, 0, 0);
    c.fillStyle = '#0e0f11'; c.fillRect(0, 0, W, H); c.font = FONT; c.textBaseline = 'middle'; this.hit = [];
    const d = this.d; if (!d || d.note || !d.a.px.length) { c.fillStyle = '#8b8f94'; c.textAlign = 'center'; c.fillText(d ? d.note || 'Nothing rests yet at the clock.' : 'Loading the orders', W / 2, H / 2); return; }
    const A = d.a, n = A.px.length, T = d.hdr.t_ms, bw = Math.max(40, W - LEFT - RIGHT), midY = HEAD + this.depth() * ROW;
    c.fillStyle = '#8b8f94'; c.textAlign = 'left'; c.save(); c.beginPath(); c.rect(0, 0, W - RIGHT + 14, HEAD); c.clip(); c.fillText(`${fmtClock(T, 3)}   one box per order, first in line at left`, 8, 9); c.restore();
    let x = LEFT; c.fillText('age', 8, 25); AGES.forEach((a, i) => { c.fillStyle = AGE_COL[0][i]; c.fillRect(x - 74, 21, 8, 8); c.fillStyle = AGE_COL[1][i]; c.fillRect(x - 66, 21, 8, 8); c.fillStyle = '#8b8f94'; c.fillText(a[1], x - 54, 25); x += 24 + c.measureText(a[1]).width; });
    c.textAlign = 'right'; ['add', 'fill', 'move', 'pull'].forEach((t, i) => c.fillText(t, W - RIGHT + 38 + i * 36, 9));
    // one scale for every row: shares per pixel such that the largest level fits, with a floor of 2 px an order so small ones are not lost
    let tot = 0, k = Infinity; const S = [];
    for (let i = 0; i < n; i++) { let s = 0; for (let q = 0; q < A.cnt[i]; q++) s += A.o_left[A.off[i] + q]; S.push(s); tot = Math.max(tot, s); k = Math.min(k, Math.max(bw - 2 * A.cnt[i], bw * 0.3) / Math.max(s, 1)); }
    let ia = 0, ib = 0;
    for (let i = 0; i < n; i++) {
      const ask = A.ask[i], y = ask ? midY - ROW * ++ia : midY + MID + ROW * ib++, dec = A.px[i] < 1 ? 4 : Math.abs(A.px[i] * 100 - Math.round(A.px[i] * 100)) > 1e-6 ? 4 : 2;
      c.textAlign = 'left'; c.fillStyle = ask ? '#f09a92' : '#6fd0a8'; c.fillText(A.px[i].toFixed(dec), 8, y + ROW / 2); c.textAlign = 'right'; c.fillStyle = '#d1d3d7'; c.fillText(sh(S[i]), LEFT - 8, y + ROW / 2);
      let bx = LEFT;
      for (let q = 0; q < A.cnt[i]; q++) {
        const o = A.off[i] + q, w = Math.max(1, Math.min(A.o_left[o] * k + 2, LEFT + bw - bx)); if (bx >= LEFT + bw - 1) break;
        c.fillStyle = AGE_COL[ask][ageIdx(T - A.o_t0[o])]; c.fillRect(bx, y + 2, Math.max(1, w - 1), ROW - 4); this.hit.push([bx, y, w, i, q]); bx += w;
      }
      [['add', '#9fb8dd'], ['fil', '#f2d27a'], ['mov', '#a79bd8'], ['pul', '#8b8f94']].forEach(([f, col], z) => { if (A[f][i] > 0) { c.fillStyle = col; c.fillText(sh(A[f][i]), W - RIGHT + 38 + z * 36, y + ROW / 2); } });
    }
    const bb = Math.max(...[...A.px].filter((_, i) => !A.ask[i]), -Infinity), ba = Math.min(...[...A.px].filter((_, i) => A.ask[i]), Infinity);
    c.fillStyle = '#1b1d20'; c.fillRect(0, midY, W, MID); c.fillStyle = '#d1d3d7'; c.textAlign = 'left'; if (isFinite(bb) && isFinite(ba)) c.fillText(`spread ${(ba - bb).toFixed(ba < 1 ? 4 : 2)} (${((ba - bb) / (ba + bb) * 2e4).toFixed(0)} bp)`, 8, midY + MID / 2);
    c.textAlign = 'right'; c.fillStyle = '#8b8f94'; c.fillText(`shares in the last ${d.hdr.recent_ms / 1000} s`, W - 6, midY + MID / 2);
  }
  hover(e) {
    const h = (this.hit || []).find(([x, y, w]) => e.offsetX >= x && e.offsetX < x + w && e.offsetY >= y && e.offsetY < y + ROW); if (!h) { this.tip.style.display = 'none'; return; }
    const A = this.d.a, [, , , i, q] = h, o = A.off[i] + q; let ahead = 0; for (let z = 0; z < q; z++) ahead += A.o_left[A.off[i] + z];
    this.tip.textContent = `${A.o_left[o].toLocaleString('en-US')} sh ${A.ask[i] ? 'offered' : 'bid'} at ${A.px[i].toFixed(4)}\nresting ${age(this.d.hdr.t_ms - A.o_t0[o])}\norder ${q + 1} of ${A.cnt[i]}, ${ahead.toLocaleString('en-US')} sh ahead`;
    this.tip.style.display = 'block'; this.tip.style.left = Math.min(e.offsetX + 12, this.wrap.clientWidth - 190) + 'px'; this.tip.style.top = Math.min(e.offsetY + 12, this.wrap.clientHeight - 60) + 'px';
  }
}
