// L2: the Nasdaq order book as price levels, derived from the purchased L3 (order-by-order) feed. Every order resting at a price is summed into one row
// (shares, order count, running total from the touch), asks above the spread (best ask nearest it), bids below. It reads the shared clock like Quote and
// Tape: the server applies every message with ts <= clock and none after (mbo_store.MboStore.ladder), so in Replay nothing past the clock is ever shown.
// Display only: Nasdaq's own displayed book, not the consolidated market. A day without a bought MBO file shows an empty state.
import { StatePoller } from '../engine/panels.js';
import { decode } from '../engine/data.js';
import { fmtClock, DAY_START_MS, SESSION_MS } from '../engine/format.js';
import { Panel } from './panel.js';
import { App, bus, ctxOf } from './store.js';

const ROW_PX = 19;                                                   // one ladder row (css .l2row height): the fit-to-panel depth divides by it
const ROUND_LOT = 100;                                               // levels under this are odd lots: they never set the consolidated NBBO
const FLASH_MAX_STEP_MS = 2000;                                      // a clock move bigger than this (a seek, fast-forward) flashes nothing
const fmtInt = (v) => Math.round(v).toLocaleString('en-US');
const fmtSh = (v) => (v >= 1e6 ? (v / 1e6).toFixed(v >= 1e7 ? 0 : 2) + 'M' : v >= 1e4 ? (v / 1e3).toFixed(v >= 1e5 ? 0 : 1) + 'k' : fmtInt(v));
const tickOf = (p) => (p >= 1 ? 0.01 : 0.0001);
/** Time of day (ET) of an axis value. fmtClock wraps anything before 04:00 into the previous slot, but the MBO files start at midnight ET, so the book has a pre-04:00 life. */
function todOf(ms, digits = 6) {
  if (ms >= 0 && ms <= SESSION_MS) return fmtClock(ms, digits);
  let tot = ms + DAY_START_MS;
  if (tot < 0 || tot >= 86400000) return fmtClock(ms, digits);       // not a time of this calendar day: the wrapped slot clock
  const p2 = (n) => String(n).padStart(2, '0'), h = Math.floor(tot / 3600000); tot -= h * 3600000;
  const m = Math.floor(tot / 60000); tot -= m * 60000; const sec = Math.floor(tot / 1000); tot -= sec * 1000;
  const whole = Math.floor(tot + 1e-9), us = Math.min(999, Math.round((tot - whole) * 1000));
  return `${p2(h)}:${p2(m)}:${p2(sec)}.${String(whole).padStart(3, '0')}${digits >= 6 ? String(us).padStart(3, '0') : ''}`;
}

/** Prices of one render share their decimals so the column lines up: 2 for >= $1 unless some level sits off the cent, else 4. */
function decimalsFor(prices) {
  for (const p of prices) { if (p < 1) return 4; const c = p * 100; if (Math.abs(c - Math.round(c)) > 1e-5) return 4; }
  return 2;
}

export class L2Panel extends Panel {
  constructor() {
    super('l2', 'L2 book');
    Object.assign(this.state, { depth: 'auto', gaps: 'levels', bars: 'log', flash: true, orders: true, cum: true });
    this.fit = 8; this.prev = null; this.shown = false;                 // shown: this context has had its first answer (until then a slow cold build reads 'loading')
  }
  settingsSchema() {
    return [
      { key: 'depth', label: 'Levels per side', type: 'select', options: [['auto', 'fit the panel'], [5, '5'], [10, '10'], [15, '15'], [20, '20'], [30, '30'], [50, '50']], default: 'auto' },
      { key: 'gaps', label: 'Rows', type: 'select', options: [['levels', 'priced levels only'], ['ticks', 'every tick (gaps shown)']], default: 'levels' },
      { key: 'bars', label: 'Depth bars', type: 'select', options: [['log', 'level size (log)'], ['linear', 'level size (linear)'], ['cum', 'running total'], ['off', 'off']], default: 'log' },
      { key: 'orders', label: 'Orders column', type: 'bool', default: true },
      { key: 'cum', label: 'Total column', type: 'bool', default: true },
      { key: 'flash', label: 'Flash changes', type: 'bool', default: true },
    ];
  }

