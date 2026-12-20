"""Resting orders (Plan.limit, Exits.take_*), the limit fill models and fees, against plain-loop references on random tapes; the strategy contract for them; replay equivalence through the
load-time self-test; and that a plan without them is unchanged (its settings hash too)."""
import types

import numpy as np
import pytest

from Terminal.replay_terminal.backtest import selftest as BST
from Terminal.replay_terminal.backtest.engine import FEES, Market, Settings, fees_per_share, simulate, tick_of
from Terminal.replay_terminal.backtest.runner import run_event
from Terminal.replay_terminal.backtest.strategy import Exits, Limit, Plan, Size, StrategyError, strategy
from Terminal.replay_terminal.indicators import _selftest as ST
from Terminal.replay_terminal.indicators._feed import H, RTH_OPEN

SEC = 1000.0


class Fake:
    """What Market reads from a Feed, with the fill-evidence columns."""

    def __init__(self, q: dict, t: dict):
        self.quotes = types.SimpleNamespace(t=q["t"], col=lambda k: q[k])
        self.trades = types.SimpleNamespace(t=t["t"], col=lambda k: t[k])


def tape(seed, n_q=3000, n_t=4000):
    rng = np.random.default_rng(seed)
    qt = np.sort(rng.uniform(RTH_OPEN, RTH_OPEN + 2 * H, n_q))
    mid = 4.0 * np.exp(np.cumsum(rng.normal(0, 0.0015, n_q)))
    half = np.maximum(np.round(mid * rng.uniform(0.0005, 0.004, n_q), 2), 0.01)
    bid = np.round(mid - half, 2)
    ask = np.round(bid + 2 * half, 2)
    q = {"t": qt, "bid": bid, "ask": ask, "bsz": rng.integers(1, 30, n_q) * 100.0, "asz": rng.integers(1, 30, n_q) * 100.0, "valid": np.ones(n_q, bool)}
    tt = np.sort(rng.uniform(qt[0], qt[-1], n_t))
    j = np.searchsorted(qt, tt, "right") - 1
    j = np.maximum(j, 0)
    side = rng.random(n_t)
    tp = np.where(side < 0.4, bid[j], np.where(side < 0.8, ask[j], np.round(bid[j] - rng.integers(0, 4, n_t) * 0.01, 2)))
    t = {"t": tt, "price": tp, "size": rng.choice([1.0, 37.0, 100.0, 300.0], n_t),
         "xch": rng.choice([1.0, 0.0], n_t, p=[0.6, 0.4]), "fq": (rng.random(n_t) < 0.9).astype(float),
         "pts": np.where(rng.random(n_t) < 0.5, tt - rng.uniform(0, 2000, n_t), np.nan)}
    return Market(Fake(q, t), None), q, t


def ref_resting(q, t, side, P, tick, t0, t1, model):
    """Plain loops: the evidence a resting order at P over (t0, t1] gets."""
    buy = side == "buy"
    out_t, out_v = [], []
    if model == "touch":
        best = None
        jq = max(int(np.searchsorted(q["t"], t0, "right")) - 1, 0)
        for k in range(jq, len(q["t"])):
            if q["t"][k] > t1:
                break
            px = q["bid"][k] if buy else q["ask"][k]
            if (px <= P + tick / 2) if buy else (px >= P - tick / 2):
                best = max(q["t"][k], t0)
                break
        for k in range(len(t["t"])):
            if t0 < t["t"][k] <= t1 and ((t["price"][k] <= P + tick / 2) if buy else (t["price"][k] >= P - tick / 2)):
                best = t["t"][k] if best is None else min(best, t["t"][k])
                break
        return ([best], [np.inf]) if best is not None else ([], [])
    queue_from, ahead = None, None
    if model == "queue":
        jq = max(int(np.searchsorted(q["t"], t0, "right")) - 1, 0)
        for k in range(jq, len(q["t"])):
            if q["t"][k] > t1:
                break
            px = q["bid"][k] if buy else q["ask"][k]
            if abs(px - P) < tick / 2:
                queue_from, ahead = max(q["t"][k], t0), (q["bsz"][k] if buy else q["asz"][k])
                break
    seen, reached = 0.0, 0.0
    for k in range(len(t["t"])):
        tk = t["t"][k]
        if not (t0 < tk <= t1):
            continue
        ok = t["fq"][k] == 1 and not (np.isfinite(t["pts"][k]) and t["pts"][k] < t0)
        v = 0.0
        thr = (t["price"][k] <= P - tick / 2) if buy else (t["price"][k] >= P + tick / 2)
        if ok and t["xch"][k] != 0 and thr:
            v += t["size"][k]
        if queue_from is not None and ok and abs(t["price"][k] - P) < tick / 2 and tk > queue_from:
            seen += t["size"][k]
            now = max(seen - ahead, 0.0)
            if now > reached:
                v += now - reached
                reached = now
        if v > 0:
            out_t.append(tk)
            out_v.append(v)
    return out_t, out_v


