// Scanner: the day's +30% alerts replayed on the shared clock, the way a live scanner would show them.
// Replay mode: a name appears the moment the clock reaches its crossing (plus an optional alert delay) and not before; the
// count of names still to come is not shown. Hindsight mode: every alert of the day, the ones after the clock dimmed.
// Alert time = the stored tick-derived crossing (tau). Prices "now" come from the minute bars (last COMPLETED minute in
// Replay), so nothing after the clock enters. The clock range is the whole 04:00-20:00 session while a scanner is open.
import { fmtClock, fmtNum } from '../engine/format.js';
import { icon, svg } from './icons.js';
import { EventsPanel, fmtVol } from './eventspanel.js';
import { App, DAY_MS, ctxOf, setCtx } from './store.js';
import { Watch } from './crossmarket.js';

const SESS = { premarket: 'pre', rth: 'rth', post: 'post' };
const FLASH_S = 3;
let audio = null;

function beep() {
  try {
    audio = audio || new (window.AudioContext || window.webkitAudioContext)();
    const o = audio.createOscillator(), g = audio.createGain();
    o.frequency.value = 880; g.gain.value = 0.05; o.connect(g); g.connect(audio.destination);
    o.start(); o.stop(audio.currentTime + 0.12);
  } catch (e) { /* no audio available */ }
}
const ageText = (ms) => { const s = Math.max(0, Math.floor(ms / 1000)); return s >= 3600 ? `${Math.floor(s / 3600)}h${String(Math.floor(s % 3600 / 60)).padStart(2, '0')}` : `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; };

export class ScannerPanel extends EventsPanel {
  constructor() {
    super('scanner', 'Scanner');
    Object.assign(this.state, { newestFirst: true, delay: 0, autoOpen: false, pauseOnAlert: false, sound: false });
    this._sorted = []; this._times = []; this._n = 0; this._flash = new Map();
  }
  settingsSchema() {
    return [{ key: 'inScopeOnly', label: 'In-scope events only', type: 'bool', default: true },
      { key: 'session', label: 'Crossing session', type: 'select', options: [['all', 'all'], ['premarket', 'premarket'], ['rth', 'regular hours'], ['post', 'after hours']], default: 'all' },
      { key: 'newestFirst', label: 'Newest alert on top', type: 'bool', default: true },
      { key: 'delay', label: 'Alert delay (s): pipeline latency', type: 'number', min: 0, max: 600, default: 0 },
      { key: 'autoOpen', label: 'Open each new alert in the linked chart', type: 'bool', default: false },
      { key: 'pauseOnAlert', label: 'Pause the clock on a new alert', type: 'bool', default: false },
      { key: 'sound', label: 'Beep on a new alert', type: 'bool', default: false }];
  }
  extraBar(bar) {
    for (const [txt, dir, tip] of [['skip-start', -1, 'previous alert (Shift+A)'], ['skip-end', 1, 'jump to the next alert (A)']]) {
      const b = document.createElement('button'); b.className = 'pbtn'; b.replaceChildren(icon(txt)); b.title = tip; b.onclick = () => this.jump(dir); bar.appendChild(b);
    }
  }
  build() {
    super.build();
    this.offScan = App.clock.on((kind) => { if (kind === 'tick' || kind === 'set') this.onClock(kind); });
  }
  onDispose() { super.onDispose(); this.offScan && this.offScan(); App.scanRanges.delete(this.id); }

  /** Called by EventsPanel once the day's events have loaded: register the range, start from the top of the session. */
  onRows() {
    this._flash.clear(); this._rebuild(); this._n = 0;
    App.scanRanges.set(this.id, { date: this._date, lo: 0, hi: DAY_MS });
    App.setClockRange([0, DAY_MS], true, this._date, true);
  }
  onSetting() { this._rebuild(); this._n = this._countFired(); this.render(); }

  alertMs(r) { return r.tau_ms == null ? null : r.tau_ms + (this.state.delay || 0) * 1000; }
  _base() {
    const s = this.state, f = s.filter.trim().toUpperCase();
    return this.rows.filter((r) => (!s.inScopeOnly || r.in_scope) && (!f || r.ticker.includes(f)) && (s.session === 'all' || r.tau_session_segment === s.session));
  }
  _rebuild() {
    this._sorted = this._base().filter((r) => r.tau_ms != null).sort((a, b) => this.alertMs(a) - this.alertMs(b));
    this._times = this._sorted.map((r) => this.alertMs(r));
  }
  _countFired(clock = App.clock.t) {            // alerts with time <= clock (binary search on the sorted times)
    const ts = this._times; let lo = 0, hi = ts.length;
    if (clock == null) return 0;
    while (lo < hi) { const m = (lo + hi) >> 1; if (ts[m] <= clock) lo = m + 1; else hi = m; }
    return lo;
  }

  onClock(kind) {
    if (!this.rows.length) return;
    const prev = this._n, n = this._countFired();
    this._n = n;
    if (n > prev && n - prev <= 5) {                       // new alerts reached by playback or a small step: announce them
      const fresh = this._sorted.slice(prev, n), now = performance.now();
      for (const r of fresh) this._flash.set(r.ticker, now);
      const s = this.state;
      if (s.sound) beep();
      if (s.pauseOnAlert && kind === 'tick') App.clock.pause();
      if (s.autoOpen) setCtx(this, { ticker: fresh[fresh.length - 1].ticker });
    }
    if (n !== prev || kind === 'set') this.render();       // otherwise a tick re-renders at most ~4 times a second (prices, age, %)
    else if (kind === 'tick') this.requestRender();
  }

  onTick() { /* onClock handles ticks: it knows which alerts are new */ }
  onClockSet() { this.requestRender(); }                 // a pause: settle the prices (set is rendered by onClock)

  jump(dir) {
    const c = App.clock.t ?? 0, ts = this._times; let t = null;
    if (dir > 0) t = ts.find((x) => x > c);
    else for (let i = ts.length - 1; i >= 0; i--) if (ts[i] < c - 1500) { t = ts[i]; break; }
    if (t != null) App.clock.set(t + 1, { jump: true });
  }

  render() {
    if (!this.tableWrap) return;
    this._rebuild(); this._lastRender = performance.now();
    const s = this.state, rp = App.replay, clock = App.clock.t ?? 0, cur = (ctxOf(this) || {}).ticker, now = performance.now();
    const all = this._base();
    const timed = [...this._sorted]; if (s.newestFirst) timed.reverse();
    let rows = timed;
    if (rp) rows = timed.filter((r) => this.alertMs(r) <= clock);                       // Replay: only what the scanner has already shown
    else rows = timed.concat(all.filter((r) => r.tau_ms == null));                        // Hindsight: everything, untimed ones last
    const fired = this._countFired(clock);
    this.count.textContent = rp ? `${fired} alert${fired === 1 ? '' : 's'} so far` : `${fired} fired of ${all.length}`;
    const head = ['Alert (ET)', 'Ticker', 'Age', 'Alert px', 'Now', '% vs prior close', 'Since alert', 'Vol', 'Sess', 'Shares out', 'Last filing', 'Flags']
      .map((t, i) => `<th data-k="${i}">${t}${i === 0 ? (s.newestFirst ? ' ▼' : ' ▲') : ''}</th>`).join('');
    const body = rows.map((r) => {
      const am = this.alertMs(r), isFired = am != null && am <= clock, mv = this.moveOf(r);
      const pct = mv && mv.pct != null ? `${mv.pct >= 0 ? '+' : ''}${mv.pct.toFixed(1)}%` : '–';
      const since = isFired && mv && mv.price != null && r.tau_price && (mv.tick ? mv.endMs > r.tau_ms : (mv.minute + 1) * 60000 > r.tau_ms) ? (mv.price / r.tau_price - 1) * 100 : null;
      const flags = [r.spl_reverse_split_365d ? 'RS' : '', r.flag_eth_dominant_t0 ? 'ETH' : '', r.in_scope ? '' : 'out', r.quotes_ingested ? '' : 'noQ'].filter(Boolean).join(' ');
      const fl = this._flash.get(r.ticker), el = fl == null ? null : (now - fl) / 1000;
      const flash = el != null && el < FLASH_S ? ` new" style="animation-delay:-${el.toFixed(2)}s` : '';
      const cls = `${r.ticker === cur ? 'sel ' : ''}${r.in_scope ? '' : 'out '}${isFired ? '' : 'future'}`;
      return `<tr data-t="${r.ticker}" class="${cls}${flash}"><td>${am == null ? '–' : fmtClock(am, 0)}</td><td><b>${r.ticker}</b><span class="addw" title="add to the watchlist (Grid / Overlay / Leaderboard / Activity)">${svg('plus')}</span></td><td class="dim">${isFired ? ageText(clock - am) : ''}</td>
        <td>${r.tau_price != null ? r.tau_price.toFixed(2) : '–'}</td><td>${mv && mv.price != null ? mv.price.toFixed(2) : '–'}</td>
        <td class="${mv && mv.pct != null ? (mv.pct >= 0 ? 'pos' : 'neg') : ''}">${pct}</td>
        <td class="${since == null ? '' : since >= 0 ? 'pos' : 'neg'}">${since == null ? '–' : `${since >= 0 ? '+' : ''}${since.toFixed(1)}%`}</td>
        <td>${mv ? fmtVol(mv.vol) : '–'}</td><td>${SESS[r.tau_session_segment] || '–'}</td><td>${r.shs_shares_outstanding ? fmtNum(r.shs_shares_outstanding, 0) : '–'}</td><td>${r.flg_last_form || '–'}</td><td class="dim">${flags}</td></tr>`;
    }).join('');
    const empty = !rows.length ? `<div class="dim pad">${rp ? 'No alert yet at this clock. Press play, or A to jump to the first alert.' : 'No alerts match.'}</div>` : '';
    const st = this.tableWrap.scrollTop;
    this.tableWrap.innerHTML = `<table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>${empty}`;
    this.tableWrap.scrollTop = st;
    const first = this.tableWrap.querySelector('th[data-k="0"]');
    if (first) first.onclick = () => { s.newestFirst = !s.newestFirst; this.saveState(); this.render(); };
    this.tableWrap.querySelectorAll('tbody tr').forEach((tr) => { tr.onclick = () => setCtx(this, { ticker: tr.dataset.t }); const w = tr.querySelector('.addw'); if (w) w.onclick = (e) => { e.stopPropagation(); Watch.add(this._date, [tr.dataset.t]); }; });
  }
}

/** Jump the shared clock to the next / previous alert of the first open scanner (shortcut A / Shift+A). */
export function jumpAlert(dir) {
  const p = [...App.panels.values()].find((x) => x.type === 'scanner');
  if (p) p.jump(dir);
}
