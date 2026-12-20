"""Browser check of the chart's Regimes menu: open it, add a regime on an indicator (a rolling z-score band, then a state regime), see the episodes arrive and be shaded, switch the
unit of the window to prints, then Replay at a clock: no episode extends past the clock. Leaves the chart's saved state as it found it (the regime is removed). Needs the server on
127.0.0.1:8765.

    python Terminal/replay_terminal/scripts/chart_regime_check.py MLGO 2024-02-08 [out.png]
"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from Terminal.replay_terminal.scripts.browser_harness import Browser           # noqa: E402

CTX_JS = r"""
(async () => {
  const A = window.__app, App = A.App, sleep = (ms) => new Promise(r => setTimeout(r, ms));
  App.settings = { ...App.settings, start_prior_close: false };
  A.applyBuiltin('Single event'); await sleep(2500);
  const ch = A.panelsOfType('chart')[0], E = ch.engine;
  await A.setCtx(ch, { ticker: '__TK__', date: '__DATE__' });
  for (let i = 0; i < 200 && !(E.meta && E.meta.ticker === '__TK__'); i++) await sleep(100);
  await sleep(1500);
  const specs = (await (await fetch('/api/indicators')).json()).indicators;
  const sx = specs.find(s => s.id === 'kalman_intensity');
  ch.setSetting('indicators', [{ key: 'k-t', id: sx.id, params: Object.fromEntries(sx.params.map(q => [q.key, q.default])), lagMs: 0, color: sx.color }]);
  await sleep(1500);
  await ch.regimeMenu(ch.regBtn); await sleep(800);
  return !!document.querySelector('.rgui');
})()
"""

BTN = r"""
(async () => { const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  const b = [...document.querySelectorAll('.rgui button')].find(x => x.textContent.trim() === '__T__'); if (!b) return 'no button __T__';
  b.click(); await sleep(__W__); return 'ok'; })()
