"""Indicator plug-in tools.

    python -m Terminal.replay_terminal.indicators list                         every plug-in found, offered or not, and why not
    python -m Terminal.replay_terminal.indicators new ID [--pane price|sub] [--from trades|quotes|bars] [--name "Shown name"]
                                                                            write indicators/ID.py, a working starting point
    python -m Terminal.replay_terminal.indicators check [ID ...] [--ticker T --date D] [--synthetic-only]
                                                                            the load-time self-test, verbosely, then a run on a real day:
                                                                            no look-ahead at four clocks, timing, NaN share, value range

Exit code 1 when anything checked fails. Real-day runs read the tick data read-only (DayStore); nothing is written except by `new`.
"""
from __future__ import annotations

import argparse
import re
import sys
import time

import numpy as np

from . import DIR, all_indicators, get, run, status
from . import _selftest
from ._feed import DAY_MS, H

TEMPLATES = {
    "trades": '''    tr = feed.trades                                      # prints: t, price, size, dollar
    return tr.mean("price", grid, window_ms=p["window_s"] * S, weights="size")      # size-weighted mean price over the trailing window''',
    "quotes": '''    q = feed.quotes                                       # quotes: t, bid, ask, bsz, asz, valid, mid, spread, spread_bps, imbalance
    return q.mean("spread_bps", grid, window_ms=p["window_s"] * S)                  # mean quoted spread (bps) over the trailing window''',
    "bars": '''    bars = feed.trades.bars(60 * S)                       # 1-minute bars: open high low close volume count vwap (closed bars only)
    if len(bars) == 0:
        return np.full(len(grid), np.nan)
    series = bars.rolling(bars.close, max(1, round(p["window_s"] / 60)), "mean")    # any numpy over the bar arrays
    return bars.at(series, grid)                          # value of the last bar closed by each g - lag''',
}

FILE = '''"""{name}: {doc}

Edit compute() and save; reopen the chart's Indicators menu (it re-reads changed files; no restart). The file is self-tested on
load (look-ahead, zoom, lag, view, empty day); if it fails, the menu says why. Check it from a shell:

    python -m Terminal.replay_terminal.indicators check {id}

Helpers (feed.trades / feed.quotes): count sum mean std max min first last rate ema decayed_sum bars. Each takes the grid and reads
only rows stamped at or before g - lag, restarting at each session's 04:00. See base.py and the examples next to this file."""
import numpy as np  # noqa: F401

from .base import H, MIN, RTH_OPEN, S, Choice, Int, Number, Output, Toggle, indicator  # noqa: F401


@indicator(id="{id}", name="{name}", pane="{pane}", unit="", color="{color}", category="Mine",
           params=(Int("window_s", "Window (seconds)", 60, min=5, max=3600),))
def compute(feed, grid, p):
    """{doc}"""
{body}
'''


def cmd_list(_a) -> int:
    rows = status()
    for r in rows:
        mark = "ok  " if r["ok"] else "FAIL"
        print(f"{mark} {r['file']}.py  {r['id'] or '(import)'}")
        if not r["ok"]:
            print("     " + r["message"].strip().replace("\n", "\n     "))
    print(f"{sum(r['ok'] for r in rows)} offered, {sum(not r['ok'] for r in rows)} not")
    return 0 if all(r["ok"] for r in rows) else 1


def cmd_new(a) -> int:
    if not re.match(r"^[a-z][a-z0-9_]{0,39}$", a.id):
        print("id must be lower_snake_case, starting with a letter")
        return 1
    path = DIR / f"{a.id}.py"
    if path.exists():
        print(f"{path} already exists; not overwritten")
        return 1
    if get(a.id) is not None:
        print(f"an indicator with id '{a.id}' already exists (in {get(a.id)._file}.py)")
        return 1
    name = a.name or a.id.replace("_", " ").capitalize()
    doc = {"trades": "size-weighted mean print price over the trailing window", "quotes": "mean quoted spread (bps) over the trailing window",
           "bars": "rolling mean of 1-minute bar closes"}[a.source]
    pane = a.pane or ("sub" if a.source == "quotes" else "price")
    path.write_text(FILE.format(id=a.id, name=name, doc=doc, pane=pane, color="#e0a526", body=TEMPLATES[a.source]), encoding="utf-8")
    print(f"wrote {path}")
    ok = get(a.id) is not None                                                  # loading it runs the self-test
    msg = next((r["message"] for r in status() if r["file"] == a.id and not r["ok"]), "")
    print("self-test: passed" if ok else "self-test FAILED:\n" + msg)
    print(f"next: edit compute() in {path.name}, then open a chart's Indicators menu (or run `check {a.id}`).")
    return 0 if ok else 1


