"""Scanner replay acceptance checks in headless Chrome (server must be running on :8765). 2020-2024 days only.

  Replay: at the clock only alerts with tau <= clock (+ delay) are listed, nothing about later ones is in the DOM;
  jumps and playback add alerts in order; pause-on-alert stops the clock at the alert; clicking an alert opens the name
  in the linked chart WITHOUT moving the clock; Hindsight lists every alert (later ones dimmed); the alert delay shifts alerts.

    python -m Terminal.replay_terminal.scripts.scanner_check [DATE]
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
  const settle = async (ms = 700) => { for (let i = 0; i < 80; i++) { await sleep(80); if (A.panelsOfType('chart').every(c => !c.engine.trades.inflight && !c.engine.quotes.inflight)) break; } await sleep(ms); };
  const sc = () => A.panelsOfType('scanner')[0];
  const rowsOf = () => [...sc().tableWrap.querySelectorAll('tbody tr')].map(tr => ({ t: tr.dataset.t, cls: tr.className, cells: [...tr.children].map(td => td.textContent) }));

  A.applyBuiltin('Scanner replay'); await settle(2500);
  const P = sc(); out.replay_on_start = App.replay;
  if (!App.replay) bad('Scanner replay layout should start in Replay mode');
  // the events of the day as the scanner sees them
  const evs = P._base().filter(r => r.tau_ms != null).sort((a, b) => a.tau_ms - b.tau_ms);
  out.n_events = evs.length; if (evs.length < 3) { bad('day has fewer than 3 timed events'); return JSON.stringify(out); }
  out.clock_start = App.clock.t; out.clock_range = [App.clock.lo, App.clock.hi];
  if (App.clock.lo !== 0 || App.clock.hi < 15.9 * 3600 * 1000) bad('clock range should span 04:00-20:00 while a scanner is open');
  if (App.clock.t !== 0) bad(`clock should start at 04:00, is ${App.clock.t}`);

  // ---- 1. nothing before the first alert
  App.clock.set(evs[0].tau_ms - 1000, { jump: true }); await sleep(400);
  out.before_first = { rows: rowsOf().length, count: P.count.textContent };
  if (rowsOf().length !== 0) bad('rows listed before the first alert');
  if (/of \d+/.test(P.count.textContent)) bad('replay count must not reveal the total');

  // ---- 2. at the k-th alert exactly the first k tickers, none of the later ones anywhere in the table
  for (const k of [1, 2, Math.min(5, evs.length)]) {
    App.clock.set(evs[k - 1].tau_ms + 1, { jump: true }); await sleep(350);
    const want = new Set(evs.filter(e => e.tau_ms <= evs[k - 1].tau_ms + 1).map(e => e.ticker)), got = new Set(rowsOf().map(r => r.t));
    const html = P.tableWrap.innerHTML, later = evs.filter(e => e.tau_ms > evs[k - 1].tau_ms + 1 && !want.has(e.ticker));
    out['k' + k] = { want: [...want], got: [...got] };
    if (want.size !== got.size || [...want].some(t => !got.has(t))) bad(`at alert ${k}: listed ${[...got]} != expected ${[...want]}`);
    for (const e of later) if (html.includes(`>${e.ticker}<`)) bad(`later alert ${e.ticker} appears in the table at alert ${k}`);
  }
  // alerts are newest-first and each Alert (ET) <= clock
  const rows = rowsOf(); out.first_row = rows[0] && rows[0].cells.slice(0, 4);

  // ---- 3. next / previous alert buttons
  App.clock.set(0, { jump: true }); await sleep(300);
  P.jump(1); await sleep(400); const c1 = App.clock.t; const r1 = rowsOf();
  P.jump(1); await sleep(400); const c2 = App.clock.t; const r2 = rowsOf();
  out.jump = { c1, c2, rows: [r1.length, r2.length] };
  if (!(c2 > c1) || r1.length < 1 || r2.length <= r1.length) bad('jump to next alert did not advance');
  if (!r2.length || !/new/.test(r2[0].cls)) bad('the alert jumped to should flash');
  P.jump(-1); await sleep(400); out.jump_back = App.clock.t; if (!(App.clock.t < c2)) bad('previous alert did not go back');

  // ---- 4. click an alert: chart opens that name, clock does not move
  App.clock.set(evs[Math.min(2, evs.length - 1)].tau_ms + 5000, { jump: true }); await sleep(400);
  const before = App.clock.t, target = rowsOf().find(r => r.t !== A.panelsOfType('chart')[0].cur.ticker);
  P.tableWrap.querySelector(`tr[data-t="${target.t}"]`).click(); await settle(1500);
  out.click = { ticker: A.panelsOfType('chart')[0].cur.ticker, clock_before: before, clock_after: App.clock.t };
  if (A.panelsOfType('chart')[0].cur.ticker !== target.t) bad('click did not open the ticker in the linked chart');
  if (Math.abs(App.clock.t - before) > 1) bad(`clicking an alert moved the clock (${before} -> ${App.clock.t})`);

  // ---- 5. playback + pause on alert
  P.setSetting('pauseOnAlert', true);
  App.clock.set(evs[0].tau_ms - 20000, { jump: true }); await sleep(300); App.clock.setSpeed(60); App.clock.play(); await sleep(1500);
  out.pause_on_alert = { playing: App.clock.playing, clock: App.clock.t, first_tau: evs[0].tau_ms, rows: rowsOf().length };
  if (App.clock.playing) bad('clock should have paused on the first alert');
  if (App.clock.t < evs[0].tau_ms || App.clock.t > evs[0].tau_ms + 3000) bad('clock paused far from the alert');
  if (rowsOf().length < 1 || !/new/.test(rowsOf()[0].cls)) bad('alert row missing or not flashing after pause');
  P.setSetting('pauseOnAlert', false);

  // ---- 6. playback with no pause: alert count tracks the clock
  App.clock.setSpeed(300); App.clock.set(evs[0].tau_ms - 5000, { jump: true }); await sleep(200); App.clock.play(); await sleep(2500); App.clock.pause(); await sleep(400);
  const want6 = evs.filter(e => e.tau_ms <= App.clock.t).length;
  out.playback = { clock: App.clock.t, listed: rowsOf().length, expected: want6 };
  if (rowsOf().length !== want6) bad(`playback: ${rowsOf().length} listed, ${want6} expected at the clock`);

  // ---- 7. alert delay shifts the appearance
  App.clock.setSpeed(1); P.setSetting('delay', 60); App.clock.set(evs[0].tau_ms + 30000, { jump: true }); await sleep(400);
  const a30 = rowsOf().length; App.clock.set(evs[0].tau_ms + 61000, { jump: true }); await sleep(400); const a61 = rowsOf().length;
  out.delay = { at_plus_30s: a30, at_plus_61s: a61 };
  if (a30 !== 0 || a61 < 1) bad('alert delay of 60 s not applied');
  P.setSetting('delay', 0);

  // ---- 8. hindsight: everything listed, later ones dimmed, count shows the total
  document.querySelector('#viewMode button[data-vm="hindsight"]').click(); await settle(500);
  App.clock.set(evs[1].tau_ms + 1, { jump: true }); await sleep(500);
  const hr = rowsOf(), fut = hr.filter(r => /future/.test(r.cls)).length;
  out.hindsight = { rows: hr.length, future: fut, count: P.count.textContent };
  if (hr.length < evs.length) bad('hindsight should list every alert');
  const untimed = hr.length - evs.length;                       // events with no stored crossing time are listed last, dimmed
  if (fut !== evs.filter(e => e.tau_ms > evs[1].tau_ms + 1).length + untimed) bad('hindsight: later alerts should be dimmed');
  out.ok = out.problems.length === 0;
  return JSON.stringify(out);
})()
"""


async def main(date="2023-05-05", w=1800, h=1000):
    async with Browser(w, h) as b:
        await b.goto(f"http://127.0.0.1:8765/#{date}")
        await b.wait_js("window.__ready", 60)
        await asyncio.sleep(2.0)
        r = json.loads(await b.js(JS))
        r["console"] = b.console[:8]
        print(json.dumps(r, indent=1))
        return r


if __name__ == "__main__":
    a = sys.argv[1:]
    sys.exit(0 if asyncio.run(main(*a)).get("ok") else 1)
