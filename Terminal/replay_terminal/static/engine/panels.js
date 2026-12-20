// Panels that follow the shared clock: quote box (with the quote-age meter), time-and-sales tape, scrub bar.
import { fmtClock, fmtNum, fmtPrice } from './format.js';
import { ChartEngine } from './chart.js';

const COL = { fresh: '#3da57f', aging: '#c9a04e', stale: '#d9645f', buy: '#3da57f', sell: '#d9645f', mid: '#93979c' };

/** Age -> {color, word}. Same thresholds the chart HUD uses (cfg.quoteAge). */
export function ageClass(ageMs, qa = { warnS: 1, badS: 10 }) {
  const s = ageMs / 1000;
  return s < qa.warnS ? { color: COL.fresh, word: 'fresh' } : s < qa.badS ? { color: COL.aging, word: 'aging' } : { color: COL.stale, word: 'stale' };
}

/** Polls /api/state at the clock, at most ~10 Hz, never with two requests in flight; the latest clock always wins.
 *  `fetcher(key, signal)` (optional) replaces the /api/state request: it resolves to what `onState` takes, or null to skip this round (the L2 panel's feed). */
export class StatePoller {
  constructor(getKey, onState, fetcher) { this.getKey = getKey; this.onState = onState; this.fetcher = fetcher || null; this.busy = false; this.dirty = false; this.last = 0; this.timer = null; this.ctrl = null; }
  poke(immediate = false) {
    if (this.timer) { this.dirty = true; return; }
    const wait = immediate ? 0 : Math.max(0, 100 - (performance.now() - this.last));
    this.timer = setTimeout(() => { this.timer = null; this._run(); }, wait);
  }
  async _run() {
    if (this.busy) { this.dirty = true; return; }
    const key = this.getKey(); if (!key) return;
    this.busy = true; this.last = performance.now();
    if (this.ctrl) this.ctrl.abort();
    this.ctrl = new AbortController();
    try {
      if (this.fetcher) { const d = await this.fetcher(key, this.ctrl.signal); if (d != null) this.onState(d, key); }
      else {
        const r = await fetch(`/api/state?ticker=${key.ticker}&date=${key.date}&clock=${key.clock}&n=${key.n || 40}`, { signal: this.ctrl.signal });
        if (r.ok) this.onState(await r.json(), key);
      }
    } catch (e) { if (e.name !== 'AbortError') console.error(e); }
    this.busy = false;
    if (this.dirty) { this.dirty = false; this.poke(); }
  }
  reset() { if (this.ctrl) this.ctrl.abort(); this.busy = false; }
}

export class QuotePanel {
  constructor(el, getPrior, qa) { this.el = el; this.getPrior = getPrior; this.qa = qa; this.render(null); }
  render(st) {
    const q = st && st.quote, last = st && st.last, prior = this.getPrior();
    if (!st) { this.el.innerHTML = '<div class="dim">Quote at the clock appears here.</div>'; return; }
    let html = '';
    if (q) {
      const a = ageClass(q.age_ms, this.qa);
      const logAge = Math.min(1, Math.log10(1 + q.age_ms / 1000) / Math.log10(61));      // 0..60 s on a log meter
      html += `<div class="qrow"><span class="lbl">BID</span><b class="bid">${fmtPrice(q.bid)}</b><span class="dim">× ${q.bsz} · ex ${q.bex}</span></div>
        <div class="qrow"><span class="lbl">ASK</span><b class="ask">${fmtPrice(q.ask)}</b><span class="dim">× ${q.asz} · ex ${q.aex}</span></div>
        <div class="qrow dim">${q.valid ? `spread ${fmtPrice(q.spread)} (${q.spread_bps.toFixed(1)} bps) · mid ${fmtPrice((q.bid + q.ask) / 2)}` : 'no valid two-sided quote'}${q.crossed ? ' · CROSSED' : ''}${q.locked ? ' · LOCKED' : ''}</div>
        <div class="age"><div class="agehead"><span>Quote age</span><b style="color:${a.color}">${ChartEngine.fmtAge(q.age_ms)} · ${a.word}</b></div>
          <div class="meter"><i style="width:${(logAge * 100).toFixed(1)}%;background:${a.color}"></i></div>
          <div class="dim small">since the last quote update (${fmtClock(q.ts_ms, 3)}); meter is log, full = 60 s</div></div>`;
    } else html += '<div class="qrow dim">No quote yet at the clock.</div>';
    if (last) {
      const pc = prior ? ` (${((last.price / prior - 1) * 100).toFixed(2)}% vs prior close)` : '';
      html += `<div class="qrow"><span class="lbl">LAST</span><b>${fmtPrice(last.price)}</b><span class="dim">${last.size} @ ${fmtClock(last.t_ms, 3)}${pc}</span></div>`;
    }
    html += `<div class="qrow dim">${st.n_prints.toLocaleString()} prints · ${fmtNum(st.volume, 0)} shares so far</div>`;
    this.el.innerHTML = html;
  }
}

