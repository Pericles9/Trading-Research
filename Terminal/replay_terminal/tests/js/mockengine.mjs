// Node harness: a mock ChartEngine + a recording 2D context, driving the real static/engine/mbo.js against a live server.
export const BASE = process.env.MBO_BASE || 'http://127.0.0.1:8790';
const realFetch = globalThis.fetch;
export const reqs = [];
globalThis.fetch = (u, o) => { const url = u.startsWith('/') ? BASE + u : u; reqs.push({ url: u, t: performance.now() }); return realFetch(url, o).then((r) => { const e = reqs.find((x) => x.url === u && x.bytes == null); if (e) e.status = r.status; return r; }); };
globalThis.ImageData = class { constructor(w, h) { this.width = w; this.height = h; this.data = new Uint8ClampedArray(w * h * 4); } };
export const canvases = [];
class Cv { constructor() { this.width = 0; this.height = 0; this.rgba = null; this.puts = 0; this.putPx = 0; canvases.push(this); }
  getContext() { const c = this; return { putImageData(img, dx, dy, sx = 0, sy = 0, sw = img.width, sh = img.height) { c.puts++; c.putPx += sw * sh;
    if (!c.rgba) c.rgba = new Uint8ClampedArray(img.width * img.height * 4); c.w = img.width;
    for (let y = sy; y < sy + sh; y++) c.rgba.set(img.data.subarray((y * img.width + sx) * 4, (y * img.width + sx + sw) * 4), (y * img.width + sx) * 4); } }; } }
globalThis.document = { createElement: () => new Cv() };
export function mkEngine(o) {
  const L = { pw: o.pw || 1400, ph: o.ph || 600 };
  const e = { meta: { ticker: o.ticker, date: o.date, mbo: { available: o.avail !== false } }, cfg: { mbo: true, log: false, mboHeat: true, mboLines: true, mboTrades: false, mboProfile: true, mboSide: true, mboAgg: 'peak', mboScale: 0, ...(o.cfg || {}) },
    view: { x0: o.x0, x1: o.x1, y0: o.p0, y1: o.p1 }, dayMs: 57600000, replay: !!o.clock, clockMs: o.clock ?? null, L, _dpr: o.dpr || 1, mouse: null,
    theme: { bid: '#3da57f', ask: '#d9645f', quoteWidth: 1, font: '11px sans', text: '#9a9ea3', textStrong: '#d1d3d7' }, _pw: () => L.pw, invalidate() { e.dirty = true; }, _updateHover() { e.hovers = (e.hovers || 0) + 1; } };
  let timer = null; e.layer = null;
  e._scheduleFetch = (d = 60) => { if (timer) return; timer = setTimeout(() => { timer = null; e.layer && e.layer.refetch(); }, d); };
  e._u = (p) => (e.cfg.log ? Math.log(p) : p); e._uinv = (u) => (e.cfg.log ? Math.exp(u) : u);
  e._Y = (p) => { const v = e.view; return L.ph - (e._u(p) - v.y0) / (v.y1 - v.y0) * L.ph; };
  e._priceAt = (py) => { const v = e.view; return e._uinv(v.y0 + (L.ph - py) / L.ph * (v.y1 - v.y0)); };
  e._X = (ms) => (ms - e.view.x0) * (L.pw / (e.view.x1 - e.view.x0)); e._msAt = (px) => e.view.x0 + px * (e.view.x1 - e.view.x0) / L.pw;
  return e;
}
export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
/** wait until the layer has no request in flight and nothing wants fetching (two quiet polls) */
export async function settle(e, L, maxMs = 8000) {
  const t0 = performance.now(); let quiet = 0;
  while (performance.now() - t0 < maxMs) {
    const busy = [L.ht, L.ln, L.tr, L.bk].some((s) => s.pending);
    if (!busy) { const n = reqs.length; L.refetch(); await sleep(120); if (reqs.length === n && ![L.ht, L.ln, L.tr, L.bk].some((s) => s.pending)) { if (++quiet >= 2) return performance.now() - t0; } else quiet = 0; } else await sleep(15);
  }
  throw new Error('settle timeout');
}
export function rec() {
  const ops = [], c = { ops, text: [], fillStyle: '#000', strokeStyle: '#000', lineWidth: 1, font: '', textAlign: 'left', textBaseline: 'alphabetic' };
  let path = [], dash = [];
  Object.assign(c, { save: () => ops.push(['save']), restore: () => ops.push(['restore']), beginPath: () => { path = []; }, moveTo: (x, y) => path.push(['M', x, y]), lineTo: (x, y) => path.push(['L', x, y]),
    rect: (x, y, w, h) => path.push(['R', x, y, w, h]), arc: (x, y, r) => path.push(['A', x, y, r]), clip: () => ops.push(['clip', path.slice()]),
    stroke: () => ops.push(['stroke', c.strokeStyle, c.lineWidth, dash.slice(), path.slice()]), fill: () => ops.push(['fill', c.fillStyle, path.slice()]), setLineDash: (d) => { dash = d; },
    fillRect: (x, y, w, h) => ops.push(['fillRect', c.fillStyle, x, y, w, h]), fillText: (t, x, y) => { c.text.push(t); ops.push(['text', t, x, y, c.fillStyle, c.textAlign, c.textBaseline, c.font]); },
    drawImage: (cv, ...a) => ops.push(['drawImage', canvases.indexOf(cv), ...a]), measureText: (t) => ({ width: t.length * 6 }) });
  return c;
}
import fs from 'node:fs';
/** write the ops and every canvas's pixels so a python script can composite a frame */
export function dump(dir, name, ops, w, h) {
  fs.writeFileSync(`${dir}/${name}.json`, JSON.stringify({ ops, w, h }));
  canvases.forEach((cv, i) => { if (cv.rgba) fs.writeFileSync(`${dir}/${name}.cv${i}.rgba`, Buffer.from(cv.rgba.buffer, cv.rgba.byteOffset, cv.rgba.byteLength)); });
  fs.writeFileSync(`${dir}/${name}.cvs.json`, JSON.stringify(canvases.map((cv) => cv.rgba ? { w: cv.w, h: cv.height } : null)));
}