"""

COND = r"""
(async () => { const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  const set = async (get, v) => { const el = get(); el.value = v; el.dispatchEvent(new Event('change')); await sleep(350); };
  const root = () => document.querySelector('.rgui .cond');
  await set(() => root().querySelector('input[type=text]'), '__EXPR__');
  await set(() => root().querySelector('select'), '__KIND__');
  if ('__TEXT__') await set(() => root().querySelectorAll('input[type=text]')[1], '__TEXT__');
  return { n: document.querySelectorAll('.rgui .cond').length, sum: [...document.querySelectorAll('.rgui details')].map(d => d.textContent.slice(0, 100)) };
})()
"""

DATA = "(() => { const x = window.__app.panelsOfType('chart')[0].engine.x; return JSON.stringify([...x.regimeData.values()].map(d => ({ err: d.error || null, n: (d.episodes || []).length, cov: d.coverage, hi: d.hi_ms, last: (d.episodes || []).length ? d.episodes[d.episodes.length - 1][1] : null, mode: d.mode, text: d.text, ms: d.compute_ms }))); })()"


async def data(b):
    return json.loads(await b.js(DATA))


async def main(tk, date, out=None):
    async with Browser(width=1600, height=1100) as b:
        await b.goto("http://127.0.0.1:8765/")
        await b.wait_js("!!window.__app", 60)
        assert await b.js(CTX_JS.replace("__TK__", tk).replace("__DATE__", date))
        assert await b.js(BTN.replace("__T__", "New regime").replace("__W__", "600")) == "ok"
        r = await b.js(COND.replace("__EXPR__", "kalman_intensity").replace("__KIND__", "z").replace("__TEXT__", ">1"))
        print("form:", r["n"], "condition(s)")
        await b.wait_js("window.__app.panelsOfType('chart')[0].engine.x.regimeData.size === 1", 120)
        d = (await data(b))[0]
        print("z-score regime:", d)
        assert not d["err"] and d["n"] > 0 and 0 < d["cov"] < 1 and d["mode"] == "hindsight" and "z-score of kalman_intensity" in d["text"], d
        legend = await b.js("window.__app.panelsOfType('chart')[0].state.regimes.map(r => r.name + '|' + r.color)")
        assert legend and legend[0].startswith("Regime 1|#"), legend
        if out:
            await b.js("document.querySelector('.popover') && (document.querySelector('.popover').style.display = 'none')")
            await asyncio.sleep(0.5)
            await b.screenshot(out)
            await b.js("document.querySelector('.popover') && (document.querySelector('.popover').style.display = '')")
        # the window in prints
        await b.js("(async () => { const u = [...document.querySelectorAll('.rgui .cond select')].find(s => [...s.options].some(o => o.value === 'prints')); u.value = 'prints'; u.dispatchEvent(new Event('change')); await new Promise(r => setTimeout(r, 400)); })()")
        await b.wait_js("(() => { const d = [...window.__app.panelsOfType('chart')[0].engine.x.regimeData.values()][0]; return d && d.text && d.text.includes('last 500 prints'); })()", 120)
        d = (await data(b))[0]
        print("in prints:", d)
        assert not d["err"] and d["n"] > 0, d
        # a state regime: hawkes_regime in Building
        await b.js(COND.replace("__EXPR__", "hawkes_regime").replace("__KIND__", "states").replace("__TEXT__", ""))
        await b.js("(async () => { const cb = [...document.querySelectorAll('.rgui .cond label.cb input')].find(i => i.parentElement.textContent.includes('Building')); cb.click(); await new Promise(r => setTimeout(r, 500)); })()")
        await b.wait_js("(() => { const d = [...window.__app.panelsOfType('chart')[0].engine.x.regimeData.values()][0]; return d && d.text && d.text.includes('hawkes_regime'); })()", 120)
        d = (await data(b))[0]
        print("state regime:", d)
        assert not d["err"] and d["cov"] > 0.3, d
        # a refusal is shown, not hidden: a hindsight transform
        await b.js(COND.replace("__EXPR__", "z(kalman_intensity)").replace("__KIND__", "range").replace("__TEXT__", ">0"))
        await b.wait_js("(() => { const d = [...window.__app.panelsOfType('chart')[0].engine.x.regimeData.values()][0]; return d && d.error; })()", 60)
        d = (await data(b))[0]
        print("refused:", d["err"][:90])
        assert "future" in d["err"], d
        await b.js(COND.replace("__EXPR__", "kalman_intensity").replace("__KIND__", "z").replace("__TEXT__", ">1"))
        await b.wait_js("(() => { const d = [...window.__app.panelsOfType('chart')[0].engine.x.regimeData.values()][0]; return d && !d.error && d.text.includes('z-score'); })()", 120)
        # Replay at 11:30: the regime knows only what the clock has reached
        clock = 27_000_000
        await b.js("(async () => { const A = window.__app; document.querySelector('#viewMode button[data-vm=\"replay\"]').click(); await new Promise(r => setTimeout(r, 600)); A.App.clock.set(%d, { jump: true }); })()" % clock)
        await b.wait_js("(() => { const d = [...window.__app.panelsOfType('chart')[0].engine.x.regimeData.values()][0]; return d && d.mode === 'replay' && !d.error && d.hi_ms > 26e6; })()", 180)           # the answer for the jumped clock, not the one asked for at the start
        d = (await data(b))[0]
        print("replay:", d)
        assert d["mode"] == "replay" and d["hi"] <= clock + 1 and d["n"] > 0 and d["last"] <= clock + 1, d
        # turn it off and remove it
        await b.js("(() => { const c = document.querySelector('.rgui details input[type=checkbox]'); c.click(); })()")
        await asyncio.sleep(0.8)
        assert (await data(b)) == []
        await b.js("(() => { [...document.querySelectorAll('.rgui details button')].find(x => x.title === 'remove this regime').click(); })()")
        await asyncio.sleep(0.5)
        left = await b.js("window.__app.panelsOfType('chart')[0].state.regimes.length")
        print("after remove:", left)
        assert left == 0


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None))
