"""Cross-market panels (grid, overlay, leaderboard, activity strip) in headless Chrome (server on :8765). 2020-2024 days only.

  Replay lists only names whose alert the clock has reached, every number equals a brute-force read of the tick data at the clock,
  per-minute print counts equal the server's 1-minute bars, the watchlist works, clicks open names / move the clock, layouts keep
  the watchlist, and the panels keep up during playback.

    python -m Terminal.replay_terminal.scripts.crossmarket_check [DATE]
"""
import asyncio
import json
import sys

from .browser_harness import Browser

JS = r"""
(async () => {
  const A = window.__app, App = A.App, sleep = (ms) => new Promise(r => setTimeout(r, ms));
  App.settings = { ...App.settings, start_prior_close: false };           // these checks assume Replay starts at 04:00; the user's saved setting is not touched
  const out = { problems: [] }, bad = (s) => out.problems.push(s);
  const { trackSet } = await import('/static/app/tracks.js');
  const { Watch, clockSec, columns } = await import('/static/app/crossmarket.js');
  const { decode } = await import('/static/engine/data.js');
  const get = (t) => A.panelsOfType(t)[0];
  const stateAt = async (tk, date, ms) => (await (await fetch(`/api/state?ticker=${tk}&date=${date}&clock=${ms}&n=1`)).json());

  A.applyBuiltin('Cross-market'); await sleep(2500);
  const sc = get('scanner'), grid = get('grid'), ov = get('overlay'), lb = get('leaderboard'), act = get('activity');
  const date = sc._date; out.date = date;
  for (let i = 0; i < 200 && !trackSet(date).complete; i++) await sleep(100);
  out.tracks = [trackSet(date).done, trackSet(date).total];
  if (!trackSet(date).complete) bad('tracks did not finish loading');
  if (!App.replay) bad('Cross-market layout should start in Replay');
  const evs = sc.rows.filter(r => r.in_scope && r.tau_ms != null).sort((a, b) => a.tau_ms - b.tau_ms);
  if (evs.length < 6) { bad('too few events'); return JSON.stringify(out); }

  // ---- 1. at the start nothing has alerted: every panel is empty
  App.clock.set(0, { jump: true }); await sleep(700);
  for (const p of [grid, ov, lb, act]) if (p.universe().length) bad(`${p.type} lists ${p.universe().length} names before the first alert`);
  if (lb.rowsNow().length) bad('leaderboard has rows before the first alert');

  // ---- 2. mid-replay: the universe is exactly the alerts so far, and nothing later is anywhere
  const k = 5, clock = evs[k].tau_ms + 7300;
  App.clock.set(clock, { jump: true }); await sleep(900);
  const want = evs.filter(e => e.tau_ms <= clock).map(e => e.ticker).sort();
  out.universe = want;
  for (const p of [grid, ov, lb, act]) { const got = p.universe().map(r => r.ticker).sort(); if (got.join() !== want.join()) bad(`${p.type}: universe ${got} != alerts so far ${want}`); }
  const later = evs.filter(e => e.tau_ms > clock).map(e => e.ticker);
  const lbTickers = [...lb.cvWrap.querySelectorAll('tbody tr')].map(tr => tr.dataset.t);
  if (lbTickers.some(t => later.includes(t))) bad('leaderboard lists a name that has not alerted');
  if (grid.hits.some(h => later.includes(h.ticker)) || act.hits.some(h => later.includes(h.ticker))) bad('grid/activity show a name that has not alerted');

  // ---- 3. numbers equal a brute-force read of the tick data at the end of the completed second
  const ts = trackSet(date), { sec } = clockSec(), bound = (sec + 1) * 1000;
  const rows = lb.rowsNow(); out.leaderboard_top = rows.slice(0, 3).map(x => [x.r.ticker, x.price, x.pct]);
  let compared = 0;
  for (const x of rows.slice(0, 4)) {
    const now = await stateAt(x.r.ticker, date, bound - 0.000001), back = await stateAt(x.r.ticker, date, bound - 300000 - 0.000001), N = 5;
    if (!now.last) { if (x.price != null) bad(`${x.r.ticker}: price before the first print`); continue; }
    compared++;
    if (Math.abs(x.price - now.last.price) > 1e-5 * now.last.price) bad(`${x.r.ticker}: price ${x.price} != tick ${now.last.price}`);
    if (Math.abs(x.dayvol - now.volume) > 1e-6 * now.volume + 1) bad(`${x.r.ticker}: day volume ${x.dayvol} != tick ${now.volume}`);
    const v5 = now.volume - (back.volume || 0); if (Math.abs(x.vol - v5) > 1e-6 * v5 + 1) bad(`${x.r.ticker}: 5 min volume ${x.vol} != tick ${v5}`);
    const c5 = (now.n_prints - (back.n_prints || 0)) / N; if (Math.abs(x.rate - c5) > 1e-9) bad(`${x.r.ticker}: trades/min ${x.rate} != tick ${c5}`);
    const pc = x.r.prior_close_exact ? (now.last.price / x.r.prior_close_exact - 1) * 100 : null; if (pc != null && Math.abs(x.pct - pc) > 1e-4) bad(`${x.r.ticker}: % ${x.pct} != ${pc}`);
  }
  out.compared = compared; if (compared < 3) bad('too few brute-force comparisons');
  const pcts = rows.map(x => x.pct).filter(x => x != null); if (!pcts.every((v, i) => i === 0 || pcts[i - 1] >= v)) bad('leaderboard is not sorted by % from prior close');

  // ---- 4. activity strip: per-minute prints equal the server's 1-minute bars; minutes after the clock are not drawn
  const tk = evs[0].ticker, bars = new Map();
  const bb = decode(await (await fetch(`/api/lod/bars?ticker=${tk}&date=${date}&t0=0&t1=57600000&seconds=60&max_bars=8000`)).arrayBuffer());
  for (let i = 0; i < bb.a.bar.length; i++) bars.set(bb.a.bar[i], bb.a.n[i]);
  const pm = act.perMinute(ts, tk); let mism = 0, nz = 0;
  for (let m = 0; m < 960; m++) { const e = bars.get(m) || 0; if (pm[m] !== e) mism++; if (e) nz++; }
  out.activity = { ticker: tk, minutes_with_prints: nz, mismatches: mism }; if (mism) bad(`activity per-minute counts differ from the 1-minute bars in ${mism} minutes`);
  const cm = Math.floor((sec + 1) / 60);
  for (const m of [cm + 1, cm + 30, 900]) if (act.count(ts, tk, m, sec, true) !== null) bad(`activity minute ${m} has a count after the clock`);
  const part = act.count(ts, tk, cm, sec, true), exp = ts.cumCnt(tk, sec) - ts.cumCnt(tk, cm * 60 - 1); if (part !== exp) bad(`partial minute ${part} != ${exp}`);

  // ---- 5. grid and overlay series stop at the clock
  const t1 = want[0], cols = 200, a = Math.max(0, sec - 1800), b = sec + 60, d = columns(ts, t1, a, b, cols, sec);
  let lastOk = -1; for (let c = 0; c < cols; c++) if (d.last[c] === d.last[c]) lastOk = c;
  const endSec = a + ((lastOk + 1) * (b - a)) / cols; out.series_end = { end_sec: endSec, clip_sec: sec };
  if (endSec > sec + (b - a) / cols + 1e-6) bad('a series column extends past the clock');
  if (!(ov._dom && ov._dom.series.length)) bad('overlay drew no lines');

  // ---- 6. clicks: grid cell -> linked chart opens the name; activity heat -> clock
  const ch = get('chart'), other = want.find(t => t !== (ch ? ch.cur.ticker : ''));
  if (ch) {
    grid.onPointer('click', { ticker: other }); await sleep(1500); if (ch.cur.ticker !== other) bad('grid click did not open the ticker');
    if (Math.abs(App.clock.t - clock) > 1) bad('opening a name from the grid moved the clock');
  }
  act.onPointer('click', { heat: true, ticker: want[0], px: act._geo.plotX + 100.5 * act._geo.mw }); await sleep(400);
  out.activity_click_clock = App.clock.t; if (Math.abs(App.clock.t - (100 * 60000 + 30000)) > 1) bad('activity click did not set the clock');
  App.clock.set(clock, { jump: true }); await sleep(600);

  // ---- 7. watchlist: picks are listed (even a name that has not alerted), clipped at the clock; layouts keep it
  Watch.clear(date); grid.setSetting('source', 'watch'); await sleep(400);
  if (grid.universe().length) bad('empty watchlist should list nothing');
  const target = evs[evs.length - 1].ticker;
  Watch.add(date, [target, want[0]]); await sleep(1200);
  const gu = grid.universe().map(r => r.ticker); out.watch_universe = gu;
  if (gu.join() !== [target, want[0]].join()) bad('watchlist universe wrong');
  const addBtn = sc.tableWrap.querySelector('tbody tr .addw'); if (!addBtn) bad('no + button in the scanner rows'); else { const before = Watch.list(date).length; addBtn.click(); if (Watch.list(date).length < before) bad('watchlist lost names'); }
  const snap = A.capture('t'); if (!snap.watch || !(snap.watch[date] || []).includes(target)) bad('layout capture does not carry the watchlist');
  Watch.clear(date); A.apply(JSON.parse(JSON.stringify(snap))); await sleep(2500);
  if (!(App.watch[date] || []).includes(target)) bad('layout apply did not restore the watchlist');
  Watch.clear(date); get('grid').setSetting('source', 'alerts');

  // ---- 8. hindsight lists every alert
  document.querySelector('#viewMode button[data-vm="hindsight"]').click(); await sleep(900);
  out.hindsight_universe = get('grid').universe().length; if (out.hindsight_universe !== evs.length) bad(`hindsight grid should list all ${evs.length} alerts, lists ${out.hindsight_universe}`);
  document.querySelector('#viewMode button[data-vm="replay"]').click(); await sleep(600);

  // ---- 9. playback: every panel keeps up (draw time, no stall)
  const P = [get('grid'), get('overlay'), get('leaderboard'), get('activity')], times = {};
  for (const p of P) { times[p.type] = []; const o = p.draw.bind(p); p.draw = () => { const t0 = performance.now(); o(); times[p.type].push(performance.now() - t0); }; }
  App.clock.pause(); App.clock.set(evs[0].tau_ms - 20000, { jump: true }); await sleep(500); App.clock.setSpeed(300); App.clock.play(); await sleep(5000); App.clock.pause();
  out.playback_draw_ms = Object.fromEntries(Object.entries(times).map(([k2, v]) => { v.sort((x, y) => x - y); return [k2, { n: v.length, median: +v[v.length >> 1].toFixed(1), max: +v[v.length - 1].toFixed(1) }]; }));
  for (const [k2, v] of Object.entries(out.playback_draw_ms)) { if (v.n < 8) bad(`${k2} drew only ${v.n} times in 5 s of playback`); if (v.median > 40) bad(`${k2} median draw ${v.median} ms`); }
  // ---- 10. overlay: the Cumulative line is every name's line added together (column by column), in $ volume and in % mode; nothing past the clock
  const ovp = get('overlay'); App.clock.pause(); App.clock.set(evs[Math.min(evs.length - 1, 7)].tau_ms + 90000, { jump: true }); await sleep(900);
  ovp.setSetting('sum', true); ovp.setSetting('log', false); ovp.setSetting('maxNames', 60); ovp.setSetting('align', 'time'); await sleep(500);
  const grabTotal = () => { let tl = null; const o = ovp._line.bind(ovp); ovp._line = (ctx, sr, ...rest) => { if (sr.total) tl = sr; return o(ctx, sr, ...rest); }; ovp.draw(); ovp._line = o; return tl; };
  const checkSum = (label) => {
    const tl = grabTotal(), dom = ovp._dom, res = { series: dom ? dom.series.length : 0 };
    if (!dom || !dom.series.length) { bad(`${label}: overlay drew no lines`); return res; }
    if (!tl) { bad(`${label}: no cumulative line drawn`); return res; }
    let worst = 0, cols = 0, last = -1;
    for (let c = 0; c < dom.cols; c++) {
      let sum = 0, any = false; for (const sr of dom.series) if (sr.ys[c] === sr.ys[c]) { sum += sr.ys[c]; any = true; }
      if (!any) { if (tl.ys[c] === tl.ys[c]) bad(`${label}: cumulative line has a value in column ${c} where no line does`); continue; }
      cols++; last = c; const d = Math.abs(tl.ys[c] - sum) / (Math.abs(sum) + 1e-9); if (d > worst) worst = d;
    }
    res.columns = cols; res.worst_rel_diff = worst; if (cols < 10) bad(`${label}: too few columns to compare`); if (worst > 1e-3) bad(`${label}: cumulative line differs from the sum of the lines (rel ${worst})`);
    const colSec = (dom.b - dom.a) / dom.cols, endSec = dom.a + (last + 1) * colSec; if (endSec > clockSec().sec + 1 + colSec) bad(`${label}: a column extends past the clock`);
    return res;
  };
  ovp.setSetting('metric', 'pct'); await sleep(500); out.sum_pct = checkSum('% mode');
  ovp.setSetting('metric', 'dvol'); await sleep(500); out.sum_dollar = checkSum('$ mode');
  // $ per minute: the last column's total equals the sum of every name's dollars in that column's seconds, from the tick tracks
  { const dom = ovp._dom, ts2 = trackSet(date), sec2 = clockSec().sec, colSec = (dom.b - dom.a) / dom.cols; let lc = -1; const tl = grabTotal(); for (let c = 0; c < dom.cols; c++) if (tl.ys[c] === tl.ys[c]) lc = c;
    let want2 = 0, n2 = 0; const s0 = Math.floor(dom.a + (lc * (dom.b - dom.a)) / dom.cols), s1 = Math.min(Math.floor(dom.a + ((lc + 1) * (dom.b - dom.a)) / dom.cols) - 1, sec2);
    for (const r of ovp.universe()) { const t = ts2.m.get(r.ticker); if (!t || !t.n || s1 - t.s0 < 0) continue; const k0 = Math.max(0, s0 - t.s0), k1 = Math.min(s1 - t.s0, t.n - 1); if (k1 < k0) continue; want2 += ((t.d[k1] - (k0 > 0 ? t.d[k0 - 1] : 0)) / (k1 - k0 + 1)) * 60; n2++; }
    out.sum_dollar.last_column = { total: tl.ys[lc], from_tracks: want2, names: n2, colSec }; if (Math.abs(tl.ys[lc] - want2) > 1e-4 * want2 + 1) bad(`last-column total ${tl.ys[lc]} != tick-track dollars ${want2}`); }
  // log axis and aligned on the alert: still draws, total included
  ovp.setSetting('log', true); ovp.setSetting('align', 'alert'); await sleep(600); out.sum_dollar_log_alert = { lines: ovp._dom ? ovp._dom.series.length : 0, total: !!grabTotal() };
  if (!out.sum_dollar_log_alert.lines || !out.sum_dollar_log_alert.total) bad('$ overlay (log, aligned on alert) did not draw its lines and cumulative line');
  ovp.setSetting('sum', false); await sleep(400); if (grabTotal()) bad('cumulative line still drawn with the toggle off');
  ovp.setSetting('sum', true); ovp.setSetting('metric', 'pct'); ovp.setSetting('align', 'time'); ovp.setSetting('log', false); await sleep(400);
  out.ok = out.problems.length === 0;
  return JSON.stringify(out);
})()
"""


async def main(date="2023-05-05", w=1900, h=1050):
    async with Browser(w, h) as b:
        await b.goto(f"http://127.0.0.1:8765/#{date}/ABOS")
        await b.wait_js("window.__ready", 60)
        await asyncio.sleep(2.0)
        r = json.loads(await b.js(JS))
        r["console"] = b.console[:8]
        print(json.dumps(r, indent=1))
        return r


if __name__ == "__main__":
    a = sys.argv[1:]
    sys.exit(0 if asyncio.run(main(*a)).get("ok") else 1)
