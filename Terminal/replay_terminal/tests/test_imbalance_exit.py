"""mbo_imbalance and agent_imbalance_exit: the signal against a recount of raw messages, the exit points against a plain second-by-second reference, and identical entries under every rule."""
from types import SimpleNamespace

import numpy as np
import pytest

from Terminal.replay_terminal import backtest as B, indicators as IND
from Terminal.replay_terminal.backtest.ctx import Ctx
from Terminal.replay_terminal.backtest.runner import run_event
from Terminal.replay_terminal.backtest.strategy import Exits, Plan
from Terminal.replay_terminal.indicators import _mbo as MB, _orders as OR, _selftest as ST

TK, DATE = "MEGL", "2023-01-05"


@pytest.fixture(scope="module", autouse=True)
def _quick():
    a, b = IND.SELFTEST, B.SELFTEST
    IND.SELFTEST = B.SELFTEST = False
    yield
    IND.SELFTEST, B.SELFTEST = a, b


def _mod():
    import importlib
    return importlib.import_module("Terminal.replay_terminal.strategies.agent_imbalance_exit")


def test_the_signal_passes_the_look_ahead_self_test():
    fails, _ = ST.check(IND.get("mbo_imbalance"))
    assert fails == []


@pytest.mark.skipif(not MB.available(TK, DATE), reason="MBO file not bought")
def test_net_buying_is_a_recount_of_the_raw_fills():
    from Terminal.replay_terminal import order_life as OL
    from Terminal.replay_terminal.day_store import session_window
    d = OL.read_raw(MB.raw_path(TK, DATE), recv=True)
    src = ST.synthetic(); src.orders = OR.Provider({0.0: DATE}, TK)
    ctx = Ctx(src.feed(None, 500.0, None, ST.CONTEXT), 5.0, ST.CONTEXT)
    v = ctx.ind("mbo_imbalance", "take10")
    t0 = session_window(DATE)[2]; f = (d["action"] == "F"); sec = np.ceil((d["ts"][f] - t0) / 1e9); usd = d["size"][f] * d["price"][f] / 1e9; ask = d["side"][f] == "A"
    rng = np.random.default_rng(1); k = rng.choice(np.flatnonzero(np.isfinite(v)), 200, replace=False)
    for i in k:
        s = np.floor(ctx.u[i] / 1000.0); w = (sec > s - 10) & (sec <= s); a, b = usd[w & ask].sum(), usd[w & ~ask].sum()
        assert v[i] == pytest.approx((a - b) / (a + b), abs=1e-3)          # the order table books a fill when its shares leave the book, the raw message a moment earlier


def _reference(g, enter, own, take, agree, halted, hold, flat, rule, max_trades, gap_s, step=5):
    out, busy = [], -1
    for i in range(len(g)):
        if not enter[i] or (i and enter[i - 1]) or halted[i] or not 4 * 3.6e6 <= g[i] <= 11.5 * 3.6e6 or g[i] >= flat or i < busy or (max_trades and len(out) >= max_trades):
            continue
        busy = i + (hold + 60 + max(gap_s, 60)) // step
        t = i + hold // step
        for k in range(i, len(g)):
            if g[k] >= flat:
                t = min(t, k); break
        else:
            k = len(g)
        fk = k
        j, end = i, None
        while end is None:
            j += 1
            planned = j >= t or (j < len(g) and own[j])
            if j >= len(g):
                end = max(t, len(g)) if t >= len(g) else j
            elif planned:
                end = j
                if rule in ("wait", "all") and j < fk:
                    while end < min(j + 12, fk, len(g)) and take[end] > .6:
                        end += 1
            elif rule in ("cut", "all") and agree[j] == -1:
                end = j
            elif rule in ("early", "all") and j >= t - 24 and take[j] <= -.6:
                end = j
        out.append((i, end))
    return out


@pytest.mark.parametrize("rule", ["none", "wait", "early", "cut", "all"])
def test_exit_points_match_a_plain_loop(rule):
    M = _mod(); rng = np.random.default_rng(7); n = 11 * 720; g = np.arange(1, n + 1) * 5000.0 + 500
    for r in range(6):
        take = np.repeat(rng.uniform(-1, 1, n // 5 + 1), 5)[:n]; agree = np.where(rng.random(n) < .01, -1.0, 0.0); own = rng.random(n) < .002; enter = rng.random(n) < .01; halted = rng.random(n) < .02
        ctx = SimpleNamespace(g=g, n=n, step_s=5.0, halted=lambda: halted, ind=lambda i, k, shift_s=0: {"take10": take, "agree": agree}[k])
        pl = Plan(enter=enter, exit=own, exits=Exits(max_hold_s=600.0, flat_at="14:30"), min_gap_s=300, max_trades=[None, 3][r % 2])
        assert [(a[0], a[3]) for a in M.leaves(ctx, pl, rule)] == _reference(g, enter, own, take, agree, halted, 600, 10.5 * 3.6e6, rule, pl.max_trades, 300)


def test_every_rule_trades_the_same_entries_and_the_controls_change_the_exits():
    src = ST.synthetic(); st = B.get("agent_imbalance_exit"); run = lambda **p: run_event(src, st, {"entry": "leg", **p}, dict(st.settings), context=ST.CONTEXT)["trades"]
    base = run(rule="none"); assert len(base) >= 3
    for rule in ("wait", "early", "cut", "all"):
        for c in ({}, {"shift_s": 1800}, {"flip": "yes"}):
            assert [t["entry_t"] for t in run(rule=rule, **c)] == [t["entry_t"] for t in base]
    assert [t["exit_t"] for t in run(rule="all")] != [t["exit_t"] for t in base]


@pytest.mark.skipif(not MB.available(TK, DATE), reason="MBO file not bought")
def test_the_study_driver_trades_what_the_strategy_trades():
    from research.databento_mbo.imbalance_exit import run as R
    from Terminal.replay_terminal.backtest import jobs as J
    R._init(); _, _, err, rows, paths = R.day((TK, DATE)); assert err is None and rows
    src, cx = J._loader(None).source(TK, DATE, 1); st = B.get("agent_imbalance_exit")
    for ent in ("leg", "agent_legb_dip"):
        mine = {r["i"]: r for r in rows if r["entry"] == ent}
        for name, p in (("none", {"rule": "none"}), ("all", {"rule": "all"}), ("cut_shifted", {"rule": "cut", "shift_s": 1800}), ("early_flipped", {"rule": "early", "flip": "yes"})):
            tr = [t for t in run_event(src, st, {"entry": ent, **p}, dict(st.settings), context=cx)["trades"] if t["status"] == "closed"]
            assert {t["i"] for t in tr} == set(mine) and mine
            for t in tr:
                r = mine[t["i"]]; assert t["net_bp"] == pytest.approx(r["base"] + (0 if name == "none" else r[name]), abs=1e-6)
    for r, p in zip(rows, paths):
        if r["reason"] == "signal":
            assert p[r["k_base"] - 1] == pytest.approx(r["base"], abs=.02)
