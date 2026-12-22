"""The load-time self-test every indicator must pass before it is offered (and `python -m Terminal.replay_terminal.indicators check`).

It runs the indicator on SYNTHETIC sessions (three sessions of random-walk prints and quotes, with invalid quotes, duplicate stamps
and quiet stretches; seeded, so a failure reproduces), never on research data, and checks the properties the terminal relies on:

  definition   the Indicator is well formed (id, pane, params, outputs, colours...)
  runs         it returns one finite-or-NaN value per grid time for every output, with the defaults and every select / toggle option
  empty        a day with no rows and a day with one row do not crash it
  look-ahead   values at or before a clock are identical whether the rows after it are present or removed (several clocks and lags)
  zoom         values at the same times are identical on a fine grid and on a coarse one (no smoothing over grid points)
  lag          the value at g with lag L equals the value at g - L with no lag (lag is pure latency)
  view         values in a session do not depend on which earlier sessions are loaded (the chart's view decides that)
  determinism  the same call twice gives the same numbers
  halts        on a tape with trading halts (one knowable from its first quote, one only at the reopen): it still runs, a value never depends on rows or
               halts after the clock, a fine and a coarse grid agree, and (unless it opts out with halts='show') the value is blank inside a halt

Each failure is one line saying what differed, where, and how to fix it.
"""
from __future__ import annotations

import math
import time
import traceback

import numpy as np

from ._feed import DAY_MS, H, Source, slot_start
from .base import Indicator, IndicatorError

SLOTS = (-2 * DAY_MS, -1 * DAY_MS, 0.0)
CLOCKS = (-1 * DAY_MS + 6.0 * H + 1234.5, 0.5 * H + 17.0, 5.5 * H + 61_000.0, 9.1 * H)        # prior-session RTH, 04:30, 09:31, ~13:06
LAGS = (0.0, 2_500.0)


