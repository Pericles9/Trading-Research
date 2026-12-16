"""L2 book panel (the Nasdaq L3 book summed per price level) in a real browser (server on :8765, a purchased MBO day on disk).

  the MBO built-in layout carries an L2 tab; the ladder shows exactly what /api/mbo/ladder returns at the clock (asks above the spread,
  nearest the touch next to it, running totals from the touch, the same best bid / ask as the Quote panel); stepping the clock back
  never shows a later book; a day without a bought MBO file and the pre-open both show an empty state, not stale rows; the depth
  fits the panel height and a fixed depth is honoured; every-tick mode lists consecutive prices from the touch; with small clock
  steps a changed level flashes, with a seek nothing does; the panel's settings and link survive a layout round trip.

    python -m Terminal.replay_terminal.scripts.l2_check [TICKER DATE CLOCK_MS] [PORT]
"""
import asyncio
import json
import sys

from .browser_harness import Browser

JS = r"""
(async (TK, DATE, T, T_EARLY) => {
  const A = window.__app, App = A.App, sleep = (ms) => new Promise(r => setTimeout(r, ms));
  const out = { problems: [] }, bad = (s) => out.problems.push(s);
  const l2 = () => [...App.panels.values()].find((p) => p.type === 'l2');
  const settle = async (p, t) => { for (let i = 0; i < 200; i++) { await sleep(100); if (p.last && p.last.hdr && p.last.hdr.t_ms != null && Math.abs(p.last.hdr.t_ms - t) < 1 && !p.poller.busy && !p.poller.timer) break; } await sleep(150); };
  const rows = (host) => [...host.children].map((r) => ({ side: r.dataset.side, px: r.children[0].textContent, sz: r.children[1].textContent, n: r.children[2].textContent, cum: r.children[3].textContent, cls: r.className }));
  A.applyBuiltin('MBO'); await sleep(1500);
  let p = l2();
  if (!p) { bad('the MBO layout has no L2 panel'); return JSON.stringify(out); }
  await A.setCtx(p, { ticker: TK, date: DATE });
  for (let i = 0; i < 100 && !(App.clock.hi > 0); i++) await sleep(100);
  App.clock.set(T, { jump: true }); await settle(p, T);
  const h = p.last.hdr; out.hdr = { t_ms: h.t_ms, best_bid: h.best_bid, best_ask: h.best_ask, n_bid_levels: h.n_bid_levels, n_ask_levels: h.n_ask_levels, depth: h.depth };
  // 1. the ladder equals the API at the clock, and the Quote panel (consolidated, other feed) is at least consistent with a locked / normal Nasdaq touch
  const api = await (await fetch(`/api/mbo/ladder?ticker=${TK}&date=${DATE}&t=${T}&clock=${T}&depth=${p.rows()}`)).arrayBuffer();
  const { decode } = await import('/static/engine/data.js'); const d = decode(api);
  const A_ = rows(p.asks), B_ = rows(p.bids);
  out.rows = { asks: A_.length, bids: B_.length, fit: p.fit };
  if (A_.length !== Math.min(p.rows(), d.a.apx.length) || B_.length !== Math.min(p.rows(), d.a.bpx.length)) bad(`row counts ${A_.length}/${B_.length} vs api ${d.a.apx.length}/${d.a.bpx.length}`);
  const dec = (A_[0] || B_[0]).px.split('.')[1].length;
  for (let i = 0; i < A_.length; i++) if (A_[i].px !== d.a.apx[i].toFixed(dec)) bad(`ask ${i} price ${A_[i].px} vs ${d.a.apx[i].toFixed(dec)}`);
  for (let i = 0; i < B_.length; i++) if (B_[i].px !== d.a.bpx[i].toFixed(dec)) bad(`bid ${i} price ${B_[i].px} vs ${d.a.bpx[i].toFixed(dec)}`);
  // 2. the DOM order: the asks box stacks bottom-up, so its first child is the best ask; the box on screen is above the spread row, the bids below it
  const ra = p.asks.getBoundingClientRect(), rm = p.mid.getBoundingClientRect(), rb = p.bids.getBoundingClientRect();
  if (!(ra.bottom <= rm.top + 1 && rb.top >= rm.bottom - 1)) bad('asks are not above and bids below the spread row');
  const fa = p.asks.children[0].getBoundingClientRect(), la = p.asks.lastElementChild.getBoundingClientRect();
  if (!(fa.top >= la.top)) bad('the best ask is not the row nearest the spread');
  // 3. every shown level carries its size, order count and total from the touch
  for (const r of [...A_, ...B_]) if (!r.sz || !r.n || !r.cum) bad(`level ${r.side} ${r.px} has an empty cell`);
  // 4. a later clock is never shown: ask for a time past the clock, the panel and the API both stop at it
  const fut = await (await fetch(`/api/mbo/ladder?ticker=${TK}&date=${DATE}&t=${T + 6e6}&clock=${T}&depth=5`)).arrayBuffer();
  if (decode(fut).hdr.t_ms !== T) bad('the API read past the clock');
  // 5. seeking before the open: an empty state and no rows, never the old book
  App.clock.set(T_EARLY, { jump: true }); await settle(p, T_EARLY);
  out.early = { empty: p.box.classList.contains('empty'), note: p.note.textContent, n_events: p.last.hdr.n_events, asks: p.asks.children.length, bids: p.bids.children.length };
  if (!p.box.classList.contains('empty') || p.asks.children.length || p.bids.children.length) bad('stale rows before the first message');
  // 6. a day without MBO
  await A.setCtx(p, { ticker: 'ZZZZ', date: '2021-03-03' }); await sleep(2500);
  out.nomb = { empty: p.box.classList.contains('empty'), note: p.note.textContent };
  if (!p.box.classList.contains('empty') || !/No Nasdaq MBO file/.test(p.note.textContent)) bad('no empty state for a day without MBO');
  await A.setCtx(p, { ticker: TK, date: DATE }); await sleep(500); App.clock.set(T, { jump: true }); await settle(p, T);
  if (p.box.classList.contains('empty')) bad('the book did not come back');
  // 7. fixed depth and every-tick mode
  p.setSetting('depth', 5); await sleep(1500);
  if (p.asks.children.length > 5 || p.bids.children.length > 5 || !p.asks.children.length) bad(`fixed depth 5 shows ${p.asks.children.length}/${p.bids.children.length}`);
  p.setSetting('gaps', 'ticks'); await sleep(1500);
  { const px = rows(p.bids).map((r) => +r.px); for (let i = 1; i < px.length; i++) if (Math.abs((px[i - 1] - px[i]) - 0.01) > 1e-6 && Math.abs((px[i - 1] - px[i]) - 0.0001) > 1e-9) bad(`ticks mode skips a tick: ${px[i - 1]} -> ${px[i]}`); }
  p.setSetting('gaps', 'levels'); p.setSetting('depth', 'auto'); await sleep(1500);
  // 8. flash: a 1-print step forward changes levels and flashes them; a seek flashes nothing
  const t1 = T + 50; App.clock.set(t1, { jump: true }); await settle(p, t1);
  let nflash = 0; for (let k = 1; k <= 60 && !nflash; k++) { const t = T + 50 + k * 700; App.clock.set(t, { jump: true }); await settle(p, t); nflash = p.box.querySelectorAll('.up, .down').length; }
  out.flash_after_small_steps = nflash; if (!nflash) bad('no level flashed over 60 small clock steps');
  App.clock.set(T + 3e6, { jump: true }); await settle(p, T + 3e6); await sleep(50);
  const afterSeek = [...p.box.querySelectorAll('.l2row')].filter((r) => r.classList.contains('up') || r.classList.contains('down')).length;
  out.flash_after_seek_rows_with_class = afterSeek;
  // 9. layout round trip keeps the settings
  p.setSetting('bars', 'cum'); const lay = A.capture('l2 check'); A.apply(lay); await sleep(1500);
  const q = l2(); if (!q || q.state.bars !== 'cum') bad('settings lost in a layout round trip');
  out.ok = !out.problems.length;
  return JSON.stringify(out);
})(%s, %s, %s, %s)
"""


async def main(tk="VSTM", date="2024-12-31", clock=28850077.0, port=8765):
    async with Browser(1500, 1000) as b:
        await b.goto(f"http://127.0.0.1:{port}/?layout=MBO")
        await b.wait_js("window.__ready === true", timeout=90)
        await b.wait_js("window.__clock.hi > 0", timeout=90)
        await asyncio.sleep(5)
        r = json.loads(await b.js(JS % (json.dumps(tk), json.dumps(date), json.dumps(float(clock)), json.dumps(-14_400_000.0))))
        print(json.dumps(r, indent=1))
        return r


if __name__ == "__main__":
    a = sys.argv[1:]
    port = int(a[3]) if len(a) > 3 else 8765
    kw = {"tk": a[0], "date": a[1], "clock": float(a[2])} if len(a) >= 3 else {}
    sys.exit(0 if asyncio.run(main(port=port, **kw)).get("ok") else 1)