export class TapePanel {
  constructor(el, condName, qa) { this.el = el; this.condName = condName; this.qa = qa; this.el.innerHTML = '<div class="dim pad">Tape at the clock appears here.</div>'; }
  render(st) {
    if (!st || !st.tape.length) { this.el.innerHTML = '<div class="dim pad">No prints yet at the clock.</div>'; return; }
    const rows = st.tape.map((t) => {
      const c = t.side === 1 ? COL.buy : t.side === -1 ? COL.sell : COL.mid;
      const qa = t.qage_ms == null ? '–' : ChartEngine.fmtAge(t.qage_ms), qc = t.qage_ms == null ? COL.mid : ageClass(t.qage_ms, this.qa).color;
      const codes = t.cond.map((k) => this.condName(k) ? `${k}` : k).join(',');
      return `<tr title="${t.cond.map((k) => `${k} ${this.condName(k) || '(unnamed)'}`).join('\n')}"><td>${fmtClock(t.t_ms, 3)}</td><td style="color:${c}">${fmtPrice(t.price)}</td><td>${t.size}</td><td>${t.exch}</td><td style="color:${qc}">${qa}</td><td class="dim">${codes}</td></tr>`;
    }).join('');
    this.el.innerHTML = `<table><thead><tr><th>time</th><th>price</th><th>size</th><th>ex</th><th>q age</th><th>cond</th></tr></thead><tbody>${rows}</tbody></table>`;
  }
}