  build() {
    const el = (cls, tag = 'div') => Object.assign(document.createElement(tag), { className: cls });
    this.box = el('l2box');
    this.top = el('l2top'); this.time = el('l2time'); this.touch = el('l2touch dim small'); this.top.append(this.time, this.touch);
    this.meter = el('l2meter'); this.mBid = el('mb', 'i'); this.mAsk = el('ma', 'i'); this.mTxt = el('l2mtxt small');
    this.meter.append(this.mBid, this.mAsk); this.meter.title = 'bid vs ask shares across the levels shown';
    this.head = el('l2row l2hd'); this.head.append(...['Price', 'Size', 'Orders', 'Total'].map((t) => Object.assign(el('', 'span'), { textContent: t })));
    this.asks = el('l2side l2asks'); this.bids = el('l2side l2bids');
    this.mid = el('l2spread'); this.spr = el('', 'span'); this.lastEl = el('l2last', 'span'); this.mid.append(this.spr, this.lastEl);
    this.foot = el('l2foot small'); this.fBid = el('', 'div'); this.fAsk = el('', 'div'); this.foot.append(this.fBid, this.fAsk);
    this.note = el('l2note dim');
    this.ladder = el('l2ladder'); this.ladder.append(this.head, this.asks, this.mid, this.bids);
    this.box.append(this.top, this.meter, this.mTxt, this.ladder, this.foot, this.note);
    this.body.appendChild(this.box);
    this.applyCols();
    this.ro = new ResizeObserver(() => this.refit()); this.ro.observe(this.ladder);

    this.poller = new StatePoller(() => this.key(), (d) => this.render(d), (key, sig) => this.fetchBook(key, sig));
    this.offClock = App.clock.on((kind) => { if (kind === 'tick' || kind === 'set') this.poller.poke(kind === 'set'); });
    this.offDay = bus.on('day-opened', () => this.poller.poke(true));
    this.offSealed = bus.on('sealed-changed', () => this.poller.poke(true));
    this.showNote('Select an MBO event.');
  }
  onDispose() { for (const f of [this.offClock, this.offDay, this.offSealed]) f && f(); this.ro && this.ro.disconnect(); this.poller && this.poller.reset(); }
  onContext() { if (!this.poller) return; this.prev = null; this.shown = false; this.poller.reset(); this.poller.poke(true); }
  onSetting(k) {
    if (k === 'orders' || k === 'cum') this.applyCols();
    this.prev = null;                                                 // a different row set: no change to flash against
    this.refit(); if (this.last) this.paint(this.last); this.poller.poke(true);
  }
  applyCols() { this.ladder.classList.toggle('no-orders', !this.state.orders); this.ladder.classList.toggle('no-cum', !this.state.cum); }

