"""Stage 5 in headless Chrome (server on :8765): indicators (no look-ahead, lag, sub-panes), print filter, annotations, bookmarks,
theme editor, layout PNG, and layouts keeping all of it. 2020-2024 days only.

    python -m Terminal.replay_terminal.scripts.stage5_check [DATE TICKER]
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
  const chart = () => A.panelsOfType('chart')[0];
  const settle = async (ms = 800) => { for (let i = 0; i < 150; i++) { await sleep(80); const c = chart(); if (c.engine && !c.engine.trades.inflight && !c.engine.quotes.inflight && !c.engine.bars.inflight) break; } await sleep(ms); };
  const J = async (u, o) => (await fetch(u, o)).json();
  const post = (u, b, m = 'POST') => J(u, { method: m, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) });
  A.applyBuiltin('Single event'); await settle(2000);
  const ch = chart(), E = ch.engine, { ticker, date } = ch.cur; out.ticker = ticker; out.date = date;
  const dm = E.meta.data_ms; const span = dm[1] - dm[0];

  // ---- 1. indicators: every plug-in at once (price overlays, several outputs, bands, and one sub-pane each for the rest)
  const lst = await J('/api/indicators'), specs = lst.indicators; out.available = specs.map(s => s.id);
  if (!['vwap', 'trades_per_min', 'spread_roll'].every(id => out.available.includes(id))) bad('example indicators missing from /api/indicators');
  if (Object.keys(lst.errors || {}).length) bad(`plug-ins not offered: ${Object.keys(lst.errors).join(', ')}`);
  const nSubs = specs.filter(s => s.pane === 'sub').length;
  document.querySelector('#viewMode button[data-vm="hindsight"]').click(); await settle(500);
  const defaults = (sx) => Object.fromEntries(sx.params.map(q => [q.key, q.default]));
  ch.setSetting('indicators', specs.map((sx, i) => ({ key: sx.id + '-t', id: sx.id, params: defaults(sx), lagMs: 0, color: sx.color })));
  E.fitData(); await settle(1500);
  out.hindsight = {}; for (const a of E.x.active) { const d = E.x.data.get(a.key); out.hindsight[a.id] = d ? { n: d.t.length, finite: d.v.filter(x => x === x).length } : null; if (!d || !d.v.some(x => x === x)) bad(`indicator ${a.id} drew no values in Hindsight`); }
  if (E.L.subs.length + E.L.hiddenSubs !== nSubs) bad(`expected ${nSubs} sub-panes, got ${E.L.subs.length} shown + ${E.L.hiddenSubs} hidden`);
  const sub0 = E.L.subs[0]; out.layout = { price_h: E.L.ph, sub_h: sub0 && sub0.h, subs: E.L.subs.length, hidden: E.L.hiddenSubs, h: E._h };
  if (!(sub0.h >= 16) || !(E.L.ph >= 0.38 * (E._h - 22))) bad('sub-pane layout leaves no room for the price pane');
  for (const a of E.x.active) { if (E.x.errors.get(a.key)) bad(`${a.id}: ${E.x.errors.get(a.key)}`); for (const o of a.outs) { const d = E.x.data.get(a.key), hm = a.spec.heatmap; if (hm && o.key === hm.key) { const h = d && d.heat && d.heat[o.key]; if (!h || !h.z.some(x => x === x)) bad(`${a.id}.${o.key}: no heat-map values`); continue; } if (!d || !d.lines[o.key] || !d.lines[o.key].some(x => x === x)) bad(`${a.id}.${o.key}: no values`); } }
  if (E.L.bottom > E._h - 22 + 1) bad('panes overflow the chart');
  // ---- replay: values stop at the clock, equal the Hindsight values at the same times, and a stepped-back clock hides what was shown
  const clock = dm[0] + span * 0.5;
  document.querySelector('#viewMode button[data-vm="replay"]').click(); await settle(400);
  App.clock.pause(); App.clock.set(clock, { jump: true }); await settle(1500);
  out.replay_clock = clock;
  const hind = {}; for (const a of E.x.active) { const r = await J(`/api/indicator?id=${a.id}&ticker=${ticker}&date=${date}&t0=0&t1=57600000&n=2000`); hind[a.id] = r; }
  for (const a of E.x.active) {
    const d = E.x.data.get(a.key); if (!d || !d.t.length) { bad(`${a.id}: no replay data`); continue; }
    const tmax = Math.max(...d.t); if (tmax > clock + 1e-6) bad(`${a.id}: replay value stamped ${tmax} after the clock ${clock}`);
    const v = await J(`/api/indicator?id=${a.id}&ticker=${ticker}&date=${date}&t0=0&t1=57600000&n=300&clock=${clock}&verify=1`);
    if (v.peek_free !== true) bad(`${a.id}: verify says it peeks`);
    if (Math.max(...v.t) > clock + 1e-6) bad(`${a.id}: server grid passed the clock`);
    // same time, same number: replay (cut feed) vs the full-day computation
    const full = await J(`/api/indicator?id=${a.id}&ticker=${ticker}&date=${date}&t0=0&t1=57600000&n=300`);      // same grid, no clock: the whole day is readable
    let worst = 0, cmp = 0; for (let i = 0; i < v.t.length; i++) { const x = v.v[i], y = full.v[i]; if (x == null || y == null) { if ((x == null) !== (y == null)) bad(`${a.id}: NaN pattern differs at ${v.t[i]}`); continue; } cmp++; worst = Math.max(worst, Math.abs(x - y) / (Math.abs(y) + 1e-9)); }
    out['replay_vs_full_' + a.id] = { compared: cmp, worst_rel_diff: worst }; if (worst > 1e-9) bad(`${a.id}: replay value differs from the full-day value (${worst})`);
  }
  // ---- lag: a lagged VWAP lags
  const l0 = await J(`/api/indicator?id=vwap&ticker=${ticker}&date=${date}&t0=${clock - 600000}&t1=${clock}&n=50&clock=${clock}`), l1 = await J(`/api/indicator?id=vwap&ticker=${ticker}&date=${date}&t0=${clock - 600000}&t1=${clock}&n=50&clock=${clock}&lag=120000`);
  out.lag = { same_points: l0.t.length === l1.t.length, differs: l0.v.some((x, i) => x !== l1.v[i]) }; if (!out.lag.differs) bad('a 2 minute lag changed nothing');
  // layout round trip keeps the indicators and the filter
  const snap = A.capture('t'); const panelState = JSON.stringify(snap).includes('trades_per_min'); if (!panelState) bad('layout capture lost the indicators');
  ch.setSetting('indicators', []); await settle(300); if (E.L.subs.length) bad('sub-panes remain after removing the indicators');

  // ---- 2. print filter
  document.querySelector('#viewMode button[data-vm="hindsight"]').click(); await settle(500);
  E.fitSession(); await settle(1500);
  const cnt = () => { const b = E.trades.detail || E.trades.coarse; return b ? b.hdr.n_in_view : -1; };
  const n0 = cnt(); const known = Object.keys(App.cond).map(Number);
  let used = null, n1 = n0;
  for (const c of known) { ch.setSetting('hideCodes', [c]); await settle(1200); n1 = cnt(); if (n1 >= 0 && n1 < n0) { used = c; break; } }
  out.filter = { prints: n0, after: n1, code: used }; if (used == null) { bad('no known condition code removed any print on this day'); }
  else { if (!String(E.cfg.cx).includes(String(used))) bad('engine cx not set'); ch.setSetting('hideCodes', []); await settle(1200); if (cnt() !== n0) bad(`clearing the filter did not restore the prints (${cnt()} != ${n0})`); }

  // ---- 3. annotations
  E.fitData(); await settle(600);
  const pw = E.L.pw, ph = E.L.ph;
  await post(`/api/annotations/__none__?ticker=${ticker}&date=${date}`, {}, 'DELETE');
  ch.setTool('note'); const placeX = pw * 0.4, placeY = ph * 0.5;
  E.x.click({ x: placeX, y: placeY }); await sleep(300);
  const box = ch.hostWrap.querySelector('.askbox input'); if (!box) bad('no text box after clicking with the note tool');
  else { box.value = 'check note'; box.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' })); }
  await sleep(900);
  const anns = (await J(`/api/annotations?ticker=${ticker}&date=${date}`)).annotations; out.annotations = anns.length;
  const mine = anns.find(a => a.text === 'check note'); if (!mine) bad('the note was not saved'); else if (E.x.anns.findIndex(a => a.id === mine.id) < 0) bad('the note is not on the chart');
  for (const b of ch.hostWrap.querySelectorAll('.askbox')) b.remove();
  ch.setTool('hline'); E.x.click({ x: pw * 0.5, y: ph * 0.3 }); await sleep(200); const bx2 = ch.hostWrap.querySelector('.askbox input'); if (bx2) { bx2.value = 'level'; bx2.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' })); } await sleep(700);
  if (!(await J(`/api/annotations?ticker=${ticker}&date=${date}`)).annotations.some(a => a.kind === 'hline')) bad('price line not saved');
  if (mine) {
    // replay: hidden until the clock reaches it; cannot be placed in the future
    document.querySelector('#viewMode button[data-vm="replay"]').click(); await settle(500);
    App.clock.pause(); App.clock.set(mine.t_ms - 60000, { jump: true }); await settle(900);
    if (E.x._visible(mine)) bad('an annotation in the future is visible in Replay');
    const before = (await J(`/api/annotations?ticker=${ticker}&date=${date}`)).annotations.length;
    for (const b of ch.hostWrap.querySelectorAll('.askbox')) b.remove();
    { const sp = E.view.x1 - E.view.x0; E.view.x0 = E.clockMs - sp * 0.5; E.view.x1 = E.view.x0 + sp; } E.follow = false; E.invalidate(); await sleep(300);
    ch.setTool('vline'); E.x.click({ x: E._X(E.clockMs) + 60, y: 30 }); await sleep(400); if (ch.hostWrap.querySelector('.askbox')) bad('Replay let me place an annotation right of the clock');
    App.clock.set(mine.t_ms + 60000, { jump: true }); await settle(600); if (!E.x._visible(mine)) bad('annotation not shown once the clock passed it');
    // erase
    ch.setTool('erase'); E.fitData(); await settle(400); const hx = E._X(mine.t_ms), hy = E._Y(mine.price);
    E.x.click({ x: hx, y: hy }); await sleep(800);
    const after = (await J(`/api/annotations?ticker=${ticker}&date=${date}`)).annotations; if (after.some(a => a.id === mine.id)) bad('erase did not delete the note');
    for (const a of after) await post(`/api/annotations/${a.id}?ticker=${ticker}&date=${date}`, {}, 'DELETE');
    void before;
  }
  ch.setTool(null);

  // ---- 4. bookmarks
  document.querySelector('#viewMode button[data-vm="hindsight"]').click(); await settle(500);
  const { addBookmarkHere, gotoBookmark, loadBookmarks } = await import('/static/app/bookmarks.js');
  App.clock.set(dm[0] + span * 0.3, { jump: true }); const bm = await addBookmarkHere('check bookmark'); if (!bm) bad('bookmark not created');
  else {
    out.bookmark = { ticker: bm.ticker, date: bm.date, t_ms: bm.t_ms };
    App.clock.set(dm[0] + span * 0.8, { jump: true });
    A.panelsOfType('bookmarks')[0] || document.getElementById('panelsBtn').click();
    await gotoBookmark(bm); await settle(800); if (Math.abs(App.clock.t - bm.t_ms) > 1) bad(`goto bookmark left the clock at ${App.clock.t}, not ${bm.t_ms}`);
    // other name / other day
    const evs = await A.eventsFor(date); const other = evs.find(e => e.in_scope && e.ticker !== ticker);
    if (other) { const b2 = await addBookmarkHere('other'); void b2; await A.setCtx(chart(), { ticker: other.ticker, date }); await settle(1500); await gotoBookmark(bm); await settle(1200); if (chart().cur.ticker !== ticker) bad('goto bookmark did not reopen the ticker'); if (Math.abs(App.clock.t - bm.t_ms) > 1) bad('goto bookmark across tickers: clock wrong'); }
    for (const b of (await loadBookmarks(true))) await fetch(`/api/bookmarks/${b.id}`, { method: 'DELETE' });
  }

  // ---- 5. theme
  const { applyTheme, PRESETS } = await import('/static/app/theme.js');
  applyTheme(PRESETS.Amber); await sleep(300);
  const css = getComputedStyle(document.documentElement).getPropertyValue('--bg').trim(); if (css !== PRESETS.Amber.bg) bad(`--bg is ${css} after the Amber preset`);
  if (chart().engine.theme.bg !== PRESETS.Amber.chartBg) bad('chart background did not follow the theme');
  const saved = await post('/api/settings', { theme: App.theme }); if (saved.theme.bg !== PRESETS.Amber.bg) bad('theme not persisted by the server');
  const rej = await post('/api/settings', { theme: { bg: 'red', evil: '#000000', text: '#12345' } }); if (Object.keys(rej.theme).length) bad('server accepted invalid theme values');
  applyTheme({}); await post('/api/settings', { theme: {} }); await sleep(300); if (chart().engine.theme.bg !== '#0d1017') bad('reset did not restore the chart background');

  // ---- 6. layout PNG
  const { layoutPNG } = await import('/static/app/snapshot.js');
  const shot = await layoutPNG(1); out.png = { bytes: shot.blob.size, w: shot.width, h: shot.height };
  if (shot.blob.type !== 'image/png' || shot.blob.size < 30000) bad(`layout PNG too small (${shot.blob.size} bytes)`);
  const bmp = await createImageBitmap(shot.blob), cv = document.createElement('canvas'); cv.width = 200; cv.height = 120; const cx = cv.getContext('2d'); cx.drawImage(bmp, 0, 0, 200, 120);
  const px = cx.getImageData(0, 0, 200, 120).data, seen = new Set(); for (let i = 0; i < px.length; i += 4) seen.add((px[i] >> 4) * 256 + (px[i + 1] >> 4) * 16 + (px[i + 2] >> 4));
  out.png.distinct_colours = seen.size; if (seen.size < 12) bad('layout PNG looks blank');
  out.ok = out.problems.length === 0;
  return JSON.stringify(out);
})()
"""


async def main(date="2023-05-05", ticker="ABOS", w=1700, h=950):
    async with Browser(w, h) as b:
        await b.goto(f"http://127.0.0.1:8765/#{date}/{ticker}")
        await b.wait_js("window.__ready", 60)
        await asyncio.sleep(2.0)
        r = json.loads(await b.js(JS))
        r["console"] = b.console[:8]
        print(json.dumps(r, indent=1))
        return r


if __name__ == "__main__":
    a = sys.argv[1:]
    sys.exit(0 if asyncio.run(main(*a)).get("ok") else 1)
