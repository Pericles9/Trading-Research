// Grid: many tickers at once, each a small price chart on the SHARED replay clock. Cells read the per-second tick tracks, so a
// 6x6 grid costs no requests while playing. Replay: a cell stops at the last completed second before the clock; the alert
// marker appears when the clock reaches it. Click a cell to open that name in the linked chart.
import { fmtClock } from '../engine/format.js';
import { icon } from './icons.js';
import { App } from './store.js';
import { MarketPanel, columns, clockSec, colorOf, fmtPct, fmtVol, pctOf, watchControls, daySec, DAY_S } from './crossmarket.js';

const LAYOUTS = [[1, 1], [1, 2], [2, 2], [2, 3], [3, 3], [3, 4], [4, 4], [4, 6], [5, 6], [6, 6], [6, 8]];

export class GridPanel extends MarketPanel {
  constructor() { super('grid', 'Grid'); Object.assign(this.state, { rows: 3, cols: 3, view: 'last', windowMin: 30, yMode: 'pct', showVol: true, sort: 'alert', page: 0 }); }
  settingsSchema() {
    return [
      { key: 'source', label: 'Names', type: 'select', options: [['alerts', 'alerts so far'], ['watch', 'watchlist']], default: 'alerts' },
      { key: 'inScopeOnly', label: 'In-scope events only', type: 'bool', default: true },
      { key: 'view', label: 'Time window', type: 'select', options: [['last', 'last N minutes (follows the clock)'], ['day', 'whole session 04:00-20:00']], default: 'last' },
      { key: 'windowMin', label: 'N minutes', type: 'select', options: [[5, '5'], [15, '15'], [30, '30'], [60, '60'], [120, '120'], [240, '240']], default: 30 },
      { key: 'yMode', label: 'Y axis', type: 'select', options: [['pct', '% from prior close'], ['price', 'price']], default: 'pct' },
      { key: 'sort', label: 'Order', type: 'select', options: [['alert', 'alert time'], ['pct', '% from prior close'], ['vol', 'volume so far'], ['rate', 'trades per minute (5 min)']], default: 'alert' },
      { key: 'showVol', label: 'Volume bars', type: 'bool', default: true },
    ];
  }
  toolbar(tools) {
    watchControls(this, tools);
    const lay = document.createElement('select'); lay.title = 'rows x columns';
    for (const [r, c] of LAYOUTS) lay.add(new Option(`${r}×${c}`, `${r}x${c}`));
    lay.value = `${this.state.rows}x${this.state.cols}`; this.laySel = lay;
    lay.onchange = () => { const [r, c] = lay.value.split('x').map(Number); this.state.page = 0; this.setSetting('rows', r); this.setSetting('cols', c); this.draw(); };
    const pg = (txt, d) => { const b = document.createElement('button'); b.replaceChildren(icon(txt)); b.title = d > 0 ? 'next page' : 'previous page'; b.onclick = () => { this.state.page = Math.max(0, (this.state.page || 0) + d); this.saveState(); this.draw(); }; return b; };
    this.pageLbl = document.createElement('span'); this.pageLbl.className = 'dim small';
    tools.append(lay, pg('chev-left', -1), pg('chev-right', 1), this.pageLbl);
  }
  onSetting() { if (this.laySel) this.laySel.value = `${this.state.rows}x${this.state.cols}`; super.onSetting(); }

  /** Live value used for ordering. */
  _key(r, ts, sec) {
    const k = this.state.sort;
    if (k === 'pct') { const p = ts.price(r.ticker, sec); const x = pctOf(r, p); return x == null ? -Infinity : x; }
    if (k === 'vol') return ts.cumVol(r.ticker, sec);
    if (k === 'rate') return ts.cumCnt(r.ticker, sec) - ts.cumCnt(r.ticker, sec - 300);
    return r.tau_ms == null ? Infinity : r.tau_ms;
  }