@pytest.mark.parametrize("seed", range(6))
@pytest.mark.parametrize("model", ["through", "queue", "touch"])
def test_resting_evidence_matches_loops(seed, model):
    mk, q, t = tape(seed)
    rng = np.random.default_rng(100 + seed)
    for _ in range(40):
        t0 = float(rng.uniform(q["t"][10], q["t"][-50]))
        t1 = t0 + float(rng.choice([15, 60, 300])) * SEC
        j = int(np.searchsorted(q["t"], t0, "right")) - 1
        side = "buy" if rng.random() < 0.6 else "sell"
        base = q["bid"][j] if side == "buy" else q["ask"][j]
        P = round(base + (-1 if side == "buy" else 1) * int(rng.integers(0, 3)) * 0.01, 2)
        ev = mk.resting(side, P, 0.01, t0, t1, model)
        rt, rv = ref_resting(q, t, side, P, 0.01, t0, t1, model)
        assert list(ev["t"]) == pytest.approx(rt) and list(ev["v"]) == pytest.approx(rv), (side, P, t0)


def test_through_ignores_offexchange_late_and_disallowed_prints():
    q = {"t": np.array([0.0, 10 * SEC]), "bid": np.array([5.00, 5.00]), "ask": np.array([5.02, 5.02]), "bsz": np.array([500.0, 500.0]), "asz": np.array([500.0, 500.0]), "valid": np.ones(2, bool)}
    t = {"t": np.array([1 * SEC, 2 * SEC, 3 * SEC, 4 * SEC, 5 * SEC]), "price": np.array([4.99, 4.99, 4.99, 4.99, 4.99]), "size": np.array([100.0, 200.0, 300.0, 400.0, 500.0]),
         "xch": np.array([0.0, 1.0, 1.0, 1.0, -1.0]), "fq": np.array([1.0, 0.0, 1.0, 1.0, 1.0]), "pts": np.array([np.nan, np.nan, -5 * SEC, np.nan, np.nan])}
    mk = Market(Fake(q, t), None)
    ev = mk.resting("buy", 5.00, 0.01, 0.5 * SEC, 9 * SEC, "through")
    assert list(ev["t"]) == [4 * SEC, 5 * SEC] and list(ev["v"]) == [400.0, 500.0]      # TRF, disallowed code, executed-before-live dropped; unknown venue kept
    assert ev["evidence"] == "all_venues"
    assert mk.resting("buy", 5.00, 0.01, 0.5 * SEC, 4.5 * SEC, "through")["evidence"] == "exchange"
    assert not mk.resting("buy", 4.99, 0.01, 0.5 * SEC, 9 * SEC, "through")["t"].size              # AT the price is not through it


def _limit_plan(n, life=60.0, ticks=0.0, offset=None, exits=None, inside=True, notional=1500.0):
    enter = np.zeros(n, bool)
    enter[::7] = True
    return Plan(enter=enter, exits=exits or Exits(max_hold_s=90), size=Size(notional=notional), edge=False, limit=Limit(ticks=ticks, offset_bp=offset, life_s=life, inside=inside))