/** Scrub bar: a profile of the session and the clock handle. In replay mode the profile stops at the clock. */
export class Scrub {
  constructor(canvas, engine, clock) {
    this.cv = canvas; this.engine = engine; this.clock = clock; this.drag = false;
    const pos = (e) => { const r = canvas.getBoundingClientRect(); return (e.clientX - r.left) / r.width; };
    canvas.addEventListener('pointerdown', (e) => { canvas.setPointerCapture(e.pointerId); this.drag = true; this._seek(pos(e)); });
    canvas.addEventListener('pointermove', (e) => { if (this.drag) this._seek(pos(e)); this._hoverX = e.clientX - canvas.getBoundingClientRect().left; this.draw(); });
    canvas.addEventListener('pointerup', () => { this.drag = false; });
    canvas.addEventListener('pointerleave', () => { this._hoverX = null; this.draw(); });
    new ResizeObserver(() => this.draw()).observe(canvas);
  }
  /** The bar spans the shared clock's range (so it works with no chart open, and starts at 16:00 yesterday when the day does);
   *  before the clock has a range, the chart's data. */
  domain() {
    const c = this.clock; if (Number.isFinite(c.lo) && Number.isFinite(c.hi) && c.hi > c.lo) return [c.lo, c.hi];
    const m = this.engine.meta; if (!m) return [0, 57600000]; const d = m.data_ms, r = d && d[1] > d[0] ? d : [0, m.day_ms];
    const st = this.engine.startMs; return st != null && st < r[0] ? [st, r[1]] : r;
  }
  _seek(f) { const [a, b] = this.domain(); this.clock.set(a + Math.min(1, Math.max(0, f)) * (b - a), { jump: true }); }
  draw() {
    const cv = this.cv, dpr = window.devicePixelRatio || 1, w = cv.clientWidth, h = cv.clientHeight;
    if (!w || !h) return;
    if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); }
    const ctx = cv.getContext('2d'); ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.fillStyle = '#111213'; ctx.fillRect(0, 0, w, h);
    const E = this.engine, m = E.meta;
    const [d0, d1] = this.domain(), X = (ms) => (ms - d0) / (d1 - d0) * w, clk = this.clock.t;
    const rp = E.replay && clk != null;
    if (d0 < 0) { ctx.fillStyle = 'rgba(238,240,243,0.045)'; ctx.fillRect(0, 0, X(0), h); ctx.fillStyle = '#35383d'; ctx.fillRect(Math.round(X(0)), 0, 1, h); }   // yesterday after its close
    if (m && m.rth_ms) { ctx.fillStyle = 'rgba(82,106,188,0.10)'; const xa = Math.max(0, X(0)); ctx.fillRect(xa, 0, Math.max(0, X(m.rth_ms[0]) - xa), h); ctx.fillStyle = 'rgba(196,139,74,0.09)'; ctx.fillRect(Math.min(w, X(m.rth_ms[1])), 0, w, h); }
    // profile from the whole-session buffer: closes per bin (agg) or prints (raw), decimated; stops at the clock in replay
    const src = E.cfg.mode === 'dots' ? E.trades : E.bars, c = src.coarse, pts = [];
    if (c && c.hdr.n) {
      const A = c.a;
      if (c.hdr.mode === 'raw') { const st = Math.max(1, Math.floor(A.t.length / 900)); for (let i = 0; i < A.t.length; i += st) pts.push([A.t[i], A.price[i]]); }
      else { const wb = c.hdr.bin_ms || c.hdr.bar_ms, idx = A.bin || A.bar, cl = A.last || A.c; for (let i = 0; i < idx.length; i++) pts.push([(idx[i] + 0.5) * wb, cl[i]]); }
    }
    const inDom = pts.filter((p) => p[0] >= d0 && p[0] <= d1);                       // the overview may hold other sessions: the scrub bar is one session
    const vis = rp ? inDom.filter((p) => p[0] <= clk) : inDom;
    if (vis.length > 1) {
      let lo = Infinity, hi = -Infinity; for (const p of vis) { if (p[1] < lo) lo = p[1]; if (p[1] > hi) hi = p[1]; }
      if (hi <= lo) hi = lo + 1e-6;
      ctx.strokeStyle = '#7689b1'; ctx.lineWidth = 1; ctx.beginPath();
      vis.forEach((p, i) => { const x = X(p[0]), y = h - 6 - (p[1] - lo) / (hi - lo) * (h - 14); i ? ctx.lineTo(x, y) : ctx.moveTo(x, y); }); ctx.stroke();
    }
    for (const mk of E._visibleMarkers()) {
      if (mk.kind === 'gap') continue;
      ctx.fillStyle = mk.kind === 'cross30' ? '#d4a64a' : '#a79bd8'; ctx.fillRect(X(mk.t_ms) - 0.5, 0, 1, 8);
    }
    if (rp) { ctx.fillStyle = 'rgba(0,0,0,0.0)'; }
    if (clk != null) {
      const x = X(clk); ctx.fillStyle = rp ? '#c9a04e' : '#eef0f3'; ctx.fillRect(x - 1, 0, 2, h);
      ctx.beginPath(); ctx.moveTo(x - 5, 0); ctx.lineTo(x + 5, 0); ctx.lineTo(x, 6); ctx.closePath(); ctx.fill();
    }
    ctx.font = '11px "Source Sans 3", Segoe UI, sans-serif'; ctx.fillStyle = '#8b8f94'; ctx.textBaseline = 'bottom';
    ctx.textAlign = 'left'; ctx.fillText(fmtClock(d0, 0), 4, h - 2); ctx.textAlign = 'right'; ctx.fillText(fmtClock(d1, 0), w - 4, h - 2);
    if (this._hoverX != null) { const ms = d0 + this._hoverX / w * (d1 - d0); ctx.textAlign = 'center'; ctx.fillStyle = '#d1d3d7'; ctx.fillText(fmtClock(ms, 0), Math.min(Math.max(this._hoverX, 30), w - 30), h - 2); }
  }
}
