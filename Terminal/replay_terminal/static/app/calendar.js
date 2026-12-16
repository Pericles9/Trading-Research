// The calendar histogram (events per day across the whole date range), shared by the Timeline panel and the day bar above the
// header. Wheel zooms (years -> months -> days), drag pans, double-click shows everything, click a bar picks that day.
// Colour by crossing session, year, or in-scope. Bars come from /api/calendar?scope=all (respects the sealed-2025 setting).
import { j } from './store.js';

export const DAY = 86400000;
const SEG = { premarket: '#5b8fd0', rth: '#3da57f', post: '#c9a04e', none: '#63676c' };
const YEAR_COL = ['#5b8fd0', '#3da57f', '#c9a04e', '#a79bd8', '#d9645f', '#43b5c8', '#d291b4'];
export const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
export const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
export const dayMs = (d) => Date.parse(d + 'T00:00:00Z');
export const isoOf = (t) => new Date(t).toISOString().slice(0, 10);

let cache = null;
/** Per-day counts (all events, so the out-of-scope colouring works). Cached; call with fresh=true after the sealed setting changes. */
export function loadCalendar(fresh) {
  if (fresh || !cache) cache = j('/api/calendar?scope=all').then((r) => r.days).catch(() => { cache = null; return []; });
  return cache;
}

export class CalendarStrip {
  /** `opt.style()` -> {colorBy, includeOut}; `opt.selected()` -> the highlighted date; `opt.pick(day)` on a click; `opt.compact` for the bar. */
  constructor(cv, tip, opt) {
    this.cv = cv; this.tip = tip; this.opt = opt; this.days = []; this.dm = []; this.view = null; this.full = null; this.mx = null; this.hit = [];
    cv.addEventListener('wheel', (e) => this.onWheel(e), { passive: false });
    let drag = null;
    cv.addEventListener('pointerdown', (e) => { cv.setPointerCapture(e.pointerId); drag = { x: e.clientX, v0: this.view[0], v1: this.view[1], moved: false }; });
    cv.addEventListener('pointermove', (e) => {
      const r = cv.getBoundingClientRect(); this.mx = e.clientX - r.left;
      if (drag && this.view) { const dx = e.clientX - drag.x; if (Math.abs(dx) > 3) drag.moved = true; const k = (drag.v1 - drag.v0) / r.width; this.view = this.clampView(drag.v0 - dx * k, drag.v1 - dx * k); this.onView(); }
      this.draw(); this.hoverTip();
    });
    cv.addEventListener('pointerup', () => { if (drag && !drag.moved) { const d = this.mx != null ? this.dayAt(this.mx) : null; if (d) opt.pick(d); } drag = null; });
    cv.addEventListener('pointerleave', () => { this.mx = null; if (this.tip) this.tip.style.display = 'none'; this.draw(); });
    cv.addEventListener('dblclick', () => { this.fitAll(); this.onView(); this.draw(); });
    this.ro = new ResizeObserver(() => this.draw()); this.ro.observe(cv);
  }
  dispose() { this.ro.disconnect(); }
  onView() { if (this.opt.onView) this.opt.onView(this.view); }

