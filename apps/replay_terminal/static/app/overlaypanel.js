// Overlay: every name on ONE chart as % change, so you can see which is leading and how they move together. Y is % from the
// prior close (or from the alert price); X is the time of day, or minutes since each name's own alert ("align").
// Metric 'dvol' draws DOLLAR volume instead (price x size, from the tick tracks): per-minute rate, or the cumulative line, plus a
// total line summing every name. Tick tracks only; Replay stops every line at the last completed second before the clock. Click a legend row or a line to open it.
import { fmtClock, linearTicks, logTicks } from '../engine/format.js';
import { App } from './store.js';
import { MarketPanel, columns, clockSec, colorOf, fmtPct, pctOf, watchControls, fmtUsd, DAY_S } from './crossmarket.js';

const LEG_W = 138, PAD_L = 46, PAD_B = 22, PAD_T = 8;

export class OverlayPanel extends MarketPanel {
  constructor() { super('overlay', 'Overlay'); Object.assign(this.state, { metric: 'pct', cum: false, total: true, yMode: 'prior', align: 'time', view: 'last', windowMin: 60, log: false, maxNames: 30 }); }
  settingsSchema() {
    return [
      { key: 'metric', label: 'Measure', type: 'select', options: [['pct', '% change'], ['dvol', 'dollar volume ($)']], default: 'pct' },
      { key: 'cum', label: '$ volume: cumulative line', type: 'bool', default: false },
      { key: 'total', label: '$ volume: total line (all names)', type: 'bool', default: true },
      { key: 'source', label: 'Names', type: 'select', options: [['alerts', 'alerts so far'], ['watch', 'watchlist']], default: 'alerts' },
      { key: 'inScopeOnly', label: 'In-scope events only', type: 'bool', default: true },
      { key: 'yMode', label: 'Y axis', type: 'select', options: [['prior', '% from prior close'], ['alert', '% from alert price']], default: 'prior' },
      { key: 'align', label: 'X axis', type: 'select', options: [['time', 'time of day'], ['alert', 'minutes since each alert']], default: 'time' },
      { key: 'view', label: 'Time window (time of day)', type: 'select', options: [['last', 'last N minutes (follows the clock)'], ['day', 'whole session 04:00-20:00']], default: 'last' },
      { key: 'windowMin', label: 'N minutes (also the horizon after the alert)', type: 'select', options: [[15, '15'], [30, '30'], [60, '60'], [120, '120'], [240, '240']], default: 60 },
      { key: 'log', label: 'Log scale (% mode: ln of 1+%; $ mode: log axis)', type: 'bool', default: false },
      { key: 'maxNames', label: 'Max lines', type: 'number', min: 2, max: 60, default: 30 },
    ];
  }
  toolbar(tools) {
    watchControls(this, tools);
    const mk = (key, opts, title) => { const sel = document.createElement('select'); sel.title = title; for (const [v, t] of opts) sel.add(new Option(t, v)); sel.value = this.state[key]; sel.onchange = () => this.setSetting(key, sel.value); this['_' + key] = sel; tools.appendChild(sel); };
    mk('metric', [['pct', '% change'], ['dvol', '$ volume']], 'what the lines show: % change, or dollar volume (price x size)');
    const tg = (key, text, title) => { const b = document.createElement('button'); b.textContent = text; b.title = title; b.onclick = () => this.setSetting(key, !this.state[key]); this['_' + key] = b; tools.appendChild(b); };
    tg('cum', 'Cumulative', '$ volume: draw the running total per name (since 04:00, or since each name alert when aligned on the alert)');
    tg('total', 'Σ Total', '$ volume: add a line summing every name');
    mk('yMode', [['prior', '% vs prior close'], ['alert', '% vs alert price']], 'what the lines are measured from');
    mk('align', [['time', 'time of day'], ['alert', 'since alert']], 'x axis: the clock, or minutes since each name alerted');
    this._sync();
  }
  _sync() {
    for (const k of ['metric', 'yMode', 'align']) if (this['_' + k]) this['_' + k].value = this.state[k];
    const dv = this.state.metric === 'dvol';
    for (const k of ['cum', 'total']) if (this['_' + k]) { this['_' + k].classList.toggle('on', !!this.state[k]); this['_' + k].style.display = dv ? '' : 'none'; }
    if (this._yMode) this._yMode.style.display = dv ? 'none' : '';
  }
  onSetting() { this._sync(); super.onSetting(); }