  // ---------------------------------------------------------------- feed
  /** How many rows each side shows: the panel height (ladder minus header and spread row, halved) in rows, or the fixed setting. */
  rows() { return this.state.depth === 'auto' ? this.fit : Math.max(1, +this.state.depth || 10); }
  refit() {
    const h = this.ladder.clientHeight, n = Math.max(2, Math.min(60, Math.floor((h - 2 * ROW_PX) / 2 / ROW_PX)));
    if (n !== this.fit) { this.fit = n; if (this.state.depth === 'auto' && this.poller) { this.prev = null; this.poller.poke(true); } }
  }
  key() {
    const c = ctxOf(this);
    if (!c.ticker || !c.date) { this.showNote('Select an MBO event.'); return null; }
    if (App.clock.t == null) { this.showNote('Move the clock to see the book.'); return null; }
    return { ticker: c.ticker, date: c.date, clock: App.clock.t, depth: this.state.gaps === 'ticks' ? Math.min(400, this.rows() * 4) : this.rows() };
  }
  async fetchBook(key, signal) {
    if (!this.shown) this.showNote('Loading the Nasdaq book…');                // a day's book is built from its messages on first use: seconds for a busy day
    const q = new URLSearchParams({ ticker: key.ticker, date: key.date, t: key.clock, clock: key.clock, depth: key.depth });
    const r = await fetch(`/api/mbo/ladder?${q}`, { signal });
    if (r.status === 403) return { sealed: true };
    if (!r.ok) throw new Error(`/api/mbo/ladder ${r.status}`);
    const d = decode(await r.arrayBuffer());
    return { ...d, ticker: key.ticker, date: key.date };
  }