  setDays(days) {
    this.days = days; this.dm = days.map((d) => dayMs(d.d));
    this.full = days.length ? [this.dm[0] - 5 * DAY, this.dm[this.dm.length - 1] + 6 * DAY] : [0, DAY];
  }
  fitAll() { this.view = this.full ? [...this.full] : [0, 1]; }
  clampView(a, b) {
    const span = Math.min(Math.max(b - a, 12 * DAY), this.full[1] - this.full[0]); let lo = a;
    if (lo < this.full[0]) lo = this.full[0]; if (lo + span > this.full[1]) lo = this.full[1] - span; return [lo, lo + span];
  }
  /** Keep `date` in view: re-centre on it (keeping the zoom) when it sits outside the middle 90% of the view. */
  follow(date, spanDays) {
    if (!date || !this.full) return;
    const t = dayMs(date) + DAY / 2, span = this.view ? this.view[1] - this.view[0] : spanDays * DAY;
    if (this.view && t >= this.view[0] + 0.05 * span && t <= this.view[1] - 0.05 * span) return;
    this.view = this.clampView(t - span / 2, t + span / 2);
  }
  onWheel(e) {
    e.preventDefault(); if (!this.view) return;
    const r = this.cv.getBoundingClientRect(), f = Math.exp(Math.sign(e.deltaY) * Math.min(Math.abs(e.deltaY), 240) * 0.0016), px = e.clientX - r.left;
    const [a, b] = this.view, t = a + px / r.width * (b - a), span = (b - a) * f;
    this.view = this.clampView(t - (t - a) * f, t - (t - a) * f + span); this.onView(); this.draw();
  }

  value(d) { const s = this.opt.style(); return s.colorBy === 'scope' ? d.n_in + d.n_out : s.includeOut ? d.n_in + d.n_out : d.n_in; }
  segments(d) {
    const s = this.opt.style();
    if (s.colorBy === 'year') return [[YEAR_COL[(+d.d.slice(0, 4) - 2020) % YEAR_COL.length], this.value(d)]];
    if (s.colorBy === 'scope') return [['#5b8fd0', d.n_in], ['#44474c', d.n_out]];
    const out = ['premarket', 'rth', 'post', 'none'].map((k) => [SEG[k], d.seg[k] || 0]);
    if (s.includeOut) out.push(['#44474c', d.n_out]);
    return out;
  }

