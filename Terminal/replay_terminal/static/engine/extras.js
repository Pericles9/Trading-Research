// Chart extras: indicator plug-ins (drawn over the price pane or in their own sub-panes) and the user's annotations.
// The chart engine owns one `Extras`; it calls layout/draw/hover/click hooks. Indicators are computed on the SERVER from a feed
// that is cut at the replay clock (see indicators/base.py); this file asks for values on a time grid and draws only what comes back,
// and in Replay it also drops every point stamped after the clock, so a stale response can never show the future.

const lowerBound = (arr, v) => { let lo = 0, hi = arr.length; while (lo < hi) { const m = (lo + hi) >>> 1; if (arr[m] < v) lo = m + 1; else hi = m; } return lo; };

const NOW = () => performance.now();

/** Colours of an instance's lines: the spec's per-output colours, re-based on the instance colour when the user picked one. */
function lineColors(spec, color) {
  const outs = spec.outputs || [{ key: 'value', color: spec.color }];
  if (!color || color === spec.color) return outs.map((o) => o.color);
  return outs.map((o, i) => (i === 0 ? color : shade(color, i, outs.length)));
}
function shade(hex, i, n) {
  const c = hex.replace('#', ''), rgb = [0, 2, 4].map((k) => parseInt(c.length === 3 ? c[k / 2] + c[k / 2] : c.slice(k, k + 2), 16));
  const f = (i % 2 ? 0.45 : -0.35) * (1 + Math.floor((i - 1) / 2)) / (1 + Math.floor((n - 1) / 2));
  return '#' + rgb.map((v) => Math.max(0, Math.min(255, Math.round(f > 0 ? v + (255 - v) * f : v * (1 + f)))).toString(16).padStart(2, '0')).join('');
}
function rgba(hex, a) { const c = hex.replace('#', ''), n = c.length === 3 ? c.split('').map((x) => x + x).join('') : c; return `rgba(${parseInt(n.slice(0, 2), 16)},${parseInt(n.slice(2, 4), 16)},${parseInt(n.slice(4, 6), 16)},${a})`; }

export class Extras {
  constructor(engine) {
    this.e = engine;
    this.active = [];                 // [{key, id, params, lagMs, color, spec, outs: [{key, label, color, style, dash, width}]}]
    this.data = new Map();            // key -> {t: Float64Array, lines: {outKey: Float64Array}, ms}
    this.errors = new Map();          // key -> message (the plug-in raised; shown in its legend)
    this.anns = [];                   // [{id, kind: note|hline|vline, t_ms, price, text, color}]
    this.tool = null;                 // null | 'note' | 'hline' | 'vline' | 'erase'
    this.onTool = null;               // ({tool, t_ms, price, hit}) => void
    this._last = 0; this._timer = null; this._seq = new Map(); this._ctrl = new Map();
    this.busy = new Map();            // indicator key -> when its (latest) request started: the loading bar and the legends say it is computing
    this.band = null; this.bandOn = false; this.onBand = null; this._bd = null;      // a time crop {t0, t1} (ms on the axis) drawn over every pane; see bandDown
    this.regions = null;              // regime episodes [[t0, t1], ...] (ms on the axis) shaded behind every pane; see setRegions
    this.trades = []; this.tradesLabel = ''; this.tradeFocus = null; this._tmarks = []; this._tbands = [];      // backtest trades (see setTrades)
    this.regimes = [];                // the chart's own regimes: [{key, name, color, spec, lagMs, step_s, sig}] (conditions on indicators, evaluated by /api/regime_chart); see setRegimes
    this.regimeData = new Map();      // key -> {episodes, coverage, n_on, n_window, n_blank, text, error?, sig, day, mode, axis, cx, clock}
    this.onRegime = null;             // () => void, called whenever a regime's answer (or error) arrives
    this._rseq = new Map(); this._rctrl = new Map(); this._rbusy = new Map();
    this._anim = null;
  }

  // ------------------------------------------------------------------ indicators
  /** `list`: the chosen indicators; `specs`: Map id -> spec from /api/indicators. Unknown ids are dropped. A plug-in whose file changed
   *  (spec version) loses its cached values so they are fetched again. */
  setIndicators(list, specs) {
    const before = new Map(this.active.map((a) => [a.key, a.spec && a.spec.version]));
    this.active = (list || []).filter((a) => a.on !== false && specs.has(a.id)).map((a) => {
      const s = specs.get(a.id), cols = lineColors(s, a.color);
      const outs = (s.outputs || [{ key: 'value', label: s.name, style: 'line', dash: false, width: 1.5 }]).map((o, i) => ({ ...o, color: cols[i] }));
      return { ...a, name: s.name, pane: s.pane, unit: s.unit, color: a.color || s.color, spec: s, outs };
    });
    const keep = new Set(this.active.map((a) => a.key));
    for (const k of [...this.data.keys()]) if (!keep.has(k)) this.data.delete(k);
    for (const a of this.active) if (before.has(a.key) && before.get(a.key) !== a.spec.version) { this.data.delete(a.key); this.errors.delete(a.key); }
    this.e._layout(); this.e.invalidate(); this.refetch(true);
  }
  subs() { return this.active.filter((a) => a.pane === 'sub'); }
  /** Drop every value (the mode, the print filter or the day changed) and ask again. */
  reset() { this.data.clear(); this.errors.clear(); for (const c of this._ctrl.values()) c.abort(); this._ctrl.clear(); this.regimeData.clear(); for (const c of this._rctrl.values()) c.abort(); this._rctrl.clear(); this.refetch(true); }

  refetch(force = false) {
    this.refetchRegimes(force);
    const e = this.e; if (!e.meta || !this.active.length) return;
    const now = NOW();
    if (!force && now - this._last < 250) { if (!this._timer) this._timer = setTimeout(() => { this._timer = null; this.refetch(true); }, 250 - (now - this._last)); return; }
    this._last = now;
    const span = e.view.x1 - e.view.x0, t0 = Math.max(e.axisLo, e.view.x0 - span * 0.1), t1 = Math.min(e.axisHi, e.view.x1 + span * 0.1);
    if (t1 <= t0) return;                                            // the view is off the axis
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
    if (!this.busy.has(a.key)) this.busy.set(a.key, NOW());
    if (!this._anim) this._anim = setInterval(() => { if (!this.busy.size && !this._rbusy.size) { clearInterval(this._anim); this._anim = null; } e.invalidate(); }, 60);
    try {
      const r = await fetch(`/api/indicator?${q}`, { signal: ctrl.signal });
      const j = await r.json().catch(() => ({ error: `HTTP ${r.status}` })); if (this._seq.get(a.key) !== seq) return;
      if (!r.ok) { this.errors.set(a.key, j.error || `HTTP ${r.status}`); e.invalidate(); return; }
      this.errors.delete(a.key);
      const conv = (arr) => Float64Array.from(arr, (x) => (x == null ? NaN : x));
      const lines = {}; for (const [k, v] of Object.entries(j.lines || { value: j.v })) lines[k] = conv(v);
      const first = lines[a.outs[0].key] || conv(j.v);
      const heat = {};
      for (const [k, h] of Object.entries(j.heat || {})) {
        const nt = j.t.length, nr = h.axis.length, z = new Float32Array(nt * nr);
        for (let i = 0; i < nt; i++) { const row = h.z[i]; for (let r = 0; r < nr; r++) { const v = row[r]; z[i * nr + r] = v == null ? NaN : v; } }
        heat[k] = { axis: Float64Array.from(h.axis), z, nt, nr, vmin: h.vmin, vmax: h.vmax, palette: h.palette, label: h.label, img: null };
      }
      this.data.set(a.key, { t: Float64Array.from(j.t), v: first, lines, heat, px: j.px ? conv(j.px) : null, profile: j.profile || null, clock: j.clock_ms, lag: j.lag_ms, ms: j.compute_ms });
      e.invalidate();
    } catch (err) { if (err.name !== 'AbortError') { this.errors.set(a.key, err.message); console.error(err); } }
    finally { if (this._seq.get(a.key) === seq) { this.busy.delete(a.key); e.invalidate(); } }
  }

