"""Backtest tools.

    python -m Terminal.replay_terminal.backtest list                               every strategy found, offered or not, and why not
    python -m Terminal.replay_terminal.backtest new ID [--name "Shown name"]       write strategies/ID.py, a working starting point
    python -m Terminal.replay_terminal.backtest check [ID ...]                     the load-time self-test, verbosely (replay equivalence on synthetic tapes)
    python -m Terminal.replay_terminal.backtest run ID TICKER DATE [--clock HH:MM[:SS]] [--set key=value ...] [--fill-model M] [--latency MS] [--lag MS] [--step S] [--session S]
                                                                                   one strategy on one real event (read-only); prints the trades and the summary

Exit code 1 when anything checked fails. `run` refuses sealed dates (2025, D40).
"""
from __future__ import annotations

import argparse
import re
import sys

from . import DIR, all_strategies, get, status

FILE = '''"""{name}: describe the idea in one line.

Edit signals() and save; the strategy is re-read when the file changes (no restart) and self-tested on load (replay equivalence: the same trades on a tape cut at a clock as on the full tape).
Long by default; Plan(side="short") sells first. Check it: python -m Terminal.replay_terminal.backtest check {id}"""
from Terminal.replay_terminal.backtest.strategy import Exits, Int, Number, Plan, Size, strategy


@strategy(id="{id}", name="{name}", category="Mine",
          params=(Number("z", "Entry z-score above", 1.5, min=0.0, max=10.0), Int("hold_s", "Max hold (s)", 300, min=10, max=7200)),
          settings={{"session": "rth"}})
def signals(ctx, p):
    """What it does, in a sentence (shown in the menu)."""
    z = ctx.value("rz(trades_per_min, 900)")                  # any indicator, composite or expression; windows in seconds or ticks (500t); functions that read the future are refused
    ok = ctx.rth() & ~ctx.halted()
    return Plan(enter=ok & (z > p["z"]),
                exits=Exits(stop_bp=100, trail_bp=80, max_hold_s=p["hold_s"], flat_at="15:55"),
                size=Size(notional=2000), min_gap_s=30)
'''


def cmd_list(_a) -> int:
    all_strategies()
    rows = status()
    for r in rows:
        print(f"{'OK ' if r['ok'] else 'NO '} {r['file']:24s} {r['id'] or '-':24s} {r['message'].splitlines()[0] if r['message'] else ''}")
    return 0 if all(r["ok"] for r in rows) else 1


def cmd_new(a) -> int:
    if not re.match(r"^[a-z][a-z0-9_]{0,39}$", a.id):
        print("id must be lower_snake_case, start with a letter, at most 40 characters")
        return 1
    DIR.mkdir(parents=True, exist_ok=True)
    f = DIR / f"{a.id}.py"
    if f.exists():
        print(f"{f} already exists")
        return 1
    f.write_text(FILE.format(id=a.id, name=a.name or a.id.replace("_", " ").title()), encoding="utf-8")
    print(f"wrote {f}")
    return 0


def cmd_check(a) -> int:
    from . import selftest
    all_strategies()
    ids = a.ids or [r["id"] for r in status() if r["id"]]
    bad = 0
    from . import _files
    for sid in ids:
        s = get(sid)
        if s is None:
            print(f"{sid}: not offered: {next((r['message'] for r in status() if r['id'] == sid), 'unknown id')}")
            bad += 1
            continue
        fails, info = selftest.check(s)
        print(f"{'PASS' if not fails else 'FAIL'} {sid}: {info['trades']} trades on the synthetic tape, {info['ms']:.0f} ms")
        for f in fails:
            print("   " + f.replace("\n", "\n   "))
        bad += bool(fails)
    return 1 if bad else 0


def _hms(text: str) -> float:
    hh, mm, *ss = [int(x) for x in text.split(":")]
    return float(((hh - 4) * 3600 + mm * 60 + (ss[0] if ss else 0)) * 1000)


def cmd_run(a) -> int:
    import pandas as pd
    from ..plotting.load import Loader
    from . import metrics
    from .runner import run_event
    if a.date >= "2025-01-01":
        print("2025 is sealed (D40); this tool does not read it")
        return 1
    s = get(a.id)
    if s is None:
        print(f"{a.id}: not offered")
        return 1
    params = dict(kv.split("=", 1) for kv in (a.set or []))
    settings = {k: v for k, v in (("fill_model", a.fill_model), ("order_latency_ms", a.latency), ("signal_lag_ms", a.lag), ("step_s", a.step), ("session", a.session)) if v is not None}
    src, ctx = Loader().source(a.ticker, a.date, 3)
    r = run_event(src, s, params, settings, context=ctx, clock_ms=_hms(a.clock) if a.clock else None, meta={"ticker": a.ticker.upper(), "date": a.date})
    df = metrics.to_frame(r["trades"], {"ticker": a.ticker.upper(), "date": a.date})
    print(f"{a.ticker.upper()} {a.date}  {s.id}  params {r['params']}  settings {r['settings']}  ({r['compute_ms']:.0f} ms, {r['n_grid']} decision points, skipped {r['diag']})")
    if len(df):
        with pd.option_context("display.width", 200, "display.max_columns", 20):
            print(df[["i", "status", "entry_t", "entry_px", "exit_t", "exit_px", "exit_reason", "hold_s", "gross_bp", "net_bp", "net_stack_bp", "net_cents", "pnl_usd"]].round(2).to_string(index=False))
    summ = metrics.summarize(df)
    print(f"n = {summ['n']} trades ({summ['n_open']} open); net bp {summ.get('net_bp', {}).get('mean')}  stack-of-record bp {summ.get('net_stack_bp', {}).get('mean')}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m Terminal.replay_terminal.backtest", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list").set_defaults(fn=cmd_list)
    p = sub.add_parser("new")
    p.add_argument("id")
    p.add_argument("--name")
    p.set_defaults(fn=cmd_new)
    p = sub.add_parser("check")
    p.add_argument("ids", nargs="*")
    p.set_defaults(fn=cmd_check)
    p = sub.add_parser("run")
    p.add_argument("id")
    p.add_argument("ticker")
    p.add_argument("date")
    p.add_argument("--clock")
    p.add_argument("--set", action="append")
    p.add_argument("--fill-model", dest="fill_model")
    p.add_argument("--latency", type=float)
    p.add_argument("--lag", type=float)
    p.add_argument("--step", type=float)
    p.add_argument("--session")
    p.set_defaults(fn=cmd_run)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
