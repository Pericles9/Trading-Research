// Panels that read the shared clock and a ticker: quote (with the quote-age meter), tape, and the fundamentals card.
import { QuotePanel, StatePoller, TapePanel } from '../engine/panels.js';
import { fmtNum } from '../engine/format.js';
import { svg } from './icons.js';
import { Panel } from './panel.js';
import { App, bus, ctxOf, j, priorFor } from './store.js';

class ClockBound extends Panel {
  /** @param n tape rows requested from /api/state */
  startPolling(n, render) {
    this.poller = new StatePoller(() => { const c = ctxOf(this); return c.ticker && c.date && App.clock.t != null ? { ticker: c.ticker, date: c.date, clock: App.clock.t, n } : null; }, render);
    this.offClock = App.clock.on((kind) => { if (kind === 'tick' || kind === 'set') this.poller.poke(kind === 'set'); });
    this.offDay = bus.on('day-opened', () => this.poller.poke(true));
  }
  onDispose() { this.offClock && this.offClock(); this.offDay && this.offDay(); this.poller && this.poller.reset(); }
  onContext() { if (this.poller) { this.poller.reset(); this.poller.poke(true); } }
}

export class QuoteBox extends ClockBound {
  constructor() { super('quote', 'Quote at the clock'); }
  build() {
    const el = document.createElement('div'); el.className = 'quotebox'; this.body.appendChild(el);
    this.qp = new QuotePanel(el, () => priorFor(ctxOf(this)), { warnS: 1, badS: 10 });
    this.startPolling(1, (st) => this.qp.render(st));
  }
}

export class Tape extends ClockBound {
  constructor() { super('tape', 'Tape'); this.state.rows = 40; }
  settingsSchema() { return [{ key: 'rows', label: 'Rows', type: 'number', min: 10, max: 200, default: 40 }]; }
  build() {
    const hint = document.createElement('div'); hint.className = 'phint dim small'; hint.textContent = 'newest first · q age = age of the prevailing quote at the print';
    const el = document.createElement('div'); el.className = 'tapebox'; this.body.append(hint, el);
    this.tp = new TapePanel(el, (c) => App.cond[c] || '', { warnS: 1, badS: 10 });
    this.startPolling(this.state.rows, (st) => this.tp.render(st));
  }
  onSetting() { this.poller.reset(); this.startPollingRows(); }
  startPollingRows() { this.offClock && this.offClock(); this.offDay && this.offDay(); this.startPolling(this.state.rows, (st) => this.tp.render(st)); this.poller.poke(true); }
}

const fmtInt = (v) => (v == null ? '–' : Number(v).toLocaleString());
const money = (v) => (v == null ? '–' : (Math.abs(v) >= 1e9 ? (v / 1e9).toFixed(2) + 'B' : Math.abs(v) >= 1e6 ? (v / 1e6).toFixed(2) + 'M' : Math.abs(v) >= 1e3 ? (v / 1e3).toFixed(1) + 'k' : v.toFixed(0)));

export class Fundamentals extends Panel {
  constructor() { super('fundamentals', 'Fundamentals'); this._tok = 0; }
  build() { this.box = document.createElement('div'); this.box.className = 'fundbox'; this.body.appendChild(this.box); this.box.innerHTML = '<div class="dim pad">Select an event.</div>'; }
  async onContext(ctx) {
    if (!this.box) return;
    const { ticker, date } = ctx || {}; if (!ticker || !date) return;
    const tok = ++this._tok;
    let r;
    try { r = await j(`/api/fundamentals?ticker=${ticker}&date=${date}`); } catch (e) { this.box.innerHTML = `<div class="dim pad">${e.status === 403 ? 'Sealed year (D40).' : 'Could not load fundamentals.'}</div>`; return; }
    if (tok !== this._tok) return;
    if (!r.card) { this.box.innerHTML = `<div class="pad"><b>${ticker}</b> <span class="dim">${date}</span><div class="dim">No fundamentals row for this event (F1 covers the 20,951 in-scope events).</div></div>`; return; }
    const c = r.card, rs = c.reverse_split, so = c.shares_outstanding, si = c.short_interest, lf = c.last_filing, fin = c.financials, fp = c.financials_period;
    const warn = (t) => `<div class="fcaveat">${svg('warning')} ${t}</div>`;
    this.box.innerHTML = `
      <div class="fhead"><b>${ticker}</b> <span class="dim">${date}</span> <span class="dim small">F1 anchor t0: ${c.t0.ns || '–'} (${c.t0.source || '–'})</span></div>
      <div class="frow"><span>Shares outstanding</span><b>${fmtInt(so.value)}</b></div>
      <div class="fsub dim">${so.as_of ? 'as of ' + so.as_of : ''}${so.form ? ' · form ' + so.form : ''}</div>${warn(so.caveat)}
      ${rs.in_365d ? warn(`REVERSE SPLIT in the last 365 days (${rs.n_splits_365d ?? '?'} split(s), last ratio ${rs.last_ratio ?? '?'}${rs.last_split ? ' on ' + rs.last_split : ''}). Share counts and prices on either side of a split are on different bases.`) : `<div class="frow"><span>Reverse split (365 d)</span><b>${rs.in_365d === false ? 'none' : '–'}</b></div>`}
      <div class="frow"><span>Short interest</span><b>${fmtInt(si.shares_short)}</b></div>
      <div class="fsub dim">settlement date ${si.settlement_date || '–'}</div>${warn(si.caveat)}
      <div class="frow"><span>Last filing before t0</span><b>${lf.form || '–'}</b></div>
      <div class="fsub dim">accepted ${lf.accepted || '–'} · ${lf.n_filings_24h ?? '–'} filings in 24 h · ${lf.n_filings_72h ?? '–'} in 72 h${lf.dilution_form_before_t0 ? ' · <b style="color:#c9a04e">dilution-type form before t0</b>' : ''}</div>
      <div class="fsub dim small">${lf.caveat}</div>
      <div class="fhead2">Latest financials ${fp.period_end ? `<span class="dim small">period ${fp.period_end} ${fp.timeframe || ''}, filed ${fp.accepted || '–'}</span>` : ''}</div>
      <div class="fgrid">${Object.entries(fin).map(([k, v]) => `<span class="dim">${k.replace(/_/g, ' ')}</span><b>${money(v)}</b>`).join('')}</div>`;
  }
}
