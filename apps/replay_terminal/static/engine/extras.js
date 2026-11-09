// Chart extras: indicator plug-ins (drawn over the price pane or in their own sub-panes) and the user's annotations.
// The chart engine owns one `Extras`; it calls layout/draw/hover/click hooks. Indicators are computed on the SERVER from a feed
// that is cut at the replay clock (see indicators/base.py); this file asks for values on a time grid and draws only what comes back,
// and in Replay it also drops every point stamped after the clock, so a stale response can never show the future.

const lowerBound = (arr, v) => { let lo = 0, hi = arr.length; while (lo < hi) { const m = (lo + hi) >>> 1; if (arr[m] < v) lo = m + 1; else hi = m; } return lo; };

export class Extras {
  constructor(engine) {
    this.e = engine;
    this.active = [];                 // [{key, id, params, lagMs, color, name, pane, unit}]
    this.data = new Map();            // key -> {t: Float64Array, v: Float64Array, clock}
    this.anns = [];                   // [{id, kind: note|hline|vline, t_ms, price, text, color}]
    this.tool = null;                 // null | 'note' | 'hline' | 'vline' | 'erase'
    this.onTool = null;               // ({tool, t_ms, price, hit}) => void
    this._last = 0; this._timer = null; this._seq = new Map(); this._ctrl = new Map();
  }

  // ------------------------------------------------------------------ indicators
  /** `list`: the chosen indicators; `specs`: Map id -> spec from /api/indicators. Unknown ids are dropped. */
  setIndicators(list, specs) {
    this.active = (list || []).filter((a) => a.on !== false && specs.has(a.id)).map((a) => {
      const s = specs.get(a.id); return { ...a, name: s.name, pane: s.pane, unit: s.unit, color: a.color || s.color };
    });
    const keep = new Set(this.active.map((a) => a.key));
    for (const k of [...this.data.keys()]) if (!keep.has(k)) this.data.delete(k);
    this.e._layout(); this.e.invalidate(); this.refetch(true);
  }
  subs() { return this.active.filter((a) => a.pane === 'sub'); }
  /** Drop every value (the mode, the print filter or the day changed) and ask again. */
  reset() { this.data.clear(); for (const c of this._ctrl.values()) c.abort(); this._ctrl.clear(); this.refetch(true); }

  refetch(force = false) {
    const e = this.e; if (!e.meta || !this.active.length) return;
    const now = performance.now();
    if (!force && now - this._last < 250) { if (!this._timer) this._timer = setTimeout(() => { this._timer = null; this.refetch(true); }, 250 - (now - this._last)); return; }
    this._last = now;
    const span = e.view.x1 - e.view.x0, t0 = Math.max(0, e.view.x0 - span * 0.1), t1 = Math.min(e.dayMs, e.view.x1 + span * 0.1);
    if (t1 <= t0) return;                                            // the view is outside the event session: indicators are event-session only
    const rp = e.replay && e.clockMs != null;
    if (rp && e.clockMs < t0) return;
    for (const a of this.active) this._one(a, t0, t1, rp);
  }

  async _one(a, t0, t1, rp) {
    const e = this.e, q = new URLSearchParams({ id: a.id, ticker: e.meta.ticker, date: e.meta.date, t0, t1, n: Math.max(50, Math.round(e._pw() * 1.2)), lag: a.lagMs || 0 });
    if (rp) q.set('clock', e.clockMs);
    if (e.cfg.cx) q.set('cx', e.cfg.cx);
    for (const [k, v] of Object.entries(a.params || {})) q.set('p_' + k, v);
    const seq = (this._seq.get(a.key) || 0) + 1; this._seq.set(a.key, seq);
    if (this._ctrl.has(a.key)) this._ctrl.get(a.key).abort();
    const ctrl = new AbortController(); this._ctrl.set(a.key, ctrl);
    try {
      const r = await fetch(`/api/indicator?${q}`, { signal: ctrl.signal }); if (!r.ok) return;
      const j = await r.json(); if (this._seq.get(a.key) !== seq) return;
      this.data.set(a.key, { t: Float64Array.from(j.t), v: Float64Array.from(j.v, (x) => (x == null ? NaN : x)), clock: j.clock_ms, lag: j.lag_ms });
      e.invalidate();
    } catch (err) { if (err.name !== 'AbortError') console.error(err); }
  }

