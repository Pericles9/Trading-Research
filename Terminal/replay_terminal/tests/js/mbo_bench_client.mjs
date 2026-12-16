import { MboLayer } from '../../static/engine/mbo.js';
import { decode } from '../../static/engine/data.js';
import { mkEngine, settle, rec, reqs, sleep, canvases } from './mockengine.mjs';
const [TK, DATE, dpr = '1'] = process.argv.slice(2);
const m0 = await (await fetch(`/api/day?ticker=${TK}&date=${DATE}`)).json(); const [d0, d1] = m0.data_ms, mid = (d0 + d1) / 2;
const bh = decode(await (await fetch(`/api/mbo/book?ticker=${TK}&date=${DATE}&t=${mid}&p0=0&p1=1e6`)).arrayBuffer()).hdr, pm = (bh.best_bid + bh.best_ask) / 2;
const med = (a) => [...a].sort((x, y) => x - y)[a.length >> 1];
console.log(`${TK} ${DATE} dpr ${dpr}: mid price ${pm.toFixed(2)}; viewport 1400x600 css px`);
console.log('view          wire kB   fetch+gunzip+decode ms (min/med)   build: ingest+decimate+LUT ms (min/med)   canvas px   drawHeat ms');
for (const [name, span, band] of [['full day', d1 - d0, 0.5], ['2 h', 7.2e6, 0.12], ['10 min', 6e5, 0.06], ['1 min', 6e4, 0.03], ['5 s', 5e3, 0.01], ['100 ms', 100, 0.005]]) {
  const fe = [], bu = [], dr = []; let wire = 0, cvpx = '', srv = '';
  for (let i = 0; i < 6; i++) {
    canvases.length = 0;
    const x0 = name === 'full day' ? 0 : mid - span / 2, x1 = name === 'full day' ? 57600000 : mid + span / 2;
    const e = mkEngine({ ticker: TK, date: DATE, x0, x1, p0: pm * (1 - band), p1: pm * (1 + band), dpr: +dpr, cfg: { mboLines: false, mboProfile: false } }); const L = new MboLayer(e); e.layer = L;
    L.refetch(); await settle(e, L, 60000); fe.push(L.stats.lastHeatMs); bu.push(L.stats.lastBuildMs); cvpx = `${L.hs.W}x${L.hs.Hc}`;
    const c = rec(), t = performance.now(); for (let k = 0; k < 20; k++) L.drawHeat(c); dr.push((performance.now() - t) / 20);
    if (i === 0) { const q = new URLSearchParams({ ticker: TK, date: DATE, t0: Math.max(0, x0 - (x1 - x0) / 2), t1: Math.min(57600000, x1 + (x1 - x0) / 2), p0: L.hs.p0, p1: L.hs.p0 + L.hs.ny * L.hs.h, bin_ns: L.hs.bin_ns, h: L.hs.h, ny: L.hs.ny, agg: 'peak' }); const r = await fetch('/api/mbo/heat?' + q); wire = +r.headers.get('content-length'); srv = r.headers.get('server-timing'); await r.arrayBuffer(); }
  }
  console.log(`${name.padEnd(12)} ${(wire / 1e3).toFixed(1).padStart(8)}   ${Math.min(...fe).toFixed(0).padStart(5)} / ${med(fe).toFixed(0).padStart(4)}                       ${Math.min(...bu).toFixed(0).padStart(4)} / ${med(bu).toFixed(0).padStart(4)}                       ${cvpx.padStart(9)}   ${med(dr).toFixed(2)}   server: ${srv}`);
}
process.exit(0);
