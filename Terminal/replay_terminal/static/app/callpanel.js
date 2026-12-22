// Call the pause: random pauses after a leg up, each opened in Replay at the second it became known. You say up or down, then it tells you. The server does not send
// how a pause ended until the call is made (pause_calls.py); a call made after the pause already ended is kept but not scored.
import { Panel } from './panel.js';
import { App, bus, j, setCtx } from './store.js';
import { setReplayMode } from './transportpanel.js';
import { fmtClock } from '../engine/format.js';

const pct = (x) => `${Math.round(x * 100)}%`;

export class CallPanel extends Panel {
  constructor() { super('callit', 'Call the pause'); this.cur = null; }
  build() {
    const el = (tag, cls, text) => Object.assign(document.createElement(tag), { className: cls || '', textContent: text || '' });
    this.box = el('div', 'callbox'); this.score = el('div', 'callscore'); this.now = el('div', 'callnow');
    const row = el('div', 'trow');
    this.next = el('button', '', 'Next pause'); this.next.onclick = () => this.openNext();
    this.up = el('button', 'callup', 'Breaks up'); this.up.onclick = () => this.call('up');
    this.down = el('button', 'calldown', 'Breaks down'); this.down.onclick = () => this.call('down');
    row.append(this.next, this.up, this.down); this.list = el('div', 'etable');
    this.box.append(row, this.now, this.score, this.list); this.body.append(this.box); this.load();
  }
  async load() {
    try { this.d = await j('/api/mbo/pauses'); } catch (e) { this.now.textContent = 'Could not load the pauses.'; return; }
    this.render();
  }
  async openNext() {
    const p = (this.d ? this.d.pauses : []).find((x) => !x.call && x !== this.cur); if (p) await this.open(p); else this.now.textContent = 'No pauses left to call.';
  }
  async open(p) {
    this.cur = p; App.clock.pause(); setReplayMode(true);
    await setCtx(this, { ticker: p.ticker, date: p.date });
    const at = p.call ? p.call.t_end + 60000 : p.t_known;
    for (let i = 0; i < 150 && !(App.clockDate === p.date && App.clock.hi >= at); i++) await new Promise((r) => setTimeout(r, 100));     // the chart sets the day's clock range when it has loaded
    if (this.cur !== p) return;
    App.clock.set(at, { jump: true }); bus.emit('order-map-span', { t0: p.t_low - 60000, t1: at }); this.render();
  }
  async call(side) {
    const p = this.cur; if (!p || p.call) return;
    try {
      const r = await j('/api/mbo/pauses/call', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: p.id, call: side, clock_ms: App.clock.t }) });
      p.call = r.call; this.d.score = r.score; this.render();
    } catch (e) { bus.emit('toast', 'The call was not saved: ' + (e.body || e.message)); }
  }
  render() {
    const d = this.d, p = this.cur, s = d.score; if (!d) return;
    this.up.disabled = this.down.disabled = !p || !!p.call; this.next.disabled = !d.pauses.some((x) => !x.call);
    if (!d.pauses.length) this.now.textContent = d.note;
    else if (!p) this.now.textContent = 'Next pause opens a stock one minute after it stopped making highs. Play the clock as long as you like, then call it before it breaks.';
    else if (!p.call) this.now.textContent = `${p.ticker} ${p.date}. High ${p.high.toFixed(p.high < 1 ? 4 : 2)} at ${fmtClock(p.t_high, 0)}. Up means ${p.up_at.toFixed(p.high < 1 ? 4 : 2)} trades first, down means ${p.down_at.toFixed(p.high < 1 ? 4 : 2)}.`;
    else this.now.textContent = `${p.ticker} ${p.date} broke ${p.call.exit} at ${fmtClock(p.call.t_end, 0)}. You said ${p.call.call}${p.call.late ? ', after it had already broken, so it is not scored' : p.call.call === p.call.exit ? ': right' : ': wrong'}.`;
    this.score.textContent = s.n ? `${s.right} of ${s.n} right (${pct(s.right / s.n)}, 95% range ${pct(s.ci[0])} to ${pct(s.ci[1])}). Always saying the same thing would have got ${pct(s.always_one_way)}. Broke up after your "up" calls: ${s.by_call.up.broke_up} of ${s.by_call.up.n}; after your "down" calls: ${s.by_call.down.broke_up} of ${s.by_call.down.n}.${s.late ? ` ${s.late} late, not scored.` : ''}` : 'No calls yet.';
    const rows = d.pauses.filter((x) => x.call).sort((a, b) => b.call.at - a.call.at);
    this.list.innerHTML = rows.length ? `<table><thead><tr><th>Ticker</th><th>Date</th><th>Pause</th><th>You</th><th>Broke</th></tr></thead><tbody>${rows.map((x) => `<tr data-i="${x.id}"><td><b>${x.ticker}</b></td><td>${x.date}</td><td>${fmtClock(x.t_high, 0)}</td><td>${x.call.call}</td><td class="${x.call.call === x.call.exit ? 'pos' : 'neg'}">${x.call.exit}${x.call.late ? ' (late)' : ''}</td></tr>`).join('')}</tbody></table>` : '';
    this.list.querySelectorAll('tbody tr').forEach((tr) => { tr.onclick = () => this.open(d.pauses.find((x) => x.id === tr.dataset.i)); });
  }
}
