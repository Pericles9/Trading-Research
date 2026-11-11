// ClockStore: ONE shared replay clock. Time unit is ms since 04:00 ET (same as the chart). Every panel subscribes;
// none keeps its own notion of "now". Playback is wall-clock driven: market time advances by wallDelta x speed.
export const SPEEDS = [1, 2, 5, 10, 30, 60, 300, 1000];

export class ClockStore {
  constructor() {
    this.t = null; this.playing = false; this.speed = 1; this.lo = 0; this.hi = 0;
    this.listeners = new Set(); this._raf = 0; this._last = 0;
    this._tick = (now) => {
      if (!this.playing) return;
      const dt = Math.min(now - this._last, 250);            // a hidden tab must not leap the clock
      this._last = now;
      this.t = Math.min(this.hi, this.t + dt * this.speed);
      this._emit('tick');
      if (this.t >= this.hi) this.pause(); else this._raf = requestAnimationFrame(this._tick);
    };
  }
  on(fn) { this.listeners.add(fn); return () => this.listeners.delete(fn); }
  _emit(kind, extra = {}) { for (const fn of this.listeners) fn(kind, this, extra); }

  setRange(lo, hi) { this.lo = lo; this.hi = hi; if (this.t != null) this.t = Math.min(Math.max(this.t, lo), hi); }
  /** Move the clock. jump=true tells subscribers this is a discontinuity (scrub, step, jump-to), not playback. */
  set(ms, { jump = true } = {}) {
    this.t = Math.min(Math.max(ms, this.lo), this.hi);
    this._emit('set', { jump });
  }
  play() {
    if (this.t == null || this.playing) return;
    if (this.t >= this.hi) this.t = this.lo;
    this.playing = true; this._last = performance.now();
    this._raf = requestAnimationFrame(this._tick); this._emit('play');
  }
  pause() { if (!this.playing) return; this.playing = false; cancelAnimationFrame(this._raf); this._emit('pause'); }
  toggle() { this.playing ? this.pause() : this.play(); }
  setSpeed(s) { this.speed = s; this._emit('speed'); }
  faster() { const i = SPEEDS.indexOf(this.speed); this.setSpeed(SPEEDS[Math.min(SPEEDS.length - 1, i + 1)]); }
  slower() { const i = SPEEDS.indexOf(this.speed); this.setSpeed(SPEEDS[Math.max(0, i - 1)]); }
}

/** "HH:MM[:SS[.mmm]]" ET -> ms since 04:00, or null. */
export function parseClock(str) {
  const m = String(str).trim().match(/^(\d{1,2}):(\d{2})(?::(\d{2})(?:\.(\d{1,6}))?)?$/);
  if (!m) return null;
  const frac = m[4] ? parseFloat('0.' + m[4]) * 1000 : 0;
  return ((+m[1]) * 3600 + (+m[2]) * 60 + (+(m[3] || 0))) * 1000 + frac - 4 * 3600 * 1000;
}
