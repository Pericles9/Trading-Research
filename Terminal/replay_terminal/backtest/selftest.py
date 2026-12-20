"""The load-time self-test every strategy passes before it is offered (and `python -m Terminal.replay_terminal.backtest check ID`). It runs on the SYNTHETIC sessions of the indicator self-test (seeded, never
research data) and checks the properties the terminal relies on:

  definition   the Strategy is well formed (id, params, a signals function)
  runs         signals() returns a valid Plan (arrays the length of the decision grid, sensible exits and size) with the defaults
  empty        a day with no rows and a day with one row do not crash it
  determinism  the same call twice gives the same trades
  replay       REPLAY EQUIVALENCE: the whole strategy run on a tape cut at a clock (several clocks, two signal lags) gives the same trades as the full run: every trade that is closed at the clock is identical,
               every one open at the clock matches the full run's entry, and nothing the full run entered before the clock is missing. A look-ahead anywhere (in the plug-in, in what it calls) shows up here.
  halts        the same on a tape with trading halts (clocks outside the stretch where a halt exists but cannot yet be known)
  long only    every trade has positive size and prices

Each failure is one line saying what differed and where."""
from __future__ import annotations

import time
import traceback

import numpy as np

from ..indicators import _selftest as ST
from ..indicators._feed import H
from .engine import Settings
from .runner import run_event
from .strategy import StrategyError

CLOCKS = (5.5 * H + 61_000.0, 7.0 * H + 3_333.0, 9.5 * H, 11.0 * H + 777.0)             # 09:31, ~11:00, ~13:30, ~15:00 ET on the event day (all outside the synthetic halts' unknown stretch)
LAGS = (0.0, 2_500.0)
_KEYS = ("i", "t_dec", "t_send", "entry_t", "entry_px", "shares", "exit_t", "exit_px", "exit_reason")


def _settings(strat, lag):
    return Settings.from_dict({"step_s": 5.0, **strat.settings, "signal_lag_ms": lag})


def _same(a, b) -> bool:
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, str) or isinstance(b, str):
        return a == b
    return bool(np.isclose(float(a), float(b), rtol=1e-12, atol=1e-9))


def _eq(t1: dict, t2: dict, keys=_KEYS) -> str | None:
    for k in keys:
        if not _same(t1.get(k), t2.get(k)):
            return f"{k}: {t1.get(k)!r} vs {t2.get(k)!r}"
    return None


def equivalence(cut: dict, full: dict, clock: float) -> list[str]:
    """Differences between a run cut at `clock` and the full run (empty when they agree as described in the module docstring)."""
    out = []
    fb = {t["entry_t"]: t for t in full["trades"]}
    seen = set()
    for t in cut["trades"]:
        ft = fb.get(t["entry_t"])
        if ft is None:
            out.append(f"the run cut at the clock has a trade entered at {t['entry_t']:.0f} that the full run does not")
            continue
        seen.add(t["entry_t"])
        if t["status"] == "closed":
            d = _eq(t, ft)
            if d:
                out.append(f"trade entered at {t['entry_t']:.0f} differs between the cut run and the full run ({d})")
        else:
            working = t.get("order") == "limit" and t.get("entry_done_t", 0) is None      # a resting entry still working at the clock: it may fill more later, never less
            d = _eq(t, ft, ("i", "t_dec", "t_send", "entry_t", "entry_px") + (() if working else ("shares",)))
            if not d and working and not t["shares"] <= ft["shares"]:
                d = f"shares: {t['shares']} at the clock but {ft['shares']} in the full run (a working order can only fill more)"
            if d:
                out.append(f"open trade entered at {t['entry_t']:.0f} differs from the full run ({d})")
            if ft.get("exit_t") is not None and ft["exit_t"] <= clock:
                out.append(f"trade entered at {t['entry_t']:.0f} is open at the clock but the full run closed it at {ft['exit_t']:.0f}")
    for et, ft in fb.items():
        if ft["entry_t"] <= clock and et not in seen:
            out.append(f"the full run entered at {et:.0f}, before the clock, but the run cut at the clock did not")
    return out