@pytest.mark.parametrize("seed", range(4))
def test_limit_entries_follow_the_rules(seed):
    mk, q, t = tape(seed)
    g = np.arange(RTH_OPEN + 60 * SEC, RTH_OPEN + 1.5 * H, 5 * SEC)
    st = Settings.from_dict({"order_latency_ms": 500.0, "signal_lag_ms": 500.0})
    plan = _limit_plan(g.size, ticks=float(seed % 3))
    trades, diag = simulate(plan, g, mk, st)
    assert trades and diag["limit_posted"] >= len(trades) and diag["limit_unfilled"] == diag["limit_posted"] - len(trades)
    for tr in trades:
        u = tr["t_dec"] - 500.0
        j = int(np.searchsorted(q["t"], u, "right")) - 1
        P = round(np.floor((q["bid"][j] - (seed % 3) * 0.01) / 0.01 + 1e-7) * 0.01, 6)
        P = min(P, round(q["ask"][j] - 0.01, 6))
        assert tr["entry_px"] == pytest.approx(P) and tr["limit_px"] == pytest.approx(P) and tr["order"] == "limit"
        rt, rv = ref_resting(q, t, "buy", P, 0.01, tr["t_send"], tr["limit_t_end"], "through")
        assert tr["entry_t"] == pytest.approx(rt[0])
        req = int(1500.0 // P)
        done = tr["entry_done_t"]
        vol = sum(v for tt_, v in zip(rt, rv) if tt_ <= done)
        assert tr["shares"] == max(1, min(req, int(vol))) and tr["shares_req"] == req
        assert tr["entry_liquidity"] == "maker"


def test_queue_and_touch_contain_through():
    mk, q, t = tape(11)
    rng = np.random.default_rng(5)
    for _ in range(200):
        t0 = float(rng.uniform(q["t"][10], q["t"][-50]))
        j = int(np.searchsorted(q["t"], t0, "right")) - 1
        P = round(q["bid"][j] - int(rng.integers(0, 3)) * 0.01, 2)
        e = {m: mk.resting("buy", P, 0.01, t0, t0 + 30 * SEC, m) for m in ("through", "queue", "touch")}
        if e["through"]["t"].size:
            assert e["queue"]["t"].size and e["queue"]["t"][0] <= e["through"]["t"][0]
            assert e["touch"]["t"].size and e["touch"]["t"][0] <= e["through"]["t"][0]
            assert e["queue"]["v"].sum() >= e["through"]["v"].sum() - 1e-9


def test_take_profit_full_partial_and_marketable():
    q = {"t": np.array([0.0, 100 * SEC]), "bid": np.array([5.00, 5.00]), "ask": np.array([5.03, 5.03]), "bsz": np.array([500.0, 500.0]), "asz": np.array([500.0, 500.0]), "valid": np.ones(2, bool)}

    def run(sell_sizes, take_ticks=1):
        tt = [2 * SEC] + [10 * SEC + k * SEC for k in range(len(sell_sizes))]
        tp = [4.99] + [5.02] * len(sell_sizes)
        sz = [1000.0] + list(sell_sizes)
        t = {"t": np.array(tt), "price": np.array(tp), "size": np.array(sz), "xch": np.ones(len(tt)), "fq": np.ones(len(tt)), "pts": np.full(len(tt), np.nan)}
        mk = Market(Fake(q, t), None)
        g = np.array([1 * SEC])
        plan = Plan(enter=np.array([True]), exits=Exits(max_hold_s=60, take_ticks=take_ticks), size=Size(shares=400), limit=Limit(life_s=5))
        tr, _ = simulate(plan, g, mk, Settings.from_dict({"order_latency_ms": 0.0, "signal_lag_ms": 0.0, "session": "all"}))
        return tr[0]
    a = run([300.0, 300.0])                                       # 600 through 5.01 at 5.02: all 400 sold passively at the second print
    assert a["exit_reason"] == "take" and a["exit_px"] == pytest.approx(5.01) and a["exit_t"] == pytest.approx(11 * SEC) and a["exit_passive_frac"] == 1.0
    b = run([100.0])                                              # only 100 of 400 sold passively: the rest at the bid at max hold
    assert b["exit_reason"] == "max_hold" and b["exit_passive_frac"] == pytest.approx(0.25)
    assert b["exit_px"] == pytest.approx(0.25 * 5.01 + 0.75 * 5.00) and b["exit_taker_px"] == pytest.approx(5.00)


def test_fees_reduce_net_by_the_schedule():
    mk, q, t = tape(3)
    g = np.arange(RTH_OPEN + 60 * SEC, RTH_OPEN + 1.5 * H, 5 * SEC)
    plan = _limit_plan(g.size, exits=Exits(max_hold_s=60, take_ticks=2))
    a, _ = simulate(plan, g, mk, Settings.from_dict({}))
    b, _ = simulate(plan, g, mk, Settings.from_dict({"fees": "retail"}))
    assert len(a) == len(b) and a
    F = FEES["retail"]
    for x, y in zip(a, b):
        assert x["fees_usd"] == 0.0 and x["net_bp"] == pytest.approx((x["exit_px"] / x["entry_px"] - 1) * 1e4)
        fee = 2 * F["comm"] + F["sec"] * y["exit_px"] + min(F["taf"] * y["shares"], F["taf_cap"]) / y["shares"] + F["take"] * (1 - y["exit_passive_frac"])
        assert y["fees_cents"] == pytest.approx(fee * 100) and y["net_bp"] == pytest.approx(x["net_bp"] - fee / y["entry_px"] * 1e4)
        assert y["gross_bp"] == pytest.approx(x["gross_bp"]) and y["net_stack_bp"] == pytest.approx(x["net_stack_bp"])
    assert fees_per_share(Settings.from_dict({"fees": "retail"}), 5.0, 100, True, 0.0) == pytest.approx(2 * 0.0035 + 2 * 0.003 + 27.8e-6 * 5 + 0.000166)


def test_settings_hash_keeps_old_names():
    d = Settings.from_dict({}).hash_dict()
    assert "limit_fill" not in d and "fees" not in d
    assert Settings.from_dict({"fees": "retail"}).hash_dict()["fees"] == "retail"
    assert Settings.from_dict({"limit_fill": "queue"}).hash_dict()["limit_fill"] == "queue"
    with pytest.raises(ValueError):
        Settings.from_dict({"limit_fill": "magic"})
    with pytest.raises(ValueError):
        Settings.from_dict({"fees": "free"})


def test_limit_contract_problems():
    n = 10
    with pytest.raises(StrategyError):
        Plan(enter=np.zeros(n, bool), limit=Limit(ref="last")).validate(n)
    with pytest.raises(StrategyError):
        Plan(enter=np.zeros(n, bool), limit=Limit(offset_bp=np.zeros(3))).validate(n)
    with pytest.raises(StrategyError):
        Plan(enter=np.zeros(n, bool), exits=Exits(take_ticks=1, take_bp=10)).validate(n)
    Plan(enter=np.zeros(n, bool), limit=Limit(offset_bp=np.full(n, 5.0)), exits=Exits(take_spread=1.0)).validate(n)


@strategy(id="limit_selftest_probe", name="Resting bid probe", params=())
def _probe(ctx, p):
    z = ctx.value("spread_bps")
    return Plan(enter=ctx.rth() & ~ctx.halted() & (z > 0), exits=Exits(max_hold_s=120, stop_bp=150, take_spread=1.0), size=Size(notional=2000), edge=False, min_gap_s=5,
                limit=Limit(ticks=1, offset_bp=z * 0.1, life_s=60))


@pytest.mark.parametrize("limit_fill", ["through", "queue", "touch"])
def test_replay_equivalence_with_resting_orders(limit_fill):
    s = _probe
    s.settings = {"limit_fill": limit_fill, "fees": "retail"}
    fails, info = BST.check(s)
    assert not fails, fails
    r = run_event(ST.synthetic(), s, {}, {"step_s": 5.0, **s.settings}, context=ST.CONTEXT)
    assert r["diag"]["limit_posted"] > 0


def test_plain_plans_carry_no_resting_fields_and_zero_fees():
    src = ST.synthetic()

    @strategy(id="plain_probe", name="plain", params=())
    def plain(ctx, p):
        return Plan(enter=ctx.rth() & (ctx.value("spread_bps") > 0), exits=Exits(max_hold_s=60), size=Size(notional=1000))
    r = run_event(src, plain, {}, {"step_s": 5.0}, context=ST.CONTEXT)
    assert r["trades"] and "limit_posted" not in r["diag"]
    for tr in r["trades"]:
        assert "order" not in tr and tr["fees_usd"] == 0.0 and tr["net_bp"] == pytest.approx((tr["exit_px"] / tr["entry_px"] - 1) * 1e4)


def test_execution_summary_counts_postings_fills_and_fees():
    """metrics.execution: the fill rate is filled / posted from the diagnostics, size filled and the passive take share come from the trades, fees only when charged."""
    import pandas as pd
    from Terminal.replay_terminal.backtest import metrics
    tr = pd.DataFrame([
        {"status": "closed", "order": "limit", "entry_liquidity": "maker", "fill_frac": 1.0, "exit_passive_frac": 1.0, "fees_bp": 10.0, "fees_cents": 0.5, "fees_usd": 5.0},
        {"status": "closed", "order": "limit", "entry_liquidity": "maker", "fill_frac": 0.4, "exit_passive_frac": 0.25, "fees_bp": 12.0, "fees_cents": 0.6, "fees_usd": 2.4},
        {"status": "closed", "order": "limit", "entry_liquidity": "taker", "fill_frac": np.nan, "exit_passive_frac": 0.0, "fees_bp": 14.0, "fees_cents": 0.7, "fees_usd": 7.0},
        {"status": "open", "order": "limit", "entry_liquidity": "maker", "fill_frac": 0.5, "exit_passive_frac": np.nan, "fees_bp": 0.0, "fees_cents": 0.0, "fees_usd": 0.0},
    ])
    x = metrics.execution(tr, {"limit_posted": 40, "limit_unfilled": 36})
    assert x["limit"]["posted"] == 40 and x["limit"]["filled"] == 4 and x["limit"]["fill_rate"] == pytest.approx(0.1)
    lo, hi = x["limit"]["ci95"]
    assert lo < 0.1 < hi
    assert x["limit"]["n_resting_fills"] == 3 and x["limit"]["full_size"] == 1
    assert x["limit"]["fill_frac"]["mean"] == pytest.approx((1.0 + 0.4 + 0.5) / 3)
    assert x["limit"]["liquidity"] == {"maker": 3, "taker": 1}
    assert x["take"] == {"n": 3, "full": 1, "partial": 1, "none": 1, "mean_passive_frac": pytest.approx(1.25 / 3)}
    assert x["fees"]["n"] == 3 and x["fees"]["fees_bp"]["mean"] == pytest.approx(12.0) and x["fees"]["total_usd"] == pytest.approx(14.4)
    plain = pd.DataFrame([{"status": "closed", "net_bp": 1.0, "fees_bp": 0.0, "fees_cents": 0.0, "fees_usd": 0.0}])
    assert metrics.execution(plain, {"candidates": 3}) is None


def test_execution_summary_on_a_real_limit_run():
    """End to end: a resting-entry run's execution block agrees with its own diagnostics and trades."""
    from Terminal.replay_terminal.backtest import metrics
    mk, q, t = tape(7)
    g = np.arange(RTH_OPEN + 60 * SEC, RTH_OPEN + 1.5 * H, 5 * SEC)
    plan = _limit_plan(g.size, exits=Exits(max_hold_s=90, take_ticks=2))
    st = Settings.from_dict({"fees": "retail"})
    trades, diag = simulate(plan, g, mk, st)
    x = metrics.execution(metrics.to_frame(trades), diag)
    assert x is not None and x["limit"]["posted"] == diag["limit_posted"]
    assert x["limit"]["filled"] == diag["limit_posted"] - diag["limit_unfilled"] == len(trades)


def test_with_execution_backfills_old_summaries_only():
    import pandas as pd
    from Terminal.replay_terminal.backtest import metrics
    tr = pd.DataFrame([{"status": "closed", "order": "limit", "entry_liquidity": "maker", "fill_frac": 1.0}])
    old = {"n": 1, "diag": {"limit_posted": 5, "limit_unfilled": 4}}
    got = metrics.with_execution(old, tr)
    assert got["execution"]["limit"]["fill_rate"] == pytest.approx(0.2) and "execution" not in old
    saved = {"n": 1, "execution": {"x": 1}}
    assert metrics.with_execution(saved, tr) is saved
    assert metrics.with_execution({"n": 0}, tr) == {"n": 0}