  /** Last finite value at or before `ms` (never after the Replay clock). */
  valueAt(a, ms) {
    const d = this.data.get(a.key); if (!d || !d.t.length) return null;
    const e = this.e, lim = e.replay && e.clockMs != null ? Math.min(ms, e.clockMs) : ms;
    for (let i = Math.min(d.t.length - 1, lowerBound(d.t, lim + 1e-9) - 1); i >= 0; i--) if (d.v[i] === d.v[i]) return d.v[i];
    return null;
  }
  _refMs() {
    const e = this.e, m = e.mouse;
    if (m && m.x <= e.L.pw) return e._msAt(m.x);
    if (e.replay && e.clockMs != null) return e.clockMs;
    return e.view.x1;
  }

  _path(ctx, a, Y) {
    const d = this.data.get(a.key), e = this.e, lim = e.replay && e.clockMs != null ? e.clockMs : Infinity;
    if (!d) return;
    ctx.beginPath(); let on = false;
    for (let i = 0; i < d.t.length; i++) {
      const t = d.t[i]; if (t > lim) break;
      const v = d.v[i]; if (v !== v) { on = false; continue; }
      const x = e._X(t), y = Y(v);
      if (!on) { ctx.moveTo(x, y); on = true; } else ctx.lineTo(x, y);
    }
    ctx.stroke();
  }

  drawPrice(ctx) {
    const list = this.active.filter((a) => a.pane === 'price'); if (!list.length) return;
    const e = this.e, { L } = e, ref = this._refMs();
    ctx.save(); ctx.beginPath(); ctx.rect(0, 0, L.pw, L.ph); ctx.clip();
    ctx.lineWidth = 1.6; ctx.font = e.theme.font; ctx.textBaseline = 'top'; ctx.textAlign = 'left';
    let ly = 40;                                                        // below the chart's own two-line header (ticker, date)
    for (const a of list) {
      ctx.strokeStyle = a.color; this._path(ctx, a, (v) => e._Y(v));
      const v = this.valueAt(a, ref);
      ctx.fillStyle = a.color; ctx.fillRect(6, ly + 3, 10, 3);
      ctx.fillStyle = e.theme.textStrong; ctx.fillText(`${a.name}${a.lagMs ? ` (lag ${a.lagMs} ms)` : ''}  ${v == null ? '–' : e._priceLabel(v)}`, 22, ly); ly += 14;
    }
    ctx.restore();
  }

  drawSubs(ctx) {
    const e = this.e, { L, theme: T } = e;
    for (const s of L.subs || []) {
      const a = s.ind, d = this.data.get(a.key);
      ctx.save(); ctx.beginPath(); ctx.rect(0, s.y, L.pw, s.h); ctx.clip();
      ctx.fillStyle = 'rgba(255,255,255,0.025)'; ctx.fillRect(0, s.y, L.pw, s.h);
      let lo = Infinity, hi = -Infinity;
      if (d) for (let i = 0; i < d.t.length; i++) { const t = d.t[i]; if (t < e.view.x0 || t > e.view.x1 || (e.replay && e.clockMs != null && t > e.clockMs)) continue; const v = d.v[i]; if (v === v) { if (v < lo) lo = v; if (v > hi) hi = v; } }
      if (lo > hi) { lo = 0; hi = 1; }
      if (lo > 0 && lo < hi * 0.5) lo = 0;                                   // rates and counts read better from zero
      if (hi === lo) hi = lo + 1;
      const pad = (hi - lo) * 0.08, top = s.y + 14, base = s.y + s.h - 3, Y = (v) => base - ((v - (lo - 0)) / (hi + pad - lo)) * (base - top);
      ctx.strokeStyle = T.grid; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(0, Math.round(base) + 0.5); ctx.lineTo(L.pw, Math.round(base) + 0.5); ctx.stroke();
      ctx.lineWidth = 1.4; ctx.strokeStyle = a.color; this._path(ctx, a, Y);
      const v = this.valueAt(a, this._refMs());
      ctx.font = T.font; ctx.textBaseline = 'top'; ctx.textAlign = 'left'; ctx.fillStyle = a.color;
      ctx.fillText(`${a.name}${a.lagMs ? ` (lag ${a.lagMs} ms)` : ''}`, 6, s.y + 2);
      ctx.fillStyle = T.textStrong; ctx.fillText(`${v == null ? '–' : fmt(v)} ${a.unit}`, 6 + ctx.measureText(`${a.name}${a.lagMs ? ` (lag ${a.lagMs} ms)` : ''}`).width + 10, s.y + 2);
      ctx.fillStyle = T.text; ctx.textAlign = 'right'; ctx.fillText(`max ${fmt(hi)}`, L.pw - 6, s.y + 2);
      ctx.restore();
    }
  }