  paint(ctx, W, H) {
    const s = this.state, ts = this.tracks(), { sec, ms } = clockSec(), cur = this.current();
    let uni = this.universe();
    const key = new Map(uni.map((r) => [r.ticker, this._key(r, ts, sec)]));
    uni = [...uni].sort((a, b) => (s.sort === 'alert' ? key.get(a.ticker) - key.get(b.ticker) : key.get(b.ticker) - key.get(a.ticker)));
    const per = s.rows * s.cols, pages = Math.max(1, Math.ceil(uni.length / per)); s.page = Math.min(s.page || 0, pages - 1);
    const list = uni.slice(s.page * per, s.page * per + per);
    if (this.pageLbl) this.pageLbl.textContent = `${uni.length} name${uni.length === 1 ? '' : 's'}${pages > 1 ? ` · page ${s.page + 1}/${pages}` : ''}`;
    if (!list.length) {
      ctx.fillStyle = '#63676c'; ctx.font = '13px "Source Sans 3", Segoe UI, sans-serif'; ctx.textAlign = 'center';
      ctx.fillText(this.source() === 'watch' ? 'Watchlist is empty: type a ticker above, press + in the event list, or All events.' : (App.replay ? 'No alert yet at this clock. Press play, or A to jump to the first alert.' : 'No events match.'), W / 2, H / 2);
      return;
    }
    const gap = 3, cw = (W - gap * (s.cols + 1)) / s.cols, ch = (H - gap * (s.rows + 1)) / s.rows;
    list.forEach((r, i) => {
      const x = gap + (i % s.cols) * (cw + gap), y = gap + Math.floor(i / s.cols) * (ch + gap);
      this.hits.push({ x, y, w: cw, h: ch, ticker: r.ticker, row: r });
      this.cell(ctx, r, x, y, cw, ch, ts, sec, ms, r.ticker === cur);
    });
  }

  cell(ctx, r, x, y, w, h, ts, sec, ms, selected) {
    const s = this.state, pct = s.yMode === 'pct' && r.prior_close_exact, rp = App.replay;
    ctx.fillStyle = '#18191b'; ctx.fillRect(x, y, w, h);
    ctx.strokeStyle = selected ? '#5b8fd0' : '#282b2f'; ctx.lineWidth = selected ? 1.5 : 1; ctx.strokeRect(x + 0.5, y + 0.5, w - 1, h - 1);
    const head = 16, plotY = y + head, plotH = h - head - 2, plotX = x + 2, plotW = w - 4;
    // time domain, seconds since 04:00
    const d0 = daySec(this.date), a = s.view === 'day' ? d0 : Math.max(d0, Math.floor(ms / 1000) - s.windowMin * 60), b = s.view === 'day' ? DAY_S : Math.max(a + 60, Math.floor(ms / 1000) + 1);
    const cols = Math.max(2, Math.floor(plotW)), d = columns(ts, r.ticker, a, b, cols, rp ? sec : null);
    const price = ts.price(r.ticker, sec), pc = pctOf(r, price);
    ctx.font = 'bold 11px "Source Sans 3", Segoe UI, sans-serif'; ctx.textAlign = 'left'; ctx.textBaseline = 'middle'; ctx.fillStyle = colorOf(r.ticker);
    ctx.fillText(r.ticker, x + 5, y + head / 2 + 0.5);
    ctx.font = '11px Cascadia Mono, Consolas, monospace'; ctx.fillStyle = '#d1d3d7'; const tw = ctx.measureText(r.ticker).width + 12;
    if (w >= 150 || price == null && w >= 120) ctx.fillText(price == null ? 'no prints yet' : price.toFixed(price >= 100 ? 2 : 3), x + 5 + tw - 1, y + head / 2 + 0.5);      // narrow cells keep just the ticker and %
    if (price != null) { ctx.fillStyle = pc == null ? '#9a9ea3' : pc >= 0 ? '#3da57f' : '#d9645f'; ctx.textAlign = 'right'; ctx.fillText(fmtPct(pc), x + w - 5, y + head / 2 + 0.5); }
    if (!d.any) return;
    const val = (p) => (pct ? (p / r.prior_close_exact - 1) * 100 : p);
    let lo = Infinity, hi = -Infinity;
    for (let c = 0; c < cols; c++) if (d.last[c] === d.last[c]) { const l = val(d.lo[c]), u = val(d.hi[c]); if (l < lo) lo = l; if (u > hi) hi = u; }
    if (!(hi > lo)) { const m = Math.abs(lo) * 0.01 + 0.01; lo -= m; hi += m; }
    const padv = (hi - lo) * 0.08; lo -= padv; hi += padv;
    const volH = s.showVol ? Math.min(plotH * 0.22, 26) : 0, pH = plotH - volH, Y = (v) => plotY + pH - ((v - lo) / (hi - lo)) * pH;
    ctx.save(); ctx.beginPath(); ctx.rect(plotX, plotY, plotW, plotH); ctx.clip();
    if (volH) {                                                                                  // volume bars from the cumulative-volume track
      let vm = 0; for (let c = 0; c < cols; c++) if (d.vol[c] > vm) vm = d.vol[c];
      if (vm > 0) { ctx.fillStyle = 'rgba(154,158,163,0.35)'; for (let c = 0; c < cols; c++) if (d.vol[c] > 0) { const bh = Math.max(1, (d.vol[c] / vm) * volH); ctx.fillRect(plotX + c * plotW / cols, plotY + plotH - bh, Math.max(1, plotW / cols), bh); } }
    }
    if (pct && 0 > lo && 0 < hi) { ctx.strokeStyle = '#c9a04e'; ctx.setLineDash([4, 3]); ctx.beginPath(); ctx.moveTo(plotX, Y(0) + 0.5); ctx.lineTo(plotX + plotW, Y(0) + 0.5); ctx.stroke(); ctx.setLineDash([]); }
    const X = (c) => plotX + (c + 0.5) * plotW / cols;
    ctx.strokeStyle = 'rgba(91,143,208,0.45)'; ctx.lineWidth = 1; ctx.beginPath();                // high-low span per column
    for (let c = 0; c < cols; c++) if (d.last[c] === d.last[c]) { const yh = Y(val(d.hi[c])), yl = Y(val(d.lo[c])); if (yl - yh > 1.5) { ctx.moveTo(X(c), yh); ctx.lineTo(X(c), yl); } }
    ctx.stroke();
    ctx.strokeStyle = '#99b7f5'; ctx.lineWidth = 1.2; ctx.beginPath(); let on = false;               // last print per column
    for (let c = 0; c < cols; c++) { if (d.last[c] !== d.last[c]) { on = false; continue; } const yy = Y(val(d.last[c])); if (!on) { ctx.moveTo(X(c), yy); on = true; } else ctx.lineTo(X(c), yy); }
    ctx.stroke();
    const xAt = (tms) => plotX + ((tms / 1000 - a) / (b - a)) * plotW;
    if (r.tau_ms != null && (!rp || r.tau_ms <= ms) && r.tau_ms / 1000 >= a && r.tau_ms / 1000 <= b) { ctx.strokeStyle = '#d4a64a'; ctx.beginPath(); ctx.moveTo(Math.round(xAt(r.tau_ms)) + 0.5, plotY); ctx.lineTo(Math.round(xAt(r.tau_ms)) + 0.5, plotY + plotH); ctx.stroke(); }
    if (s.view === 'day') { ctx.strokeStyle = rp ? '#c9a04e' : '#eef0f3'; ctx.setLineDash(rp ? [] : [3, 3]); ctx.beginPath(); ctx.moveTo(Math.round(xAt(ms)) + 0.5, plotY); ctx.lineTo(Math.round(xAt(ms)) + 0.5, plotY + plotH); ctx.stroke(); ctx.setLineDash([]); }
    ctx.restore();
    ctx.font = '10px "Source Sans 3", Segoe UI, sans-serif'; ctx.fillStyle = '#7c8187'; ctx.textAlign = 'left'; ctx.textBaseline = 'bottom';
    ctx.fillText(pct ? fmtPct(hi) : hi.toFixed(2), plotX + 2, plotY + 10); ctx.textBaseline = 'alphabetic'; ctx.fillText(pct ? fmtPct(lo) : lo.toFixed(2), plotX + 2, plotY + pH - 2);
  }

