// Per-second price tracks (tick-derived, from /api/tracks): last price and cumulative volume at the end of every second, for
// every name of a day, so list panels can follow the replay clock continuously with no request per frame.
// Replay reads the last COMPLETED second (clock - 1 s) so no print after the clock can enter; Hindsight reads the second
// containing the clock. `endMs` says up to when the value is known.
import { decode } from '../engine/data.js';

const sets = new Map();            // date -> TrackSet

export class TrackSet {
  constructor(date) { this.date = date; this.m = new Map(); this.requested = new Set(); this.done = 0; this.total = 0; this.listeners = new Set(); }
  has(ticker) { return this.m.has(ticker); }
  /** {price, vol, endMs} at the clock, or null (no print yet / no trades). */
  at(ticker, clockMs, replay) {
    const t = this.m.get(ticker); if (!t || !t.n) return null;
    const sec = Math.floor(clockMs / 1000) - (replay ? 1 : 0), k = Math.min(sec - t.s0, t.n - 1);
    if (k < 0) return null;
    const price = t.p[k]; if (!(price === price)) return null;                 // NaN
    return { price, vol: t.v[k], endMs: (t.s0 + k + 1) * 1000 };
  }
  /** Value of a per-second array at absolute second `sec` (seconds since 04:00): null before the first print, held after the last. */
  _at(ticker, key, sec) { const t = this.m.get(ticker); if (!t || !t.n) return null; const k = Math.min(sec - t.s0, t.n - 1); return k < 0 ? null : t[key][k]; }
  price(ticker, sec) { return this._at(ticker, 'p', sec); }
  /** Cumulative volume / print count through second `sec` (0 before the first print). */
  cumVol(ticker, sec) { const v = this._at(ticker, 'v', sec); return v == null ? 0 : v; }
  /** Cumulative dollar volume (sum of price x size) through second `sec`. */
  cumDol(ticker, sec) { const v = this._at(ticker, 'd', sec); return v == null ? 0 : v; }
  cumCnt(ticker, sec) { const v = this._at(ticker, 'c', sec); return v == null ? 0 : v; }
  /** The last second a reader may use at this clock: Replay = last COMPLETED second, Hindsight = the second holding the clock. */
  static secOf(clockMs, replay) { return Math.floor(clockMs / 1000) - (replay ? 1 : 0); }
  get complete() { return this.total > 0 && this.done >= this.total; }
}

export function trackSet(date) { if (!sets.has(date)) sets.set(date, new TrackSet(date)); return sets.get(date); }
export function clearTracks() { sets.clear(); }

/** Load tracks for `tickers` (skipping those already requested), 8 names per request, 2 requests at a time. */
export async function loadTracks(date, tickers, onProgress) {
  const ts = trackSet(date), todo = [...new Set(tickers)].filter((t) => !ts.requested.has(t));
  for (const t of todo) ts.requested.add(t);
  ts.total += todo.length;
  const chunks = []; for (let i = 0; i < todo.length; i += 8) chunks.push(todo.slice(i, i + 8));
  let next = 0;
  const worker = async () => {
    while (next < chunks.length) {
      const names = chunks[next++];
      try {
        const r = await fetch(`/api/tracks?date=${date}&tickers=${names.join(',')}`);
        if (r.ok) {
          const d = decode(await r.arrayBuffer());
          for (const h of d.hdr.tickers) ts.m.set(h.t, h.n ? { s0: h.s0, n: h.n, p: d.a[`p${h.i}`], v: d.a[`v${h.i}`], c: d.a[`c${h.i}`], d: d.a[`d${h.i}`] } : { s0: 0, n: 0 });
        }
      } catch (e) { /* the panel falls back to the minute bars */ }
      ts.done += names.length;
      if (onProgress) onProgress(ts);
    }
  };
  await Promise.all([worker(), worker()]);
  return ts;
}
