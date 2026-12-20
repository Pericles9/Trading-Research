// Node tests for static/engine/mbo.js against a LIVE Replay Terminal (mock engine + recording canvas, mockengine.mjs). Not part of pytest.
//   start a server on a spare port:   python -m Terminal.replay_terminal --port 8790 --no-browser
//   run:                              MBO_BASE=http://127.0.0.1:8790 node Terminal/replay_terminal/tests/js/mbo_layer_test.mjs [TICKER DATE]   (default WKHS 2020-06-24)
import { MboLayer, HeatStore } from '../../static/engine/mbo.js';
import { mkEngine, settle, rec, reqs, sleep, BASE, canvases } from './mockengine.mjs';
let fails = 0; const ok = (c, m) => { console.log((c ? 'PASS ' : 'FAIL ') + m); if (!c) fails++; };
const TK = process.argv[2] || 'WKHS', DATE = process.argv[3] || '2020-06-24';
const m0 = await (await fetch(`/api/day?ticker=${TK}&date=${DATE}`)).json();
const [d0, d1] = m0.data_ms, mid = (d0 + d1) / 2;
const bk0 = await (await fetch(`/api/mbo/book?ticker=${TK}&date=${DATE}&t=${mid}&p0=0&p1=1e6`)).arrayBuffer(); const { decode: dec0 } = await import('../../static/engine/data.js'); const bh = dec0(bk0).hdr;
const pm0 = (bh.best_bid + bh.best_ask) / 2; const P0 = +process.argv[4] || pm0 * 0.96, P1 = +process.argv[5] || pm0 * 1.04; console.log('price range', P0.toFixed(3), P1.toFixed(3));
const mk = (o) => { const e = mkEngine({ ticker: TK, date: DATE, ...o }); const L = new MboLayer(e); e.layer = L; return [e, L]; };
const heatReqs = () => reqs.filter((r) => r.url.includes('/api/mbo/heat'));
// ---- 1. hindsight: first paint, payload, then pan = strip only
let [e, L] = mk({ x0: mid - 150000, x1: mid + 150000, p0: P0, p1: P1 });
let n0 = reqs.length, t0 = performance.now(); L.refetch(); await settle(e, L);
let H = L.hs, s = L.stats;
console.log(`first paint: ${(performance.now() - t0 - 240).toFixed(0)} ms incl. settle slack | heat fetch ${s.lastHeatMs.toFixed(0)} ms, paint ${s.lastPaintMs.toFixed(0)} ms, ${(s.heatBytes / 1e3).toFixed(1)} kB, canvas ${H.W}x${H.Hc}, server grid ${H.ny} rows x ${H.capCols} cols, bin ${H.bin_ms} ms, row ${H.h}`);
ok(H && H.ready && s.rebuilds === 1 && heatReqs().length === 1, 'one heat request builds the picture');
ok(H.bin_ms / H.pxMs <= 1.0001 && H.bin_ms / H.pxMs >= 0.39, `server column (${H.bin_ms} ms) is at most one canvas pixel (${H.pxMs.toFixed(4)} ms)`);
const rowPx = H.Hc / H.ny; console.log('  canvas px per server row', rowPx.toFixed(2));
let c = rec(); L.drawHeat(c); const di = c.ops.find((o) => o[0] === 'drawImage');
ok(!!di && di[1] === canvases.indexOf(H.cv), 'drawHeat blits the one offscreen canvas');
const dest = di.slice(6); ok(dest[0] <= 1 && dest[0] + dest[2] >= e.L.pw - 1, `covers the view in time (dest x ${dest[0].toFixed(1)}..${(dest[0] + dest[2]).toFixed(1)})`);
console.log('  non-empty canvas pixels', (() => { const px = new Uint32Array(H.cv.rgba.buffer); let n = 0; for (const v of px) if (v) n++; return n; })(), 'of', H.W * H.Hc);
// pan right 20 %: must be a strip (explicit bin_ns/h/ny), never a rebuild
n0 = reqs.length; const span = e.view.x1 - e.view.x0, rb0 = s.rebuilds;
e.view.x0 += 0.7 * span; e.view.x1 += 0.7 * span; L.refetch(); await settle(e, L);
const nr = heatReqs().slice(-3);
ok(L.stats.rebuilds === rb0 && L.stats.strips >= 1, `pan right ${(0.7 * span / 1000).toFixed(0)} s: strip only (rebuilds ${L.stats.rebuilds}, strips ${L.stats.strips})`);
ok(nr.some((r) => r.url.includes('bin_ns=') && r.url.includes('&ny=')), 'strip request carries the held grid');
console.log(`  strip: ${(L.stats.heatBytes / 1e3).toFixed(1)} kB in ${L.stats.lastHeatMs.toFixed(0)} ms, paint ${L.stats.lastPaintMs.toFixed(1)} ms`);
// extend left too
e.view.x0 -= 1.4 * span; e.view.x1 -= 1.4 * span; L.refetch(); await settle(e, L);
ok(L.stats.rebuilds === rb0, 'pan back left by 1.4 spans: still strips (canvas holds 3 spans)');
// --- the extended store equals a fresh fetch on the same grid
const vlo = H.validLoMs() + 5 * H.bin_ms, vhi = H.validHiMs() - 5 * H.bin_ms;
const qs = new URLSearchParams({ ticker: TK, date: DATE, t0: vlo, t1: vhi, p0: H.p0, p1: H.p0 + H.ny * H.h, bin_ns: H.bin_ns, h: H.h, ny: H.ny, agg: H.agg });
const buf = await (await fetch('/api/mbo/heat?' + qs)).arrayBuffer(); const { decode } = await import('../../static/engine/data.js'); const d = decode(buf);
let diff = 0; for (let r = 0; r < d.hdr.ny; r++) for (let j = 0; j < d.hdr.nx; j++) { if (d.a.c[r * d.hdr.nx + j] !== H.cells[r * H.capCols + (d.hdr.col0 - H.baseCol) + j]) diff++; }
ok(diff === 0 && d.hdr.nx > 100, `store after strips == fresh fetch of the same columns (${d.hdr.nx} cols x ${d.hdr.ny} rows, ${diff} differing cells)`);
// zoom in x4 about the centre: rebuild (finer columns)
const cx = (e.view.x0 + e.view.x1) / 2, sp = e.view.x1 - e.view.x0; e.view.x0 = cx - sp / 8; e.view.x1 = cx + sp / 8; const rb1 = L.stats.rebuilds; L.refetch(); await settle(e, L);
ok(L.stats.rebuilds === rb1 + 1 && L.hs !== H && L.hs.bin_ms < H.bin_ms, `zoom in 4x: one rebuild at a finer column (${H.bin_ms} -> ${L.hs.bin_ms} ms)`);
H = L.hs;
// ---- recolor: no request
n0 = reqs.length; e.cfg.mboSide = false; L.recolor(); e.cfg.mboScale = 5000; L.recolor(); await sleep(150);
ok(reqs.length === n0, 'side tint / fixed scale change: repaint from the store, zero requests');
ok(L.hs.qhi === Math.min(127, 1 + Math.floor(126 * Math.log1p(5000) / Math.log1p(1e6))), `fixed scale 5,000 sh sets the top of the ramp (q ${L.hs.qhi})`);
e.cfg.mboSide = true; e.cfg.mboScale = 0; L.recolor();
// ---- agg change: rebuild
const rb2 = L.stats.rebuilds; e.cfg.mboAgg = 'mean'; L.refetch(); await settle(e, L); ok(L.stats.rebuilds === rb2 + 1 && L.hs.agg === 'mean', 'peak -> mean rebuilds on the same view'); e.cfg.mboAgg = 'peak'; L.refetch(); await settle(e, L);
// ---- hover + profile
e.mouse = { x: 700, y: 300 }; L.pointer(); await settle(e, L); const hv = L.hover(e.mouse); console.log('hover text:\n' + hv.split('\n').map((x) => '   ' + x).join('\n'));
ok(/resting/.test(hv) && /MBO/.test(hv), 'hover readout has the exact book line'); c = rec(); L.draw(c); ok(c.text.some((t) => /book \d\d:/.test(t)), 'depth profile labelled with its time');
// ---- 2. replay: clip at the clock
const clock = mid; const rq0 = reqs.length;
[e, L] = mk({ x0: clock - 120000, x1: clock + 60000, p0: P0, p1: P1, clock, cfg: { mboTrades: true } });
L.refetch(); await settle(e, L); H = L.hs; c = rec(); L.drawHeat(c);
const clipOp = c.ops.find((o) => o[0] === 'clip' && o[1].some((q) => q[0] === 'R' && q[3] < e.L.pw)); const clip = clipOp && clipOp[1].find((q) => q[0] === 'R'); const xClock = (clock - e.view.x0) * e.L.pw / (e.view.x1 - e.view.x0);
ok(!!clip && Math.abs(clip[3] - xClock) < 0.01, `replay: heat clipped at the clock x (${clip && clip[3].toFixed(1)} vs ${xClock.toFixed(1)})`);
const cc = H.colOfMs(clock) - H.baseCol; let beyond = 0; for (let r = 0; r < H.ny; r++) for (let j = cc + 1; j < H.capCols; j++) if (H.cells[r * H.capCols + j]) beyond++;
ok(beyond === 0, `replay: no cell in the store after the clock column (${beyond})`);
ok(reqs.slice(rq0).filter((r) => r.url.includes('/api/mbo/heat')).every((r) => r.url.includes('clock=')), 'replay: every heat request carries the clock');
// advance the clock 3 s: tail strip only, small
n0 = reqs.length; const rb3 = L.stats.rebuilds; e.clockMs = clock + 3000; e.view.x0 += 3000; e.view.x1 += 3000; L.refetch(); await settle(e, L);
ok(L.stats.rebuilds === rb3, 'clock +3 s: no rebuild'); const tail = heatReqs().slice(-1)[0]; console.log('  tail request:', tail.url.replace(/ticker.*?&t0/, 't0').slice(0, 200), `| ${(L.stats.heatBytes / 1e3).toFixed(2)} kB`);
ok(L.stats.heatBytes < 20000, 'tail strip is small'); H = L.hs;
const cc2 = H.colOfMs(clock + 3000) - H.baseCol; let beyond2 = 0; for (let r = 0; r < H.ny; r++) for (let j = cc2 + 1; j < H.capCols; j++) if (H.cells[r * H.capCols + j]) beyond2++; ok(beyond2 === 0, 'after the tail strip: nothing past the new clock');
// step back 20 s: trimmed immediately by _heat, never drawn past the clock
e.clockMs = clock - 20000; e.view.x0 = e.clockMs - 120000; e.view.x1 = e.clockMs + 60000; L.refetch(); await settle(e, L); H = L.hs;
const cc3 = H.colOfMs(e.clockMs) - H.baseCol; let beyond3 = 0; for (let r = 0; r < H.ny; r++) for (let j = cc3 + 1; j < H.capCols; j++) if (H.cells[r * H.capCols + j]) beyond3++;
ok(beyond3 === 0, 'step back 20 s: store holds nothing after the new clock (' + beyond3 + ')');
// trades: clipped at the clock
const tb = L.tr.buf; ok(tb && tb.hdr.has, 'trades loaded'); if (tb) { const A = tb.a; let late = 0; for (let i = 0; i < A.t.length; i++) if (A.t[i] > e.clockMs + 1e-9) late++; ok(late === 0 && tb.hdr.t1_ms <= e.clockMs + 1e-9, `trades: none after the clock (n ${A.t.length}, mode ${tb.hdr.mode})`); }
c = rec(); L.drawTrades(c); console.log('  bubbles drawn', c.ops.filter((o) => o[0] === 'arc').length);
// ---- 2b. replay playback: the clock runs 40 steps of 400 ms with the view following it (the chart's follow mode)
{
  let ck = mid; const sp0 = 180000; const [e5, L5] = mk({ x0: ck - 0.8 * sp0, x1: ck + 0.2 * sp0, p0: P0, p1: P1, clock: ck }); e5.view.x1 = e5.view.x0 + sp0; L5.refetch(); await settle(e5, L5);
  const rq = reqs.length, rb = L5.stats.rebuilds, st0 = L5.stats.strips; let maxBytes = 0, bad = 0, paintMax = 0;
  for (let i = 0; i < 40; i++) {
    ck += 400; e5.clockMs = ck; const v = e5.view, sp = v.x1 - v.x0; if (ck > v.x0 + sp * 0.92) { v.x0 = ck - sp * 0.8; v.x1 = v.x0 + sp; }
    const f0 = L5.stats.heatFetches; L5.refetch(); await sleep(110); const Hh = L5.hs; if (L5.stats.heatFetches > f0) { maxBytes = Math.max(maxBytes, L5.stats.heatBytes); if (process.env.DBG) console.log('  strip', i, (L5.stats.heatBytes / 1e3).toFixed(1), 'kB', heatReqs().slice(-1)[0].url.replace(/ticker.*?&t0/, 't0')); } paintMax = Math.max(paintMax, L5.stats.lastPaintMs);
    const cc5 = Hh.colOfMs(ck) - Hh.baseCol; for (let r = 0; r < Hh.ny && !bad; r++) for (let j = cc5 + 1; j < Hh.capCols; j++) if (Hh.cells[r * Hh.capCols + j]) { bad++; break; }
  }
  await settle(e5, L5);
  console.log(`playback 40 x 400 ms: ${reqs.length - rq} requests, ${L5.stats.strips - st0} tail strips, ${L5.stats.rebuilds - rb} rebuilds, largest tail response ${(maxBytes / 1e3).toFixed(1)} kB, worst paint ${paintMax.toFixed(1)} ms`);
  ok(bad === 0, 'playback: the store never held a cell after the clock'); ok(L5.stats.rebuilds - rb <= 1, 'playback: at most one rebuild while the view follows 16 s of clock'); ok(maxBytes < 100000, 'playback: tail responses stay small');
}
// ---- 3. nothing asked when off / unavailable
for (const [name, o] of [['no MBO on this day', { avail: false }], ['MBO switch off', { cfg: { mbo: false } }]]) { const [e2, L2] = mk({ x0: 1e6, x1: 2e6, p0: 1, p1: 2, ...o }); const n = reqs.length; L2.refetch(); await sleep(100); ok(reqs.length === n, `${name}: zero requests`); }
const [e3, L3] = mk({ x0: 1e6, x1: 2e6, p0: 1, p1: 2, cfg: { mboHeat: false, mboLines: false, mboProfile: false } }); { const n = reqs.length; L3.refetch(); await sleep(100); ok(reqs.length === n, 'all sub-layers off: zero requests'); }
console.log(fails ? `\n${fails} FAILED` : '\nall passed'); process.exit(fails ? 1 : 0);
