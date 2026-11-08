"""One-off patch (kept as history): replay clock + quote age in static/engine/chart.js. Every replacement must match once."""
from pathlib import Path

p = Path(__file__).resolve().parents[1] / "static" / "engine" / "chart.js"
s = p.read_text(encoding="utf-8")


def rep(old, new, count=1):
    global s
    n = s.count(old)
    assert n == count, f"expected {count} match(es), found {n}: {old[:70]!r}"
    s = s.replace(old, new)


# ---- config / state
rep("rawPerPx: 50, rawBudget: null, spread: false, spreadUnit: 'bps', ...(opts.cfg || {}) };",
    "rawPerPx: 50, rawBudget: null, spread: false, spreadUnit: 'bps', quoteAge: { warnS: 1, badS: 10 }, ...(opts.cfg || {}) };")
rep("    this.clockMs = null; this.replay = false;\n",
    "    this.clockMs = null; this.replay = false; this.follow = true; this.clockQuote = null; this._hoverQ = null; this._hoverQAt = 0;\n")

# ---- _ensureData rewritten (replay-aware, adaptive spacing)
a = s.index("  _ensureData() {")
b = s.index("  // ------------------------------------------------------------------ layout / mapping")
s = s[:a] + '''  _ensureData() {
    if (!this.meta) return;
    const { x0, x1 } = this.view, span = x1 - x0, pxPerMs = this._pw() / span;
    const rp = this.replay && this.clockMs != null, lim = rp ? this.clockMs : Infinity;
    const need0 = Math.max(0, x0), need1 = Math.min(this.dayMs, x1, lim);       // replay: never ask for anything past the clock
    const now = performance.now();
    const list = [...this._active(), ...(this.cfg.quotes ? [this.quotes] : [])];
    const refetchCoarse = (src) => src.fetch({ t0: 0, t1: this.dayMs, nbins: 3000 }, 'coarse').then(d => { if (d) { src.coarse = d; this.invalidate(); } }).catch(e => console.error(e));
    for (const src of list) {
      const c = src.coarse, gap = Math.max(60, 2 * src.lastFetchMs);            // adaptive spacing: never queue faster than the server answers
      if (c && c.hdr.mode === 'raw' && c.hdr.n_in_view === c.hdr.n) {          // the whole (clipped) session is one raw buffer
        src.detail = null;
        if (!(c.hdr.t1_ms >= Math.min(this.dayMs, lim) - 1e-6)) {              // replay: the clock has moved past what it holds
          if (now >= (src._next || 0)) { src._next = now + gap; refetchCoarse(src); } else this._scheduleFetch(src._next - now);
        }
        continue;
      }
      if (need1 < need0) continue;                                              // the whole view lies after the clock
      const d = src.detail;
      let ok = d && d.hdr.t0_ms <= need0 + 1e-6 && d.hdr.t1_ms >= need1 - 1e-6;
      if (ok && d.hdr.mode !== 'raw' && this._tainted(d)) ok = false;           // aggregate fetched at a later clock than now (stepped back)
      if (ok && src.kind !== 'bars' && d.hdr.mode === 'agg') ok = d.hdr.bin_ms * pxPerMs <= 2.0;
      if (ok && src.kind === 'bars') ok = d.hdr.seconds === this.cfg.barSeconds && (d.hdr.effective_seconds === d.hdr.seconds || span / (1000 * d.hdr.seconds) > 6000);
      if (!ok) {
        if (now < (src._next || 0)) this._scheduleFetch(src._next - now);
        else {
          src._next = now + gap;
          const p = { t0: need0, t1: need1, margin: 1.0, nbins: Math.ceil(this._pw() * 1.5 * 3) };
          if (src.kind === 'bars') p.seconds = this.cfg.barSeconds;
          src.fetch(p).then(d2 => { if (d2) { src.detail = d2; this.invalidate(); } }).catch(e => console.error(e));
        }
      }
      // the overview is only used where detail is missing; refresh it in replay when it is stale or from a later clock
      if (rp && c && (this._tainted(c) || c.hdr.t1_ms < lim - 2000) && now >= (src._cnext || 0)) { src._cnext = now + 500; refetchCoarse(src); }
    }
  }

  // ------------------------------------------------------------------ replay clock
  /** Replay mode: every response is clipped at the clock on the server BEFORE aggregation; drawing clips again here. */
  setReplay(on) {
    if (on === this.replay) return;
    this.replay = on;
    for (const x of [this.trades, this.bars, this.quotes]) x.reset();           // buffers from the other mode must never be reused
    this.cfg.autoY = true; this.hover = null; this.tip.style.display = 'none';
    this.invalidate();
    if (this.meta) this._fetchCoarse().then(() => { this.invalidate(); this._scheduleFetch(0); });
  }

  setClock(ms, { jump = false } = {}) {
    const back = this.clockMs != null && ms < this.clockMs;
    this.clockMs = ms;
    if (this.replay && this.follow) this._followClock();
    if (this.replay) this._scheduleFetch(back || jump ? 0 : 60);
    this.invalidate();
  }

  _followClock() {
    const v = this.view, span = v.x1 - v.x0;
    if (this.clockMs > v.x0 + span * 0.92 || this.clockMs < v.x0) { v.x0 = this.clockMs - span * 0.8; v.x1 = v.x0 + span; this._clampView(); }
  }

  /** An aggregate fetched at a later clock than the current one (the user stepped back) may hold future prints in
   *  the bin that straddles the clock; such bins are not drawn and the buffer is refetched. Hindsight buffers have no clock. */
  _tainted(buf) {
    return this.replay && this.clockMs != null && !(buf.hdr.clock_ms != null && buf.hdr.clock_ms <= this.clockMs + 1e-9);
  }

  /** Markers as the clock sees them: in replay a future crossing / close / gap end must not be drawn. */
  _visibleMarkers() {
    if (!(this.replay && this.clockMs != null)) return this.markers;
    const c = this.clockMs, out = [];
    for (const m of this.markers) {
      if (m.t_ms > c) continue;
      if (m.kind === 'gap' && m.t_end_ms > c) { out.push({ ...m, t_end_ms: c, label: 'no prints', detail: 'a gap that is still open at the replay clock' }); continue; }
      out.push(m);
    }
    return out;
  }

  // ------------------------------------------------------------------ quote age
  _ageColor(ageMs) {
    const s = ageMs / 1000, q = this.cfg.quoteAge;
    return s < q.warnS ? '#2fbf8f' : s < q.badS ? '#e0a526' : '#ef5b57';
  }
  static fmtAge(ms) {
    if (ms == null || !isFinite(ms)) return '–';
    if (ms < 1000) return ms.toFixed(ms < 10 ? 2 : 0) + ' ms';
    const s = ms / 1000;
    return s < 60 ? s.toFixed(2) + ' s' : `${Math.floor(s / 60)}m ${String(Math.floor(s % 60)).padStart(2, '0')}s`;
  }
  /** Prevailing quote at `ms` from the resident raw quote buffer; undefined when only aggregates are resident. */
  _quoteLocal(ms) {
    for (const sg of this._segments(this.quotes)) {
      if (ms < sg.a || ms > sg.b || sg.buf.hdr.mode !== 'raw' || sg.buf.hdr.n === 0) continue;
      const A = sg.buf.a, i = lowerBound(A.t, ms + 1e-9) - 1;
      if (i < 0) return null;
      const bid = A.bid[i], ask = A.ask[i];
      return { bid, ask, bsz: A.bsz[i], asz: A.asz[i], bex: A.bex[i], aex: A.aex[i], ageMs: ms - A.t[i], valid: bid > 0 && ask >= bid };
    }
    return undefined;
  }
  _requestHoverQuote(ms) {                                                     // aggregated view: ask the server, throttled
    const now = performance.now();
    if (now - this._hoverQAt < 120 || !this.meta) return;
    this._hoverQAt = now;
    fetch(`/api/quote?ticker=${this.meta.ticker}&date=${this.meta.date}&t=${ms}`).then(r => r.json()).then(j => {
      if (j.quote) { this._hoverQ = { q: { ...j.quote, ageMs: j.quote.age_ms }, ms }; this.invalidate(); }
    }).catch(() => {});
  }
  _drawQuoteHud(ctx) {
    const { L, theme: T } = this, m = this.mouse;
    let ref = null, src = '';
    if (m && m.x <= L.pw && m.y <= L.bottom) { ref = this._msAt(m.x); src = 'cursor'; }
    else if (this.clockMs != null) { ref = this.clockMs; src = 'clock'; }
    if (ref == null || ref < 0 || (this.replay && this.clockMs != null && ref > this.clockMs)) return;
    let q = this._quoteLocal(ref);
    if (q === undefined) {
      if (src === 'clock') q = this.clockQuote ? { ...this.clockQuote, ageMs: this.clockQuote.age_ms } : null;
      else { this._requestHoverQuote(ref); q = this._hoverQ && Math.abs(this._hoverQ.ms - ref) < Math.max(1000, (this.view.x1 - this.view.x0) / 20) ? this._hoverQ.q : null; }
    }
    ctx.font = T.font; ctx.textBaseline = 'middle'; ctx.textAlign = 'right';
    const age = q ? ChartEngine.fmtAge(q.ageMs) : '–';
    const txt = q ? `quote @${src}  ${fmtPrice(q.bid)} × ${fmtPrice(q.ask)}  (${q.bsz}×${q.asz})${q.valid ? '' : '  [invalid]'}   age ${age}` : `quote @${src}  none yet`;
    const w = ctx.measureText(txt).width + 16, x = L.pw - 8, y = 10;
    ctx.fillStyle = '#10141dd9'; ctx.fillRect(x - w, y - 9, w, 20);
    ctx.fillStyle = q ? this._ageColor(q.ageMs) : T.text; ctx.fillRect(x - w, y - 9, 3, 20);       // age colour bar: green fresh, amber, red stale
    ctx.fillStyle = T.textStrong; ctx.fillText(txt, x - 6, y + 1);
  }

''' + s[b:]

