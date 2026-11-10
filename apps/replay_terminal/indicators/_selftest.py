"""The load-time self-test every indicator must pass before it is offered (and `python -m apps.replay_terminal.indicators check`).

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


def synthetic(slots=SLOTS, seed=11, rows=True, one_row=False) -> Source:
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
    src = Source(trades, quotes, slots)
    src.context = dict(CONTEXT)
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
    info["ms"] = (time.perf_counter() - t_start) * 1000.0
    return fails, info


def _where(e: Exception) -> str:
    tb = traceback.extract_tb(e.__traceback__)
    mine = [f for f in tb if "indicators" in f.filename and not f.filename.endswith(("_selftest.py", "_feed.py", "base.py"))] or tb[-1:]
    f = mine[-1]
    name = f.filename.replace("\\", "/").split("/")[-1]
    return f"  at {name}:{f.lineno}: {f.line}"


__all__ = ["check", "synthetic", "stamp", "variants", "slot_start"]
