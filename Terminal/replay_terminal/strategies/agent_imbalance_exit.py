"""An existing long entry with Nasdaq order imbalance timing its exit (config/imbalance_exit.json). The entry is another strategy's, at its shipped defaults; only WHEN it leaves changes:
  wait   when the strategy would leave on time or on its own signal, stay while the last 10 s show strong buying, 60 s at most
  early  in the last 120 s before the time exit, leave at the first strong selling
  cut    leave at the first moment net buying, order flow and resting orders all show strong selling
Stops are never delayed. The next entry waits until the longest any rule could have held the last one, so every rule trades exactly the same entries and two runs can be compared trade by trade.
Result: waiting on a confirmed leg is confirmed on 2024 but worth 1-3 bp against losses near 100; the rest failed (results/databento_mbo/imbalance_exit/REPORT.md). Nasdaq only, and only on days the archive bought (elsewhere the exits are the strategy's own)."""
from dataclasses import replace

import numpy as np

from Terminal.replay_terminal.backtest.strategy import Choice, Exits, Int, Number, Plan, Size, StrategyError, flat_at_ms, strategy

AGENTS = ("agent_lega_hod", "agent_legb_dip", "agent_legc_vwap", "agent_flush_reversal", "agent_ignition_long", "agent_attention_long")
RULES = ("none", "wait", "early", "cut", "all")
H0, H1 = 4.0 * 3_600_000.0, 11.5 * 3_600_000.0                       # entries 08:00-15:30 ET
WAIT_S, EARLY_S = 60, 120


def base_plan(ctx, entry: str) -> Plan:
    if entry == "leg":
        return Plan(enter=ctx.ind("mbo_imbalance", "phase") == 1, exits=Exits(max_hold_s=300.0, flat_at="15:55"), size=Size(notional=5000.0))
    from Terminal.replay_terminal.backtest import get
    st = get("buy_open_control" if entry == "open" else entry)
    if st is None:
        raise StrategyError(f"the entry strategy '{entry}' is not available")
    pl = st.signals(ctx, st.resolve({}))
    return replace(pl, exits=replace(pl.exits, flat_at="15:55")) if entry == "open" else pl


def leaves(ctx, pl: Plan, rule: str, shift_s: float = 0, flip: bool = False) -> list[tuple]:
    """[(entry point, time-exit point, the strategy's own leave point, the rule's leave point, what moved it)] on the decision grid. A leave point past the grid's end is a leave not reached yet.
    Each is decided from values at or before it."""
    g, n, step = ctx.g, ctx.n, ctx.step_s
    enter = np.asarray(pl.enter, bool)
    idx = np.flatnonzero(enter & ~np.r_[False, enter[:-1]] & (g >= H0) & (g <= H1) & ~ctx.halted()) if n else np.zeros(0, int)
    hold, wait, early = int(round(pl.exits.max_hold_s / step)), int(WAIT_S / step), int(EARLY_S / step)
    gap = hold + wait + int(max(pl.min_gap_s, 60) / step)
    flat = int(np.searchsorted(g, flat_at_ms(pl.exits.flat_at), "left")) if pl.exits.flat_at else n + gap
    if flat >= n:
        flat = n + gap                                               # not on the grid yet
    sgn = -1.0 if flip else 1.0
    if rule != "none" and idx.size:
        take, agree = (sgn * ctx.ind("mbo_imbalance", k, shift_s=shift_s) for k in ("take10", "agree"))
        with np.errstate(invalid="ignore"):
            buying, selling = (take > 0.6, take <= -0.6) if not flip else (take >= 0.6, take < -0.6)
            all_sell = agree == -1
    own = np.asarray(pl.exit, bool) if pl.exit is not None else np.zeros(n, bool)
    first = lambda a, lo, hi: next(iter(lo + np.flatnonzero(a[lo:min(hi, n)])), None) if lo < min(hi, n) else None
    out, nxt = [], -1
    for i in idx:
        if i < nxt or i >= flat or (pl.max_trades and len(out) >= pl.max_trades):
            continue
        nxt = i + gap
        t = min(i + hold, flat)
        q = first(own, i + 1, t)
        L = t if q is None else int(q)
        e, why = L, ""
        c = first(all_sell, i + 1, L) if rule in ("cut", "all") else None
        if c is not None:
            e, why = int(c), "cut"
        if rule in ("early", "all") and (c := first(selling, max(i + 1, t - early), e)) is not None:
            e, why = int(c), "early"
        if rule in ("wait", "all") and not why and L < flat:
            while e < min(L + wait, flat, n) and buying[e]:
                e += 1
            why = "wait" if e > L else ""
        out.append((int(i), t, L, e, why))
    return out


@strategy(id="agent_imbalance_exit", name="Exit timed by Nasdaq order imbalance, on an existing entry (agent)", category="Agent",
          params=(Choice("entry", "Entry", "leg", [("leg", "a leg up is confirmed"), ("open", "buy the open (control)")] + [(a, a) for a in AGENTS]),
                  Choice("rule", "Exit rule", "all", [("none", "the strategy's own exit"), ("wait", "wait while buying is strong"), ("early", "leave early on strong selling"), ("cut", "cut when all three sell"), ("all", "the three together")]),
                  Int("shift_s", "Control: read the signal this many seconds earlier", 0, min=0, max=7200),
                  Choice("flip", "Control: swap buying and selling", "no", ("no", "yes")),
                  Number("notional", "Dollars per trade", 5000.0, min=100.0, max=1e6)),
          settings={"session": "all", "step_s": 5},
          anchors=("the regular open (entry 'open') and, through the chosen entry, that strategy's own anchors",))
def signals(ctx, p):
    """Another strategy's entry with order imbalance timing its exit: wait while buyers press, leave early when sellers do."""
    pl = base_plan(ctx, p["entry"])
    enter, leave = np.zeros(ctx.n, bool), np.zeros(ctx.n, bool)
    rows = leaves(ctx, pl, p["rule"], p["shift_s"], p["flip"] == "yes")
    for (i, _, _, e, _), nx in zip(rows, [r[0] for r in rows[1:]] + [ctx.n]):
        enter[i] = True
        leave[e:nx] = True
    return Plan(enter=enter, exit=leave, exits=replace(pl.exits, max_hold_s=pl.exits.max_hold_s + WAIT_S + 2 * ctx.step_s), size=Size(notional=p["notional"]))
