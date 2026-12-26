"""The resting quick trade: its state filter against a plain loop, no trade before the stock joins the list, every fill has exchange prints through the price, and a cut tape gives the same trades."""
import numpy as np
import pytest

from Terminal.replay_terminal import backtest as B
from Terminal.replay_terminal.backtest.ctx import Ctx
from Terminal.replay_terminal.backtest.engine import Settings
from Terminal.replay_terminal.backtest.runner import run_event
from Terminal.replay_terminal.indicators.rested_breakout import watchlist
from Terminal.replay_terminal.strategies.squeeze_quick_rest import strong

MIN = 60_000.0
DAYS = [("CXAI", "2023-04-13"), ("CADL", "2024-04-04")]


@pytest.fixture(scope="module")
def app():
    from Terminal.replay_terminal.plotting.load import Loader
    return Loader(True).app


@pytest.fixture(scope="module", params=DAYS, ids=lambda x: x[0])
def day(app, request):
    tk, d = request.param
    return tk, d, app.indicator_source(app.multi.layout(tk, d), 0.0, 86_400_000.0, 1, ()), app.event_context(tk, d)


def test_strong_matches_a_plain_loop(day):
    _, _, src, cx = day
    f = src.feed(None, 500.0, None, cx)
    ctx = Ctx(f, 60, cx)
    b = f.trades.bars(MIN)
    want = np.zeros(ctx.n, bool)
    for i, u in enumerate(ctx.u):
        k = [q for q in range(len(b)) if b.t_start[q] >= 0 and b.t_end[q] <= u]
        if k:
            v = sum(b.volume[q] for q in k)
            vwap = sum((b.high[q] + b.low[q] + b.close[q]) / 3 * b.volume[q] for q in k) / v
            want[i] = b.close[k[-1]] > vwap and b.close[k[-1]] >= 0.9 * max(b.high[q] for q in k)
    got = strong(ctx)
    assert 0 < got.sum() < ctx.n and (got != want).sum() == 0


@pytest.mark.parametrize("buy", ["0", "3"])
def test_fills_are_real_and_nothing_happens_before_the_list(day, buy):
    tk, d, src, cx = day
    r = run_event(src, B.get("squeeze_quick_rest"), {"buy": buy, "sell": "3/6/60"}, None, context=cx)
    f = src.feed(None, 0.0, None, cx).trades
    t, px = f.t, f.col("price")
    assert r["trades"]
    for x in r["trades"]:
        assert x["t_dec"] >= (watchlist(top=20)[(tk, d)] + 1) * MIN
        seen = px[(t >= x["t_send"]) & (t <= x["entry_t"])]
        assert x["entry_t"] > x["t_send"] and seen.min() < x["entry_px"]
        if x["exit_reason"] == "take" and x["status"] == "closed":
            assert x["exit_px"] >= x["entry_px"] * 1.03 - 1e-9 and px[(t >= x["entry_t"]) & (t <= x["exit_t"])].max() > x["exit_px"]


def test_a_cut_tape_gives_the_same_trades(day):
    _, _, src, cx = day
    s = B.get("squeeze_quick_rest")
    p = {"buy": "1", "sell": "2/4/30", "strong": True}
    full = run_event(src, s, p, None, context=cx)["trades"]
    assert full
    key = lambda x: (x["t_dec"], x["entry_t"], x["entry_px"], x["exit_t"], x["exit_px"], x["shares"])
    for x in full[:: max(1, len(full) // 4)]:
        cut = run_event(src, s, p, None, context=cx, clock_ms=x["exit_t"] + 1.0)["trades"]
        assert [key(y) for y in cut if y["status"] == "closed"] == [key(y) for y in full if y["exit_t"] <= x["exit_t"]]
