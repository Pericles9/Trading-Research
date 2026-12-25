// Transport panel: Replay/Hindsight toggle, play/step/speed, jump-to, markers, scrub bar. Drives the ONE shared clock.
import { SPEEDS, parseClock } from '../engine/clock.js';
import { Scrub } from '../engine/panels.js';
import { fmtClock } from '../engine/format.js';
import { Panel } from './panel.js';
import { svg } from './icons.js';
import { App, bus, ctxOf, j, primaryChart } from './store.js';

export class TransportPanel extends Panel {
  constructor() { super('transport', 'Clock'); }

  build() {
    this.body.innerHTML = `
      <canvas class="scrub" id="scrub" title="drag to move the clock"></canvas>
      <div class="trow">
        <span class="grp" id="viewMode" title="Replay: nothing after the clock is drawn or scaled. Hindsight: the whole day is drawn and the clock is a line.">
          <button data-vm="hindsight" title="Hindsight: the whole day is drawn, the clock is a line">${svg('hindsight', '', 'Hindsight')}</button><button data-vm="replay" title="Replay: nothing after the clock is drawn or scaled">${svg('replay', '', 'Replay')}</button></span>
        <button id="tStart" title="jump to the first print">${svg('skip-start')}</button><button id="tBack" title="step back (←)">${svg('step-back')}</button>
        <button id="tPlay" class="play" title="play / pause (Space)">${svg('play')}</button><button id="tFwd" title="step forward (→)">${svg('step-fwd')}</button>
        <select id="stepUnit" title="step size"><option value="print">1 print</option><option value="1000">1 second</option><option value="60000">1 minute</option></select>
        <span class="grp" id="speeds"></span>
      </div>
      <div class="trow">
        <input id="jumpTo" size="12" placeholder="HH:MM:SS.mmm" spellcheck="false" title="jump to a time (ET)"><button id="jumpGo" title="jump to that time">${svg('go', '', 'Go')}</button>
        <button id="mPrev" title="previous marker (Shift+N)">${svg('marker-prev')}</button><button id="mNext" title="next marker (N): crossing, gap, open, close">${svg('marker-next')}</button>
        <button id="follow" title="keep the clock in view during replay">${svg('follow', '', 'Follow')}</button>
        <b id="clockText">--:--:--.---</b><span id="clockInfo" class="dim"></span>
      </div>`;
    const $ = (s) => this.body.querySelector(s);
    this.$ = $;
    this.scrub = new Scrub($('#scrub'), { get meta() { const c = primaryChart(null); return c && c.engine.meta; }, get cfg() { const c = primaryChart(null); return c ? c.engine.cfg : { mode: 'dots' }; },
      get trades() { const c = primaryChart(null); return c ? c.engine.trades : {}; }, get bars() { const c = primaryChart(null); return c ? c.engine.bars : {}; },
      get startMs() { const c = primaryChart(null); return c ? c.engine.startMs : null; },
      get replay() { return App.replay; }, _visibleMarkers() { const c = primaryChart(null); return c ? c.engine._visibleMarkers() : []; } }, App.clock);
    this.renderSpeeds();
    $('#tPlay').onclick = () => App.clock.toggle();
    $('#tStart').onclick = () => App.clock.set(App.clock.lo, { jump: true });
    $('#tBack').onclick = () => this.stepBy(-1); $('#tFwd').onclick = () => this.stepBy(1);
    $('#mPrev').onclick = () => this.jumpMarker(-1); $('#mNext').onclick = () => this.jumpMarker(1);
    $('#jumpGo').onclick = () => { const t = parseClock($('#jumpTo').value); if (t == null) { $('#jumpTo').style.borderColor = '#d9645f'; return; } $('#jumpTo').style.borderColor = ''; App.clock.set(t, { jump: true }); };
    $('#jumpTo').onkeydown = (e) => { if (e.key === 'Enter') $('#jumpGo').click(); };
    $('#follow').onclick = () => { App.follow = !App.follow; bus.emit('follow'); this.paint(); };
    this.body.querySelectorAll('#viewMode button').forEach((b) => { b.onclick = () => this.setMode(b.dataset.vm === 'replay'); });
    this.off = [
      App.clock.on((kind, c) => {
        if (kind === 'tick' || kind === 'set') { $('#clockText').textContent = c.t == null ? '--:--:--.---' : fmtClock(c.t, 3); this.scrub.draw(); }
        if (kind === 'play' || kind === 'pause' || kind === 'speed' || (kind === 'tick' && !this._playing)) { this._playing = c.playing; $('#tPlay').innerHTML = svg(c.playing ? 'pause' : 'play'); $('#clockInfo').textContent = c.playing ? ` ${c.speed}× real time` : ''; }
        if (kind === 'speed') this.renderSpeeds();
      }),
      bus.on('mode', () => this.paint()), bus.on('day-opened', () => this.scrub.draw()),
    ];
    this.paint();
  }
  onDispose() { (this.off || []).forEach((f) => f && f()); }

  paint() {
    this.body.querySelectorAll('#viewMode button').forEach((b) => b.classList.toggle('on', (b.dataset.vm === 'replay') === App.replay));
    this.$('#follow').classList.toggle('on', App.follow !== false);
    this.scrub.draw();
  }
  renderSpeeds() {
    const el = this.$('#speeds'); el.textContent = '';
    for (const s of SPEEDS) { const b = document.createElement('button'); b.textContent = `${s}×`; b.className = s === App.clock.speed ? 'on' : ''; b.onclick = () => App.clock.setSpeed(s); el.appendChild(b); }
  }
  setMode(replay) { setReplayMode(replay); }

  jumpMarker(dir) { jumpMarker(dir); }
  stepBy(dir) { return stepBy(dir, this.$('#stepUnit').value); }
}


// ---- shared actions (the keyboard shortcuts use these even when no transport panel is open)
export function markerTimes() {
  const c = primaryChart(null), m = c && c.engine.meta, clock = App.clock; if (!m) return [];
  const ts = new Set([clock.lo, clock.hi]);
  if (m.rth_ms) { ts.add(m.rth_ms[0]); ts.add(m.rth_ms[1]); }
  for (const k of m.markers || []) { ts.add(k.t_ms); if (k.t_end_ms != null) ts.add(k.t_end_ms); }
  return [...ts].filter((x) => x >= clock.lo && x <= clock.hi).sort((a, b) => a - b);
}
export function jumpMarker(dir) {
  const ts = markerTimes(), c = App.clock.t ?? App.clock.lo;
  const t = dir > 0 ? ts.find((x) => x > c + 0.5) : [...ts].reverse().find((x) => x < c - 0.5);
  if (t != null) App.clock.set(t, { jump: true });
}
export async function stepBy(dir, unit = 'print') {
  const clock = App.clock; if (clock.t == null) return;
  const ch = primaryChart(null);
  if (unit === 'print') {
    if (!(ch && ch.cur)) return;
    const r = await j(`/api/step?ticker=${ch.cur.ticker}&date=${ch.cur.date}&from=${clock.t}&dir=${dir}`);
    if (r.t_ms != null) clock.set(r.t_ms, { jump: true });
  } else clock.set(clock.t + dir * +unit, { jump: true });
}
export function setReplayMode(on) { App.replay = on; bus.emit('mode'); }
