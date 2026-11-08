// Timeline: events per day across the whole date range as a histogram. Wheel zooms (years -> months -> days), drag pans,
// double-click resets, click a bar to load that day into the linked panels. Colour by crossing session, year, or in-scope.
import { Panel } from './panel.js';
import { App, bus, ctxOf, j, setCtx } from './store.js';

const DAY = 86400000;
const SEG = { premarket: '#4c8dff', rth: '#2fbf8f', post: '#e0a526', none: '#586077' };
const YEAR_COL = ['#4c8dff', '#2fbf8f', '#e0a526', '#b388ff', '#ef5b57', '#35c0d6', '#d98ab5'];
const ms = (d) => Date.parse(d + 'T00:00:00Z');
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

export class TimelinePanel extends Panel {
  constructor() { super('timeline', 'Timeline'); this.state = { ...this.state, colorBy: 'session', includeOut: false }; this.days = []; this.view = null; }
  settingsSchema() {
    return [{ key: 'colorBy', label: 'Colour by', type: 'select', options: [['session', 'session of the crossing'], ['year', 'year'], ['scope', 'in scope / out of scope']], default: 'session' },
      { key: 'includeOut', label: 'Count out-of-scope events', type: 'bool', default: false }];
  }
  build() {
    this.cv = document.createElement('canvas'); this.cv.className = 'tlcanvas'; this.body.appendChild(this.cv);
    this.tip = document.createElement('div'); this.tip.className = 'tltip'; this.body.appendChild(this.tip);
    this.cv.addEventListener('wheel', (e) => this.onWheel(e), { passive: false });
    let drag = null;
    this.cv.addEventListener('pointerdown', (e) => { this.cv.setPointerCapture(e.pointerId); drag = { x: e.clientX, v0: this.view[0], v1: this.view[1], moved: false }; });
    this.cv.addEventListener('pointermove', (e) => {
      const r = this.cv.getBoundingClientRect(); this.mx = e.clientX - r.left;
      if (drag) { const dx = e.clientX - drag.x; if (Math.abs(dx) > 3) drag.moved = true; const k = (drag.v1 - drag.v0) / r.width; this.view = this.clampView(drag.v0 - dx * k, drag.v1 - dx * k); }
      this.draw(); this.hoverTip();
    });
    this.cv.addEventListener('pointerup', (e) => { if (drag && !drag.moved) this.click(); drag = null; });
    this.cv.addEventListener('pointerleave', () => { this.mx = null; this.tip.style.display = 'none'; this.draw(); });
    this.cv.addEventListener('dblclick', () => { this.fitAll(); this.draw(); });
    this.ro = new ResizeObserver(() => this.draw()); this.ro.observe(this.cv);
    this.load();
    this.offSealed = bus.on('sealed-changed', () => this.load());
  }
  onDispose() { this.ro && this.ro.disconnect(); this.offSealed && this.offSealed(); }
  onSetting() { this.draw(); }
  onContext() { this.draw(); }

  async load() {
    try { this.days = (await j('/api/calendar?scope=all')).days; } catch (e) { this.days = []; }
    App.days = this.days.filter((d) => d.n_in > 0).map((d) => d.d);
    this.dm = this.days.map((d) => ms(d.d));
    this.fitAll(); this.draw();
  }
  fitAll() { if (!this.days.length) { this.view = [0, 1]; return; } this.full = [this.dm[0] - 5 * DAY, this.dm[this.dm.length - 1] + 6 * DAY]; this.view = [...this.full]; }
  clampView(a, b) { const span = Math.min(Math.max(b - a, 12 * DAY), this.full[1] - this.full[0]); let lo = a; if (lo < this.full[0]) lo = this.full[0]; if (lo + span > this.full[1]) lo = this.full[1] - span; return [lo, lo + span]; }
  onWheel(e) {
    e.preventDefault(); if (!this.view) return;
    const r = this.cv.getBoundingClientRect(), f = Math.exp(Math.sign(e.deltaY) * Math.min(Math.abs(e.deltaY), 240) * 0.0016), px = e.clientX - r.left;
    const [a, b] = this.view, t = a + px / r.width * (b - a), span = (b - a) * f;
    this.view = this.clampView(t - (t - a) * f, t - (t - a) * f + span); this.draw();
  }

  value(d) {
    const s = this.state;
    return s.colorBy === 'scope' ? d.n_in + d.n_out : s.includeOut ? d.n_in + d.n_out : d.n_in;
  }
  segments(d) {
    const s = this.state;
    if (s.colorBy === 'year') return [[YEAR_COL[(+d.d.slice(0, 4) - 2020) % YEAR_COL.length], this.value(d)]];
    if (s.colorBy === 'scope') return [['#4c8dff', d.n_in], ['#3a4256', d.n_out]];
    const out = ['premarket', 'rth', 'post', 'none'].map((k) => [SEG[k], d.seg[k] || 0]);
    if (s.includeOut) out.push(['#3a4256', d.n_out]);
    return out;
  }

