"""Buy when a rise is speeding up, sell when Nasdaq order imbalance flips to selling (config/accel_imbalance.json).
Entry: the mid's return over the last w seconds is at least twice the return over the w seconds before, both up, together at least 1% and twice the spread. Exit: the first step where net buying over the last
10 s on Nasdaq is at or below -0.6, with a stop and a maximum hold behind it. Result: no better than random entries on the same stock and day, and it loses about 65 bp a trade: results/databento_mbo/accel_imbalance/REPORT.md.
Nasdaq only, and only on days the archive bought (elsewhere it leaves on the stop or the clock)."""
import numpy as np

from Terminal.replay_terminal.backtest.strategy import Choice, Exits, Int, Number, Plan, Size, strategy

H0, H1 = 4.0 * 3_600_000.0, 11.5 * 3_600_000.0                       # entries 08:00-15:30 ET
GAP_S, HOLD_S = 360, 300


def eligible(ctx, max_spread_bp=100.0):
    """Moments an entry is allowed at all: the window, no known halt, a tight enough two-sided quote."""
    with np.errstate(invalid="ignore"):
        return (ctx.g >= H0) & (ctx.g <= H1) & ~ctx.halted() & (ctx.value("spread_bps") > 0) & (ctx.value("spread_bps") <= max_spread_bp)


def accelerating(ctx, w, speed_up=2.0, min_rise_bp=100.0, rise_spreads=2.0):
    m, k = ctx.value("mid"), int(round(w / ctx.step_s))
    a, b = np.full(ctx.n, np.nan), np.full(ctx.n, np.nan)
    if ctx.n > 2 * k:
        a[2 * k:], b[2 * k:] = m[k:-k], m[:-2 * k]
    with np.errstate(invalid="ignore", divide="ignore"):
        late, early, both = (m / a - 1) * 1e4, (a / b - 1) * 1e4, (m / b - 1) * 1e4
        return (early > 0) & (late >= speed_up * early) & (both >= min_rise_bp) & (both >= rise_spreads * ctx.value("spread_bps"))


def entries(ctx, w, **kw):
    """Decision points of the entry: the first moment it turns true, 360 s apart."""
    a = accelerating(ctx, w, **kw) & eligible(ctx); idx = np.flatnonzero(a & ~np.r_[False, a[:-1]]) if ctx.n else []
    out, nxt = [], -1
    for i in idx:
        if i >= nxt:
            out.append(int(i)); nxt = i + int(GAP_S / ctx.step_s)
    return out


def selling(ctx, strong=0.6):
    with np.errstate(invalid="ignore"):
        return ctx.ind("mbo_imbalance", "take10") <= -strong


def exits(order, stop_bp=300.0):
    return Exits(stop_bp=stop_bp, max_hold_s=float(HOLD_S), flat_at="15:55", take_spread=1.0 if order == "rest" else None)


@strategy(id="agent_accel_imbalance", name="Buy a rise that is speeding up, sell on Nasdaq order imbalance (agent)", category="Agent",
          params=(Int("window_s", "Compare the last this many seconds with the same before", 30, min=5, max=600),
                  Number("speed_up", "Latest rise at least this many times the earlier", 2.0, min=1.0, max=20.0),
                  Number("min_rise_bp", "Both together at least, bp", 100.0, min=0.0, max=5000.0),
                  Choice("leave", "Leave", "imbalance", [("imbalance", "on strong selling"), ("hold", "after the maximum hold")]),
                  Choice("order", "Sell order", "bid", [("bid", "at the bid"), ("rest", "also rest one entry spread above the entry")]),
                  Number("stop_bp", "Stop below entry, bp", 300.0, min=10.0, max=5000.0),
                  Number("notional", "Dollars per trade", 5000.0, min=100.0, max=1e6)),
          settings={"session": "all", "step_s": 5}, anchors=())
def signals(ctx, p):
    """Buy an accelerating rise; sell on strong net selling, a stop or the clock."""
    enter = np.zeros(ctx.n, bool); enter[entries(ctx, p["window_s"], speed_up=p["speed_up"], min_rise_bp=p["min_rise_bp"])] = True
    return Plan(enter=enter, exit=selling(ctx) if p["leave"] == "imbalance" else None, exits=exits(p["order"], p["stop_bp"]), size=Size(notional=p["notional"]))