def _session(rng, off, n_tr=1400, n_q=2600, p0=5.0):
    """One synthetic session: prints clustered in RTH, a quiet pre-market, a gap, duplicate stamps; quotes around the prints."""
    t = np.concatenate([rng.uniform(0.2 * H, 5.5 * H, n_tr // 6), rng.uniform(5.5 * H, 12 * H, n_tr - n_tr // 6 - n_tr // 10),
                        rng.uniform(12 * H, 15.8 * H, n_tr // 10)])
    t = np.sort(t)
    t[5:40:7] = t[4:39:7]                                                   # duplicate stamps
    t = t[(t < 7.0 * H) | (t > 7.4 * H)]                                    # a 24-minute hole
    price = p0 * np.exp(np.cumsum(rng.normal(0, 0.004, t.size)))
    size = rng.choice([1, 50, 100, 100, 200, 500, 1000, 5000], t.size)
    qt = np.sort(rng.uniform(0.1 * H, 15.9 * H, n_q))
    mid = np.interp(qt, t, price)
    half = mid * rng.uniform(0.0005, 0.01, n_q)
    bid, ask = np.round(mid - half, 4), np.round(mid + half, 4)
    bad = rng.random(n_q) < 0.02
    bid[bad & (rng.random(n_q) < 0.5)] = 0.0                                # no bid
    crossed = bad & (bid > 0)
    ask[crossed] = bid[crossed] - 0.01                                      # crossed book
    return (t + off, price, size.astype(np.int64)), (qt + off, bid, ask, rng.integers(1, 50, n_q) * 100, rng.integers(1, 50, n_q) * 100)


# what the server supplies for a real event (feed.context); here fixed, so indicators anchored on the event are exercised too
CONTEXT = {"prior_close": 3.0, "shares_outstanding": 5.0e6, "tau_ms": 2 * H}


# halts of the synthetic tape (start, end, known; axis ms): the first two are knowable from their first pause-state quote, the last one only at the reopen
HALTS = ((-1 * DAY_MS + 6.0 * H, -1 * DAY_MS + 6.0 * H + 300_000.0, -1 * DAY_MS + 6.0 * H),
         (5.5 * H + 600_000.0, 5.5 * H + 900_000.0, 5.5 * H + 600_000.0),
         (9.0 * H, 9.0 * H + 600_000.0, 9.0 * H + 600_000.0))


def synthetic(slots=SLOTS, seed=11, rows=True, one_row=False, halts=False) -> Source:
    rng = np.random.default_rng(seed)
    tr, qu = [], []
    for i, off in enumerate(SLOTS):
        a, b = _session(rng, off, p0=4.0 + i)
        if off in slots:
            tr.append(a)
            qu.append(b)
    if not rows:
        tr, qu = [], []
    cat = lambda parts, j, dt: np.concatenate([p[j] for p in parts]).astype(dt) if parts else np.zeros(0, dt)
    trades = {"t": cat(tr, 0, np.float64), "price": cat(tr, 1, np.float64), "size": cat(tr, 2, np.int64)}
    quotes = {"t": cat(qu, 0, np.float64), "bid": cat(qu, 1, np.float64), "ask": cat(qu, 2, np.float64), "bsz": cat(qu, 3, np.int64), "asz": cat(qu, 4, np.int64)}
    if one_row:
        trades = {k: v[:1] for k, v in trades.items()}
        quotes = {k: v[:1] for k, v in quotes.items()}
    src = Source(trades, quotes, slots, halts=[h for h in HALTS if slot_start(h[0]) in slots] if halts else None)
    src.context = dict(CONTEXT)
    from ._market import SyntheticProvider
    src.market = SyntheticProvider(slots, rows=rows)                         # feed.market: fake other names joining before and after the clocks
    from ._mbo import SyntheticProvider as MboProvider
    src.mbo = MboProvider(slots)                                             # feed.mbo: a fake Nasdaq book, one row per second with messages
    from ._orders import SyntheticProvider as OrdersProvider
    src.orders = OrdersProvider(slots)                                       # feed.orders: the same, with flows split by kind
    return src


def stamp(t: float) -> str:
    k = int(np.floor(t / DAY_MS))
    ms = int(round(t - k * DAY_MS + 4 * H))
    hh, rem = divmod(ms, 3_600_000)
    mm, rem = divmod(rem, 60_000)
    day = "event day" if k == 0 else f"T{k:+d}"
    return f"{day} {hh:02d}:{mm:02d}:{rem // 1000:02d}.{rem % 1000:03d}"


def _diff(a: np.ndarray, b: np.ndarray):
    """Index of the first time (row) two arrays differ (NaN pattern, or beyond 1e-9 relative), else None. 2-D: any column of the row."""
    na, nb = np.isnan(a), np.isnan(b)
    bad = na != nb
    both = ~na & ~nb
    scale = max(1.0, float(np.nanmax(np.abs(a))) if (~na).any() else 1.0)
    bad[both] |= ~np.isclose(a[both], b[both], rtol=1e-9, atol=1e-12 * scale)
    if bad.ndim > 1:
        bad = bad.any(axis=tuple(range(1, bad.ndim)))
    i = np.flatnonzero(bad)
    return int(i[0]) if i.size else None


def _first_diff(A: dict, B: dict):
    for k in A:
        i = _diff(A[k], B[k])
        if i is not None:
            return k, i
    return None


def _fmt(v):
    if isinstance(v, np.ndarray):                                      # a heat-map row: show the first value that differs from NaN
        f = v[np.isfinite(v)]
        return "a row of NaN" if not f.size else f"a row starting {f[0]:.10g}"
    return "NaN" if math.isnan(v) else f"{v:.10g}"


def variants(ind: Indicator) -> list[dict]:
    """The defaults, plus each other select option and the flipped toggles, one at a time (each still a valid parameter set)."""
    base = {q.key: q.default for q in ind.params}
    out = [dict(base)]
    if getattr(ind, "selftest", "full") == "light":
        return [{**base, **{k: next(q for q in ind.params if q.key == k).coerce(v) for k, v in ind.selftest_params.items()}}]
    for q in ind.params:
        if q.kind == "select":
            out += [{**base, q.key: v} for v, _ in q.options if v != q.default]
        elif q.kind == "bool":
            out.append({**base, q.key: not q.default})
        elif q.kind in ("number", "int"):
            for lim in (q.min, q.max):
                if lim is not None and lim != q.default:
                    out.append({**base, q.key: q.coerce(lim)})
    return out


def check(ind: Indicator, full: bool = True) -> tuple[list[str], dict]:
    """(failures, info). full=False runs only the definition, runs and empty checks plus one look-ahead clock (the quick pass done for
    every parameter variant)."""
    fails = list(ind.problems())
    info = {"ms": 0.0}
    if fails:
        return fails, info
    t_start = time.perf_counter()
    src = synthetic()
    lo, hi = SLOTS[0], SLOTS[-1] + DAY_MS
    fine = np.linspace(lo + 1.0, hi - 1.0, 721)

    def ev(source, grid, p, as_of=None, lag=0.0):
        return ind.evaluate(source.feed(as_of, lag), grid, p)

    for p in (variants(ind) if full else [ind.resolve({})]):
        tag = "" if p == ind.resolve({}) else f" with {', '.join(f'{k}={v!r}' for k, v in p.items() if v != ind.resolve({})[k])}"
        try:
            ref = ev(src, fine, p)
        except IndicatorError as e:
            fails.append(f"OUTPUT{tag}: {e}")
            return fails, info
        except Exception as e:                                           # noqa: BLE001  (a plug-in may raise anything)
            fails.append(f"CRASH{tag}: {type(e).__name__}: {e}\n{_where(e)}")
            return fails, info
        d = _first_diff(ref, ev(src, fine, p))                           # first: a random value would otherwise read as look-ahead
        if d:
            fails.append(f"NONDETERMINISTIC{tag}: output '{d[0]}' changed between two identical calls at {stamp(fine[d[1]])} (no random numbers, no state kept between calls).")
            return fails, info
        for label, s in (("an empty day", synthetic(rows=False)), ("a day with one print and one quote", synthetic(one_row=True))):
            try:
                ev(s, fine, p)
            except Exception as e:                                       # noqa: BLE001
                fails.append(f"EMPTY{tag}: crashes on {label}: {type(e).__name__}: {e}\n{_where(e)}  (guard: `if len(feed.trades) == 0: return np.full(len(grid), np.nan)`; the helpers already return NaN)")
        clocks = CLOCKS if full else CLOCKS[2:3]
        for clock in clocks:
            for lag in (LAGS if full else LAGS[:1]):
                g = fine[fine <= clock]
                cut = ev(src, g, p, clock - lag, lag)
                unc = ev(src, g, p, None, lag)
                d = _first_diff(cut, unc)
                if d:
                    k, i = d
                    fails.append(f"LOOK-AHEAD{tag}: output '{k}' at {stamp(g[i])} (clock {stamp(clock)}, lag {lag:g} ms) is {_fmt(cut[k][i])} with "
                                 f"the rows after the clock removed but {_fmt(unc[k][i])} with them present. Read rows only through the feed "
                                 f"helpers (they stop at g - lag) or feed.n_trades(grid); never a whole-array statistic such as "
                                 f"feed.price.max(), feed.price[-1] or np.mean(feed.size).")
                    break
            else:
                continue
            break
        if not full:
            continue
        # zoom: a coarse grid's times are a subset of the fine grid's
        coarse = fine[::8]
        a = ev(src, coarse, p)
        d = _first_diff(a, {k: v[::8] for k, v in ref.items()})
        if d:
            k, i = d
            fails.append(f"ZOOM{tag}: output '{k}' at {stamp(coarse[i])} is {_fmt(a[k][i])} on a coarse grid but {_fmt(ref[k][i * 8])} on a fine one. "
                         f"Compute each value from rows, not by recursing, smoothing or differencing over grid points (the grid changes with the zoom).")
        # lag is pure latency
        L = 4_000.0
        g = fine[(fine - L) > lo]
        a, b = ev(src, g, p, None, L), ev(src, g - L, p, None, 0.0)
        d = _first_diff(a, b)
        if d:
            k, i = d
            fails.append(f"LAG{tag}: output '{k}' at {stamp(g[i])} with lag {L:g} ms is {_fmt(a[k][i])}, but the lag-free value at {stamp(g[i] - L)} is "
                         f"{_fmt(b[k][i])}. Do time arithmetic on u = feed.u(grid), not on grid (or use the helpers, which do).")
        # view: the event session must not depend on whether sessions before the ones the server loads are present
        g = fine[(fine >= 0.0) & (fine < DAY_MS)]
        need = [s for s in SLOTS if s >= 0.0 - DAY_MS * ind.sessions_back]
        a, b = ev(src, g, p), ev(synthetic(slots=tuple(need)), g, p)
        d = _first_diff(a, b)
        if d:
            k, i = d
            fails.append(f"VIEW{tag}: output '{k}' at {stamp(g[i])} is {_fmt(a[k][i])} with earlier sessions loaded but {_fmt(b[k][i])} without them, "
                         f"so it would change with the chart's view. Keep the helpers session-local (the default), or declare sessions_back=N on the "
                         f"indicator if it really needs N earlier sessions.")
        if fails:
            break
    if full and not fails:
        fails += _halt_checks(ind, ev, fine)
    if full and not fails and ind.profile is not None:
        fails += _profile_checks(ind)
    if full and not fails:
        fails += _context_checks(ind, fine)
    info["reads"] = (["ticks"] + (["market"] if getattr(src.market, "touched", False) else []) + (["mbo"] if getattr(getattr(src, "mbo", None), "touched", False) else []) + (["model"] if getattr(src, "models_touched", False) else []))
    info["ms"] = (time.perf_counter() - t_start) * 1000.0
    return fails, info


def _context_checks(ind: Indicator, fine: np.ndarray) -> list[str]:
    """feed.context['tau_ms'] (the event's first +30% crossing) is a fact of the whole day: before the crossing has happened it is the future. Values at times before the crossing
    must not change when the crossing is moved later or is absent (an indicator may anchor ON the crossing once it has happened, never use it earlier)."""
    p = ind.resolve({})
    if getattr(ind, "selftest", "full") == "light":
        p = {**p, **{k: next(q for q in ind.params if q.key == k).coerce(v) for k, v in ind.selftest_params.items()}}
    tau = CONTEXT["tau_ms"]
    runs = []
    for alt in (tau, 9.5 * H, None):
        s = synthetic()
        s.context = {**CONTEXT, "tau_ms": alt}
        try:
            runs.append(ind.evaluate(s.feed(None, 0.0), fine, p))
        except Exception as e:                                           # noqa: BLE001
            return [f"CONTEXT: crashes when the event's +30% crossing is {'absent' if alt is None else 'later'}: {type(e).__name__}: {e}\n{_where(e)}"]
    before = fine < tau
    for alt, r in zip(("at 11:30 instead of 06:00", "absent"), runs[1:]):
        d = _first_diff({k: v[before] for k, v in runs[0].items()}, {k: v[before] for k, v in r.items()})
        if d:
            k, i = d
            return [f"CONTEXT look-ahead: output '{k}' at {stamp(fine[before][i])}, before the event's +30% crossing (06:00), changes when the crossing is {alt}. feed.context['tau_ms'] is only "
                    f"knowable once it has happened: use it only for times u >= tau_ms (e.g. `np.where(feed.u(grid) >= tau, ..., np.nan)`), never to decide anything earlier."]
    return []


def _profile_checks(ind: Indicator) -> list[str]:
    """A profile as of a clock is the same with the rows after the clock removed, with and without halts, and an empty day gives None."""
    p = ind.resolve({})
    for label, src in (("", synthetic()), (" (tape with halts)", synthetic(halts=True))):
        for clock in CLOCKS[1:]:
            for lag in LAGS:
                try:
                    a = ind.profile(src.feed(clock - lag, lag), clock, p)
                    b = ind.profile(src.feed(None, lag), clock, p)
                except Exception as e:                                       # noqa: BLE001
                    return [f"PROFILE{label}: crashes: {type(e).__name__}: {e}\n{_where(e)}"]
                same = (a is None and b is None) or (a is not None and b is not None and all(np.array_equal(np.asarray(a[k]), np.asarray(b[k])) for k in ("lo", "hi", "vol", "hvn")))
                if not same:
                    return [f"PROFILE look-ahead{label}: the profile as of {stamp(clock)} (lag {lag:g} ms) changes when the rows after the clock are removed. Use only rows stamped at or before grid_time - lag."]
    try:
        if ind.profile(synthetic(rows=False).feed(None, 0.0), CLOCKS[1], p) is not None:
            return ["PROFILE: an empty day must give None"]
    except Exception as e:                                                   # noqa: BLE001
        return [f"PROFILE: crashes on an empty day: {type(e).__name__}: {e}"]
    return []


def _halt_checks(ind: Indicator, ev, fine: np.ndarray) -> list[str]:
    """The indicator on a tape with halts (defaults only): runs, causal (halt knowledge included), grid independent, blank inside a halt."""
    from . import run
    p = ind.resolve({})
    if getattr(ind, "selftest", "full") == "light":
        p = {**p, **{k: next(q for q in ind.params if q.key == k).coerce(v) for k, v in ind.selftest_params.items()}}
    hs = synthetic(halts=True)
    out: list[str] = []
    try:
        ref = ev(hs, fine, p)
    except Exception as e:                                               # noqa: BLE001
        return [f"HALTS: crashes on a tape with trading halts: {type(e).__name__}: {e}\n{_where(e)}  (rows inside a halt are not in the feed; durations "
                f"between two times belong on the active clock: feed.active(x), feed.back(grid, w), feed.since_start(grid), stream.times(active=True))"]
    for clock in CLOCKS[1:]:
        g = fine[fine <= clock]
        cut = ind.evaluate(hs.feed(clock, 0.0), g, p)
        unc = ind.evaluate(hs.feed(None, 0.0), g, p)
        outside = ~hs.warp.inside(g)                  # inside a halt the replay cannot know yet (no pause-state quote) the hindsight value is blank: not comparable
        d = _first_diff({k: v[outside] for k, v in cut.items()}, {k: v[outside] for k, v in unc.items()})
        if d:
            k, i = d
            gi = g[outside][i]
            out.append(f"HALTS look-ahead: output '{k}' at {stamp(gi)} (clock {stamp(clock)}) is {_fmt(cut[k][outside][i])} with the rows after the clock removed but "
                       f"{_fmt(unc[k][outside][i])} with them present, on a tape with halts.")
            return out
    coarse = fine[::8]
    a = ev(hs, coarse, p)
    d = _first_diff(a, {k: v[::8] for k, v in ref.items()})
    if d:
        k, i = d
        out.append(f"HALTS zoom: output '{k}' at {stamp(coarse[i])} is {_fmt(a[k][i])} on a coarse grid but {_fmt(ref[k][i * 8])} on a fine one, on a tape with halts "
                   f"(a recursion over grid points, or time measured on the real clock across a halt).")
        return out
    if getattr(ind, "halts", "blank") == "blank":
        r = run(ind, hs, fine, {k: v for k, v in p.items()}, context=CONTEXT)
        inside = hs.feed(None, 0.0).halted(fine)
        for k, v in r["lines"].items():
            if np.isfinite(v[inside]).any():
                out.append(f"HALTS blank: output '{k}' has a value inside a halt (the runner blanks it; an indicator that wants to draw through halts declares halts='show').")
                break
    return out


def _where(e: Exception) -> str:
    tb = traceback.extract_tb(e.__traceback__)
    mine = [f for f in tb if "indicators" in f.filename and not f.filename.endswith(("_selftest.py", "_feed.py", "base.py"))] or tb[-1:]
    f = mine[-1]
    name = f.filename.replace("\\", "/").split("/")[-1]
    return f"  at {name}:{f.lineno}: {f.line}"


__all__ = ["check", "synthetic", "stamp", "variants", "slot_start"]
