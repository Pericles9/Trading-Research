"""Behaviour features borrowed from other fields, all causal (as of g - lag).

agent_panel_flow  - group motion of the scanner panel and winner-take-all rotation: the median 5-minute log return of the other panel names (the group),
                    the share of them rising (breadth), the 5-minute return of the panel's dollar leader, and this name's 5-minute return relative to the group.
                    The look-back never reaches before 04:00 of the session.
agent_tape_mix    - who is trading: the share of dollars printed in large prints (>= big_usd) and the share of prints that are odd lots (< 100 shares).
agent_slowing     - critical slowing down (ecology early-warning signals): lag-1 autocorrelation of 10-second mid log returns over the window, and the
                    variance of those returns in the window against the window before it.
agent_round       - round-number behaviour (Osler 2003): seconds since the last 1-second sample crossed UP through a round price level (step by price: 0.10 under $1,
                    0.50 under $10, 1 under $50, 5 above), and the distance above that level in bp.
Panel values are conditional on the archive's selection (A13)."""
import numpy as np

from .base import RTH_CLOSE, RTH_OPEN, S, Number, Output, indicator


@indicator(id="agent_panel_flow", name="Agent panel group motion and leader rotation", pane="sub", unit="ln", color="#c9a0ff", category="Agent",
           outputs=(Output("group_ret", "median 5-min ln return of the other panel names"),
                    Output("breadth", "share of other panel names up over the window"),
                    Output("leader_ret", "5-min ln return of the panel's dollar leader"),
                    Output("rel_ret", "own 5-min ln return minus the group's")),
           params=(Number("window_s", "Window (s)", 300, min=30, max=3600, step=30),))
def panel_flow(feed, grid, p):
    """Panel last prices now and window_s earlier (never before the session's 04:00), dollar leader over the window, own return."""
    m = feed.market
    w = p["window_s"] * S
    grid = np.asarray(grid, dtype=np.float64)
    n = len(grid)
    out = {k: np.full(n, np.nan) for k in ("group_ret", "breadth", "leader_ret", "rel_ret")}
    g_then = np.maximum(grid - w, feed.session_start(grid) + feed.lag_ms)
    own_now = feed.trades.last("price", grid)
    own_then = feed.trades.last("price", g_then)
    with np.errstate(invalid="ignore", divide="ignore"):
        own_r = np.log(own_now / own_then)
    now = m.matrix("last", grid)
    then = m.matrix("last", g_then)
    if now.shape[1] == 0 or then.shape != now.shape:
        return out
    dol = m.matrix("dollar", grid, window_ms=w)
    with np.errstate(invalid="ignore", divide="ignore"):
        r = np.log(now / then)
    fin = np.isfinite(r)
    k = fin.sum(axis=1)
    rows = np.flatnonzero(k > 0)
    if rows.size:
        out["group_ret"][rows] = np.nanmedian(r[rows], axis=1)
        out["breadth"][rows] = (np.where(fin[rows], r[rows], -np.inf) > 0).sum(axis=1) / k[rows]
        d = np.where(fin & np.isfinite(dol), dol, -np.inf)[rows]
        j = np.argmax(d, axis=1)
        ok = np.isfinite(d[np.arange(rows.size), j])
        out["leader_ret"][rows[ok]] = r[rows[ok], j[ok]]
        out["rel_ret"][rows] = own_r[rows] - out["group_ret"][rows]
    av = m.available(grid)
    for a in out.values():
        a[~av] = np.nan
    return out


@indicator(id="agent_tape_mix", name="Agent tape population mix (blocks, odd lots)", pane="sub", unit="share", color="#ffb86b", category="Agent",
           outputs=(Output("big_share", "share of $ in prints >= big_usd"), Output("odd_share", "share of prints under 100 shares")),
           params=(Number("window_s", "Window (s)", 300, min=10, max=3600, step=10), Number("big_usd", "Large print, $", 25000, min=1000, max=1e7)))
def tape_mix(feed, grid, p):
    """Window sums of $ (all / large prints) and print counts (all / odd lots)."""
    t = feed.trades
    w = p["window_s"] * S
    big = np.asarray(t.dollar) >= p["big_usd"]
    odd = np.asarray(t.size) < 100
    tot = t.sum("dollar", grid, window_ms=w)
    bigd = t.sum("dollar", grid, window_ms=w, where=big)
    n = t.count(grid, window_ms=w)
    nodd = t.count(grid, window_ms=w, where=odd)
    with np.errstate(invalid="ignore", divide="ignore"):
        return {"big_share": np.where(tot > 0, bigd / tot, np.nan), "odd_share": np.where(n > 0, nodd / n, np.nan)}