  tip(hit) {
    const r = hit.row, ts = this.tracks(), { sec, ms } = clockSec(), price = ts.price(r.ticker, sec);
    const lines = [`${r.ticker}   in scope: ${r.in_scope ? 'yes' : 'no'}`];
    if (r.tau_ms != null && (!App.replay || r.tau_ms <= ms)) lines.push(`alert ${fmtClock(r.tau_ms, 0)} ET at ${r.tau_price != null ? r.tau_price.toFixed(3) : '–'}`);
    lines.push(price == null ? 'no prints yet' : `price ${price}   ${fmtPct(pctOf(r, price))} vs prior close ${r.prior_close_exact ?? '–'}`);
    lines.push(`volume so far ${fmtVol(ts.cumVol(r.ticker, sec))}   prints ${ts.cumCnt(r.ticker, sec)}`);
    lines.push(`last 5 min: ${ts.cumCnt(r.ticker, sec) - ts.cumCnt(r.ticker, sec - 300)} prints, ${fmtVol(ts.cumVol(r.ticker, sec) - ts.cumVol(r.ticker, sec - 300))} shares`);
    lines.push('click: open in the linked chart');
    return lines.join('\n');
  }
  onPointer(kind, hit) { if (kind === 'click' && hit) this.open(hit.ticker); }
}
