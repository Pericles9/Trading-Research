// Activity strip: trades per minute for every name across the whole session, one row per ticker, minutes left to right, colour =
// prints that minute (log scale), with the total across the names on top. Click anywhere to put the shared clock there; click a
// row label to open that name. Replay: nothing past the last completed second before the clock is drawn (the minute holding the
// clock is partial), and only names whose alert the clock has reached are listed.
import { App } from './store.js';
import { MarketPanel, clockSec, colorOf, fmtVol, watchControls, hhmm } from './crossmarket.js';

const MINUTES = 960, GUT = 56, TOP = 36, AXIS = 18;
const STOPS = [[0.0, [17, 24, 48]], [0.35, [30, 96, 176]], [0.65, [47, 191, 143]], [1.0, [255, 213, 79]]];
function ramp(t) {
  t = Math.min(1, Math.max(0, t));
  for (let i = 1; i < STOPS.length; i++) if (t <= STOPS[i][0]) { const [t0, c0] = STOPS[i - 1], [t1, c1] = STOPS[i], f = (t - t0) / (t1 - t0); return `rgb(${Math.round(c0[0] + (c1[0] - c0[0]) * f)},${Math.round(c0[1] + (c1[1] - c0[1]) * f)},${Math.round(c0[2] + (c1[2] - c0[2]) * f)})`; }
  return 'rgb(255,213,79)';
}

export class ActivityPanel extends MarketPanel {
  constructor() { super('activity', 'Activity'); Object.assign(this.state, { sort: 'alert', scaleMax: 1000 }); this._pm = new Map(); this.minInterval = 200; }
  settingsSchema() {
    return [
      { key: 'source', label: 'Names', type: 'select', options: [['alerts', 'alerts so far'], ['watch', 'watchlist']], default: 'alerts' },
      { key: 'inScopeOnly', label: 'In-scope events only', type: 'bool', default: true },
      { key: 'sort', label: 'Row order', type: 'select', options: [['alert', 'alert time'], ['activity', 'prints so far']], default: 'alert' },
      { key: 'scaleMax', label: 'Colour scale tops out at (prints/min)', type: 'select', options: [[100, '100'], [300, '300'], [1000, '1,000'], [3000, '3,000'], [10000, '10,000']], default: 1000 },
    ];
  }
  toolbar(tools) { watchControls(this, tools); }

  /** Prints per minute of one name over the whole session (cached per track): Int32Array(960). */
  perMinute(ts, ticker) {
    const t = ts.m.get(ticker); if (!t || !t.n) return null;
    const hit = this._pm.get(ticker); if (hit && hit.t === t) return hit.a;
    const a = new Int32Array(MINUTES);
    for (let m = 0; m < MINUTES; m++) a[m] = ts.cumCnt(ticker, (m + 1) * 60 - 1) - ts.cumCnt(ticker, m * 60 - 1);
    this._pm.set(ticker, { t, a }); return a;
  }
  /** Prints in minute m as the clock sees it (partial for the minute holding the clock, null if it has not started). */
  count(ts, ticker, m, sec, full) {
    if (!full) return this.perMinute(ts, ticker) ? this.perMinute(ts, ticker)[m] : null;
    if ((m + 1) * 60 - 1 <= sec) return this.perMinute(ts, ticker) ? this.perMinute(ts, ticker)[m] : null;
    if (m * 60 > sec) return null;
    return ts.cumCnt(ticker, sec) - ts.cumCnt(ticker, m * 60 - 1);
  }

