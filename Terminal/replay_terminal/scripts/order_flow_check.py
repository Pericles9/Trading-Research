"""Order flow layout (order map, order queue, call the pause) in a real browser. Makes no pause calls, so it leaves user/pause_calls.json alone.

  the built-in layout opens the three panels with no script error; in Replay every order, second and phase held by the map was read at or before the clock, and an
  order still resting then is not labelled with how it later ended; hovering an order shows its own size and price; stepping back drops the later data; while playing
  the map keeps up with the clock; the queue's boxes add up to the ladder's sizes; Hindsight shows more than Replay did; the pause list carries no outcome.

    python -m Terminal.replay_terminal.scripts.order_flow_check [TICKER DATE CLOCK_MS] [PORT] [SCREENSHOT.png]
"""
import asyncio
import json
import sys

from .browser_harness import Browser

JS = r"""
(async (TK, DATE, T) => {
  const A = window.__app, App = A.App, sleep = (ms) => new Promise(r => setTimeout(r, ms)), out = { problems: [] }, bad = (s) => out.problems.push(s);
  const get = (t) => [...App.panels.values()].find((p) => p.type === t), m = get('ordermap'), q = get('orderqueue'), cp = get('callit');
  if (!m || !q || !cp) { bad('a panel is missing'); return JSON.stringify(out); }
  const { decode } = await import('/static/engine/data.js'), { setReplayMode } = await import('/static/app/transportpanel.js');
  const settle = async (t) => { for (let i = 0; i < 300; i++) { await sleep(100); if (m.o && m.f && m.g && m.o.clk === t && m.f.clk === t && m.g.clk === t && !m.busy.o && (t == null || (q.d && q.d.hdr && Math.abs(q.d.hdr.t_ms - t) < 1))) break; } await sleep(200); };
  setReplayMode(true); App.clock.set(T, { jump: true }); await settle(T);
  const causal = (t, tag) => {
    const O = m.o.a, F = m.f.a; let late = 0, f = 0; for (let i = 0; i < O.t0.length; i++) if (O.t0[i] > t || (O.end[i] && O.t1[i] > t)) late++; for (const x of F.t) if (x - m.f.hdr.bin_ms > t) f++;
    if (m.o.clk > t || late) bad(`${tag}: ${late} orders from after the clock`); if (f) bad(`${tag}: ${f} flow bins from after the clock`); if (m.g.segments.some((s) => s.t1 > t + 1)) bad(`${tag}: a phase ends after the clock`);
  };
  causal(T, 'at the clock'); out.orders = m.o.a.px.length; out.phases = m.g.segments.length; if (!out.orders) bad('no orders at the clock');
  const h = m.hit[Math.floor(m.hit.length * 0.9)], i = h[4]; m.mouse = [h[0] + h[2] / 2, h[1] + h[3] / 2]; m.hover(); out.tip = m.tip.textContent; if (m.tip.style.display !== 'block' || !/ sh (offered|bid) at /.test(out.tip)) bad('hover shows nothing');
  const L = decode(await (await fetch(`/api/mbo/ladder?ticker=${TK}&date=${DATE}&t=${T}&clock=${T}&depth=${q.depth()}`)).arrayBuffer()).a, Q = q.d.a, sum = {};
  for (let k = 0; k < Q.px.length; k++) { let s = 0; for (let z = 0; z < Q.cnt[k]; z++) s += Q.o_left[Q.off[k] + z]; sum[(Q.ask[k] ? 'a' : 'b') + Q.px[k].toFixed(4)] = s; }
  const lad = {}; for (const [s, p, z] of [['a', L.apx, L.asz], ['b', L.bpx, L.bsz]]) for (let k = 0; k < p.length; k++) lad[s + p[k].toFixed(4)] = z[k];
  const diff = Object.keys({ ...sum, ...lad }).filter((k) => sum[k] !== lad[k]); out.levels = Object.keys(sum).length; if (diff.length) bad(`queue and ladder differ at ${diff.slice(0, 4)}: ${sum[diff[0]]} vs ${lad[diff[0]]}`);
  const T0 = T - 120000; App.clock.set(T0, { jump: true }); await settle(T0); causal(T0, 'after stepping back');
  App.clock.speed = 30; App.clock.play(); let lag = 0; for (let k = 0; k < 40; k++) { await sleep(100); if (k > 10 && m.o && m.o.clk != null) lag = Math.max(lag, (App.clock.t - m.o.clk) / 30); if (m.o && m.o.clk > App.clock.t) bad('read past the clock while playing'); } App.clock.pause(); out.worst_lag_ms = Math.round(lag); if (lag > 1500) bad(`the map fell ${Math.round(lag)} ms behind while playing`);
  const tp = App.clock.t; await settle(tp); causal(tp, 'after playing'); App.clock.speed = 1;
  setReplayMode(false); await settle(null); out.hindsight_phases = m.g.segments.length; if (m.o.clk != null) bad('Hindsight still clipped'); if (out.hindsight_phases < out.phases) bad('Hindsight shows fewer phases than Replay');
  const P = (await (await fetch('/api/mbo/pauses')).json()).pauses; out.pauses = P.length; if (P.some((p) => 'exit' in p || 't_end' in p)) bad('the pause list tells how a pause ended');
  setReplayMode(true); App.clock.set(T, { jump: true }); await settle(T); out.ok = !out.problems.length; return JSON.stringify(out);
})(%s, %s, %s)
"""


async def main(tk="MEGL", date="2023-01-05", clock=25300000.0, port=8765, shot=None):
    async with Browser(1920, 1080, port=9391) as b:
        await b.goto(f"http://127.0.0.1:{port}/?layout=Order%20flow#{date}/{tk}")
        await b.wait_js("window.__ready === true", timeout=90)
        await b.wait_js("window.__clock.hi > 0", timeout=90)
        r = json.loads(await b.js(JS % (json.dumps(tk), json.dumps(date), json.dumps(float(clock)))))
        r["console_errors"] = [c for c in b.console if c.startswith("EXC") or "Error" in c]
        r["ok"] = r.get("ok", False) and not r["console_errors"]
        if shot:
            await b.screenshot(shot)
        print(json.dumps(r, indent=1))
        return r


if __name__ == "__main__":
    a = sys.argv[1:]
    kw = {}
    if len(a) >= 3:
        kw.update(tk=a[0], date=a[1], clock=float(a[2]))
    if len(a) > 3:
        kw["port"] = int(a[3])
    if len(a) > 4:
        kw["shot"] = a[4]
    sys.exit(0 if asyncio.run(main(**kw))["ok"] else 1)
