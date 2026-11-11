"""Headless Chrome driver over the DevTools protocol (aiohttp websocket; no extra packages, works offline).

    from Terminal.replay_terminal.scripts.browser_harness import Browser
    async with Browser(width=1600, height=900) as b:
        await b.goto("http://127.0.0.1:8765/#2021-06-02/AMC")
        await b.wait_js("window.__engine && window.__engine.trades.coarse")
        png = await b.screenshot()
"""
from __future__ import annotations

import asyncio
import base64
import json
import os
import shutil
import subprocess
import tempfile

import aiohttp

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"


class Browser:
    def __init__(self, width=1600, height=900, port=9333, headless=True):
        self.w, self.h, self.port, self.headless = width, height, port, headless
        self._id = 0
        self._pending: dict[int, asyncio.Future] = {}
        self.console: list[str] = []

    async def __aenter__(self):
        self.tmp = tempfile.mkdtemp(prefix="rt_chrome_")
        args = [CHROME, f"--remote-debugging-port={self.port}", f"--user-data-dir={self.tmp}", f"--window-size={self.w},{self.h}",
                "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--enable-unsafe-swiftshader"]
        if self.headless:
            args.append("--headless=new")
        self.proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.http = aiohttp.ClientSession()
        for _ in range(60):
            try:
                async with self.http.get(f"http://127.0.0.1:{self.port}/json/version") as r:
                    if r.status == 200:
                        break
            except Exception:
                await asyncio.sleep(0.25)
        async with self.http.put(f"http://127.0.0.1:{self.port}/json/new?about:blank") as r:
            tab = await r.json()
        self.ws = await self.http.ws_connect(tab["webSocketDebuggerUrl"], max_msg_size=0)
        self._reader = asyncio.create_task(self._read())
        await self.send("Page.enable"); await self.send("Runtime.enable")
        await self.send("Emulation.setDeviceMetricsOverride", {"width": self.w, "height": self.h, "deviceScaleFactor": 1, "mobile": False})
        return self

    async def __aexit__(self, *exc):
        self._reader.cancel()
        await self.ws.close(); await self.http.close()
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.proc.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)   # the whole process tree, not just the parent
        try:
            self.proc.wait(timeout=5)
        except Exception:
            self.proc.kill()
        shutil.rmtree(self.tmp, ignore_errors=True)

    async def _read(self):
        async for msg in self.ws:
            if msg.type != aiohttp.WSMsgType.TEXT:
                continue
            d = json.loads(msg.data)
            if "id" in d and d["id"] in self._pending:
                self._pending.pop(d["id"]).set_result(d)
            elif d.get("method") == "Runtime.consoleAPICalled":
                self.console.append(" ".join(str(a.get("value", a.get("description", ""))) for a in d["params"]["args"]))
            elif d.get("method") == "Runtime.exceptionThrown":
                self.console.append("EXC " + json.dumps(d["params"]["exceptionDetails"].get("exception", {}).get("description", ""))[:400])

    async def send(self, method, params=None):
        self._id += 1
        fut = asyncio.get_running_loop().create_future()
        self._pending[self._id] = fut
        await self.ws.send_str(json.dumps({"id": self._id, "method": method, "params": params or {}}))
        d = await fut
        if "error" in d:
            raise RuntimeError(f"{method}: {d['error']}")
        return d["result"]

    async def goto(self, url):
        await self.send("Page.navigate", {"url": url})

    async def js(self, expr, await_promise=True):
        r = await self.send("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": await_promise})
        if "exceptionDetails" in r:
            raise RuntimeError(r["exceptionDetails"].get("exception", {}).get("description", str(r["exceptionDetails"])))
        return r["result"].get("value")

    async def wait_js(self, cond, timeout=60.0, every=0.2):
        t = 0.0
        while t < timeout:
            try:
                if await self.js(f"!!({cond})"):
                    return True
            except Exception:
                pass
            await asyncio.sleep(every); t += every
        raise TimeoutError(cond)

    async def screenshot(self, path=None):
        r = await self.send("Page.captureScreenshot", {"format": "png"})
        data = base64.b64decode(r["data"])
        if path:
            with open(path, "wb") as f:
                f.write(data)
        return data

    async def mouse(self, kind, x, y, **kw):
        await self.send("Input.dispatchMouseEvent", {"type": kind, "x": x, "y": y, **kw})