# ---- segments: clamp the right edge at the clock in replay
rep("""    const { x0, x1 } = this.view, c = src.coarse, d = src.detail;
    if (!c && !d) return [];""", """    const x0 = this.view.x0, c = src.coarse, d = src.detail;
    let x1 = this.view.x1;
    if (this.replay && this.clockMs != null) x1 = Math.min(x1, this.clockMs);      // nothing right of the clock is ever drawn or scaled
    if (!c && !d) return [];
    if (x1 <= x0) return [];""")

# ---- aggregate loops: skip tainted straddling bins
rep("""        const w = h.bin_ms || h.bar_ms, idx = A.bin || A.bar, L = A.lo || A.l, H = A.hi || A.h;""",
    """        const w = h.bin_ms || h.bar_ms, idx = A.bin || A.bar, L = A.lo || A.l, H = A.hi || A.h, tn = this._tainted(buf);""")
rep("""        for (let i = i0; i < i1; i++) { if (L[i] < lo) lo = L[i]; if (H[i] > hi) hi = H[i]; }""",
    """        for (let i = i0; i < i1; i++) { if (tn && (idx[i] + 1) * w > this.clockMs) continue; if (L[i] < lo) lo = L[i]; if (H[i] > hi) hi = H[i]; }""")
rep("""        const w = h.bin_ms, i0 = lowerBound(A.bin, Math.floor(a / w) - 1), i1 = lowerBound(A.bin, Math.ceil(b / w) + 1);
        const wpx""", """        const w = h.bin_ms, i0 = lowerBound(A.bin, Math.floor(a / w) - 1), i1 = lowerBound(A.bin, Math.ceil(b / w) + 1), tn = this._tainted(buf);
        const wpx""")
