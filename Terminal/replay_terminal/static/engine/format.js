// Formatting + tick helpers. Time coordinate everywhere is float64 milliseconds since 04:00:00 ET of the session
// date (f64 resolves ~0.01 ns at the 5.76e7 ms day length, so the exact ns is recoverable by rounding).
export const DAY_START_MS = 4 * 3600 * 1000;
export const SESSION_MS = 16 * 3600 * 1000;      // one 04:00-20:00 slot; multi-day charts lay slots end to end

const p2 = (n) => String(n).padStart(2, '0');

/** "HH:MM:SS.mmm" (digits=3), "HH:MM:SS.mmmuuu" (digits=6), "HH:MM:SS" (0), "HH:MM" (-1). */
export function fmtClock(ms, digits = 3) {
  if (ms < 0 || ms > SESSION_MS) ms = ((ms % SESSION_MS) + SESSION_MS) % SESSION_MS;     // another session's slot: time of day
  let tot = ms + DAY_START_MS;
  const h = Math.floor(tot / 3600000); tot -= h * 3600000;
  const m = Math.floor(tot / 60000); tot -= m * 60000;
  const s = Math.floor(tot / 1000); tot -= s * 1000;
  if (digits < 0) return `${p2(h)}:${p2(m)}`;
  let out = `${p2(h)}:${p2(m)}:${p2(s)}`;
  if (digits >= 3) {
    let msPart = Math.floor(tot + 1e-9);
    if (digits === 3) return `${out}.${String(msPart).padStart(3, '0')}`;
    let us = Math.round((tot - msPart) * 1000);
    if (us >= 1000) { us -= 1000; msPart += 1; }
    return `${out}.${String(msPart).padStart(3, '0')}${String(us).padStart(3, '0')}`;
  }
  return out;
}

/** Exact nanosecond epoch (BigInt) of a ms-since-04:00 value, given the day's 04:00 epoch ns as a string. */
export function toEpochNs(ms, t0400NsStr) {
  return BigInt(t0400NsStr) + BigInt(Math.round(ms * 1e6));
}

export function fmtNum(v, d = 2) {
  if (!isFinite(v)) return '–';
  const a = Math.abs(v);
  if (a >= 1e9) return (v / 1e9).toFixed(2) + 'B';
  if (a >= 1e6) return (v / 1e6).toFixed(2) + 'M';
  if (a >= 1e4) return (v / 1e3).toFixed(1) + 'k';
  return v.toFixed(d);
}

export function fmtPrice(p) {
  if (!isFinite(p)) return '–';
  return Math.abs(p) >= 100 ? p.toFixed(2) : Math.abs(p) >= 1 ? p.toFixed(3).replace(/0$/, '') : p.toFixed(4).replace(/0$/, '');
}

const TIME_STEPS = [0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500,
  1000, 2000, 5000, 10000, 15000, 30000, 60000, 120000, 300000, 600000, 900000, 1800000, 3600000, 7200000, 14400000, 28800000, 57600000];

/** Time ticks for [x0,x1] ms at pxPerMs, spaced >= minPx apart, with labels sized to the step. */
export function timeTicks(x0, x1, pxPerMs, minPx = 96) {
  let step = TIME_STEPS[TIME_STEPS.length - 1];
  for (const s of TIME_STEPS) if (s * pxPerMs >= minPx) { step = s; break; }
  const digits = step < 1 ? 6 : step < 1000 ? 3 : step < 60000 ? 0 : -1;
  const out = [];
  for (let k = Math.ceil(x0 / step), n = 0; k * step <= x1 && n < 400; k++, n++) {
    const ms = k * step;
    out.push({ ms, label: fmtClock(ms, digits) });
  }
  return { step, ticks: out };
}

function niceStep(raw) {
  const e = Math.floor(Math.log10(raw)), f = raw / Math.pow(10, e);
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * Math.pow(10, e);
}

/** Linear ticks of value space. */
export function linearTicks(lo, hi, pixels, minPx = 38) {
  const n = Math.max(2, Math.floor(pixels / minPx));
  const step = niceStep((hi - lo) / n);
  const out = [];
  for (let v = Math.ceil(lo / step) * step, i = 0; v <= hi && i < 200; v += step, i++) out.push(+v.toFixed(10));
  return out;
}

/** Log ticks (1-2-5 style, denser when the range is narrow). Falls back to linear when the range is under 1.3x. */
export function logTicks(lo, hi, pixels, minPx = 38) {
  if (hi / lo < 1.3) return linearTicks(lo, hi, pixels, minPx);
  const out = [];
  const ratio = hi / lo;
  const mults = ratio > 30 ? [1, 2, 5] : ratio > 4 ? [1, 1.5, 2, 3, 5, 7] : [1, 1.2, 1.5, 1.8, 2, 2.5, 3, 3.5, 4, 5, 6, 7, 8, 9];
  for (let e = Math.floor(Math.log10(lo)); e <= Math.ceil(Math.log10(hi)); e++)
    for (const m of mults) { const v = m * Math.pow(10, e); if (v >= lo && v <= hi) out.push(v); }
  // thin to the pixel budget
  const keep = Math.max(2, Math.floor(pixels / minPx));
  if (out.length <= keep) return out;
  const stride = Math.ceil(out.length / keep);
  return out.filter((_, i) => i % stride === 0);
}
