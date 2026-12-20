"""Browser check of the icon folder: the controls that were text are icons (with the old words as tooltip / accessible name), and when an icon's file is missing the control shows its text again.
It briefly renames two files in static/icons (and puts them back) to prove the fallback. Point it at a throwaway server, not the one you use:

    python Terminal/replay_terminal/scripts/icons_check.py [http://127.0.0.1:8765] [png-prefix]
"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from Terminal.replay_terminal.scripts.browser_harness import Browser       # noqa: E402

FOLDER = Path(__file__).resolve().parents[1] / "static" / "icons"

READ = r"""
(async () => {
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  for (let i = 0; i < 100 && !document.querySelector('#jumpGo'); i++) await sleep(150);
  await sleep(1500);
  const info = (sel) => { const e = document.querySelector(sel); return e ? { svg: !!e.querySelector('svg.ic'), text: e.textContent.trim(), title: e.title, aria: e.getAttribute('aria-label') } : null; };
  return {
    bundle: Object.keys(await (await fetch('/api/icons')).json()).length,
    top: ['#layoutsBtn', '#panelsBtn', '#themeBtn', '#shotBtn', '#helpBtn'].map(info),
    go: info('#jumpGo'), follow: info('#follow'),
    lib: (() => { const e = document.querySelector('#libBtn'); return e ? { svg: !!e.querySelector('svg.ic'), text: e.textContent.trim(), h: +document.querySelector('#top').getBoundingClientRect().height.toFixed(2) } : null; })(),
    panelLib: (() => { const e = [...document.querySelectorAll('.btp button.libLink')][0]; return e ? { svg: !!e.querySelector('svg.ic'), text: e.textContent.trim() } : null; })(),
    day: [...document.querySelectorAll('#daybar [data-step]')].map(b => ({ svg: !!b.querySelector('svg.ic'), text: b.textContent.trim() })),
    float: info('.pbtn[title^="float"]'),
    mode: [...document.querySelectorAll('#viewMode button')].map(b => ({ svg: !!b.querySelector('svg.ic'), text: b.textContent.trim(), title: b.title })),
    chart: [...document.querySelectorAll('.ctools button')].filter(b => ['fit the data', 'whole 04:00-20:00 session', 'save the chart as PNG'].includes(b.title) || b.title.startsWith('show every session')).map(b => ({ svg: !!b.querySelector('svg.ic'), text: b.textContent.trim(), aria: b.getAttribute('aria-label') })),
  };
})()
"""


async def read(base, png=None):
    async with Browser(width=1500, height=900) as b:
        await b.goto(base + "/")
        r = await b.js(READ)
        if png:
            await b.screenshot(png)
        errs = [c for c in b.console if "Error" in c or "EXC" in c]
        return r, errs


async def main(base, out):
    r, errs = await read(base, f"{out}_icons.png" if out else None)
    print(json.dumps(r, indent=1)[:1800])
    assert not errs, errs[:3]
    assert r["bundle"] >= 40
    assert all(t and t["svg"] and t["text"] == "" and t["title"] and t["aria"] for t in r["top"]), r["top"]
    assert r["go"]["svg"] and r["go"]["text"] == "" and r["follow"]["svg"] and r["follow"]["text"] == ""
    assert r["lib"] and r["lib"]["svg"] and r["lib"]["text"] == "Strategy library" and r["lib"]["h"] == int(r["lib"]["h"]), r["lib"]      # labelled, with its icon, and the bar stays a whole number of pixels tall
    assert r["day"] and all(d["svg"] and d["text"] == "" for d in r["day"]), r["day"]
    assert r["float"] and r["float"]["svg"] and r["float"]["aria"]
    assert len(r["mode"]) == 2 and all(m["svg"] and m["text"] == "" and m["title"] for m in r["mode"]), r["mode"]
    assert len(r["chart"]) == 4 and all(c["svg"] and c["text"] == "" and c["aria"] for c in r["chart"]), r["chart"]
    hidden = [FOLDER / "go.svg", FOLDER / "follow.svg", FOLDER / "snapshot.svg"]
    try:
        for p in hidden:
            p.rename(p.with_suffix(".svg.off"))
        r2, errs2 = await read(base)
        print("with three icons missing:", json.dumps({k: r2[k] for k in ("go", "follow")}), r2["top"][3])
        assert not errs2, errs2[:3]
        assert not r2["go"]["svg"] and r2["go"]["text"] == "Go" and not r2["follow"]["svg"] and r2["follow"]["text"] == "Follow"
        assert not r2["top"][3]["svg"] and r2["top"][3]["text"] == "Layout PNG", r2["top"][3]
        assert r2["top"][0]["svg"], "an icon that exists must be unaffected"
    finally:
        for p in hidden:
            off = p.with_suffix(".svg.off")
            if off.exists():
                off.rename(p)
    print("ok")


if __name__ == "__main__":
    a = sys.argv[1:]
    asyncio.run(main(a[0] if a else "http://127.0.0.1:8765", a[1] if len(a) > 1 else None))