  // ------------------------------------------------------------------ annotations
  setAnnotations(list) { this.anns = list || []; this.e.invalidate(); }
  _visible(a) { const e = this.e; return !(e.replay && e.clockMs != null && a.t_ms > e.clockMs); }

  drawAnnotations(ctx) {
    const e = this.e, { L, theme: T } = e;
    ctx.save(); ctx.font = T.font; ctx.textBaseline = 'middle'; ctx.lineWidth = 1;
    for (const a of this.anns) {
      if (!this._visible(a)) continue;
      ctx.strokeStyle = a.color; ctx.fillStyle = a.color;
      if (a.kind === 'hline') {
        const y = e._Y(a.price); if (y < 0 || y > L.ph) continue;
        ctx.setLineDash([6, 4]); ctx.beginPath(); ctx.moveTo(0, Math.round(y) + 0.5); ctx.lineTo(L.pw, Math.round(y) + 0.5); ctx.stroke(); ctx.setLineDash([]);
        ctx.textAlign = 'right'; ctx.fillText(`${a.text ? a.text + '  ' : ''}${e._priceLabel(a.price)}`, L.pw - 6, y - 8);
      } else if (a.kind === 'vline') {
        const x = e._X(a.t_ms); if (x < 0 || x > L.pw) continue;
        ctx.setLineDash([2, 4]); ctx.beginPath(); ctx.moveTo(Math.round(x) + 0.5, 0); ctx.lineTo(Math.round(x) + 0.5, L.bottom); ctx.stroke(); ctx.setLineDash([]);
        ctx.textAlign = 'left'; if (a.text) ctx.fillText(a.text, x + 5, 10);
      } else {
        const x = e._X(a.t_ms), y = e._Y(a.price); if (x < 0 || x > L.pw || y < 0 || y > L.ph) continue;
        ctx.beginPath(); ctx.moveTo(x, y - 6); ctx.lineTo(x + 5, y); ctx.lineTo(x, y + 6); ctx.lineTo(x - 5, y); ctx.closePath(); ctx.fill();
        if (a.text) {
          ctx.textAlign = 'left'; const w = ctx.measureText(a.text).width + 10, bx = Math.min(x + 9, L.pw - w - 2);
          ctx.fillStyle = 'rgba(13,16,23,0.85)'; ctx.fillRect(bx, y - 9, w, 18); ctx.strokeRect(bx + 0.5, y - 8.5, w - 1, 17);
          ctx.fillStyle = T.textStrong; ctx.fillText(a.text, bx + 5, y);
        }
      }
    }
    ctx.restore();
  }

  /** The visible annotation under pixel (x, y) within a few pixels, or null. */
  hit(x, y) {
    const e = this.e; let best = null, bd = 10;
    for (const a of this.anns) {
      if (!this._visible(a)) continue;
      let d;
      if (a.kind === 'hline') d = Math.abs(e._Y(a.price) - y);
      else if (a.kind === 'vline') d = Math.abs(e._X(a.t_ms) - x);
      else d = Math.hypot(e._X(a.t_ms) - x, e._Y(a.price) - y);
      if (d < bd) { bd = d; best = a; }
    }
    return best;
  }
  hover(m) {
    const a = this.hit(m.x, m.y); if (!a) return null;
    return `${a.kind === 'note' ? 'note' : a.kind === 'hline' ? 'price line' : 'time line'}${a.text ? ': ' + a.text : ''}\n${this.e._stamp(a.t_ms, 3)} ET${a.price != null ? '   ' + this.e._priceLabel(a.price) : ''}`;
  }
  /** A click (not a drag) while a tool is chosen. In Replay nothing can be placed right of the clock. */
  click(m) {
    if (!this.tool || !this.onTool) return false;
    const e = this.e, L = e.L; if (m.x > L.pw || m.y > L.bottom) return false;
    const t_ms = e._msAt(m.x), price = m.y <= L.ph ? e._priceAt(m.y) : null;
    if (this.tool === 'erase') { const h = this.hit(m.x, m.y); if (h) this.onTool({ tool: 'erase', hit: h }); return true; }
    if (e.replay && e.clockMs != null && t_ms > e.clockMs) return true;                       // nothing is placed in the unseen future
    if ((this.tool === 'note' || this.tool === 'hline') && price == null) return true;
    this.onTool({ tool: this.tool, t_ms, price: this.tool === 'vline' ? null : price, x: m.x, y: m.y });
    return true;
  }
}

function fmt(v) { const a = Math.abs(v); return a >= 1000 ? v.toFixed(0) : a >= 100 ? v.toFixed(1) : a >= 1 ? v.toFixed(2) : v.toFixed(3); }
