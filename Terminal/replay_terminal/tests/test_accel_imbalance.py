"""agent_accel_imbalance: entry points against a plain loop, the study's driver against the strategy trade by trade, and the noise controls on made-up numbers."""
import importlib
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from Terminal.replay_terminal import backtest as B, indicators as IND
from Terminal.replay_terminal.backtest.runner import run_event
from Terminal.replay_terminal.indicators import _mbo as MB

TK, DATE = "MEGL", "2023-01-05"


@pytest.fixture(scope="module", autouse=True)
def _quick():
    a, b = IND.SELFTEST, B.SELFTEST
    IND.SELFTEST = B.SELFTEST = False
    yield
    IND.SELFTEST, B.SELFTEST = a, b


@pytest.mark.parametrize("w", [15, 30, 60])
def test_entries_match_a_plain_loop(w):
    S = importlib.import_module("Terminal.replay_terminal.strategies.agent_accel_imbalance"); rng = np.random.default_rng(w); n = 11 * 720; g = np.arange(1, n + 1) * 5000.0
    mid = 5 * np.exp(np.cumsum(rng.normal(0, 25e-4, n))); mid[rng.random(n) < .01] = np.nan; sp = rng.uniform(5, 130, n); halt = rng.random(n) < .02
    ctx = SimpleNamespace(g=g, n=n, step_s=5.0, halted=lambda: halt, value=lambda k: {"mid": mid, "spread_bps": sp}[k]); q = w // 5; want, was, free = [], False, -1
    for i in range(n):
        now = False
        if i >= 2 * q and np.isfinite([mid[i], mid[i - q], mid[i - 2 * q]]).all():
            late, early, both = [(x - 1) * 1e4 for x in (mid[i] / mid[i - q], mid[i - q] / mid[i - 2 * q], mid[i] / mid[i - 2 * q])]
            now = early > 0 and late >= 2 * early and both >= 100 and both >= 2 * sp[i] and sp[i] <= 100 and not halt[i] and 4 * 3.6e6 <= g[i] <= 11.5 * 3.6e6
        if now and not was and i >= free:
            want.append(i); free = i + 72
        was = now
    assert S.entries(ctx, w) == want and len(want) > 5


@pytest.mark.skipif(not MB.available(TK, DATE), reason="MBO file not bought")
def test_the_driver_trades_what_the_strategy_trades():
    from research.databento_mbo.accel_imbalance import run as R
    from Terminal.replay_terminal.backtest import jobs as J
    R.X._init(); _, _, err, rows, arr = R.day((TK, DATE, False)); assert err is None and rows
    src, cx = J._loader(None).source(TK, DATE, 1); st = B.get("agent_accel_imbalance")
    for w in R.WS:
        for o, order in enumerate(R.ORDERS):
            for leave in ("imbalance", "hold"):
                tr = [t for t in run_event(src, st, {"window_s": w, "order": order, "leave": leave}, {**st.settings, "signal_lag_ms": 500, "order_latency_ms": 500}, context=cx)["trades"] if t["status"] == "closed"]
                mine = {r["i"]: (r, a) for r, a in zip(rows, arr[0]) if r["w"] == w}; assert {t["i"] for t in tr} == set(mine)
                for t in tr:
                    r, K = mine[t["i"]]; assert t["net_bp"] == pytest.approx(K[o, (r["k"] if leave == "imbalance" else R.KN) - 1], abs=2e-2)


def test_noise_is_not_called_a_signal_and_a_planted_one_is():
    from research.databento_mbo.accel_imbalance import analyze as A
    rng = np.random.default_rng(3); n = 3000; d = pd.DataFrame({"ticker": rng.integers(0, 300, n).astype(str)}); K = np.cumsum(rng.normal(0, 20, (n, 2, A.KN)), 2); D = rng.normal(0, 150, (n, 2, 10, 2)); d["k"] = rng.integers(1, A.KN + 1, n)
    k = d.k.to_numpy(); x = K[np.arange(n), 0, k - 1]; c, m, W = A.weights(d.ticker, nb=50); deal = np.mean([K[np.arange(n), 0, rng.permutation(k) - 1].mean() for _ in range(3000)])
    assert A.shuffled(K[:, 0], k, c, m, W)[0] == pytest.approx(deal, abs=.2)             # the exact average is the average of many real shuffles
    h = A.noise(d, K, D); assert h["entry"][0] <= 4 and h["exit"][0] <= 4
    d["k"] = K[:, 0].argmax(1) + 1; t = A.tests(d, K, D - 40)["bid"]; assert t["exit"]["lo"] > 0 and t["entry"]["random_day"]["lo"] > 0
