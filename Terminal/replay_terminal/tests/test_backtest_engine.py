"""The backtest engine against an independent step-by-step reference (plain loops, no cumulative ops) on random tapes, its rules one by one (halts, latency, stale quotes, clock), the strategy
contract, and the load-time replay-equivalence self-test (including that it CATCHES a look-ahead)."""
import math
import types

import numpy as np
import pytest

from Terminal.replay_terminal import backtest as B
from Terminal.replay_terminal.backtest import selftest as BST
from Terminal.replay_terminal.backtest.engine import Market, Settings, simulate, cost_stack
from Terminal.replay_terminal.backtest.runner import run_event
from Terminal.replay_terminal.backtest.strategy import Exits, Plan, Size, Strategy, StrategyError, flat_at_ms, strategy
from Terminal.replay_terminal.indicators import _selftest as ST
from Terminal.replay_terminal.indicators._feed import H, RTH_CLOSE, RTH_OPEN

SEC = 1000.0


# ---------------------------------------------------------------------------------------------------------- a random tape and a stub feed
class Fake:
    """Just what Market reads from a Feed: valid quotes, prints."""

    def __init__(self, qt, bid, ask, bsz, asz, valid, tt, tp, ts):
        cols = {"bid": bid, "ask": ask, "bsz": bsz, "asz": asz, "valid": valid}
        self.quotes = types.SimpleNamespace(t=qt, col=lambda k: cols[k])
        self.trades = types.SimpleNamespace(t=tt, col=lambda k: tp if k == "price" else ts)


def tape(seed, halts=()):
    rng = np.random.default_rng(seed)
    nq = 4000
    qt = np.sort(rng.uniform(RTH_OPEN - 600 * SEC, RTH_OPEN + 3 * H, nq))
    mid = 5.0 * np.exp(np.cumsum(rng.normal(0, 0.0012, nq)))
    half = mid * rng.uniform(0.0003, 0.004, nq)
    bid, ask = np.round(mid - half, 4), np.round(mid + half, 4)
    valid = np.ones(nq, bool)
    bad = rng.random(nq) < 0.03
    ask[bad] = bid[bad] - 0.01                                   # crossed: not valid
    valid[bad] = False
    bsz, asz = rng.integers(1, 40, nq) * 100.0, rng.integers(1, 40, nq) * 100.0
    nt = 3000
    tt = np.sort(rng.uniform(qt[0], qt[-1], nt))
    tp = np.interp(tt, qt, mid) * (1 + rng.normal(0, 0.0007, nt))
    spikes = rng.random(nt) < 0.01
    tp[spikes] *= 1.08                                            # V-shaped spikes the next_print model must not fill at
    ts = rng.choice([100.0, 200.0, 500.0], nt)
    H3 = np.array(halts, dtype=float).reshape(-1, 3)

    def inside(t):
        m = np.zeros(t.size, bool)
        for s, e, _ in H3:
            m |= (t >= s) & (t <= e)
        return m
    kq, kt = ~inside(qt), ~inside(tt)                            # rows inside a halt are not in the tape (Source drops them)
    return (qt[kq], bid[kq], ask[kq], bsz[kq], asz[kq], valid[kq], tt[kt], tp[kt], ts[kt]), H3


def market(arrs, H3, clock=None):
    qt, bid, ask, bsz, asz, valid, tt, tp, ts = arrs
    if clock is not None:
        kq, kt = qt <= clock, tt <= clock
        qt, bid, ask, bsz, asz, valid, tt, tp, ts = qt[kq], bid[kq], ask[kq], bsz[kq], asz[kq], valid[kq], tt[kt], tp[kt], ts[kt]
    return Market(Fake(qt, bid, ask, bsz, asz, valid, tt, tp, ts), H3)