@indicator(id="agent_slowing", name="Agent critical slowing down (AC1, variance ratio)", pane="sub", unit="", color="#7fe0c0", category="Agent", selftest="light",
           outputs=(Output("ac1", "lag-1 autocorrelation of 10 s mid returns over the window"),
                    Output("var_ratio", "variance of those returns: window / the window before")),
           params=(Number("window_s", "Window (s)", 600, min=120, max=3600, step=60),))
def slowing(feed, grid, p):
    """10-second lattice of mids; returns within a session; trailing AC1 and variance ratio from the lattice points at or before each u."""
    out = {"ac1": np.full(len(grid), np.nan), "var_ratio": np.full(len(grid), np.nan)}
    lat = feed.lattice(10 * S, for_grid=grid)
    if not len(lat):
        return out
    mid = feed.quotes.last("mid", lat.grid)
    nlat = len(lat)
    r = np.full(nlat, np.nan)
    same = np.zeros(nlat, dtype=bool)
    same[1:] = lat.slot[1:] == lat.slot[:-1]
    with np.errstate(invalid="ignore", divide="ignore"):
        r[1:] = np.where(same[1:], np.log(mid[1:] / mid[:-1]), np.nan)
    k = int(p["window_s"] // 10)
    ac = np.full(nlat, np.nan)
    vr = np.full(nlat, np.nan)
    start = 0
    for i in range(nlat):
        if i > 0 and not same[i]:
            start = i
        a = i - k + 1
        if a - k < start:
            continue
        x = r[a:i + 1]
        y = r[a - 1:i]
        f = np.isfinite(x) & np.isfinite(y)
        if f.sum() >= k // 2:
            xs, ys = x[f], y[f]
            sx, sy = xs.std(), ys.std()
            if sx > 0 and sy > 0:
                ac[i] = float(np.mean((xs - xs.mean()) * (ys - ys.mean())) / (sx * sy))
        prev = r[a - k:a]
        fp, fx = np.isfinite(prev), np.isfinite(x)
        if fp.sum() >= k // 2 and fx.sum() >= k // 2:
            v0 = np.var(prev[fp])
            if v0 > 0:
                vr[i] = float(np.var(x[fx]) / v0)
    out["ac1"] = lat.at(ac, grid)
    out["var_ratio"] = lat.at(vr, grid)
    return out


def _step(price):
    return np.where(price < 1, 0.10, np.where(price < 10, 0.50, np.where(price < 50, 1.0, 5.0)))


@indicator(id="agent_round", name="Agent round-number crossings", pane="sub", unit="s / bp", color="#f2e374", category="Agent", selftest="light",
           outputs=(Output("up_age_s", "seconds since the last upward cross of a round level (RTH)"),
                    Output("dist_bp", "last price above the round level just below it, bp")))
def round_cross(feed, grid, p):
    """1-second lattice of last prices in the regular session; an up-cross is a sample at or above a round level whose previous sample was below it."""
    out = {"up_age_s": np.full(len(grid), np.nan), "dist_bp": np.full(len(grid), np.nan)}
    lat = feed.lattice(1 * S, for_grid=grid)
    if not len(lat):
        return out
    px = feed.trades.last("price", lat.grid)
    tod = lat.u - lat.slot
    nlat = len(lat)
    age = np.full(nlat, np.nan)
    t_up, prev, slot = np.nan, np.nan, None
    for i in range(nlat):
        if lat.slot[i] != slot:
            t_up, prev, slot = np.nan, np.nan, lat.slot[i]
        if tod[i] < RTH_OPEN or tod[i] > RTH_CLOSE:
            prev = np.nan
            continue
        c = px[i]
        if np.isfinite(c) and np.isfinite(prev) and c > prev:
            st = float(_step(np.array([c]))[0])
            lvl = np.floor(c / st) * st
            if prev < lvl <= c:
                t_up = lat.u[i]
        if np.isfinite(c):
            prev = c
        age[i] = (lat.u[i] - t_up) / 1000.0 if np.isfinite(t_up) else np.nan
    last = feed.trades.last("price", grid)
    st = _step(np.where(np.isfinite(last), last, 1.0))
    with np.errstate(invalid="ignore", divide="ignore"):
        lvl = np.floor(last / st) * st
        dist = np.where(lvl > 0, 1e4 * (last / lvl - 1.0), np.nan)
    tod_g = feed.time_of_day(grid)
    rth = (tod_g >= RTH_OPEN) & (tod_g <= RTH_CLOSE)
    out["up_age_s"] = np.where(rth, lat.at(age, grid), np.nan)
    out["dist_bp"] = np.where(rth, dist, np.nan)
    return out
