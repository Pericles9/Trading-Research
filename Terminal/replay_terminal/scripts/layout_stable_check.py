"""Browser check that the terminal's layout is still: load it at several window sizes and display scalings, sample the size of every canvas and page bar each frame for 3 s,
and fail if anything keeps changing size. Guards against the page-scrollbar feedback loop (a fraction of a pixel of overflow -> scrollbar -> smaller dock -> no overflow ->
no scrollbar -> ...) that made the whole terminal pulse by a few pixels. Read-only; any server will do:

    python Terminal/replay_terminal/scripts/layout_stable_check.py [http://127.0.0.1:8765] [png-prefix]
"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from Terminal.replay_terminal.scripts.browser_harness import Browser       # noqa: E402

SAMPLE = r"""
(async () => {
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  for (let i = 0; i < 100 && !document.querySelector('#jumpGo'); i++) await sleep(150);
  await sleep(2500);
  const els = () => {
    const out = {};
    const add = (k, e) => { if (!e) return; const r = e.getBoundingClientRect(); out[k] = [Math.round(r.width * 10) / 10, Math.round(r.height * 10) / 10, e.width ?? '', e.height ?? '']; };
    document.querySelectorAll('canvas').forEach((c, i) => add('canvas' + i + ':' + (c.className || c.parentElement.className || ''), c));
    document.querySelectorAll('.ctools, #top, #daybar, .dv-groupview, .trow, #viewMode, .pbar').forEach((e, i) => add(e.className.split(' ')[0] + i + (e.id ? '#' + e.id : ''), e));
    out.doc = [document.documentElement.scrollWidth, document.documentElement.scrollHeight, innerWidth, innerHeight];
    return out;
  };
  const seen = {}; let frames = 0;
  const t0 = performance.now();
  while (performance.now() - t0 < 3000) {
    await new Promise(r => requestAnimationFrame(r)); frames++;
    const s = els();
    for (const [k, v] of Object.entries(s)) { const j = JSON.stringify(v); (seen[k] = seen[k] || new Set()).add(j); }
  }
  const moving = {};
  for (const [k, v] of Object.entries(seen)) if (v.size > 1) moving[k] = [...v].slice(0, 6);
  return { frames, moving, dpr: devicePixelRatio };
})()
"""


async def one(base, w, h, dpr):
    async with Browser(width=w, height=h) as b:
        await b.send("Emulation.setDeviceMetricsOverride", {"width": w, "height": h, "deviceScaleFactor": dpr, "mobile": False})
        await b.goto(base + "/")
        r = await b.js(SAMPLE)
        if r["moving"] and len(sys.argv) > 2:
            await b.screenshot(f"{sys.argv[2]}_{w}x{h}_{dpr}.png")
        return r


async def main(base):
    bad = []
    for w, h in [(1280, 720), (1500, 900), (1920, 1080), (2560, 1440)]:
        for dpr in (1, 1.25, 1.5):
            r = await one(base, w, h, dpr)
            print(f"{w}x{h} scaling {dpr}: {r['frames']} frames, changing: {json.dumps(r['moving'])[:400] or '{}'}", flush=True)
            if r["moving"]:
                bad.append((w, h, dpr))
    assert not bad, f"layout keeps changing size at {bad}"
    print("ok")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765"))