  /** Value of a name's price as the chosen % (null if it cannot be computed). */
  _val(r, p) {
    if (p == null) return null;
    const x = this.state.yMode === 'alert' ? (r.tau_price ? (p / r.tau_price - 1) * 100 : null) : pctOf(r, p);
    return x == null ? null : this.state.log ? Math.log(Math.max(1e-6, 1 + x / 100)) : x;
  }
  _fromU(u) { return this.state.log ? (Math.exp(u) - 1) * 100 : u; }
  /** Dollar-volume value of a column: per-minute rate, or the running total ($ since 04:00; since the alert when aligned on it). Null when not drawable. */
  _dv(d, c, base, relStart) {
    if (!(d.sc[c] > 0)) return null;
    if (this.state.cum) { if (relStart != null && relStart < 0) return null; return d.cd[c] - base; }
    return (d.dol[c] / d.sc[c]) * 60;
  }
  _dvU(v) { return v == null ? null : this.state.log ? (v > 0 ? Math.log10(v) : null) : v; }

  paint(ctx, W, H) {
    const s = this.state, ts = this.tracks(), { sec, ms } = clockSec(), rp = App.replay, cur = this.current();
    const padL = s.metric === 'dvol' ? 62 : PAD_L, plotX = padL, plotY = PAD_T, plotW = W - padL - LEG_W, plotH = H - PAD_T - PAD_B, cols = Math.max(2, Math.floor(plotW));
    const dv = s.metric === 'dvol';
    let uni = this.universe().filter((r) => ts.has(r.ticker) && (dv || (s.yMode === 'prior' ? r.prior_close_exact : r.tau_price)));
    if (s.align === 'alert') uni = uni.filter((r) => r.tau_ms != null);
    if (!uni.length) {
      ctx.fillStyle = '#586077'; ctx.font = '13px "Segoe UI", sans-serif'; ctx.textAlign = 'center';
      ctx.fillText(this.source() === 'watch' ? 'Watchlist is empty: type a ticker above, press ＋ in the event list, or All events.' : (rp ? 'No alert yet at this clock.' : 'No events match.'), W / 2, H / 2); return;
    }
    // rank by the live value, keep the strongest few lines
    const liveDv = (r) => { const base = s.align === 'alert' && s.cum ? ts.cumDol(r.ticker, Math.floor(r.tau_ms / 1000) - 1) : 0, now = ts.cumDol(r.ticker, sec); return s.cum ? now - base : (now - ts.cumDol(r.ticker, sec - 300)) / 5; };
    const live = new Map(uni.map((r) => [r.ticker, dv ? liveDv(r) : this._val(r, ts.price(r.ticker, sec))]));
    uni.sort((a, b) => (live.get(b.ticker) ?? -Infinity) - (live.get(a.ticker) ?? -Infinity));
    const shown = uni.slice(0, s.maxNames);
    // x domain in seconds since 04:00 (time) or seconds relative to each alert (alert)
    const hor = s.windowMin * 60;
    let a, b;
    if (s.align === 'alert') { a = -300; b = hor; } else if (s.view === 'day') { a = 0; b = DAY_S; } else { a = Math.max(0, Math.floor(ms / 1000) - hor); b = Math.max(a + 60, Math.floor(ms / 1000) + 1); }
    const series = [];
    let lo = Infinity, hi = -Infinity;
    const tot = dv && s.total ? new Float64Array(cols) : null, totN = tot ? new Uint16Array(cols) : null;     // total line: sum over EVERY name in the universe, not only the drawn ones
    const shownSet = new Set(shown.map((r) => r.ticker));
    for (const r of tot ? uni : shown) {
      const off = s.align === 'alert' ? Math.floor(r.tau_ms / 1000) : 0;
      const d = columns(ts, r.ticker, a + off, b + off, cols, rp ? sec : null);
      if (!d.any) continue;
      const base = dv && s.cum && s.align === 'alert' ? ts.cumDol(r.ticker, off - 1) : 0;
      const ys = new Float32Array(cols).fill(NaN), draw = shownSet.has(r.ticker);
      for (let c = 0; c < cols; c++) {
        if (dv) {
          const v = this._dv(d, c, base, s.align === 'alert' ? a + (c * (b - a)) / cols : null);
          if (v == null) continue;
          if (tot) { tot[c] += v; totN[c]++; }
          const u = this._dvU(v); if (u == null || !draw) continue;
          ys[c] = u; if (u < lo) lo = u; if (u > hi) hi = u;
        } else if (d.last[c] === d.last[c]) { const v = this._val(r, d.last[c]); if (v != null) { ys[c] = v; if (v < lo) lo = v; if (v > hi) hi = v; } }
      }
      if (draw) series.push({ r, ys });
    }
    let totalSeries = null;
    if (tot) {
      const ys = new Float32Array(cols).fill(NaN);
      for (let c = 0; c < cols; c++) if (totN[c]) { const u = this._dvU(tot[c]); if (u != null) { ys[c] = u; if (u < lo) lo = u; if (u > hi) hi = u; } }
      totalSeries = { r: { ticker: 'Σ all' }, ys, total: true, color: '#ffffff', n: uni.length };
    }
    if ((!series.length && !totalSeries) || !(hi >= lo)) { ctx.fillStyle = '#586077'; ctx.font = '13px "Segoe UI", sans-serif'; ctx.textAlign = 'center'; ctx.fillText('no prints in this window yet', W / 2, H / 2); return; }
    if (!(hi > lo)) { hi += 1; lo -= 1; }
    const pad = (hi - lo) * 0.06; lo -= pad; hi += pad;
    const Y = (u) => plotY + plotH - ((u - lo) / (hi - lo)) * plotH, X = (c) => plotX + (c + 0.5) * plotW / cols;
    // grid + axes
    ctx.font = '10px "Segoe UI", sans-serif'; ctx.textBaseline = 'middle'; ctx.textAlign = 'right';
    const loP = dv ? lo : this._fromU(lo), hiP = dv ? hi : this._fromU(hi);
    const ticks = dv ? (s.log ? logTicks(10 ** lo, 10 ** hi, plotH, 34) : linearTicks(lo, hi, plotH, 34)) : linearTicks(loP, hiP, plotH, 34);
    const tickU = (t) => (dv ? (s.log ? Math.log10(t) : t) : s.log ? Math.log(Math.max(1e-6, 1 + t / 100)) : t);
    ctx.strokeStyle = '#1a2030'; ctx.fillStyle = '#6f7b94'; ctx.lineWidth = 1; ctx.beginPath();
    for (const t of ticks) { const y = Math.round(Y(tickU(t))) + 0.5; if (y > plotY && y < plotY + plotH) { ctx.moveTo(plotX, y); ctx.lineTo(plotX + plotW, y); } }
    ctx.stroke();
    for (const t of ticks) { const y = Y(tickU(t)); if (y > plotY + 5 && y < plotY + plotH - 5) ctx.fillText(dv ? fmtUsd(t) : fmtPct(t), plotX - 4, y); }
    if (!dv && loP < 0 && hiP > 0) { const y = Math.round(Y(0)) + 0.5; ctx.strokeStyle = '#d7b13a'; ctx.setLineDash([4, 3]); ctx.beginPath(); ctx.moveTo(plotX, y); ctx.lineTo(plotX + plotW, y); ctx.stroke(); ctx.setLineDash([]); }
    ctx.textAlign = 'center'; ctx.textBaseline = 'top'; ctx.fillStyle = '#6f7b94';
    const nt = Math.max(2, Math.floor(plotW / 90));
    for (let i = 0; i <= nt; i++) {
      const frac = i / nt, secv = a + frac * (b - a), x = plotX + frac * plotW;
      ctx.fillText(s.align === 'alert' ? `${secv >= 0 ? '+' : ''}${Math.round(secv / 60)} min` : fmtClock(secv * 1000, -1), Math.min(Math.max(x, plotX + 14), plotX + plotW - 14), plotY + plotH + 5);
    }
    ctx.save(); ctx.beginPath(); ctx.rect(plotX, plotY, plotW, plotH); ctx.clip();
    for (const sr of series) {                                                                 // lines (selected name last, thicker)
      if (sr.r.ticker === cur) continue; this._line(ctx, sr, cols, X, Y, 1.2, 0.85);
    }
    const sel = series.find((x) => x.r.ticker === cur); if (sel) this._line(ctx, sel, cols, X, Y, 2.4, 1);
    if (totalSeries) { ctx.setLineDash([6, 3]); this._line(ctx, totalSeries, cols, X, Y, 2.2, 1); ctx.setLineDash([]); }
    if (s.align === 'alert') { const x0 = plotX + ((0 - a) / (b - a)) * plotW; ctx.strokeStyle = '#ffb300'; ctx.beginPath(); ctx.moveTo(Math.round(x0) + 0.5, plotY); ctx.lineTo(Math.round(x0) + 0.5, plotY + plotH); ctx.stroke(); }
    if (s.align === 'time' && s.view === 'day') { const xc = plotX + ((ms / 1000 - a) / (b - a)) * plotW; ctx.strokeStyle = rp ? '#e0a526' : '#ffffff'; ctx.setLineDash(rp ? [] : [3, 3]); ctx.beginPath(); ctx.moveTo(Math.round(xc) + 0.5, plotY); ctx.lineTo(Math.round(xc) + 0.5, plotY + plotH); ctx.stroke(); ctx.setLineDash([]); }
    ctx.restore();
    // legend: sorted by the live value, one row per line
    const lx = W - LEG_W + 6, rowH = Math.min(15, Math.max(11, (H - 10) / Math.max(1, series.length)));
    ctx.textAlign = 'left'; ctx.textBaseline = 'middle'; ctx.font = '11px Consolas, monospace';
    series.sort((p, q) => (live.get(q.r.ticker) ?? -Infinity) - (live.get(p.r.ticker) ?? -Infinity)).forEach((sr, i) => {
      const y = 8 + i * rowH; if (y > H - (totalSeries ? 34 : 6)) return;
      this.hits.push({ x: lx - 2, y: y - rowH / 2, w: LEG_W - 4, h: rowH, ticker: sr.r.ticker, row: sr.r });
      ctx.fillStyle = colorOf(sr.r.ticker); ctx.fillRect(lx, y - 3, 8, 6);
      ctx.fillStyle = sr.r.ticker === cur ? '#ffffff' : '#c8d1e0'; ctx.fillText(sr.r.ticker, lx + 13, y);
      const v = live.get(sr.r.ticker); const x = v == null ? null : dv ? v : this._fromU(v);
      ctx.textAlign = 'right'; ctx.fillStyle = dv ? '#c8d1e0' : x == null ? '#6f7b94' : x >= 0 ? '#2fbf8f' : '#ef5b57'; ctx.fillText(dv ? fmtUsd(x) + (s.cum ? '' : '/m') : fmtPct(x), W - 8, y); ctx.textAlign = 'left';
    });
    if (totalSeries) { const y = H - 22; ctx.fillStyle = '#ffffff'; ctx.fillRect(lx, y - 3, 8, 6); ctx.fillText(`Σ all ${uni.length}`, lx + 13, y); ctx.textAlign = 'right'; const tv = uni.reduce((q, r) => q + (live.get(r.ticker) || 0), 0); ctx.fillText(fmtUsd(tv) + (s.cum ? '' : '/m'), W - 8, y); ctx.textAlign = 'left'; }
    if (series.length < uni.length) { ctx.fillStyle = '#586077'; ctx.fillText(`+${uni.length - series.length} more${totalSeries ? ' (in total)' : ''}`, lx, H - 8); }
    this.hits.push({ x: plotX, y: plotY, w: plotW, h: plotH, plot: true });
    this._dom = { a, b, plotX, plotW, cols, series, Y, lo, hi, dv };
  }
  _line(ctx, sr, cols, X, Y, w, alpha) {
    ctx.strokeStyle = sr.color || colorOf(sr.r.ticker); ctx.globalAlpha = alpha; ctx.lineWidth = w; ctx.beginPath(); let on = false;
    for (let c = 0; c < cols; c++) { const v = sr.ys[c]; if (v !== v) { on = false; continue; } if (!on) { ctx.moveTo(X(c), Y(v)); on = true; } else ctx.lineTo(X(c), Y(v)); }
    ctx.stroke(); ctx.globalAlpha = 1;
  }
  /** The line nearest to a point inside the plot (within 9 px), or null. */
  _nearest(hit) {
    const d = this._dom; if (!d) return null;
    const c = Math.min(d.cols - 1, Math.max(0, Math.floor(((hit.px - d.plotX) / d.plotW) * d.cols)));
    let best = null, bd = 9;
    for (const sr of d.series) for (let k = Math.max(0, c - 2); k <= Math.min(d.cols - 1, c + 2); k++) { const v = sr.ys[k]; if (v === v) { const dy = Math.abs(d.Y(v) - hit.py); if (dy < bd) { bd = dy; best = sr.r; } } }
    return best;
  }
  tip(hit) {
    const r = hit.plot ? this._nearest(hit) : hit.row; if (!r) return null;
    const ts = this.tracks(), { sec } = clockSec(), p = ts.price(r.ticker, sec);
    const lines = [r.ticker, `price ${p ?? '–'}   ${fmtPct(pctOf(r, p))} vs prior close`, `$ traded today ${fmtUsd(ts.cumDol(r.ticker, sec))}   last 5 min ${fmtUsd(ts.cumDol(r.ticker, sec) - ts.cumDol(r.ticker, sec - 300))}`];
    if (r.tau_price != null && p != null) lines.push(`${fmtPct((p / r.tau_price - 1) * 100)} vs alert price ${r.tau_price}`);
    lines.push('click: open in the linked chart');
    return lines.join('\n');
  }
  onPointer(kind, hit) {
    if (kind !== 'click' || !hit) return;
    const r = hit.plot ? this._nearest(hit) : hit.row; if (r) this.open(r.ticker);
  }
}