  /** How long this indicator's current request has been running (ms), or 0 when it is not computing or has only just started (under 300 ms: no flicker). */
  _busyMs(a) { const t0 = this.busy.get(a.key); const d = t0 == null ? 0 : NOW() - t0; return d > 300 ? d : 0; }
  _busyTag(a) { const d = this._busyMs(a); return d ? `computing ${(d / 1000).toFixed(1)} s` : ''; }

  // ------------------------------------------------------------------ the chart's own regimes: conditions on indicators, the stretches where they hold shaded on the chart
  /** `list`: [{key, name, color, on, spec (the server's regime spec), lagMs, step_s}]. A regime whose definition changed loses its answer and is asked for again. */
  setRegimes(list) {
    const old = new Map(this.regimes.map((r) => [r.key, r.sig]));
    this.regimes = (list || []).filter((r) => r.on !== false && r.spec).map((r) => ({ ...r, sig: JSON.stringify([r.spec, r.lagMs || 0, r.step_s || 5]) }));
    const now = new Map(this.regimes.map((r) => [r.key, r.sig]));
    let changed = false;
    for (const k of [...this.regimeData.keys(), ...this._rbusy.keys()]) if (now.get(k) !== old.get(k) || !now.has(k)) { changed = true; this.regimeData.delete(k); if (this._rctrl.has(k)) this._rctrl.get(k).abort(); this._rbusy.delete(k); }
    for (const k of now.keys()) if (!old.has(k)) changed = true;
    this.e.invalidate();
    if (changed) this.refetchRegimes(true);
    if (this.onRegime) this.onRegime();
  }
  regimeState(key) { return { data: this.regimeData.get(key) || null, busy: this._rbusy.has(key) }; }

  /** Ask for every regime whose answer is missing or stale: another definition, day, print filter or mode, or (in Replay) a clock that has moved on by a step or a second. */
  refetchRegimes(force = false) {
    const e = this.e; if (!e.meta || !this.regimes.length) return;
    const rp = e.replay && e.clockMs != null;
    for (const r of this.regimes) {
      const d = this.regimeData.get(r.key), step = Math.max(1000, (r.step_s || 5) * 1000);
      const fresh = d && d.sig === r.sig && d.cx === (e.cfg.cx || '') && d.day === `${e.meta.ticker} ${e.meta.date}` && d.mode === (rp ? 'replay' : 'hindsight') && d.axis === `${e.axisLo}|${e.axisHi}`
        && (!rp || Math.abs(e.clockMs - d.clock) < step);
      if (fresh && !force) continue;
      if (this._rbusy.has(r.key) && !force && rp) continue;                  // Replay: one request at a time; the next tick asks again
      if (rp && e.clockMs <= e.axisLo) continue;
      this._regime(r, rp);
    }
  }