  paint(ctx, W, H) {
    const s = this.state, ts = this.tracks(), { sec, ms } = clockSec(), rp = App.replay, cur = this.current();
    let uni = this.universe().filter((r) => ts.has(r.ticker) && ts.m.get(r.ticker).n);
    if (s.sort === 'activity') uni.sort((a, b) => ts.cumCnt(b.ticker, sec) - ts.cumCnt(a.ticker, sec)); else uni.sort((a, b) => (a.tau_ms ?? Infinity) - (b.tau_ms ?? Infinity));
    const plotX = GUT, plotW = W - GUT - 4, plotY = TOP + 4, avail = H - plotY - AXIS, rowH = Math.max(4, Math.min(18, avail / Math.max(1, uni.length)));
    const fit = Math.max(1, Math.floor(avail / rowH)), rows = uni.slice(0, fit), mw = plotW / MINUTES;
    // total per minute across the listed names
    const total = new Float64Array(MINUTES); let tmax = 1;
    for (const r of uni) for (let m = 0; m < MINUTES; m++) { const c = this.count(ts, r.ticker, m, sec, rp); if (c) total[m] += c; }
    for (let m = 0; m < MINUTES; m++) if (total[m] > tmax) tmax = total[m];
    ctx.font = '10px "Segoe UI", sans-serif'; ctx.textBaseline = 'middle'; ctx.textAlign = 'right'; ctx.fillStyle = '#6f7b94';
    ctx.fillText('all names', GUT - 6, TOP / 2 + 2);
    ctx.fillStyle = '#6f7b94'; ctx.textAlign = 'left'; ctx.fillText(`max ${fmtVol(tmax)}/min`, plotX + 4, 8);
    for (let m = 0; m < MINUTES; m++) if (total[m] > 0) { const bh = Math.max(1, (Math.log10(1 + total[m]) / Math.log10(1 + tmax)) * (TOP - 6)); ctx.fillStyle = 'rgba(76,141,255,0.8)'; ctx.fillRect(plotX + m * mw, TOP - bh, Math.max(1, mw), bh); }
    this.hits.push({ x: plotX, y: 0, w: plotW, h: TOP, strip: true });
    // heat rows
    const lmax = Math.log10(1 + s.scaleMax);
    ctx.textAlign = 'right';
    rows.forEach((r, i) => {
      const y = plotY + i * rowH;
      for (let m = 0; m < MINUTES; m++) { const c = this.count(ts, r.ticker, m, sec, rp); if (c) { ctx.fillStyle = ramp(Math.log10(1 + c) / lmax); ctx.fillRect(plotX + m * mw, y, Math.max(1, mw), Math.max(1, rowH - 1)); } }
      if (rowH >= 9) { ctx.font = '10px Consolas, monospace'; ctx.fillStyle = r.ticker === cur ? '#ffffff' : colorOf(r.ticker); ctx.textAlign = 'right'; ctx.fillText(r.ticker, GUT - 6, y + rowH / 2); }
      else { ctx.fillStyle = r.ticker === cur ? '#ffffff' : colorOf(r.ticker); ctx.fillRect(GUT - 8, y, 6, Math.max(1, rowH - 1)); }
      if (r.ticker === cur) { ctx.strokeStyle = '#4c8dff'; ctx.lineWidth = 1; ctx.strokeRect(plotX + 0.5, y + 0.5, plotW - 1, Math.max(1, rowH - 1)); }
      if (r.tau_ms != null && (!rp || r.tau_ms <= ms)) { const xa = plotX + (r.tau_ms / 60000) * mw; ctx.fillStyle = '#ffb300'; ctx.fillRect(Math.round(xa) - 0.5, y, 1.5, Math.max(1, rowH - 1)); }
      this.hits.push({ x: 0, y, w: GUT, h: rowH, ticker: r.ticker, row: r, label: true });
      this.hits.push({ x: plotX, y, w: plotW, h: rowH, ticker: r.ticker, row: r, heat: true });
    });
    if (uni.length > rows.length) { ctx.fillStyle = '#586077'; ctx.font = '10px "Segoe UI", sans-serif'; ctx.textAlign = 'left'; ctx.fillText(`+${uni.length - rows.length} more names (make the panel taller or filter)`, plotX + 4, H - AXIS - 4); }
    if (!uni.length) { ctx.fillStyle = '#586077'; ctx.font = '13px "Segoe UI", sans-serif'; ctx.textAlign = 'center'; ctx.fillText(this.source() === 'watch' ? 'Watchlist is empty: type a ticker above, press ＋ in the event list, or All events.' : (rp ? 'No alert yet at this clock.' : 'No events match.'), W / 2, H / 2); }
    // hour axis + clock
    ctx.fillStyle = '#6f7b94'; ctx.font = '10px "Segoe UI", sans-serif'; ctx.textAlign = 'center'; ctx.textBaseline = 'top'; ctx.strokeStyle = '#1a2030'; ctx.lineWidth = 1; ctx.beginPath();
    for (let h = 0; h <= 16; h += 2) { const x = Math.round(plotX + h * 60 * mw) + 0.5; ctx.moveTo(x, TOP); ctx.lineTo(x, H - AXIS); ctx.fillText(`${String(4 + h).padStart(2, '0')}:00`, Math.min(Math.max(x, plotX + 12), plotX + plotW - 12), H - AXIS + 4); }
    ctx.stroke();
    const xc = plotX + (ms / 60000) * mw; ctx.strokeStyle = rp ? '#e0a526' : '#ffffff'; ctx.setLineDash(rp ? [] : [3, 3]); ctx.beginPath(); ctx.moveTo(Math.round(xc) + 0.5, 0); ctx.lineTo(Math.round(xc) + 0.5, H - AXIS); ctx.stroke(); ctx.setLineDash([]);
    this._geo = { plotX, plotW, mw, total };
  }

  tip(hit) {
    const g = this._geo; if (!g) return null;
    const m = Math.min(MINUTES - 1, Math.max(0, Math.floor((hit.px - g.plotX) / g.mw))), { sec } = clockSec(), ts = this.tracks();
    const when = `${hhmm(m * 60000)} ET`;
    if (hit.strip) return `${when}\n${Math.round(g.total[m])} prints across the listed names\nclick: move the clock here`;
    if (hit.label) return `${hit.ticker}\nclick: open in the linked chart`;
    const c = this.count(ts, hit.ticker, m, sec, App.replay);
    const vol = ts.cumVol(hit.ticker, Math.min(sec, (m + 1) * 60 - 1)) - ts.cumVol(hit.ticker, m * 60 - 1);
    return `${hit.ticker}  ${when}\n${c == null ? 'not yet' : `${c} prints, ${fmtVol(Math.max(0, vol))} shares`}\nclick: move the clock here`;
  }
  onPointer(kind, hit) {
    if (kind !== 'click' || !hit) return;
    const g = this._geo;
    if (hit.label) { this.open(hit.ticker); return; }
    if (g && (hit.heat || hit.strip)) { const m = Math.min(MINUTES - 1, Math.max(0, Math.floor((hit.px - g.plotX) / g.mw))); App.clock.set(m * 60000 + 30000, { jump: true }); if (hit.heat) this.open(hit.ticker); }
  }
}
