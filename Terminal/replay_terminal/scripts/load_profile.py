"""How fast does the terminal open, and does every built-in layout and page load without errors?

    python -m Terminal.replay_terminal.scripts.load_profile [--port 8765] [--event 2021-06-02/AMC] [--only "Single event"] [--pages] [--shots DIR]

Each layout opens in a fresh tab of one headless Chrome. `shell` = the layout is on screen (__ready), `settled` = no request in flight for 0.7 s,
`long` = main-thread time in tasks over 50 ms. Exit code 1 when anything logged an uncaught error or never got ready. Needs a running server.
"""
import argparse
import asyncio
import sys
from pathlib import Path

from .browser_harness import Browser

HOOK = """(() => { if (window.__lp) return; const P = window.__lp = {open: 0, last: performance.now(), long: 0, bad: []};
 const f = window.fetch; window.fetch = function (...a) { P.open++; return f.apply(this, a).then((r) => { if (r.status >= 400) P.bad.push(r.status + ' ' + r.url.replace(location.origin, '')); return r; })
   .finally(() => { P.open--; P.last = performance.now(); }); };
 new PerformanceObserver((l) => { for (const e of l.getEntries()) P.long += e.duration; }).observe({type: 'longtask', buffered: true}); })()"""


async def visit(b, url, ready, settle_ms, timeout):
    b.console.clear()
    await b.goto("about:blank")
    await b.goto(url)
    out = {"shell": None, "settled": None}
    for _ in range(int(timeout / 0.05)):
        s = await b.js(f"window.__lp ? {{now: performance.now(), ready: !!({ready}), open: __lp.open, idle: performance.now() - __lp.last}} : null")
        if s and s["ready"] and out["shell"] is None:
            out["shell"] = s["now"]
        if s and s["ready"] and s["open"] == 0 and s["idle"] > settle_ms:
            out["settled"] = s["now"] - s["idle"]
            break
        await asyncio.sleep(0.05)
    out.update(await b.js("""({long: __lp.long, bad: __lp.bad, reqs: performance.getEntriesByType('resource').map((e) => ({u: e.name.replace(location.origin, ''), s: e.startTime, d: e.duration, kb: e.transferSize / 1024}))})"""))
    out["errors"] = [c for c in b.console if c.startswith("EXC") or "rror" in c]
    return out


async def main(a) -> int:
    base, fails = f"http://127.0.0.1:{a.port}", 0
    async with Browser(width=1600, height=950, port=a.debug_port) as b:
        await b.send("Page.addScriptToEvaluateOnNewDocument", {"source": HOOK})
        todo = []
        if not a.only:
            todo += [(p, f"{base}{p}", "document.readyState === 'complete'") for p in ("/plots", "/backtest", "/backtest#library")] if a.pages else []
        await b.goto(base + "/")
        await b.wait_js("window.__ready || document.querySelector('#banners .banner')", timeout=30) if not a.pages_only else None
        names = [] if a.pages_only else await b.js("import('/static/app/layouts.js').then((m) => Object.keys(m.BUILTINS))")
        todo += [(n, f"{base}/?layout={n.replace(' ', '%20')}#{a.event}", "window.__ready") for n in names if not a.only or n == a.only]
        for n, url, ready in todo:
            r = await visit(b, url, ready, 700, a.timeout)
            ok = r["shell"] is not None and not r["errors"]
            fails += not ok
            ms = lambda x: "never" if x is None else f"{x:.0f}"
            print(f"{'ok  ' if ok else 'FAIL'} {n:<24} shell {ms(r['shell']):>6} ms  settled {ms(r['settled']):>6} ms  long {r['long']:.0f} ms  requests {len(r['reqs'])}  {sum(q['kb'] for q in r['reqs']):.0f} kB", flush=True)
            for e in r["errors"] + [f"http {x}" for x in r["bad"]]:
                print("      ", e[:300])
            for q in sorted(r["reqs"], key=lambda q: -q["d"])[: a.slow]:
                print(f"       {q['s']:7.0f} +{q['d']:6.0f} ms {q['kb']:7.0f} kB  {q['u'][:130]}")
            if a.shots:
                Path(a.shots).mkdir(parents=True, exist_ok=True)
                (Path(a.shots) / f"{n.strip('/').replace('/', '_').replace('#', '_').replace(' ', '_')}.png").write_bytes(await b.screenshot())
    return 1 if fails else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765); ap.add_argument("--debug-port", type=int, default=9341)
    ap.add_argument("--event", default="2021-06-02/AMC"); ap.add_argument("--only"); ap.add_argument("--pages", action="store_true"); ap.add_argument("--pages-only", action="store_true")
    ap.add_argument("--slow", type=int, default=6); ap.add_argument("--shots"); ap.add_argument("--timeout", type=float, default=25)
    a = ap.parse_args()
    a.pages = a.pages or a.pages_only
    sys.exit(asyncio.run(main(a)))