  async _regime(r, rp) {
    const e = this.e, key = r.key, clock = rp ? e.clockMs : null;
    const body = { ticker: e.meta.ticker, date: e.meta.date, spec: r.spec, t0: e.axisLo, t1: e.axisHi, lag: r.lagMs || 0, step_s: r.step_s || 5, cx: e.cfg.cx || '' };
    if (rp) body.clock = clock;
    const seq = (this._rseq.get(key) || 0) + 1; this._rseq.set(key, seq);
    if (this._rctrl.has(key)) this._rctrl.get(key).abort();
    const ctrl = new AbortController(); this._rctrl.set(key, ctrl);
    if (!this._rbusy.has(key)) this._rbusy.set(key, NOW());
    if (!this._anim) this._anim = setInterval(() => { if (!this.busy.size && !this._rbusy.size) { clearInterval(this._anim); this._anim = null; } e.invalidate(); }, 60);
    const stamp = { sig: r.sig, day: `${e.meta.ticker} ${e.meta.date}`, mode: rp ? 'replay' : 'hindsight', axis: `${e.axisLo}|${e.axisHi}`, cx: e.cfg.cx || '', clock };
    try {
      const res = await fetch('/api/regime_chart', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal: ctrl.signal });
      const j = await res.json().catch(() => ({ error: `HTTP ${res.status}` })); if (this._rseq.get(key) !== seq) return;
      this.regimeData.set(key, res.ok ? { ...j, ...stamp } : { error: j.error || `HTTP ${res.status}`, episodes: [], ...stamp });
      e.invalidate();
    } catch (err) { if (err.name !== 'AbortError') { this.regimeData.set(key, { error: err.message, episodes: [], ...stamp }); console.error(err); } }
    finally {
      if (this._rseq.get(key) === seq) {
        this._rbusy.delete(key); e.invalidate(); if (this.onRegime) this.onRegime();
        if (rp) setTimeout(() => this.refetchRegimes(false), 300);         // the clock may have moved while this was running (a jump, or playback): ask again if the answer is now stale
      }
    }
  }

  /** The chart's regimes behind every pane: a light fill over each episode, a coloured strip along the top (one row per regime), and a legend at the top right. In Replay nothing is drawn past the clock. */
  _drawRegimeLayers(ctx) {
    const e = this.e, { L } = e; if (!this.regimes.length) return;
    const H = L.bottom || L.ph, lim = e.replay && e.clockMs != null ? e.clockMs : Infinity;
    ctx.save();
    this.regimes.forEach((rg, idx) => {
      const d = this.regimeData.get(rg.key), col = rg.color || '#4aae9b';
      for (const [a, b0] of (d && d.episodes) || []) {
        const b = Math.min(b0, lim), x0 = Math.max(0, e._X(a)), x1 = Math.min(L.pw, e._X(b)); if (x1 < 0 || x0 > L.pw || x1 <= x0) continue;
        const w = Math.max(1, x1 - x0);
        ctx.fillStyle = rgba(col, 0.10); ctx.fillRect(x0, 0, w, H);
        ctx.fillStyle = rgba(col, 0.9); ctx.fillRect(x0, idx * 4, w, 3);
      }
    });
    ctx.font = e.theme.font; ctx.textBaseline = 'top'; ctx.textAlign = 'right';
    this.regimes.forEach((rg, idx) => {
      const d = this.regimeData.get(rg.key), busy = this._rbusy.has(rg.key), col = rg.color || '#4aae9b';
      const note = d && d.error ? `${rg.name}: ${d.error}` : `${rg.name}${d && d.n_window ? `  ${(100 * d.coverage).toFixed(0)}% · ${d.episodes.length}` : ''}${busy ? '  computing…' : ''}`;
      const t = note.length > 80 ? `${note.slice(0, 79)}…` : note, tw = ctx.measureText(t).width + 14, x1 = L.pw - 8, y = 28 + idx * 16;                       // below the quote readout at the top right
      ctx.fillStyle = 'rgba(23,24,25,0.8)'; ctx.fillRect(x1 - tw, y - 1, tw + 4, 15);
      ctx.fillStyle = d && d.error ? '#d9645f' : col; ctx.fillRect(x1 - tw + 3, y + 3, 6, 6);
      ctx.fillStyle = d && d.error ? '#d9645f' : col; ctx.fillText(t, x1, y + 1);
    });
    ctx.restore();
  }

  // ------------------------------------------------------------------ regime episodes (the relationship-plots page shades when the regime classifier says "in")
  /** `list`: [[from_ms, to_ms], ...] or null; `label`: what the regime is (shown in the strip). */
  setRegions(list, label = '') { this.regions = list && list.length ? { list, label } : null; this.e.invalidate(); }
  drawRegions(ctx) {
    this._drawRegimeLayers(ctx);
    const e = this.e, { L } = e, r = this.regions; if (!r) return;
    const H = L.bottom || L.ph; ctx.save();
    for (const [a, b] of r.list) {
      const x0 = Math.max(0, e._X(a)), x1 = Math.min(L.pw, e._X(b)); if (x1 < 0 || x0 > L.pw || x1 <= x0) continue;
      const w = Math.max(1, x1 - x0);
      ctx.fillStyle = 'rgba(74,174,155,0.11)'; ctx.fillRect(x0, 0, w, H);
      ctx.fillStyle = 'rgba(74,174,155,0.9)'; ctx.fillRect(x0, 0, w, 3);
    }
    if (r.label) { ctx.font = e.theme.font; ctx.textBaseline = 'top'; ctx.textAlign = 'right'; const t = `regime: ${r.label.length > 90 ? r.label.slice(0, 89) + '…' : r.label}`, tw = ctx.measureText(t).width, x1 = L.pw - 8; ctx.fillStyle = 'rgba(23,24,25,0.8)'; ctx.fillRect(x1 - tw - 4, 5, tw + 8, 15); ctx.fillStyle = 'rgba(74,174,155,1)'; ctx.fillText(t, x1, 8); }
    ctx.restore();
  }

  // ------------------------------------------------------------------ a time crop (the relationship-plots page uses it to say which stretch of the day to read)
  /** Set (or clear, with null) the crop {t0, t1}. */
  setBand(b) { this.band = b && b.t1 > b.t0 ? { t0: b.t0, t1: b.t1 } : null; this.e.invalidate(); }
  _bandEdge(px) { const e = this.e, b = this.band; if (!b) return null; const a = e._X(b.t0), c = e._X(b.t1); if (Math.abs(px - a) <= 6) return 't0'; if (Math.abs(px - c) <= 6) return 't1'; return null; }
  /** Pointer down: Shift+drag draws a new crop, dragging an edge moves it, Alt+drag inside moves the whole crop. Returns true when it took the gesture. */
  bandDown(ev) {
    if (!this.bandOn) return false;
    const e = this.e, r = e.ov.getBoundingClientRect(), px = ev.clientX - r.left, ms = e._msAt(px), edge = this._bandEdge(px), b = this.band;
    const inside = b && px > e._X(b.t0) && px < e._X(b.t1);
    let mode = null;
    if (edge) mode = edge; else if (ev.shiftKey) mode = 'new'; else if (inside && ev.altKey) mode = 'move';
    if (!mode) return false;
    this._bd = { mode, ms, orig: b ? { ...b } : null };
    if (mode === 'new') this.band = { t0: ms, t1: ms };
    e.ov.setPointerCapture(ev.pointerId); ev.preventDefault();
    return true;
  }
  bandMove(ev) {
    if (!this.bandOn) return false;
    const e = this.e, r = e.ov.getBoundingClientRect(), px = ev.clientX - r.left;
    if (!this._bd) { e.ov.style.cursor = this._bandEdge(px) ? 'ew-resize' : (this.band && ev.altKey ? 'move' : (ev.shiftKey ? 'col-resize' : '')); return false; }
    const d = this._bd, lo = 0, hi = e.dayMs, ms = Math.min(hi, Math.max(lo, e._msAt(px)));
    if (d.mode === 'new') this.band = { t0: Math.min(d.ms, ms), t1: Math.max(d.ms, ms) };
    else if (d.mode === 'move') { const w = d.orig.t1 - d.orig.t0; let t0 = d.orig.t0 + (ms - d.ms); t0 = Math.min(hi - w, Math.max(lo, t0)); this.band = { t0, t1: t0 + w }; }
    else { const o = d.orig, t0 = d.mode === 't0' ? ms : o.t0, t1 = d.mode === 't1' ? ms : o.t1; this.band = { t0: Math.min(t0, t1), t1: Math.max(t0, t1) }; }
    if (this.onBand) this.onBand(this.band, false);
    return true;
  }
  bandUp(ev) {
    if (!this._bd) return false;
    this._bd = null; try { this.e.ov.releasePointerCapture(ev.pointerId); } catch { /* already released */ }
    if (this.band && this.band.t1 - this.band.t0 < 1000) this.band = null;          // a click, not a selection
    if (this.onBand) this.onBand(this.band, true);
    this.e.invalidate(); return true;
  }
  /** Everything outside the crop is dimmed in every pane; the two edges are drawn with handles and the times at the top. */
  drawBand(ctx) {
    const e = this.e, { L } = e, b = this.band; if (!this.bandOn || !b) return;
    const x0 = Math.max(0, Math.min(L.pw, e._X(b.t0))), x1 = Math.max(0, Math.min(L.pw, e._X(b.t1))), H = L.bottom || L.ph;
    ctx.save();
    ctx.fillStyle = 'rgba(11,12,13,0.58)'; ctx.fillRect(0, 0, x0, H); ctx.fillRect(x1, 0, L.pw - x1, H);
    ctx.strokeStyle = 'rgba(224,158,76,0.95)'; ctx.lineWidth = 1.5;
    for (const x of [e._X(b.t0), e._X(b.t1)]) { if (x < -2 || x > L.pw + 2) continue; ctx.beginPath(); ctx.moveTo(Math.round(x) + 0.5, 0); ctx.lineTo(Math.round(x) + 0.5, H); ctx.stroke(); ctx.fillStyle = 'rgba(224,158,76,0.95)'; ctx.fillRect(x - 3, 0, 6, 18); }
    const txt = `crop ${e._stamp(b.t0, 0)} → ${e._stamp(b.t1, 0)} ET  (${Math.round((b.t1 - b.t0) / 60000)} min)`;
    ctx.font = e.theme.font; ctx.textBaseline = 'top'; ctx.textAlign = 'center'; const tw = ctx.measureText(txt).width, cx = Math.min(L.pw - tw / 2 - 8, Math.max(tw / 2 + 8, (x0 + x1) / 2));
    ctx.fillStyle = 'rgba(23,24,25,0.85)'; ctx.fillRect(cx - tw / 2 - 5, 22, tw + 10, 16); ctx.fillStyle = 'rgba(224,158,76,1)'; ctx.fillText(txt, cx, 25);
    ctx.restore();
  }

  /** An indeterminate bar along the top of the price pane while any indicator is computing, with what it is waiting for. The server computes in one go and does not
   *  report progress, so the bar shows that work is under way and how long it has been, not how much is left. */
  drawBusy(ctx) {
    const e = this.e, { L } = e, names = this.active.filter((a) => this._busyMs(a) > 0); if (!names.length) return;
    const t = NOW(), w = Math.max(60, L.pw * 0.18), x = ((t / 900) % 1) * (L.pw + w) - w;
    ctx.save(); ctx.beginPath(); ctx.rect(0, 0, L.pw, L.ph); ctx.clip();
    ctx.fillStyle = 'rgba(224,158,76,0.18)'; ctx.fillRect(0, 0, L.pw, 3);
    ctx.fillStyle = 'rgba(224,158,76,0.95)'; ctx.fillRect(x, 0, w, 3);
    const el = Math.max(...names.map((a) => this._busyMs(a))), txt = `computing ${names.length > 1 ? names.length + ' indicators' : names[0].name}  ${(el / 1000).toFixed(1)} s`;
    ctx.font = e.theme.font; ctx.textAlign = 'center'; ctx.textBaseline = 'top'; const tw = ctx.measureText(txt).width, cx = L.pw / 2;
    ctx.fillStyle = 'rgba(23,24,25,0.85)'; ctx.fillRect(cx - tw / 2 - 6, 5, tw + 12, 16); ctx.fillStyle = 'rgba(224,158,76,1)'; ctx.fillText(txt, cx, 8);
    ctx.restore();
  }

  /** Last finite value of one output at or before `ms` (never after the Replay clock). `out` defaults to the first output. */
  valueAt(a, ms, out) {
    const d = this.data.get(a.key); if (!d || !d.t.length) return null;
    const v = out ? d.lines[out] : d.v; if (!v) return null;
    const e = this.e, lim = e.replay && e.clockMs != null ? Math.min(ms, e.clockMs) : ms;
    for (let i = Math.min(d.t.length - 1, lowerBound(d.t, lim + 1e-9) - 1); i >= 0; i--) if (v[i] === v[i]) return v[i];
    return null;
  }
  _refMs() {
    const e = this.e, m = e.mouse;
    if (m && m.x <= e.L.pw) return e._msAt(m.x);
    if (e.replay && e.clockMs != null) return e.clockMs;
    return e.view.x1;
  }
  _lim() { const e = this.e; return e.replay && e.clockMs != null ? e.clockMs : Infinity; }

  /** One output, in its style (line | step | histogram | dots). `base`: the y pixel of zero / the pane floor, for histograms. */
  _drawOut(ctx, a, o, Y, base) {
    const d = this.data.get(a.key), e = this.e, lim = this._lim(); if (!d) return;
    const v = d.lines[o.key]; if (!v) return;
    ctx.strokeStyle = o.color; ctx.fillStyle = o.color; ctx.lineWidth = o.width || 1.5; ctx.setLineDash(o.dash ? [5, 4] : []);
    if (o.style === 'histogram' || o.style === 'dots') {
      const bw = d.t.length > 1 ? Math.max(1, (e._X(d.t[1]) - e._X(d.t[0])) * 0.8) : 2;
      for (let i = 0; i < d.t.length; i++) {
        const t = d.t[i]; if (t > lim) break; const y = v[i]; if (y !== y) continue;
        const x = e._X(t), py = Y(y);
        if (o.style === 'dots') { ctx.fillRect(x - 1.5, py - 1.5, 3, 3); continue; }
        ctx.globalAlpha = 0.75; ctx.fillRect(x - bw / 2, Math.min(py, base), bw, Math.max(1, Math.abs(base - py))); ctx.globalAlpha = 1;
      }
    } else {
      ctx.beginPath(); let on = false, py = 0;
      for (let i = 0; i < d.t.length; i++) {
        const t = d.t[i]; if (t > lim) break;
        const y = v[i]; if (y !== y) { on = false; continue; }
        const x = e._X(t), yy = Y(y);
        if (!on) { ctx.moveTo(x, yy); on = true; } else if (o.style === 'step') { ctx.lineTo(x, py); ctx.lineTo(x, yy); } else ctx.lineTo(x, yy);
        py = yy;
      }
      ctx.stroke();
    }
    ctx.setLineDash([]);
  }

  /** Shade between two outputs (bands), point by point, broken where either is missing. */
  _fill(ctx, a, [ku, kl], Y, color) {
    const d = this.data.get(a.key), e = this.e, lim = this._lim(); if (!d || !d.lines[ku] || !d.lines[kl]) return;
    const U = d.lines[ku], Lo = d.lines[kl]; ctx.fillStyle = rgba(color, 0.09);
    let seg = [];
    const flush = () => { if (seg.length > 1) { ctx.beginPath(); seg.forEach(([x, yu], k) => (k ? ctx.lineTo(x, yu) : ctx.moveTo(x, yu))); for (let k = seg.length - 1; k >= 0; k--) ctx.lineTo(seg[k][0], seg[k][2]); ctx.closePath(); ctx.fill(); } seg = []; };
    for (let i = 0; i < d.t.length; i++) { const t = d.t[i]; if (t > lim) break; const u = U[i], l = Lo[i]; if (u !== u || l !== l) { flush(); continue; } seg.push([e._X(t), Y(u), Y(l)]); }
    flush();
  }

  _label(a) { return `${a.name}${a.lagMs ? ` (lag ${a.lagMs} ms)` : ''}`; }

  /** What the indicators mark ON the price chart (spec.overlays; see indicators/base.py Overlay): shaded stretches where an output is above / below a level, and a
   *  triangle at the price of each upward / downward crossing. Derived here from the values the server already returned, so nothing can come from after the
   *  clock (points past it are dropped). a.overlay === false turns an indicator's marks off; a.ovl[i] overrides overlay i's level. */
  overlayLevel(a, i, ov) { return a.ovl && a.ovl[i] != null && Number.isFinite(+a.ovl[i]) ? +a.ovl[i] : ov.level; }
  drawOverlays(ctx) {
    const e = this.e, { L } = e, lim = this._lim(); this._bands = []; this._marks = [];
    ctx.save(); ctx.beginPath(); ctx.rect(0, 0, L.pw, L.ph); ctx.clip();
    const near = (e.view.x1 - e.view.x0) < 600000;                     // labels next to markers only when zoomed in (under 10 minutes in view)
    for (const a of this.active) {
      const ovs = (a.spec && a.spec.overlays) || []; if (a.overlay === false || !ovs.length) continue;
      const d = this.data.get(a.key); if (!d || !d.t.length) continue;
      ovs.forEach((ov, oi) => {
        const v = d.lines[ov.output]; if (!v) return;
        const lvl = this.overlayLevel(a, oi, ov), col = ov.color || ((a.outs.find((o) => o.key === ov.output) || a.outs[0]).color), text = `${a.name}: ${ov.label || ov.op}`;
        if (ov.op === 'above' || ov.op === 'below') {
          const hit = (i) => { const x = v[i]; return x === x && (ov.op === 'above' ? x > lvl : x < lvl); };
          ctx.fillStyle = rgba(col, 0.13);
          for (let i = 0; i < d.t.length; i++) {
            if (d.t[i] > lim) break; if (!hit(i)) continue;
            let k = i; while (k + 1 < d.t.length && d.t[k + 1] <= lim && hit(k + 1)) k++;
            const t0 = d.t[i], t1 = k + 1 < d.t.length && d.t[k + 1] <= lim ? d.t[k + 1] : d.t[k];
            const x0 = Math.max(0, e._X(t0)), x1 = Math.min(L.pw, e._X(t1));
            if (x1 > x0) { ctx.fillRect(x0, 0, x1 - x0, L.ph); ctx.fillStyle = rgba(col, 0.55); ctx.fillRect(x0, 0, 2, L.ph); ctx.fillStyle = rgba(col, 0.13); this._bands.push({ x0, x1, t0, t1, text, col }); }
            i = k;
          }
          return;
        }
        if (!d.px) return;
        const up = ov.op === 'up';
        for (let i = 1; i < d.t.length; i++) {
          if (d.t[i] > lim) break;
          const p = v[i - 1], c = v[i]; if (!(p === p && c === c) || !(up ? (p < lvl && c >= lvl) : (p > lvl && c <= lvl))) continue;
          const px = d.px[i]; if (px !== px) continue;
          const x = e._X(d.t[i]), y = e._Y(px); if (x < -6 || x > L.pw + 6 || y < -20 || y > L.ph + 20) continue;
          const dy = up ? 11 : -11;                                      // the triangle sits just below (up) / above (down) the print so it does not hide it
          ctx.fillStyle = col; ctx.strokeStyle = 'rgba(0,0,0,0.7)'; ctx.lineWidth = 1; ctx.beginPath();
          if (up) { ctx.moveTo(x, y + dy - 5); ctx.lineTo(x - 5, y + dy + 4); ctx.lineTo(x + 5, y + dy + 4); } else { ctx.moveTo(x, y + dy + 5); ctx.lineTo(x - 5, y + dy - 4); ctx.lineTo(x + 5, y + dy - 4); }
          ctx.closePath(); ctx.fill(); ctx.stroke();
          this._marks.push({ x, y: y + dy, t: d.t[i], px, text });
          if (near) { ctx.fillStyle = e.theme.text; ctx.textAlign = 'left'; ctx.textBaseline = 'middle'; ctx.font = e.theme.font; ctx.fillText(ov.label || ov.op, x + 8, y + dy); }
        }
      });
    }
    // a one-line key for the shaded stretches: the label at the start of each wide-enough band
    ctx.font = e.theme.font; ctx.textAlign = 'left'; ctx.textBaseline = 'top';
    const placed = [];                                                    // label boxes already drawn: a later label moves up rather than overprint
    for (const b of this._bands) if (b.x1 - b.x0 > 60) {
      const txt = b.text.split(': ')[1] || b.text, w = ctx.measureText(txt).width;
      let y = L.ph - 14; while (placed.some((q) => q.y === y && b.x0 + 5 < q.x1 && b.x0 + 5 + w > q.x0)) y -= 13;
      placed.push({ x0: b.x0 + 5, x1: b.x0 + 5 + w, y }); ctx.fillStyle = rgba(b.col, 0.95); ctx.fillText(txt, b.x0 + 5, y);
    }
    ctx.restore();
  }
  /** A volume profile (spec.profile; indicators/volume_profile.py): the distribution of volume over price as of the right edge of the view (the clock in Replay), drawn as bars
   *  growing leftward from the price axis (the top-volume bins brighter), a dashed line and a faint band through every high-volume node across the chart, and a solid line at the
   *  POC. The server computed it from rows stamped at or before that time only. params.show_profile / show_nodes / width_pct control it. */
  drawProfiles(ctx) {
    const e = this.e, { L } = e; this._prof = [];
    ctx.save(); ctx.beginPath(); ctx.rect(0, 0, L.pw, L.ph); ctx.clip(); ctx.font = e.theme.font; ctx.textBaseline = 'bottom'; ctx.textAlign = 'left';
    const taken = [];
    for (const a of this.active) {
      if (!(a.spec && a.spec.profile)) continue;
      const d = this.data.get(a.key), P = d && d.profile; if (!P || !P.vol || !P.vol.length) continue;
      const col = a.color || a.spec.color, prm = a.params || {}, W = Math.max(0.05, Math.min(0.7, (prm.width_pct ?? 22) / 100)) * L.pw;
      const maxV = Math.max(...P.vol); if (!(maxV > 0)) continue;
      if (prm.show_nodes !== false) {
        const nodes = P.nodes || [], big = Math.max(1, ...nodes.map((n) => n.vol));
        for (const nd of nodes) {                                           // every node a line + band, the heavier ones stronger
          const y0 = e._Y(nd.hi), y1 = e._Y(nd.lo), yc = e._Y(nd.price); if (y1 < 0 || y0 > L.ph) continue;
          const k = nd.vol / big;
          ctx.fillStyle = rgba(col, 0.04 + 0.07 * k); ctx.fillRect(0, y0, L.pw, Math.max(1, y1 - y0));
          ctx.strokeStyle = rgba(col, 0.22 + 0.4 * k); ctx.lineWidth = 1; ctx.setLineDash([4, 4]); ctx.beginPath(); ctx.moveTo(0, Math.round(yc) + 0.5); ctx.lineTo(L.pw, Math.round(yc) + 0.5); ctx.stroke(); ctx.setLineDash([]);
        }
        for (const nd of [...nodes].sort((p, q) => q.vol - p.vol).slice(0, 6)) {   // only the six heaviest are named, none on top of another
          const yc = e._Y(nd.price); if (yc < 8 || yc > L.ph || taken.some((y) => Math.abs(y - yc) < 13)) continue;
          taken.push(yc); ctx.fillStyle = rgba(col, 0.95); ctx.fillText(`HVN ${e._priceLabel(nd.price)}`, 6, yc - 2);
        }
      }
      if (prm.show_profile !== false) {
        for (let i = 0; i < P.vol.length; i++) {
          const v = P.vol[i]; if (!(v > 0)) continue;
          const y0 = e._Y(P.hi[i]), y1 = e._Y(P.lo[i]); if (y1 < 0 || y0 > L.ph) continue;
          const w = v / maxV * W;
          ctx.fillStyle = rgba(col, P.hvn[i] ? 0.6 : 0.26); ctx.fillRect(L.pw - w, y0, w, Math.max(1, y1 - y0 - (y1 - y0 > 3 ? 1 : 0)));
        }
        const ya = e._Y(P.hi[P.poc]), yb = e._Y(P.lo[P.poc]);
        ctx.strokeStyle = rgba(col, 0.95); ctx.lineWidth = 1.5; ctx.beginPath(); ctx.moveTo(L.pw - W, Math.round((ya + yb) / 2) + 0.5); ctx.lineTo(L.pw, Math.round((ya + yb) / 2) + 0.5); ctx.stroke();
        ctx.fillStyle = rgba(col, 0.95); ctx.textAlign = 'right'; ctx.fillText(`POC ${e._priceLabel(P.poc_price)}`, L.pw - 4, Math.min(L.ph, Math.max(12, (ya + yb) / 2 - 3))); ctx.textAlign = 'left';
        this._prof.push({ a, P, W, name: a.name });
      }
      const ypoc = e._Y(P.poc_price);                                   // the POC across the chart as well: a solid thin line
      ctx.strokeStyle = rgba(col, 0.55); ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(0, Math.round(ypoc) + 0.5); ctx.lineTo(L.pw - (prm.show_profile !== false ? W : 0), Math.round(ypoc) + 0.5); ctx.stroke();
    }
    ctx.restore();
  }
  profileHover(m) {
    const e = this.e;
    for (const q of this._prof || []) {
      if (m.x < e.L.pw - q.W || m.x > e.L.pw || m.y > e.L.ph) continue;
      const price = e._priceAt(m.y), P = q.P;
      let i = -1; for (let k = 0; k < P.vol.length; k++) if (price >= P.lo[k] && price < P.hi[k]) { i = k; break; }
      if (i < 0) continue;
      return `${q.name}  (profile as of ${e._stamp(P.as_of_ms, 0)} ET, ${P.span === 'session' ? 'session so far' : P.span === 'rth' ? 'regular hours so far' : 'last ' + P.span + ' min'})\n${e._priceLabel(P.lo[i])} - ${e._priceLabel(P.hi[i])}: ${fmt(P.vol[i])} shares (${(100 * P.vol[i] / P.total).toFixed(1)}% of ${fmt(P.total)})${P.hvn[i] ? '\nhigh-volume node (top ' + P.hvn_top + '% of bins)' : ''}${i === P.poc ? '\nPOC: the most-traded bin' : ''}`;
    }
    return null;
  }
  /** Tooltip of the overlay mark (or band) under the pointer, or null. */
  overlayHover(m) {
    const e = this.e;
    const pr = this.profileHover(m); if (pr) return pr;
    for (const k of this._marks || []) if (Math.hypot(k.x - m.x, k.y - m.y) < 8) return `${k.text}\n${e._stamp(k.t, 3)} ET   ${e._priceLabel(k.px)}`;
    if (m.y <= e.L.ph) for (const b of this._bands || []) if (m.x >= b.x0 && m.x <= b.x1) return `${b.text}\n${e._stamp(b.t0, 3)} -> ${e._stamp(b.t1, 3)} ET`;
    return null;
  }

  drawPrice(ctx) {
    const list = this.active.filter((a) => a.pane === 'price'); if (!list.length) return;
    const e = this.e, { L } = e, ref = this._refMs(), Y = (v) => e._Y(v);
    ctx.save(); ctx.beginPath(); ctx.rect(0, 0, L.pw, L.ph); ctx.clip();
    for (const a of list) for (const f of a.spec.fills || []) this._fill(ctx, a, f, Y, a.outs[0].color);
    for (const a of list) for (const o of a.outs) this._drawOut(ctx, a, o, Y, L.ph);
    ctx.font = e.theme.font; ctx.textBaseline = 'top'; ctx.textAlign = 'left';
    let ly = 40;                                                        // below the chart's own two-line header (ticker, date)
    for (const a of list) {
      ctx.fillStyle = a.outs[0].color; ctx.fillRect(6, ly + 3, 10, 3);
      const err = this.errors.get(a.key);
      let x = 22; ctx.fillStyle = e.theme.textStrong; ctx.fillText(this._label(a), x, ly); x += ctx.measureText(this._label(a)).width + 8;
      const bt = this._busyTag(a); if (bt) { ctx.fillStyle = 'rgba(224,158,76,1)'; ctx.fillText(bt, x, ly); x += ctx.measureText(bt).width + 10; }
      if (err) { ctx.fillStyle = '#d9645f'; ctx.fillText(`error: ${err}`, x, ly); }
      else for (const o of a.outs) {
        const v = this.valueAt(a, ref, o.key), txt = `${a.outs.length > 1 ? o.label + ' ' : ''}${v == null ? '–' : e._priceLabel(v)}`;
        ctx.fillStyle = a.outs.length > 1 ? o.color : e.theme.textStrong; ctx.fillText(txt, x, ly); x += ctx.measureText(txt).width + 10;
      }
      ly += 14;
    }
    ctx.restore();
  }

  /** Colour of a value in a heat map's palette: 'seq' (dark -> yellow) or 'div' (blue below 0, red above, dark at 0). -> [r, g, b]. */
  _heatColor(h, z) {
    const lerp = (A, B, t) => [0, 1, 2].map((i) => Math.round(A[i] + (B[i] - A[i]) * t));
    if (h.palette === 'div') {
      const mid = [28, 32, 44];
      return z < 0 ? lerp(mid, [74, 163, 255], Math.min(1, z / (h.vmin || -1))) : lerp(mid, [255, 106, 77], Math.min(1, z / (h.vmax || 1)));
    }
    const S = [[18, 16, 40], [59, 82, 139], [33, 145, 140], [94, 201, 98], [253, 231, 37]], t = Math.max(0, Math.min(1, (z - h.vmin) / ((h.vmax - h.vmin) || 1))) * (S.length - 1);
    const i = Math.min(S.length - 2, Math.floor(t));
    return lerp(S[i], S[i + 1], t - i);
  }
  _heatImage(h) {
    const c = document.createElement('canvas'); c.width = h.nt; c.height = h.nr;
    const g = c.getContext('2d'), im = g.createImageData(h.nt, h.nr), px = im.data;
    for (let i = 0; i < h.nt; i++) for (let r = 0; r < h.nr; r++) {
      const z = h.z[i * h.nr + r]; if (z !== z) continue;
      const [R, G, B] = this._heatColor(h, z), o = ((h.nr - 1 - r) * h.nt + i) * 4;       // narrow widths at the bottom
      px[o] = R; px[o + 1] = G; px[o + 2] = B; px[o + 3] = 255;
    }
    g.putImageData(im, 0, 0); return c;
  }
  /** One heat-map pane: the image (only the columns at or before the Replay clock), the width axis, and a Y function for 'scale'-style lines. */
  _drawHeat(ctx, a, s, top, floor) {
    const e = this.e, { L, theme: T } = e, d = this.data.get(a.key), sp = a.spec.heatmap, h = d && d.heat && d.heat[sp.key];
    const Y0 = (v) => floor;
    if (!h || !(h.nr > 1) || floor - top < 8) return Y0;
    if (!h.img) h.img = this._heatImage(h);
    const lim = this._lim(); let n = h.nt; while (n > 0 && d.t[n - 1] > lim) n--;
    const dt = h.nt > 1 ? d.t[1] - d.t[0] : 1;
    if (n > 0) {
      const x0 = e._X(d.t[0] - dt / 2), x1 = e._X(d.t[n - 1] + dt / 2);
      ctx.save(); ctx.imageSmoothingEnabled = false; ctx.globalAlpha = 0.95;
      ctx.drawImage(h.img, 0, 0, n, h.nr, x0, top, Math.max(1, x1 - x0), floor - top); ctx.restore();
    }
    const a0 = Math.log(h.axis[0]), aN = Math.log(h.axis[h.nr - 1]);
    const Y = (v) => (v > 0 ? floor - ((((Math.log(v) - a0) / (aN - a0)) * (h.nr - 1) + 0.5) / h.nr) * (floor - top) : NaN);
    ctx.font = T.font; ctx.textAlign = 'right'; ctx.textBaseline = 'middle'; ctx.lineWidth = 1;
    for (const v of [0.5, 1, 2, 5, 10, 30, 60, 120, 300, 600, 1800, 3600]) {
      if (v < h.axis[0] * 0.999 || v > h.axis[h.nr - 1] * 1.001) continue;
      const y = Math.round(Y(v)) + 0.5; if (!(y >= top && y <= floor)) continue;
      ctx.strokeStyle = 'rgba(207,210,213,0.14)'; ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(L.pw, y); ctx.stroke();
      ctx.fillStyle = T.text; ctx.fillText(v >= 60 ? `${v / 60}m` : `${v}s`, L.pw - 4, y);
    }
    return Y;
  }

  drawSubs(ctx) {
    const e = this.e, { L, theme: T } = e, lim = this._lim();
    for (const s of L.subs || []) {
      const a = s.ind, d = this.data.get(a.key), sp = a.spec || {};
      ctx.save(); ctx.beginPath(); ctx.rect(0, s.y, L.pw, s.h); ctx.clip();
      ctx.fillStyle = 'rgba(238,240,243,0.025)'; ctx.fillRect(0, s.y, L.pw, s.h);
      let lo = Infinity, hi = -Infinity;
      if (sp.y_range) { [lo, hi] = sp.y_range; }
      else if (d) {
        for (const o of a.outs) { const v = d.lines[o.key]; if (!v) continue; for (let i = 0; i < d.t.length; i++) { const t = d.t[i]; if (t < e.view.x0 || t > e.view.x1 || t > lim) continue; const y = v[i]; if (y === y) { if (y < lo) lo = y; if (y > hi) hi = y; } } }
        for (const lv of sp.levels || []) { if (lo <= hi) { lo = Math.min(lo, lv); hi = Math.max(hi, lv); } }
      }
      if (lo > hi) { lo = 0; hi = 1; }
      const zero = sp.zero_based === true || (sp.zero_based == null && lo > 0 && lo < hi * 0.5);
      if (zero && lo > 0) lo = 0;
      if (hi === lo) hi = lo + 1;
      const pad = sp.y_range ? 0 : (hi - lo) * 0.08, top = s.y + 14, floor = s.y + s.h - 3, Y = (v) => floor - ((v - lo) / (hi + pad - lo)) * (floor - top);
      const hm = sp.heatmap || null;
      if (hm) {                                                      // a heat-map pane: the colour map, then the other outputs as lines over it
        const Yh = this._drawHeat(ctx, a, s, top, floor);
        for (const o of a.outs) if (o.key !== hm.key) this._drawOut(ctx, a, { ...o, color: o.style === 'scale' ? '#eef0f3' : o.color, style: o.style === 'scale' ? 'line' : o.style }, Yh, floor);
      } else if (floor - top >= 3) {                                // a pane squeezed to its legend strip draws no plot
        ctx.strokeStyle = T.grid; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(0, Math.round(floor) + 0.5); ctx.lineTo(L.pw, Math.round(floor) + 0.5); ctx.stroke();
        ctx.setLineDash([3, 4]); ctx.strokeStyle = 'rgba(171,174,179,0.35)';
        const lvls = (sp.levels || []).map((lv) => [lv, Math.round(Y(lv)) + 0.5]).filter(([, y]) => y >= top - 1 && y <= floor);
        const roomy = lvls.every(([, y], i) => i === 0 || Math.abs(y - lvls[i - 1][1]) >= 12);      // labels only when they do not touch
        for (const [lv, y] of lvls) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(L.pw, y); ctx.stroke(); if (roomy) { ctx.fillStyle = T.text; ctx.textAlign = 'left'; ctx.textBaseline = 'bottom'; ctx.fillText(fmt(lv), L.pw - 30, y - 1); } }
        ctx.setLineDash([]);
        for (const f of sp.fills || []) this._fill(ctx, a, f, Y, a.outs[0].color);
        const zeroY = Math.min(floor, Math.max(top, Y(Math.max(lo, 0))));
        for (const o of a.outs) this._drawOut(ctx, a, o, Y, zeroY);
      }
      const ref = this._refMs(), err = this.errors.get(a.key);
      ctx.font = T.font; ctx.textBaseline = 'top'; ctx.textAlign = 'left'; ctx.fillStyle = a.outs[0].color;
      let x = 6; ctx.fillText(this._label(a), x, s.y + 2); x += ctx.measureText(this._label(a)).width + 10;
      const bt = this._busyTag(a); if (bt) { ctx.fillStyle = 'rgba(224,158,76,1)'; ctx.fillText(bt, x, s.y + 2); x += ctx.measureText(bt).width + 10; }
      if (err) { ctx.fillStyle = '#d9645f'; ctx.fillText(`error: ${err}`, x, s.y + 2); }
      else for (const o of a.outs) {
        if (hm && o.key === hm.key) continue;
        const v = this.valueAt(a, ref, o.key), txt = `${a.outs.length > 1 ? o.label + ' ' : ''}${v == null ? '–' : fmt(v)}${a.outs.length > 1 ? '' : ' ' + a.unit}`;
        ctx.fillStyle = a.outs.length > 1 ? o.color : T.textStrong; ctx.fillText(txt, x, s.y + 2); x += ctx.measureText(txt).width + 10;
      }
      if (L.hiddenSubs && s === L.subs[L.subs.length - 1]) { ctx.fillStyle = '#e19365'; ctx.textAlign = 'left'; ctx.fillText(`+${L.hiddenSubs} more hidden: not enough height`, x, s.y + 2); }
      if (hm) {
        const dh = this.data.get(a.key), hh = dh && dh.heat && dh.heat[hm.key];
        ctx.fillStyle = T.text; ctx.textAlign = 'right'; ctx.fillText(hh ? `${hh.label}  ${fmt(hh.vmin)} … ${fmt(hh.vmax)}` : '', L.pw - 6, s.y + 2);
      } else { ctx.fillStyle = T.text; ctx.textAlign = 'right'; ctx.fillText(sp.y_range ? `${fmt(lo)} – ${fmt(hi)}` : `max ${fmt(hi)}`, L.pw - 6, s.y + 2); }
      ctx.restore();
    }
  }

  // ------------------------------------------------------------------ backtest trades (the Backtest panel hands them over; the chart only draws them)
  /** `list`: the trades of /api/backtest/event ({i, entry_t, entry_px, exit_t, exit_px, mark_px, status, exit_reason, hold_s, net_bp, gross_bp, net_stack_bp, net_cents, pnl_usd, shares, mfe_bp, mae_bp...}); `label`: one line saying what it is. */
  setTrades(list, label = '') { this.trades = list || []; this.tradesLabel = label; this.tradeFocus = null; this.e.invalidate(); }
  focusTrade(i) { this.tradeFocus = i == null ? null : i; this.e.invalidate(); }
  /** Where a trade stands: closed (its exit, unless Replay's clock has not reached it) or open (marked at the clock). Nothing is ever drawn past the Replay clock. */
  _tradeEnd(tr) {
    const e = this.e, rp = e.replay && e.clockMs != null;
    if (tr.exit_t != null && (!rp || tr.exit_t <= e.clockMs)) return { t: tr.exit_t, px: tr.exit_px, open: false };
    return { t: rp ? Math.min(e.clockMs, tr.exit_t ?? e.clockMs) : (tr.exit_t ?? tr.entry_t), px: tr.mark_px ?? tr.exit_px ?? tr.entry_px, open: true };
  }
  _tradeText(tr, end) {
    const e = this.e, f = (v, d = 1) => (v == null ? '' : `${v >= 0 ? '+' : ''}${v.toFixed(d)}`), usd = (v) => `${v >= 0 ? '+' : '-'}$${Math.abs(v).toFixed(2)}`, pc = (v) => `${Math.round(100 * v)}%`;
    const bp = end.open ? (end.px / tr.entry_px - 1) * 1e4 : tr.net_bp;
    const lim = tr.order === 'limit', maker = lim && tr.entry_liquidity === 'maker';
    const how = !lim ? '(ask)' : maker ? `(resting buy, ${tr.limit_fill || 'through'} fills)` : '(limit marketable on arrival: bought at the ask)';
    let lines = `TRADE ${tr.i}  ${end.open ? 'OPEN (marked at the bid)' : `closed: ${tr.exit_reason}`}
bought ${e._stamp(tr.entry_t, 3)} ET  ${e._priceLabel(tr.entry_px)} ${how}  ×${tr.shares}`;
    if (maker) {
      const done = tr.entry_done_t == null ? 'still working at the clock' : tr.fill_frac >= 1 - 1e-9 ? `full size by ${e._stamp(tr.entry_done_t, 1)}` : `${pc(tr.fill_frac)} of ${tr.shares_req} filled, rest cancelled ${e._stamp(tr.entry_done_t, 1)}`;
      lines += `
  posted ${e._stamp(tr.t_send, 1)} at ${e._priceLabel(tr.limit_px)}, live to ${e._stamp(tr.limit_t_end, 1)} · ${done}`;
    }
    let sold = end.open ? '' : ' (bid)';
    if (!end.open && tr.take_px != null && tr.exit_passive_frac != null) {
      if (tr.exit_passive_frac >= 1 - 1e-9) sold = ' (take-profit, resting sell filled)';
      else if (tr.exit_passive_frac > 1e-9) sold = ` (blend: ${pc(tr.exit_passive_frac)} at the take-profit ${e._priceLabel(tr.take_px)}, the rest at the bid ${e._priceLabel(tr.exit_taker_px)})`;
      else sold = ` (bid; the take-profit at ${e._priceLabel(tr.take_px)} never filled)`;
    }
    lines += `
${end.open ? 'marked' : 'sold  '} ${e._stamp(end.t, 3)} ET  ${e._priceLabel(end.px)}${sold}`;
    lines += `
net ${f(bp)} bp${end.open ? '' : `  (${f(tr.net_cents)} ¢)  gross ${f(tr.gross_bp)} bp  stack of record ${f(tr.net_stack_bp)} bp`}${!end.open && tr.fees_bp ? `
fees ${f(-tr.fees_bp)} bp (${f(-tr.fees_cents, 2)} ¢/share), inside net` : ''}`;
    lines += `
held ${((end.t - tr.entry_t) / 1000).toFixed(1)} s${end.open ? '' : `   P&L ${usd(tr.pnl_usd)}`}   MFE ${f(tr.mfe_bp, 0)} / MAE ${f(tr.mae_bp, 0)} bp${tr.spans_halt ? '\nspans a trading halt' : ''}`;
    return lines;
  }
  /** The resting orders of a trade as dashed price levels: the buy limit from when it reached the market to when it filled in full or was cancelled, and the
   * take-profit sell from when it was posted to the exit. Clipped to the Replay clock. Unfilled postings are not trades and are not drawn (the panel counts them). */
  _drawResting(ctx, tr, end, rp) {
    const e = this.e, { L } = e, cut = (t) => (rp ? Math.min(t, e.clockMs) : t);
    const level = (px, t0, t1, col, lbl) => {
      if (px == null || t0 == null || t1 == null || t1 < t0) return;
      const y = e._Y(px), xa = Math.max(0, e._X(t0)), xb = Math.min(L.pw, e._X(t1));
      if (xb < xa || y < 0 || y > L.ph) return;
      ctx.strokeStyle = col; ctx.lineWidth = 1.25; ctx.setLineDash([5, 3]);
      ctx.beginPath(); ctx.moveTo(xa, Math.round(y) + 0.5); ctx.lineTo(Math.max(xb, xa + 3), Math.round(y) + 0.5); ctx.stroke(); ctx.setLineDash([]);
      if (xb - xa > 40) { ctx.fillStyle = col; ctx.textAlign = 'left'; ctx.textBaseline = 'bottom'; ctx.fillText(lbl, xa + 3, y - 2); }
    };
    ctx.save(); ctx.font = e.theme.font;
    if (tr.order === 'limit' && tr.entry_liquidity === 'maker') {
      const t1 = cut(tr.entry_done_t ?? tr.limit_t_end);
      level(tr.limit_px, tr.t_send, t1, '#6aaec6', tr.fill_frac != null && tr.fill_frac < 1 - 1e-9 ? `buy ${Math.round(100 * tr.fill_frac)}%` : 'buy');
    }
    if (tr.take_px != null) {
      const t0 = tr.entry_done_t ?? tr.entry_t;
      const t1 = cut(end.open ? end.t : (tr.exit_t ?? end.t));
      const pf = tr.exit_passive_frac;
      level(tr.take_px, t0, t1, '#3da57f', pf == null ? 'take' : pf >= 1 - 1e-9 ? 'take ✓' : pf > 1e-9 ? `take ${Math.round(100 * pf)}%` : 'take ✗');
    }
    ctx.restore();
  }
  drawTrades(ctx) {
    const e = this.e, { L } = e, rp = e.replay && e.clockMs != null;
    this._tmarks = []; this._tbands = [];
    if (!this.trades.length) return;
    ctx.save(); ctx.lineWidth = 1.5;
    const seen = [];
    for (const tr of this.trades) {
      if (rp && tr.entry_t > e.clockMs) continue;
      const end = this._tradeEnd(tr), x0 = e._X(tr.entry_t), x1 = e._X(end.t);
      if (x1 < -12 || x0 > L.pw + 12) continue;
      const pnl = end.px / tr.entry_px - 1, col = end.open ? '#c9a04e' : pnl > 0 ? '#3da57f' : '#d9645f', foc = this.tradeFocus === tr.i;
      const bx0 = Math.max(0, x0), bx1 = Math.min(L.pw, Math.max(x1, x0 + 2));
      ctx.fillStyle = rgba(col, foc ? 0.2 : 0.085); ctx.fillRect(bx0, 0, Math.max(1, bx1 - bx0), L.ph);
      this._tbands.push({ x0: bx0, x1: bx1, tr, end });
      if (tr.order === 'limit' || tr.take_px != null) this._drawResting(ctx, tr, end, rp);
      const ye = e._Y(tr.entry_px), yx = e._Y(end.px);
      ctx.strokeStyle = col; ctx.setLineDash(end.open ? [4, 3] : []); ctx.lineWidth = foc ? 2.5 : 1.5;
      ctx.beginPath(); ctx.moveTo(x0, ye); ctx.lineTo(x1, yx); ctx.stroke(); ctx.setLineDash([]);
      ctx.strokeStyle = 'rgba(0,0,0,0.75)'; ctx.lineWidth = 1;
      if (x0 >= -6 && x0 <= L.pw + 6) { ctx.fillStyle = '#6aaec6'; ctx.beginPath(); ctx.moveTo(x0, ye - 9); ctx.lineTo(x0 - 6, ye + 2); ctx.lineTo(x0 + 6, ye + 2); ctx.closePath(); ctx.fill(); ctx.stroke(); this._tmarks.push({ x: x0, y: ye - 3, tr, end }); }
      if (x1 >= -6 && x1 <= L.pw + 6) {
        ctx.beginPath(); ctx.moveTo(x1, yx + 9); ctx.lineTo(x1 - 6, yx - 2); ctx.lineTo(x1 + 6, yx - 2); ctx.closePath();
        if (end.open) { ctx.strokeStyle = col; ctx.stroke(); } else { ctx.fillStyle = col; ctx.fill(); ctx.stroke(); }
        this._tmarks.push({ x: x1, y: yx + 3, tr, end });
      }
      seen.push(tr);
    }
    if (this.tradesLabel) {
      ctx.font = e.theme.font; ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic';
      const t = `backtest: ${this.tradesLabel}${rp ? '  (up to the clock)' : ''}  ·  ${seen.length} trade${seen.length === 1 ? '' : 's'} shown`, w = ctx.measureText(t).width + 10;
      ctx.fillStyle = 'rgba(23,24,25,0.82)'; ctx.fillRect(6, L.ph - 22, w, 16); ctx.fillStyle = '#6aaec6'; ctx.fillText(t, 11, L.ph - 10);
    }
    ctx.restore();
  }
  /** Tooltip of the trade mark (or holding band) under the pointer, or null. */
  tradeHover(m) {
    for (const k of this._tmarks || []) if (Math.hypot(k.x - m.x, k.y - m.y) < 10) return this._tradeText(k.tr, k.end);
    if (m.y <= this.e.L.ph) for (const b of this._tbands || []) if (m.x >= b.x0 && m.x <= b.x1) return this._tradeText(b.tr, b.end);
    return null;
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
          ctx.fillStyle = 'rgba(17,18,19,0.85)'; ctx.fillRect(bx, y - 9, w, 18); ctx.strokeRect(bx + 0.5, y - 8.5, w - 1, 17);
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
    const a = this.hit(m.x, m.y); if (!a) return this.tradeHover(m) || this.overlayHover(m);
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

function fmt(v) { if (Number.isInteger(v)) return String(v); const a = Math.abs(v); return a >= 1000 ? v.toFixed(0) : a >= 100 ? v.toFixed(1) : a >= 1 ? v.toFixed(2) : v.toFixed(3); }