  draw() {
    const cv = this.cv, dpr = window.devicePixelRatio || 1, w = cv.clientWidth, h = cv.clientHeight; if (!w || !h || !this.view) return;
    if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); }
    const ctx = cv.getContext('2d'); ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.fillStyle = '#0d1017'; ctx.fillRect(0, 0, w, h);
    const [a, b] = this.view, X = (t) => (t - a) / (b - a) * w, bottom = h - 18, top = 6, pxPerDay = w / ((b - a) / DAY);
    // visible days and the y scale from what is in view
    let mx = 1; const vis = [];
    for (let i = 0; i < this.days.length; i++) { const t = this.dm[i]; if (t < a - DAY || t > b + DAY) continue; vis.push(i); mx = Math.max(mx, this.value(this.days[i])); }
    ctx.font = '11px "Segoe UI", sans-serif'; ctx.fillStyle = '#7f8ba0'; ctx.textBaseline = 'top';
    // axis ticks: years, months or days depending on the zoom
    const spanD = (b - a) / DAY; ctx.strokeStyle = '#1a2030'; ctx.beginPath();
    const d0 = new Date(a), d1 = new Date(b);
    if (spanD > 700) { for (let y = d0.getUTCFullYear(); y <= d1.getUTCFullYear() + 1; y++) { const x = X(Date.UTC(y, 0, 1)); if (x >= 0 && x <= w) { ctx.moveTo(Math.round(x) + 0.5, 0); ctx.lineTo(Math.round(x) + 0.5, bottom); ctx.fillText(String(y), x + 3, bottom + 3); } } }
    else if (spanD > 120) { for (let y = d0.getUTCFullYear(); y <= d1.getUTCFullYear(); y++) for (let m = 0; m < 12; m++) { const x = X(Date.UTC(y, m, 1)); if (x >= 0 && x <= w) { ctx.moveTo(Math.round(x) + 0.5, 0); ctx.lineTo(Math.round(x) + 0.5, bottom); ctx.fillText(m === 0 ? `${MONTHS[m]} ${y}` : MONTHS[m], x + 3, bottom + 3); } } }
    else { const step = pxPerDay > 22 ? 1 : pxPerDay > 8 ? 7 : 14; for (let t = Math.ceil(a / DAY) * DAY; t <= b; t += DAY) { const dt = new Date(t); if ((step === 1) || (dt.getUTCDay() === 1 && (step === 7 || dt.getUTCDate() % 14 < 7))) { const x = X(t); ctx.moveTo(Math.round(x) + 0.5, 0); ctx.lineTo(Math.round(x) + 0.5, bottom); ctx.fillText(`${dt.getUTCDate()} ${MONTHS[dt.getUTCMonth()]}`, x + 2, bottom + 3); } } }
    ctx.stroke();
    // bars (one per day that has events), stacked by colour
    const bw = Math.max(1, Math.min(pxPerDay * 0.8, 40)), sel = (ctxOf(this) || {}).date;
    this.hit = [];
    for (const i of vis) {
      const d = this.days[i], x = X(this.dm[i] + DAY / 2) - bw / 2; let y = bottom;
      for (const [col, n] of this.segments(d)) { if (!n) continue; const hh = n / mx * (bottom - top - 4); ctx.fillStyle = col; ctx.fillRect(x, y - hh, bw, hh); y -= hh; }
      this.hit.push({ x, w: bw, i });
      if (d.d === sel) { ctx.strokeStyle = '#fff'; ctx.lineWidth = 1.5; ctx.strokeRect(x - 1, y - 1, bw + 2, bottom - y + 2); ctx.lineWidth = 1; }
    }
    ctx.fillStyle = '#7f8ba0'; ctx.textAlign = 'right'; ctx.fillText(`max ${mx}`, w - 4, 2); ctx.textAlign = 'left';
    if (this.mx != null) { ctx.strokeStyle = '#6f7b94'; ctx.beginPath(); ctx.moveTo(Math.round(this.mx) + 0.5, 0); ctx.lineTo(Math.round(this.mx) + 0.5, bottom); ctx.stroke(); }
  }

  dayAt(px) {
    if (!this.hit) return null;
    let best = null, bd = 1e9;
    for (const h of this.hit) { const c = h.x + h.w / 2, d = Math.abs(px - c); if (d < bd && d <= Math.max(h.w / 2 + 2, 4)) { bd = d; best = h; } }
    return best ? this.days[best.i] : null;
  }
  hoverTip() {
    const d = this.mx != null ? this.dayAt(this.mx) : null;
    if (!d) { this.tip.style.display = 'none'; return; }
    const seg = Object.entries(d.seg).map(([k, v]) => `${k} ${v}`).join(' · ');
    this.tip.textContent = `${d.d}\n${d.n_in} in scope${d.n_out ? ` · ${d.n_out} out of scope` : ''}\n${seg}`;
    this.tip.style.display = 'block'; this.tip.style.left = Math.min(this.mx + 12, this.cv.clientWidth - 150) + 'px'; this.tip.style.top = '8px';
  }
  click() { const d = this.mx != null ? this.dayAt(this.mx) : null; if (d) setCtx(this, { date: d.d }); }
}
