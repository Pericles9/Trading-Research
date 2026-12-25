"""The page must actually start: every built-in layout and every other page opens in headless Chrome without an uncaught error. (On 2026-12-22 one unescaped quote in one panel's
file stopped every module from loading: the header showed, the layout area stayed empty, and no test noticed.) Needs Chrome; no node."""
import asyncio
import os

import pytest
from aiohttp.test_utils import TestServer

from Terminal.replay_terminal.scripts.browser_harness import CHROME, Browser
from Terminal.replay_terminal.server import make_app, module_closure

pytestmark = pytest.mark.skipif(not os.path.exists(CHROME), reason="Chrome is not installed")


async def _open(b, url, ready):
    b.console.clear()
    await b.goto("about:blank")
    await b.goto(url)
    try:
        await b.wait_js(f"({ready}) || document.querySelector('#banners .banner.warn')", timeout=30)
    except TimeoutError:
        return ["never became ready"] + b.console
    await asyncio.sleep(0.3)
    warn = await b.js("[...document.querySelectorAll('#banners .banner.warn')].map((e) => e.textContent)")
    return warn + [c for c in b.console if c.startswith("EXC")]


def test_every_layout_and_page_starts():
    async def main():
        srv = TestServer(make_app())
        await srv.start_server()
        base, bad = str(srv.make_url("/")).rstrip("/"), {}
        try:
            async with Browser(width=1400, height=850, port=9357) as b:
                await b.goto(base + "/plots")
                await b.wait_js("document.readyState === 'complete'")
                names = await b.js("import('/static/app/layouts.js').then((m) => Object.keys(m.BUILTINS))")
                assert len(names) >= 7
                pages = [(n, f"/?layout={n.replace(' ', '%20')}", "window.__ready && document.querySelectorAll('#dock .dv-groupview, #dock .groupview').length > 0") for n in names]
                pages += [(p, p, "document.readyState === 'complete'") for p in ("/plots", "/backtest", "/backtest#library")]
                for name, path, ready in pages:
                    errs = await _open(b, base + path, ready)
                    if errs:
                        bad[name] = errs
        finally:
            await srv.close()
        return bad
    assert asyncio.run(main()) == {}


def test_every_module_is_preloaded():
    mods = module_closure("/static/app/main.js")
    assert {"/static/app/main.js", "/static/app/backtestpanel.js", "/static/engine/chart.js", "/static/engine/extras.js"} <= set(mods)
    assert len(mods) == len(set(mods))