def check(strat, full: bool = True) -> tuple[list[str], dict]:
    fails = list(strat.problems())
    info = {"ms": 0.0, "trades": 0}
    if fails:
        return fails, info
    t_start = time.perf_counter()
    p = strat.resolve({})
    src = ST.synthetic()
    try:
        st0 = _settings(strat, 500.0)
        ref = run_event(src, strat, p, st0, context=ST.CONTEXT)
    except StrategyError as e:
        return [f"PLAN: {e}"], info
    except Exception as e:                                                       # noqa: BLE001  (a plug-in may raise anything)
        return [f"CRASH: {type(e).__name__}: {e}\n{_where(e)}"], info
    info["trades"] = len(ref["trades"])
    again = run_event(src, strat, p, st0, context=ST.CONTEXT)
    if [_eq(a, b) for a, b in zip(ref["trades"], again["trades"])] != [None] * len(ref["trades"]) or len(ref["trades"]) != len(again["trades"]):
        return [f"NONDETERMINISTIC: two identical runs gave different trades (no random numbers, no state kept between calls)"], info
    for label, s in (("an empty day", ST.synthetic(rows=False)), ("a day with one print and one quote", ST.synthetic(one_row=True))):
        try:
            run_event(s, strat, p, st0, context=ST.CONTEXT)
        except Exception as e:                                                   # noqa: BLE001
            fails.append(f"EMPTY: crashes on {label}: {type(e).__name__}: {e}\n{_where(e)}")
    for t in ref["trades"]:
        if not (t["shares"] > 0 and t["entry_px"] > 0 and (t["exit_px"] is None or t["exit_px"] > 0)):
            fails.append(f"LONG ONLY: a trade with non-positive size or price: {t}")
            break
    if not full or fails:
        info["ms"] = (time.perf_counter() - t_start) * 1000.0
        return fails, info
    for label, source in (("", src), (" (tape with halts)", ST.synthetic(halts=True))):
        for lag in LAGS:
            st = _settings(strat, lag)
            try:
                whole = run_event(source, strat, p, st, context=ST.CONTEXT)
                for clock in CLOCKS:
                    cut = run_event(source, strat, p, st, context=ST.CONTEXT, clock_ms=clock)
                    diffs = equivalence(cut, whole, clock)
                    if diffs:
                        fails.append(f"REPLAY{label}: with signal lag {lag:g} ms, the run cut at the clock {ST.stamp(clock)} differs from the full run: {diffs[0]}. Read data only through ctx.value / ctx.ind / ctx.regime "
                                     f"(they stop at the decision time minus the lag); never a whole-array statistic such as x.max() or x[-1] over the day.")
                        break
            except Exception as e:                                               # noqa: BLE001
                fails.append(f"CRASH{label}: {type(e).__name__}: {e}\n{_where(e)}")
            if fails:
                break
        if fails:
            break
    if not fails:
        fails += _context_check(strat, p, src)
    info["ms"] = (time.perf_counter() - t_start) * 1000.0
    return fails, info


def _context_check(strat, p, src) -> list[str]:
    """ctx.context['tau_ms'] (the event's first +30% crossing) is a fact of the whole day. Moving it to the close or removing it must not change any trade decided before it."""
    tau = 11.0 * H
    st = _settings(strat, 500.0)
    runs = []
    for alt in (tau, 12.5 * H, None):
        try:
            runs.append(run_event(src, strat, p, st, context={**ST.CONTEXT, "tau_ms": alt}))
        except Exception as e:                                                   # noqa: BLE001
            return [f"CONTEXT: crashes when the event's +30% crossing is {'absent' if alt is None else 'moved'}: {type(e).__name__}: {e}\n{_where(e)}"]
    early = lambda r: [t for t in r["trades"] if t["t_dec"] < tau]
    ref = early(runs[0])
    for what, r in (("moved to 16:30", runs[1]), ("absent", runs[2])):
        other = early(r)
        if len(other) != len(ref) or any(_eq(a, b, ("i", "t_dec", "entry_t", "entry_px", "shares")) for a, b in zip(ref, other)):
            return [f"CONTEXT look-ahead: trades decided before the event's +30% crossing (15:00 here) change when the crossing is {what}. ctx.context['tau_ms'] is only knowable once it has "
                    f"happened: use it only at decision times at or after it (e.g. `ctx.u >= tau`), never to decide anything earlier."]
    return []


def _where(e: Exception) -> str:
    tb = traceback.extract_tb(e.__traceback__)
    mine = [f for f in tb if "strategies" in f.filename.replace("\\", "/")] or tb[-1:]
    f = mine[-1]
    return f"  at {f.filename.replace(chr(92), '/').split('/')[-1]}:{f.lineno}: {f.line}"