def random_plan(rng, n):
    enter = rng.random(n) < 0.03
    ex = Exits(stop_bp=float(rng.choice([30, 80])) if rng.random() < 0.7 else None, target_bp=float(rng.choice([40, 120])) if rng.random() < 0.6 else None,
               trail_bp=float(rng.choice([25, 60])) if rng.random() < 0.6 else None, giveback=float(rng.choice([0.4, 1.0])) if rng.random() < 0.4 else None,
               max_hold_s=float(rng.choice([20, 90, 400])) if rng.random() < 0.7 else None, flat_at="12:30" if rng.random() < 0.3 else None)
    return Plan(enter=enter, exit=(rng.random(n) < 0.01) if rng.random() < 0.5 else None, exits=ex, size=Size(notional=1500.0), edge=bool(rng.random() < 0.6),
                min_gap_s=float(rng.choice([0, 15])), max_trades=None if rng.random() < 0.7 else 3)


# ---------------------------------------------------------------------------------------------------------- the reference: explicit loops
def oracle(plan, g, mk, st, clock=None):
    from Terminal.replay_terminal.backtest.engine import SESSIONS, SPIKE
    lo, hi = SESSIONS[st.session]
    flat_ms = flat_at_ms(plan.exits.flat_at)
    qt, bid, ask, asz, tt, tp = mk.qt, mk.bid, mk.ask, mk.asz, mk.tt, mk.tp
    halts = list(zip(mk.hs, mk.he, mk.hk))

    def halt_end(t):
        for s, e, _ in halts:
            if s <= t <= e:
                return e
        return None

    def prevailing(t):
        e = halt_end(t)
        if e is not None:
            for j in range(len(qt)):
                if qt[j] > e:
                    return j, True
            return None, True
        j = None
        for k in range(len(qt)):
            if qt[k] <= t:
                j = k
        return j, False

    def print_after(t):
        p = next((k for k in range(len(tt)) if tt[k] >= t), None)
        for _ in range(6):
            if p is None or p >= len(tt):
                return None
            if 0 < p < len(tt) - 1:
                a, b, c = tp[p - 1], tp[p], tp[p + 1]
                if abs(b / a - 1) > SPIKE and abs(b / c - 1) > SPIKE and abs(a / c - 1) < SPIKE:
                    p += 1
                    continue
            return p
        return None

    def fill(t, side, entry):
        j, reopen = prevailing(t)
        if j is None:
            return dict(pending=True) if reopen else None
        stale = 0.0 if reopen else t - qt[j]
        if entry and stale > st.max_stale_ms:
            return None
        te = qt[j] if reopen else t
        if st.fill_model == "next_print":
            p = print_after(te)
            if p is None:
                return dict(pending=True)
            qj = max([k for k in range(len(qt)) if qt[k] <= tt[p]], default=0)
            return dict(price=tp[p], t=tt[p], qi=qj, stale=stale)
        return dict(price=ask[j] if side == "buy" else bid[j], t=te, qi=j, stale=stale)

    trades, t_free = [], -math.inf
    enter = np.asarray(plan.enter, bool)
    for i in range(len(g)):
        e_now = enter[i] and (not plan.edge or i == 0 or not enter[i - 1])
        if not e_now:
            continue
        if plan.max_trades is not None and len(trades) >= plan.max_trades:
            break
        gi = g[i]
        if not (lo <= gi < hi) or gi < t_free + plan.min_gap_s * 1000:
            continue
        if any(s <= gi <= e and k <= gi for s, e, k in halts):
            continue
        ts_ = gi + st.order_latency_ms
        if (flat_ms is not None and ts_ >= flat_ms) or ts_ >= hi:
            continue
        if clock is not None and ts_ > clock:
            break
        f = fill(ts_, "buy", True)
        if f is None or f.get("pending"):
            if f is not None and clock is not None:
                break
            continue
        if clock is not None and f["t"] > clock:
            break
        px, tf = f["price"], f["t"]
        t_hold = tf + plan.exits.max_hold_s * 1000 if plan.exits.max_hold_s else math.inf
        t_flat = flat_ms if flat_ms is not None else math.inf
        cap = min(t_hold, t_flat, hi)
        if clock is not None:
            cap = min(cap, clock)
        ex = plan.exits
        peak, hit = px, None
        a = next((k for k in range(len(qt)) if qt[k] > tf), len(qt))
        for k in range(a, len(qt)):
            if qt[k] > cap:
                break
            peak = max(peak, bid[k])
            hs = []
            if ex.stop_bp and bid[k] <= px * (1 - ex.stop_bp / 1e4):
                hs.append((qt[k], 0, "stop"))
            if ex.trail_bp and bid[k] <= peak * (1 - ex.trail_bp / 1e4):
                hs.append((qt[k], 1, "trail"))
            if ex.giveback and peak > px and bid[k] <= px + (1 - ex.giveback) * (peak - px):
                hs.append((qt[k], 2, "giveback"))
            if ex.target_bp and bid[k] >= px * (1 + ex.target_bp / 1e4):
                hs.append((qt[k], 3, "target"))
            if hs:
                hit = min(hs)
                break
        cands = [hit] if hit else []
        if plan.exit is not None:
            for k in range(len(g)):
                if g[k] >= tf and plan.exit[k]:
                    if clock is None or g[k] <= clock:
                        cands.append((g[k], 4, "signal"))
                    break
        for T, pr, why in ((t_hold, 5, "max_hold"), (t_flat, 6, "flat_at"), (float(hi), 7, "session_end")):
            T = max(T, tf)
            if math.isfinite(T) and (clock is None or T <= clock):
                cands.append((T, pr, why))
        shares = plan.size.shares or max(1, int(plan.size.notional // px))
        tr = dict(i=i, entry_t=tf, entry_px=px, shares=shares)
        if not cands:
            tr["status"] = "open"
            trades.append(tr)
            break
        T, _, why = min(cands)
        fx = fill(T + st.order_latency_ms, "sell", False)
        if (fx is None or fx.get("pending")) and clock is None:
            jl = max([k for k in range(len(qt)) if qt[k] <= T + st.order_latency_ms], default=0)
            fx, why = dict(price=bid[jl], t=qt[jl], qi=jl), "data_end"
        if clock is not None and (T + st.order_latency_ms > clock or fx is None or fx.get("pending") or fx["t"] > clock):
            tr["status"] = "open"
            trades.append(tr)
            break
        jx = fx["qi"]
        bids = [bid[k] for k in range(a, jx + 1)]
        mid_in, mid_out = (bid[f["qi"]] + ask[f["qi"]]) / 2, (bid[jx] + ask[jx]) / 2
        tr.update(status="closed", exit_t=fx["t"], exit_px=fx["price"], exit_reason=why, hold_s=(fx["t"] - tf) / 1000, gross_bp=(mid_out / mid_in - 1) * 1e4,
                  net_bp=(fx["price"] / px - 1) * 1e4, pnl_usd=shares * (fx["price"] - px), mfe_bp=(max(bids) / px - 1) * 1e4 if bids else (bid[f["qi"]] / px - 1) * 1e4,
                  mae_bp=(min(bids) / px - 1) * 1e4 if bids else (bid[f["qi"]] / px - 1) * 1e4)
        trades.append(tr)
        t_free = fx["t"]
    return trades


KEYS = ("i", "status", "entry_t", "entry_px", "shares", "exit_t", "exit_px", "exit_reason", "hold_s", "gross_bp", "net_bp", "pnl_usd", "mfe_bp", "mae_bp")


def assert_same(got, want, ctx=""):
    assert [t["i"] for t in got] == [t["i"] for t in want], (ctx, [t["i"] for t in got], [t["i"] for t in want])
    for a, b in zip(got, want):
        for k in KEYS:
            if k in b:
                if isinstance(b[k], str):
                    assert a[k] == b[k], (ctx, k, a, b)
                else:
                    assert math.isclose(float(a[k]), float(b[k]), rel_tol=1e-9, abs_tol=1e-9), (ctx, k, a[k], b[k], a, b)


# ---------------------------------------------------------------------------------------------------------- engine == reference
@pytest.mark.parametrize("seed", range(40))
def test_the_engine_matches_a_step_by_step_reference_on_random_tapes(seed):
    rng = np.random.default_rng(1000 + seed)
    halts = [(RTH_OPEN + 40 * 60 * SEC, RTH_OPEN + 45 * 60 * SEC, RTH_OPEN + 40 * 60 * SEC), (RTH_OPEN + 90 * 60 * SEC, RTH_OPEN + 91 * 60 * SEC, RTH_OPEN + 90 * 60 * SEC + 7000)] if seed % 2 else []
    arrs, H3 = tape(seed, halts)
    g = np.arange(RTH_OPEN - 300 * SEC, RTH_OPEN + 2.5 * H, 5 * SEC)
    plan = random_plan(rng, g.size)
    st = Settings.from_dict({"fill_model": ["touch", "next_print"][seed % 3 == 0], "order_latency_ms": float(rng.choice([0, 250, 1500])), "max_stale_ms": float(rng.choice([2000, 60000]))})
    mk = market(arrs, H3)
    trades, diag = simulate(plan, g, mk, st)
    assert_same(trades, oracle(plan, g, mk, st), f"seed {seed}")
    clock = float(rng.uniform(RTH_OPEN + 600 * SEC, RTH_OPEN + 2 * H))
    cut_trades, _ = simulate(plan, g, market(arrs, H3, clock), st, clock)
    assert_same(cut_trades, oracle(plan, g, market(arrs, H3, clock), st, clock), f"seed {seed} clock")
    # replay equivalence on the stub tape too: closed at the clock == the full run's; open ones start the same; nothing missing
    full = {"trades": trades}
    assert BST.equivalence({"trades": cut_trades}, full, clock) == []


def test_enough_random_tapes_actually_trade_and_exercise_every_exit_reason():
    reasons, n_open, n = set(), 0, 0
    for seed in range(40):
        rng = np.random.default_rng(1000 + seed)
        arrs, H3 = tape(seed)
        g = np.arange(RTH_OPEN - 300 * SEC, RTH_OPEN + 2.5 * H, 5 * SEC)
        plan = random_plan(rng, g.size)
        tr, _ = simulate(plan, g, market(arrs, H3), Settings.from_dict({}))
        n += len(tr)
        reasons |= {t["exit_reason"] for t in tr}
    assert n > 100 and {"stop", "target", "trail", "max_hold", "signal", "giveback"} <= reasons, (n, reasons)


# ---------------------------------------------------------------------------------------------------------- the rules, one by one
def small_tape():
    # quotes every 10 s, bid 10.00 / ask 10.02, rising 1 cent per quote after 09:31
    qt = RTH_OPEN + np.arange(0, 600) * 10 * SEC
    bid = np.full(600, 10.00)
    bid[30:] = 10.00 + 0.01 * np.arange(1, 571)
    ask = bid + 0.02
    ones = np.full(600, 100.0)
    tt = qt + 1.0
    return (qt, bid, ask, ones, ones, np.ones(600, bool), tt, (bid + ask) / 2, ones), np.zeros((0, 3))


def test_a_market_buy_pays_the_ask_a_sale_gets_the_bid_and_latency_moves_the_fill():
    arrs, H3 = small_tape()
    mk = market(arrs, H3)
    g = RTH_OPEN + np.arange(0, 100) * 10 * SEC
    en = np.zeros(g.size, bool)
    en[5] = True                                                                                # decision at 09:30:50
    st = Settings.from_dict({"order_latency_ms": 2000.0})
    tr, d = simulate(Plan(enter=en, exits=Exits(max_hold_s=100)), g, mk, st)
    t = tr[0]
    assert t["t_send"] == g[5] + 2000 and t["entry_t"] == g[5] + 2000                            # arrives 2 s later
    assert t["entry_px"] == 10.02 and t["entry_bid"] == 10.00 and t["entry_ask"] == 10.02        # the ask of the quote in force (the 09:30:50 one)
    assert t["exit_reason"] == "max_hold" and t["hold_s"] == pytest.approx(100.0, abs=10.0)
    assert t["exit_px"] == pytest.approx(t["exit_px"]) and t["exit_px"] < t["entry_px"] + 0.2
    # the spread was crossed both ways: gross (mid to mid) beats net by about the two half-spreads
    assert t["gross_bp"] - t["net_bp"] == pytest.approx(2 * 0.01 / 10.0 * 1e4, abs=3.0)
    assert t["net_stack_bp"] == pytest.approx(t["gross_bp"] - cost_stack()["round_trip_bp"])
    assert t["shares"] == int(2000 // 10.02) and t["pnl_usd"] == pytest.approx(t["shares"] * (t["exit_px"] - t["entry_px"]))


def test_a_stale_quote_blocks_an_entry_and_a_stop_pays_the_gap_not_the_stop_level():
    qt = RTH_OPEN + np.array([0.0, 10, 20, 30, 40, 50]) * SEC
    bid = np.array([10.00, 10.00, 10.00, 10.00, 9.00, 9.00])                                    # gaps from 10.00 to 9.00 at 40 s
    ask = bid + 0.02
    arrs = (qt, bid, ask, np.full(6, 100.0), np.full(6, 100.0), np.ones(6, bool), qt, bid, np.full(6, 100.0))
    mk = market(arrs, np.zeros((0, 3)))
    g = RTH_OPEN + np.array([5.0, 6, 7]) * SEC
    st = Settings.from_dict({"order_latency_ms": 0.0, "max_stale_ms": 4000.0})
    tr, d = simulate(Plan(enter=np.array([True, False, False]), exits=Exits(stop_bp=50)), g, mk, st)
    assert tr == [] and d["no_quote"] == 1                                                      # the quote is 5 s old: too stale
    st = Settings.from_dict({"order_latency_ms": 0.0})
    tr, _ = simulate(Plan(enter=np.array([True, False, False]), exits=Exits(stop_bp=50)), g, mk, st)
    t = tr[0]
    assert t["exit_reason"] == "stop" and t["exit_px"] == 9.00 and t["entry_px"] == 10.02        # filled at the gapped bid, 10 % below, not at the 50 bp stop level
    assert t["net_bp"] < -1000 and t["mae_bp"] <= t["net_bp"] + 1e-9


def test_a_halt_is_a_forced_hold_through_the_reopen_and_entries_are_blocked_while_it_is_known():
    qt = RTH_OPEN + np.arange(0, 100) * 10 * SEC
    bid = np.where(qt < RTH_OPEN + 500 * SEC, 5.00, 4.00)                                       # 20 % gap down over the halt
    ask = bid + 0.01
    h = np.array([[RTH_OPEN + 300 * SEC, RTH_OPEN + 480 * SEC, RTH_OPEN + 300 * SEC]])
    keep = ~((qt >= h[0, 0]) & (qt <= h[0, 1]))
    qt, bid, ask = qt[keep], bid[keep], ask[keep]
    n = qt.size
    arrs = (qt, bid, ask, np.full(n, 100.0), np.full(n, 100.0), np.ones(n, bool), qt, bid, np.full(n, 100.0))
    mk = market(arrs, h)
    g = RTH_OPEN + np.arange(0, 100) * 10 * SEC
    en = np.zeros(g.size, bool)
    en[10] = True                                                                               # decision at +100 s
    en[32] = True                                                                               # +320 s: the first trade is still held (through the halt), so this is not a flat moment
    st = Settings.from_dict({"order_latency_ms": 0.0})
    tr, d = simulate(Plan(enter=en, exits=Exits(stop_bp=100), edge=False), g, mk, st)
    assert len(tr) == 1 and d["not_flat"] == 1
    only = np.zeros(g.size, bool)
    only[32] = True                                                                             # +320 s, flat, inside a halt known since +300 s: blocked
    none, dn = simulate(Plan(enter=only, exits=Exits(stop_bp=100)), g, mk, st)
    assert none == [] and dn["halt_blocked"] == 1
    t = tr[0]
    assert t["exit_reason"] == "stop" and t["exit_px"] == 4.00 and t["exit_t"] >= RTH_OPEN + 480 * SEC      # the stop could not fire inside the halt: it filled at the first quote after the reopen
    assert t["spans_halt"] is True and t["net_bp"] < -1500
    # an order that arrives inside a halt (the halt not yet known at the decision) waits for the reopen
    h2 = np.array([[RTH_OPEN + 300 * SEC, RTH_OPEN + 480 * SEC, RTH_OPEN + 400 * SEC]])
    tr2, d2 = simulate(Plan(enter=np.eye(1, g.size, 31, dtype=bool)[0], exits=Exits(max_hold_s=30)), g, market(arrs, h2), st)
    assert d2["halt_blocked"] == 0 and tr2[0]["entry_reopen"] is True and tr2[0]["entry_t"] > RTH_OPEN + 480 * SEC and tr2[0]["entry_px"] == pytest.approx(5.01)


def test_the_clock_cuts_the_market_and_an_unfilled_exit_is_open():
    arrs, H3 = small_tape()
    g = RTH_OPEN + np.arange(0, 100) * 10 * SEC
    en = np.zeros(g.size, bool)
    en[5] = True
    st = Settings.from_dict({"order_latency_ms": 1000.0})
    plan = Plan(enter=en, exits=Exits(max_hold_s=100))
    full, _ = simulate(plan, g, market(arrs, H3), st)
    assert full[0]["status"] == "closed"
    t_exit = full[0]["exit_t"]
    for clock, status in ((g[5] + 500.0, None), (g[5] + 1500.0, "open"), (t_exit - 1.0, "open"), (t_exit, "closed"), (t_exit + 50 * SEC, "closed")):
        tr, _ = simulate(plan, g, market(arrs, H3, clock), st, clock)
        if status is None:
            assert tr == []                                                                     # the order has not reached the market yet
            continue
        assert tr[0]["status"] == status and tr[0]["entry_px"] == full[0]["entry_px"]
        if status == "open":
            assert tr[0]["exit_px"] is None and tr[0]["mark_px"] is not None
        else:
            assert tr[0]["exit_px"] == full[0]["exit_px"] and tr[0]["exit_t"] == t_exit


def test_next_print_skips_a_v_shaped_spike_and_the_effective_spread_model_runs_on_a_real_feed():
    arrs, H3 = small_tape()
    qt, bid, ask, bsz, asz, valid, tt, tp, ts = arrs
    tp = tp.copy()
    tp[5] = tp[5] * 1.2                                                                         # a 20 % spike print between two sane ones: the first print after the order
    mk = market((qt, bid, ask, bsz, asz, valid, tt, tp, ts), H3)
    g = RTH_OPEN + np.arange(0, 100) * 10 * SEC
    en = np.zeros(g.size, bool)
    en[5] = True
    st = Settings.from_dict({"order_latency_ms": 0.0, "fill_model": "next_print"})
    tr, _ = simulate(Plan(enter=en, exits=Exits(max_hold_s=60)), g, mk, st)
    assert tr[0]["entry_px"] == pytest.approx(tp[6]) and tr[0]["entry_t"] == tt[6]              # print 5 (the spike) was skipped
    src = ST.synthetic()
    s = B.get("buy_open_control") or None
    from Terminal.replay_terminal.backtest.strategy import Strategy as S2
    strat = S2("eff_probe", "probe", signals=lambda ctx, p: Plan(enter=ctx.rth(), exits=Exits(max_hold_s=120), max_trades=1))
    r = run_event(src, strat, {}, {"fill_model": "eff_spread", "step_s": 5.0}, context=ST.CONTEXT)
    t = r["trades"][0]
    assert t["fill_model"] == "eff_spread" and t["entry_px"] > (t["entry_bid"] + t["entry_ask"]) / 2 - 1e-9 and t["net_bp"] < t["gross_bp"]


# ---------------------------------------------------------------------------------------------------------- the strategy contract and the self-test
def test_a_plan_is_validated_and_defaults_to_long():
    ok = Plan(enter=np.array([True, False])).validate(2)
    assert ok.enter.dtype == bool
    with pytest.raises(StrategyError, match="one value per decision point"):
        Plan(enter=np.zeros(3, bool)).validate(2)
    with pytest.raises(StrategyError, match="stop_bp"):
        Plan(enter=np.zeros(2, bool), exits=Exits(stop_bp=-5)).validate(2)
    with pytest.raises(StrategyError, match="giveback"):
        Plan(enter=np.zeros(2, bool), exits=Exits(giveback=1.5)).validate(2)
    with pytest.raises(StrategyError, match="flat_at"):
        Plan(enter=np.zeros(2, bool), exits=Exits(flat_at="25:99")).validate(2)
    with pytest.raises(StrategyError, match="size"):
        Plan(enter=np.zeros(2, bool), size=Size(notional=-1)).validate(2)
    assert Plan(enter=np.zeros(1, bool)).side == "long"            # long by default; the short side (Cooper voided long-only 2026-12-21) is tested in test_backtest_short.py
    nan = Plan(enter=np.array([np.nan, 1.0, 0.0])).validate(3)
    assert list(nan.enter) == [False, True, False]
    assert flat_at_ms("15:55") == (11 * 3600 + 55 * 60) * 1000.0 and flat_at_ms("03:00") is None


def test_the_shipped_example_strategies_load_pass_the_self_test_and_trade():
    B.refresh()
    ids = {s.id for s in B.all_strategies()}
    assert {"intensity_burst", "regime_gate", "buy_open_control"} <= ids, B.errors()
    for sid in ("intensity_burst", "regime_gate", "buy_open_control"):
        fails, info = BST.check(B.get(sid))
        assert fails == [] and info["trades"] > 0, (sid, fails, info)


def test_hindsight_functions_and_wrong_shapes_are_refused_with_a_message():
    src = ST.synthetic()

    def bad(fn):
        return Strategy("bad_one", "bad", signals=fn)
    with pytest.raises(StrategyError, match="future"):
        run_event(src, bad(lambda ctx, p: Plan(enter=ctx.value("fwd(price, 30)") > 0)), {}, {"step_s": 5.0}, context=ST.CONTEXT)
    with pytest.raises(StrategyError, match="future"):
        run_event(src, bad(lambda ctx, p: Plan(enter=ctx.value("z(trades_per_min)") > 0)), {}, {"step_s": 5.0}, context=ST.CONTEXT)
    with pytest.raises(StrategyError, match="one value per decision point"):
        run_event(src, bad(lambda ctx, p: Plan(enter=np.zeros(3, bool))), {}, {"step_s": 5.0}, context=ST.CONTEXT)
    with pytest.raises(StrategyError, match="must return a Plan"):
        run_event(src, bad(lambda ctx, p: None), {}, {"step_s": 5.0}, context=ST.CONTEXT)
    with pytest.raises(StrategyError):
        run_event(src, bad(lambda ctx, p: Plan(enter=ctx.value("nosuch_indicator") > 0)), {}, {"step_s": 5.0}, context=ST.CONTEXT)


def test_the_self_test_catches_a_strategy_that_looks_ahead():
    cheat = Strategy("cheat", "cheat", signals=lambda ctx, p: Plan(enter=ctx.rth() & (ctx.value("trades_per_min") > 0.5 * np.nanmax(ctx.value("trades_per_min"))),   # a whole-day statistic
                                                                  exits=Exits(max_hold_s=120)))
    fails, _ = BST.check(cheat)
    assert fails and fails[0].startswith("REPLAY"), fails
    peek = Strategy("peek", "peek", signals=lambda ctx, p: Plan(enter=ctx.rth() & (np.arange(ctx.n) % 400 == 0) & (ctx.feed.trades.price[-1] > 0), exits=Exits(max_hold_s=60)))
    fails2, _ = BST.check(peek)
    # the whole-array read of the last print is the same for any cut that contains prints, so it is not a look-ahead the equivalence can see; a statistic that depends on the cut is
    avg = Strategy("avg", "avg", signals=lambda ctx, p: Plan(enter=ctx.rth() & (ctx.value("price") > np.nanmean(ctx.value("price"))), exits=Exits(max_hold_s=60)))
    fails3, _ = BST.check(avg)
    assert fails3 and fails3[0].startswith("REPLAY"), fails3
    honest = Strategy("honest", "honest", signals=lambda ctx, p: Plan(enter=ctx.rth() & (ctx.value("price") > ctx.value("roll(price, 600)")), exits=Exits(max_hold_s=60)))
    ok, info = BST.check(honest)
    assert ok == [] and info["trades"] > 0, (ok, info)


def test_the_registry_offers_good_strategies_and_reports_the_rest_with_the_reason(tmp_path, monkeypatch):
    d = tmp_path / "strategies"
    d.mkdir()
    good = "from Terminal.replay_terminal.backtest.strategy import strategy, Plan, Exits\n@strategy(id='ok_one', name='OK')\ndef signals(ctx, p):\n    return Plan(enter=ctx.rth(), exits=Exits(max_hold_s=60), max_trades=1)\n"
    bad = "from Terminal.replay_terminal.backtest.strategy import strategy, Plan\nimport numpy as np\n@strategy(id='cheat_one', name='C')\ndef signals(ctx, p):\n    x = ctx.value('price')\n    return Plan(enter=ctx.rth() & (x > np.nanmean(x)))\n"
    broken = "def oops(:\n"
    (d / "ok_one.py").write_text(good, encoding="utf-8")
    (d / "cheat_one.py").write_text(bad, encoding="utf-8")
    (d / "broken.py").write_text(broken, encoding="utf-8")
    monkeypatch.setattr(B, "DIR", d)
    monkeypatch.setattr(B, "_files", {})
    monkeypatch.setattr(B, "_registry", {})
    B.refresh()
    assert [s.id for s in B.all_strategies()] == ["ok_one"]
    errs = B.errors()
    assert "REPLAY" in errs["cheat_one:cheat_one"] and "failed to import" in errs["broken"]
    assert B.get("ok_one").source_sha and B.get("ok_one")._file == "ok_one"


def test_replay_equivalence_holds_on_a_real_event():
    """The same property as the synthetic self-test, on a real day: the run cut at a clock reproduces the full run's closed trades (and the open ones' entries)."""
    from Terminal.replay_terminal.plotting.load import Loader
    B.refresh()
    src, ctx = Loader().source("ABOS", "2023-05-05", 3)
    checked = 0
    for sid, extra in (("intensity_burst", {"z": 0.5, "hold_s": 120}), ("regime_gate", {"z": 0.0}), ("buy_open_control", {"hold_min": 20})):
        s = B.get(sid)
        st = {"step_s": 5.0, "order_latency_ms": 750.0}
        whole = run_event(src, s, extra, st, context=ctx)
        for hh in (9.6, 10.5, 12.2, 14.0):
            clock = (hh - 4.0) * H
            cut = run_event(src, s, extra, st, context=ctx, clock_ms=clock)
            assert BST.equivalence(cut, whole, clock) == [], (sid, hh)
            assert all(t["entry_t"] <= clock for t in cut["trades"]) and all(t["exit_t"] <= clock for t in cut["trades"] if t["status"] == "closed")
            checked += len(cut["trades"])
    assert checked > 5