  draw() {
    const cv = this.cv, dpr = window.devicePixelRatio || 1, w = cv.clientWidth, h = cv.clientHeight; if (!w || !h || !this.view) return;
    if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); }
    const C = !!this.opt.compact, ctx = cv.getContext('2d'); ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.fillStyle = '#111213'; ctx.fillRect(0, 0, w, h);
    const [a, b] = this.view, X = (t) => (t - a) / (b - a) * w, bottom = h - (C ? 12 : 18), top = C ? 2 : 6, pxPerDay = w / ((b - a) / DAY);
    let mx = 1; const vis = [];
    for (let i = 0; i < this.days.length; i++) { const t = this.dm[i]; if (t < a - DAY || t > b + DAY) continue; vis.push(i); mx = Math.max(mx, this.value(this.days[i])); }
    ctx.font = C ? '10px "Source Sans 3", Segoe UI, sans-serif' : '11px "Source Sans 3", Segoe UI, sans-serif'; ctx.fillStyle = '#8b8f94'; ctx.textBaseline = 'top';
    // axis ticks: years, months or days depending on the zoom (the compact bar needs more room per label)
    const spanD = (b - a) / DAY, gap = C ? 1.6 : 1; ctx.strokeStyle = '#222528'; ctx.beginPath();
    const d0 = new Date(a), d1 = new Date(b), ty = bottom + (C ? 1 : 3);
    const tick = (x, label) => { if (x < 0 || x > w) return; ctx.moveTo(Math.round(x) + 0.5, 0); ctx.lineTo(Math.round(x) + 0.5, bottom); if (x + 3 + ctx.measureText(label).width <= w) ctx.fillText(label, x + 3, ty); };
    if (spanD > 700 * gap) { for (let y = d0.getUTCFullYear(); y <= d1.getUTCFullYear() + 1; y++) tick(X(Date.UTC(y, 0, 1)), String(y)); }
    else if (spanD > 120 * gap) { const every = spanD > 400 ? 3 : 1; for (let y = d0.getUTCFullYear(); y <= d1.getUTCFullYear(); y++) for (let m = 0; m < 12; m += every) tick(X(Date.UTC(y, m, 1)), m === 0 ? `${MONTHS[m]} ${y}` : MONTHS[m]); }
    else { const step = pxPerDay > 22 * gap ? 1 : pxPerDay > 8 * gap ? 7 : 14; for (let t = Math.ceil(a / DAY) * DAY; t <= b; t += DAY) { const dt = new Date(t); if ((step === 1) || (dt.getUTCDay() === 1 && (step === 7 || dt.getUTCDate() % 14 < 7))) tick(X(t), `${dt.getUTCDate()} ${MONTHS[dt.getUTCMonth()]}`); } }
    ctx.stroke();
    // bars (one per day that has events), stacked by colour
    const bw = Math.max(1, Math.min(pxPerDay * 0.8, 40)), sel = this.opt.selected();
    this.hit = [];
    for (const i of vis) {
      const d = this.days[i], x = X(this.dm[i] + DAY / 2) - bw / 2; let y = bottom;
      for (const [col, n] of this.segments(d)) { if (!n) continue; const hh = n / mx * (bottom - top - 4); ctx.fillStyle = col; ctx.fillRect(x, y - hh, bw, hh); y -= hh; }
      if (d.n_mbo) { ctx.fillStyle = '#e8c15a'; ctx.fillRect(x, 0, bw, C ? 3 : 4); }                    // gold cap: this day has a purchased Nasdaq MBO event-day
      this.hit.push({ x, w: bw, i });
      if (d.d === sel) { ctx.strokeStyle = '#eef0f3'; ctx.lineWidth = 1.5; ctx.strokeRect(x - 1, y - 1, bw + 2, bottom - y + 2); ctx.lineWidth = 1; }
    }
    // the selected day as a full-height line too, so it is visible when the bars are a pixel wide
    if (sel && C) { const xs = X(dayMs(sel) + DAY / 2); if (xs >= 0 && xs <= w) { ctx.strokeStyle = 'rgba(238,240,243,0.55)'; ctx.beginPath(); ctx.moveTo(Math.round(xs) + 0.5, 0); ctx.lineTo(Math.round(xs) + 0.5, bottom); ctx.stroke(); } }
    ctx.fillStyle = '#8b8f94'; ctx.textAlign = 'right'; ctx.fillText(`max ${mx}`, w - 4, 2); ctx.textAlign = 'left';
    if (this.mx != null) { ctx.strokeStyle = '#7c8187'; ctx.beginPath(); ctx.moveTo(Math.round(this.mx) + 0.5, 0); ctx.lineTo(Math.round(this.mx) + 0.5, bottom); ctx.stroke(); }
  }

  dayAt(px) {
    let best = null, bd = 1e9;
    for (const h of this.hit) { const c = h.x + h.w / 2, d = Math.abs(px - c); if (d < bd && d <= Math.max(h.w / 2 + 2, 4)) { bd = d; best = h; } }
    return best ? this.days[best.i] : null;
  }
  hoverTip() {
    if (!this.tip) return;
    const d = this.mx != null ? this.dayAt(this.mx) : null;
    if (!d) { this.tip.style.display = 'none'; return; }
    const seg = Object.entries(d.seg).map(([k, v]) => `${k} ${v}`).join(' · ');
    this.tip.textContent = `${d.d} ${WEEKDAYS[new Date(dayMs(d.d)).getUTCDay()]}\n${d.n_in} in scope${d.n_out ? ` · ${d.n_out} out of scope` : ''}${d.n_mbo ? ` · ${d.n_mbo} with MBO` : ''}\n${seg}`;
    this.tip.style.display = 'block';
    const r = this.cv.getBoundingClientRect(), pr = this.tip.offsetParent ? this.tip.offsetParent.getBoundingClientRect() : { left: 0, top: 0 };
    this.tip.style.left = Math.min(r.left - pr.left + this.mx + 12, r.left - pr.left + this.cv.clientWidth - 170) + 'px';
    this.tip.style.top = (this.opt.compact ? r.bottom - pr.top + 4 : r.top - pr.top + 8) + 'px';
  }
}