def _real_source(ticker, date):
    from ..day_store import DayStore
    from ..multiday import MultiDay
    from . import Source
    store = DayStore(max_days=6, use_disk_cache=True)
    lay = MultiDay(store, store.folders).layout(ticker, date)
    sess = [s for s in lay.sessions if s["k"] in (-1, 0)]
    return Source.from_days([(store.get(ticker, s["date"]), float(s["off_ms"])) for s in sess], [s["date"] for s in sess])


def cmd_check(a) -> int:
    all_indicators()
    rows = status()
    ids = a.ids or [r["id"] for r in rows if r["id"]]
    bad = 0
    src = None
    if not a.synthetic_only:
        try:
            t = time.perf_counter()
            src = _real_source(a.ticker, a.date)
            print(f"real day: {a.ticker} {a.date} (sessions {', '.join(src.dates)}; {src.tr.n:,} prints, {src.qu.n:,} quotes; loaded in {time.perf_counter() - t:.1f} s)")
        except Exception as e:                                                  # noqa: BLE001
            print(f"real day not available ({type(e).__name__}: {e}); synthetic checks only")
    for ind_id in ids:
        row = next((r for r in rows if r["id"] == ind_id), None)
        ind = get(ind_id)
        print(f"\n== {ind_id}" + (f"  ({row['file']}.py)" if row else ""))
        if ind is None:
            print("   not offered:\n   " + (row["message"].replace("\n", "\n   ") if row else "no such indicator"))
            bad += 1
            continue
        fails, info = _selftest.check(ind)
        print(f"   self-test on synthetic sessions: {'passed' if not fails else 'FAILED'} ({info['ms']:.0f} ms, {len(_selftest.variants(ind))} parameter sets)")
        for f in fails:
            print("   " + f.replace("\n", "\n   "))
        bad += bool(fails)
        if src is None:
            continue
        grid = np.linspace(-4 * H if len(src.dates) > 1 else 0.0, DAY_MS, 1500)
        t = time.perf_counter()
        r = run(ind, src, grid, {})
        ms = (time.perf_counter() - t) * 1000
        r2 = run(ind, src, grid, {})                                            # warm (prefix sums cached on the Source)
        for k, v in r["lines"].items():
            fin = v[np.isfinite(v)]
            rng = f"{fin.min():.6g} .. {fin.max():.6g}" if fin.size else "no values"
            print(f"   real day, output '{k}': {fin.size}/{v.size} finite, range {rng}")
        print(f"   time, 1500 points over the axis: first {ms:.0f} ms, warm {r2['compute_ms']:.0f} ms")
        peeks = []
        for clock in (1.0 * H, 5.6 * H, 9.0 * H, 14.0 * H):
            for lag in (0.0, 3000.0):
                v = run(ind, src, grid, {}, clock_ms=clock, lag_ms=lag, verify=True)
                if not v["peek_free"]:
                    peeks.append(f"clock {clock / H + 4:.1f}h ET, lag {lag:g}")
        print("   real day, look-ahead at 4 clocks x 2 lags: " + ("none" if not peeks else "FOUND at " + "; ".join(peeks)))
        bad += bool(peeks)
    print(f"\n{len(ids) - bad} of {len(ids)} passed")
    return 0 if bad == 0 else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m Terminal.replay_terminal.indicators", description="Indicator plug-in tools")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="every plug-in found, offered or not")
    n = sub.add_parser("new", help="write a working plug-in file to start from")
    n.add_argument("id")
    n.add_argument("--pane", choices=("price", "sub"))
    n.add_argument("--from", dest="source", choices=tuple(TEMPLATES), default="trades")
    n.add_argument("--name")
    c = sub.add_parser("check", help="self-test (and a real-day run) of some or all indicators")
    c.add_argument("ids", nargs="*")
    c.add_argument("--ticker", default="ABOS")
    c.add_argument("--date", default="2023-05-05")
    c.add_argument("--synthetic-only", action="store_true")
    a = ap.parse_args(argv)
    return {"list": cmd_list, "new": cmd_new, "check": cmd_check}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