rep("""          const xs = A.bin[i] * w; if (xs + w < a || xs > b) continue;""",
    """          const xs = A.bin[i] * w; if (xs + w < a || xs > b || (tn && xs + w > this.clockMs)) continue;""")
rep("""      const w = h.bar_ms, i0 = lowerBound(A.bar, Math.floor(a / w) - 1), i1 = lowerBound(A.bar, Math.ceil(b / w) + 1);""",
    """      const w = h.bar_ms, i0 = lowerBound(A.bar, Math.floor(a / w) - 1), i1 = lowerBound(A.bar, Math.ceil(b / w) + 1), tn = this._tainted(buf);""")
rep("""        const xs = A.bar[i] * w; if (xs + w < a || xs > b) continue;""",
    """        const xs = A.bar[i] * w; if (xs + w < a || xs > b || (tn && xs + w > this.clockMs)) continue;""")
rep("""          const lo = conv(A.spr_lo[i], A.mid_last[i]), hi = conv(A.spr_hi[i], A.mid_last[i]);""",
    """          if (this._tainted(buf) && (A.bin[i] + 1) * w > this.clockMs) continue;
          const lo = conv(A.spr_lo[i], A.mid_last[i]), hi = conv(A.spr_hi[i], A.mid_last[i]);""")
rep("""            const val = A[key][i]; if (!(val > 0)) { started = false; continue; }""",
    """            if (this._tainted(buf) && (A.bin[i] + 1) * w > this.clockMs) { started = false; continue; }
            const val = A[key][i]; if (!(val > 0)) { started = false; continue; }""")