  // ---------------------------------------------------------------- render
  showNote(text) { this.note.textContent = text; this.box.classList.add('empty'); }
  render(d) {
    this.last = d; this.shown = true;
    if (d.sealed) { this.prev = null; return this.showNote('Sealed year (D40): enable “show sealed 2025” to see this day.'); }
    const h = d.hdr;
    if (!h.has) { this.prev = null; return this.showNote(`No Nasdaq MBO file for ${d.ticker} ${d.date}. Open a bought day from the MBO events panel.`); }
    this.paint(d);
  }
  /** Rows of one side as [{px, sz, n}] nearest the touch first. Gaps mode lists every tick from the touch (empty ticks have sz 0); levels mode the priced levels. */
  sideRows(px, sz, n, ask, count, gaps) {
    const lv = [];
    for (let i = 0; i < px.length; i++) lv.push({ px: px[i], sz: sz[i], n: n[i] });
    if (!gaps || !lv.length) return lv.slice(0, count);
    const tick = tickOf(lv[0].px), by = new Map(lv.map((r) => [Math.round(r.px / tick), r])), k0 = Math.round(lv[0].px / tick), out = [];
    for (let k = 0; k < count; k++) {
      const key = k0 + (ask ? k : -k), r = by.get(key);
      out.push(r || { px: key * tick, sz: 0, n: 0 });
    }
    return out;
  }
  paint(d) {
    const h = d.hdr, A = d.a, R = this.rows(), gaps = this.state.gaps === 'ticks', S = this.state;
    const asks = this.sideRows(A.apx, A.asz, A.an, true, R, gaps), bids = this.sideRows(A.bpx, A.bsz, A.bn, false, R, gaps);
    this.time.textContent = `Nasdaq book ${todOf(h.t_ms, 6)}`;
    this.time.title = 'order-by-order (L3) messages with ts <= the clock, summed per price level. Nasdaq\'s displayed book only, not the consolidated market.';
    if (!h.n_events) {
      const first = h.first_ms != null ? ` The feed starts at ${todOf(h.first_ms, 3)}.` : '';
      this.touch.textContent = ''; this.fBid.textContent = this.fAsk.textContent = ''; this.mBid.style.width = this.mAsk.style.width = '0'; this.mTxt.textContent = '';
      this.box.classList.add('empty'); this.note.textContent = `Nothing rests yet at the clock.${first}`; this.clear(this.asks); this.clear(this.bids);
      this.prev = null; return;
    }
    this.box.classList.remove('empty');
    // cumulative size from the touch outward, then bar scale
    let c = 0; for (const r of asks) { c += r.sz; r.cum = c; } c = 0; for (const r of bids) { c += r.sz; r.cum = c; }
    const sumA = asks.reduce((s, r) => s + r.sz, 0), sumB = bids.reduce((s, r) => s + r.sz, 0);
    const val = (r) => (S.bars === 'cum' ? r.cum : r.sz), mx = Math.max(1, ...asks.map(val), ...bids.map(val));
    const frac = (r) => { const v = val(r); if (S.bars === 'off' || v <= 0) return 0; return S.bars === 'linear' || S.bars === 'cum' ? v / mx : Math.log1p(v) / Math.log1p(mx); };
    const dec = decimalsFor([...asks, ...bids].filter((r) => r.sz > 0).map((r) => r.px));
    const fx = (p) => p.toFixed(dec), fxe = (p) => p.toFixed(Math.max(dec, (p.toFixed(4).replace(/0+$/, '').split('.')[1] || '').length));         // fxe: a print can sit between ticks
    // flash: compare with the previous frame of this same day, only for a small clock step
    const flashOn = S.flash !== false && this.prev && this.prev.key === `${d.ticker}|${d.date}` && Math.abs(h.t_ms - this.prev.t) <= FLASH_MAX_STEP_MS && this.prev.R === R && this.prev.gaps === gaps;
    const was = flashOn ? this.prev.sizes : null, sizes = new Map();
    const lastPx = h.last ? h.last.px : null, tick = tickOf(h.best_bid || h.best_ask || 1);
    const draw = (host, rows, side) => {
      const list = rows;                                                  // nearest the touch first on both sides: the asks box stacks bottom-up (column-reverse), so the best ask sits against the spread
      this.pool(host, list.length);
      list.forEach((r, i) => {
        const row = host.children[i], key = `${side}${Math.round(r.px / tick)}`;
        sizes.set(key, r.sz);
        row.dataset.side = side;
        row.classList.toggle('empty', r.sz <= 0); row.classList.toggle('odd', r.sz > 0 && r.sz < ROUND_LOT);
        row.classList.toggle('lastpx', lastPx != null && Math.abs(r.px - lastPx) < 1e-6);          // an exact match only: a half-cent print belongs to no row
        const cells = row.children;
        set(cells[0], fx(r.px)); set(cells[1], r.sz > 0 ? fmtSh(r.sz) : '·'); set(cells[2], r.sz > 0 ? fmtInt(r.n) : ''); set(cells[3], r.sz > 0 ? fmtSh(r.cum) : '');
        const tip = r.sz > 0 ? `${side === 'ask' ? 'ask' : 'bid'} ${fx(r.px)}: ${fmtInt(r.sz)} sh in ${fmtInt(r.n)} order${r.n === 1 ? '' : 's'} (avg ${fmtInt(r.sz / Math.max(r.n, 1))}) · ${fmtInt(r.cum)} sh from the touch${r.sz < ROUND_LOT ? ' · odd lot (< 100): cannot set the NBBO' : ''}` : `${fx(r.px)}: nothing resting`;
        if (row.title !== tip) row.title = tip;
        row.style.setProperty('--w', (frac(r) * 100).toFixed(1) + '%');
        if (was) {
          const p = was.get(key) ?? 0;
          if (r.sz !== p && (r.sz > 0 || p > 0)) { row.classList.remove('up', 'down'); void row.offsetWidth; row.classList.add(r.sz > p ? 'up' : 'down'); }
        } else row.classList.remove('up', 'down');
      });
    };
    draw(this.asks, asks, 'ask'); draw(this.bids, bids, 'bid');
    this.prev = { key: `${d.ticker}|${d.date}`, t: h.t_ms, R, gaps, sizes };
    // spread row
    const bb = h.best_bid, ba = h.best_ask, mid = bb != null && ba != null ? (bb + ba) / 2 : null;
    const sp = bb != null && ba != null ? ba - bb : null, flag = sp != null && sp < -1e-9 ? ' · CROSSED' : sp != null && Math.abs(sp) < 1e-9 ? ' · LOCKED' : '';
    const bps = sp == null ? null : sp / mid * 1e4;
    set(this.spr, sp == null ? (bb == null && ba == null ? 'book empty' : `one-sided book (${bb == null ? 'no bids' : 'no asks'})`) : `spread ${sp.toFixed(dec)} · ${bps >= 10 ? bps.toFixed(0) : bps.toFixed(1)} bp${flag}`);
    this.spr.title = sp == null ? '' : `best ask − best bid = ${sp.toFixed(dec + 2)} (${bps.toFixed(2)} bp of the mid ${mid.toFixed(dec + 2)}); the Nasdaq displayed book only, any lot size`;
    if (h.last) {
      const col = h.last.side === 1 ? 'buy' : h.last.side === -1 ? 'sell' : 'none';
      this.lastEl.className = `l2last ${col}`;
      set(this.lastEl, `last ${fxe(h.last.px)} × ${fmtInt(h.last.sz)}`);
      this.lastEl.title = `last Nasdaq print ${todOf(h.last.t_ms, 6)}: ${h.last.side === 1 ? 'buyer aggressed' : h.last.side === -1 ? 'seller aggressed' : 'no side given'} (the exchange's own field)`;
    } else { this.lastEl.className = 'l2last none'; set(this.lastEl, 'no print yet'); this.lastEl.title = ''; }
    // header: round-lot touch, depth balance
    const inside = (h.rbid != null || h.rask != null) && (h.rbid !== bb || h.rask !== ba);          // odd lots sit inside the round-lot touch: the NBBO-eligible prices differ
    set(this.touch, inside ? `round-lot ${h.rbid != null ? fx(h.rbid) : '–'} / ${h.rask != null ? fx(h.rask) : '–'}` : '');
    this.touch.title = 'best bid / ask counting only levels of at least 100 shares (what the consolidated NBBO is built from); shown when odd lots sit inside it';
    const tot = sumA + sumB, wb = tot ? sumB / tot : 0.5;
    this.mBid.style.width = (wb * 100).toFixed(1) + '%'; this.mAsk.style.width = ((1 - wb) * 100).toFixed(1) + '%';
    const imb = tot ? (sumB - sumA) / tot : 0;
    const mt = `<span class="bid">${fmtSh(sumB)} bid</span><span class="dim" title="imbalance (bid − ask) / (bid + ask) over the ${R} levels each side shown">${imb >= 0 ? '+' : '−'}${Math.abs(imb * 100).toFixed(0)}%</span><span class="ask">${fmtSh(sumA)} ask</span>`;
    if (this.mTxt.innerHTML !== mt) this.mTxt.innerHTML = mt;
    const whole = (tag, sh, ord, lv) => `<b>${tag}</b> whole book ${fmtSh(sh)} sh · ${fmtInt(ord)} orders · ${fmtInt(lv)} levels`;
    for (const [el, html, tip] of [[this.fBid, whole('bid', h.bid_total, h.bid_orders, h.n_bid_levels), `${fmtInt(h.bid_total)} sh resting on the bid side in ${fmtInt(h.bid_orders)} orders at ${fmtInt(h.n_bid_levels)} price levels`],
      [this.fAsk, whole('ask', h.ask_total, h.ask_orders, h.n_ask_levels), `${fmtInt(h.ask_total)} sh resting on the ask side in ${fmtInt(h.ask_orders)} orders at ${fmtInt(h.n_ask_levels)} price levels`]]) {
      if (el.innerHTML !== html) el.innerHTML = html; if (el.title !== tip) el.title = tip;
    }
  }
  /** Keep exactly n row elements in a side (4 cells each); never rebuild the ones that exist. */
  pool(host, n) {
    while (host.children.length < n) { const r = document.createElement('div'); r.className = 'l2row'; for (let i = 0; i < 4; i++) r.appendChild(document.createElement('span')); host.appendChild(r); }
    while (host.children.length > n) host.lastChild.remove();
  }
  clear(host) { host.replaceChildren(); }
}
/** Write text only when it changed (the ladder repaints ~10 times a second; most cells are the same). */
function set(el, text) { if (el.textContent !== text) el.textContent = text; }