# ---- markers: visible set + clock line in both modes
rep("    for (const m of this.markers) if (m.kind === 'gap') band(m.t_ms, m.t_end_ms, T.gap);",
    "    for (const m of this._visibleMarkers()) if (m.kind === 'gap') band(m.t_ms, m.t_end_ms, T.gap);")
rep("    for (const m of this.markers) {\n      if (m.kind === 'gap') continue;", "    for (const m of this._visibleMarkers()) {\n      if (m.kind === 'gap') continue;")
rep("    for (const m of this.markers) if (m.kind === 'gap') {\n      const x = this._X(m.t_ms)", "    for (const m of this._visibleMarkers()) if (m.kind === 'gap') {\n      const x = this._X(m.t_ms)")
rep("    for (const mk of this.markers) {      // marker tooltips", "    for (const mk of this._visibleMarkers()) {      // marker tooltips")
rep("""    if (this.clockMs != null && !this.replay) {
      const x = this._X(this.clockMs); ctx.strokeStyle = '#fff'; ctx.beginPath(); ctx.moveTo(x + 0.5, 0); ctx.lineTo(x + 0.5, L.ph); ctx.stroke();
    }""", """    if (this.clockMs != null) {
      const x = this._X(this.clockMs);
      ctx.strokeStyle = this.replay ? '#e0a526' : '#ffffff'; ctx.lineWidth = 1; ctx.setLineDash(this.replay ? [] : [4, 3]);
      ctx.beginPath(); ctx.moveTo(Math.round(x) + 0.5, 0); ctx.lineTo(Math.round(x) + 0.5, L.bottom); ctx.stroke(); ctx.setLineDash([]);
    }""")

# ---- overlay: HUD
rep("    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, L.W, L.H);\n    const m = this.mouse;",
    "    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, L.W, L.H);\n    this._drawQuoteHud(ctx);\n    const m = this.mouse;")

# ---- hover tooltip: quote age of the print, and the quote in force
rep("          const ns = toEpochNs(t, this.t0400);",
    """          const ns = toEpochNs(t, this.t0400);
          const qa = A.qage[best], ql = this._quoteLocal(t);
          const qline = (qa != null && !isNaN(qa) ? `\\nquote age ${ChartEngine.fmtAge(qa)}` : '\\nquote age –') +
            (ql ? `  (${fmtPrice(ql.bid)} × ${fmtPrice(ql.ask)}, ${ql.bsz}×${ql.asz})` : '');""")
rep("}\\n${side}\\nconditions", "}\\n${side}${qline}\\nconditions")

# ---- status
rep("      inflight: this.trades.inflight || this.bars.inflight || this.quotes.inflight,",
    "      inflight: this.trades.inflight || this.bars.inflight || this.quotes.inflight, replay: this.replay, clockMs: this.clockMs,")

p.write_text(s, encoding="utf-8")
print("chart.js patched")
