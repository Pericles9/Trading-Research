"""Trade statistics against hand calculations: distributions, Wilson, the ticker-clustered bootstrap (deterministic), the equity curve and drawdown."""
import math

import numpy as np
import pandas as pd
import pytest

from Terminal.replay_terminal.backtest import metrics as M


def frame():
    rows = []
    # ticker A: +100, -50, +20 ; ticker B: -10, -10 ; ticker C: +200 (one open trade is counted, not scored)
    for tk, date, bp, usd, t, why in (("A", "2023-01-02", 100.0, 20.0, 10.0, "target"), ("A", "2023-01-02", -50.0, -10.0, 20.0, "stop"), ("A", "2023-01-03", 20.0, 4.0, 5.0, "max_hold"),
                                       ("B", "2023-01-03", -10.0, -2.0, 30.0, "stop"), ("B", "2023-01-04", -10.0, -2.0, 7.0, "stop"), ("C", "2023-01-04", 200.0, 40.0, 9.0, "target")):
        rows.append(dict(ticker=tk, date=date, status="closed", net_bp=bp, net_cents=bp / 10, gross_bp=bp + 30, net_stack_bp=bp + 30 - 70.98, net_stack_cents=bp / 10 - 2.5, pnl_usd=usd,
                         hold_s=t, mfe_bp=max(bp, 0) + 5, mae_bp=min(bp, 0) - 5, exit_t=t, exit_reason=why, spans_halt=False, crosses_session=False))
    rows.append(dict(ticker="C", date="2023-01-05", status="open", net_bp=5.0, pnl_usd=1.0, exit_t=None, exit_reason=None, spans_halt=False, crosses_session=False))
    return pd.DataFrame(rows)


def test_summary_numbers_match_hand_calculations_and_carry_n():
    s = M.summarize(frame())
    assert (s["n"], s["n_closed"], s["n_open"], s["n_tickers"], s["n_events"]) == (7, 6, 1, 3, 6)
    nb = s["net_bp"]
    assert nb["n"] == 6 and nb["mean"] == pytest.approx((100 - 50 + 20 - 10 - 10 + 200) / 6) and nb["median"] == pytest.approx(5.0) and nb["min"] == -50 and nb["max"] == 200
    assert s["win_rate"]["k"] == 3 and s["win_rate"]["n"] == 6 and s["win_rate"]["share"] == 0.5
    pf = s["profit_factor"]
    assert pf["gross_wins_usd"] == 64.0 and pf["gross_losses_usd"] == 14.0 and pf["value"] == pytest.approx(64 / 14)
    assert s["total_pnl_usd"] == pytest.approx(50.0) and s["by_exit_reason"]["stop"]["n"] == 3 and s["by_exit_reason"]["target"]["mean_net_bp"] == pytest.approx(150.0)
    assert s["net_stack_bp"]["mean"] == pytest.approx(nb["mean"] + 30 - 70.98)                      # the stack of record is a separate column, never merged into the realised one


def test_wilson_interval_matches_known_values():
    lo, hi = M.wilson(5, 10)
    assert lo == pytest.approx(0.2366, abs=2e-3) and hi == pytest.approx(0.7634, abs=2e-3)
    assert M.wilson(0, 0) is None and M.wilson(0, 20)[0] == 0.0 and M.wilson(20, 20)[1] == 1.0


def test_the_cluster_bootstrap_is_deterministic_clusters_by_ticker_and_is_wider_than_the_naive_one():
    df = M.to_frame([dict(ticker=t, net_bp=v, status="closed") for t, vals in (("A", [100, -50, 20, 15, 10]), ("B", [-10, -10]), ("C", [200])) for v in vals])
    a, b = M.cluster_bootstrap(df, seed=3), M.cluster_bootstrap(df, seed=3)
    assert a == b and a["n_clusters"] == 3 and a["n_trades"] == 8 and a["mean"] == pytest.approx(df["net_bp"].mean()) and a["lo"] <= a["mean"] <= a["hi"]
    # many trades on few names: the clustered interval is wider than treating every trade as independent
    rng = np.random.default_rng(0)
    big = M.to_frame([dict(ticker=f"T{k}", net_bp=float(rng.normal(k, 5))) for k in range(6) for _ in range(200)])
    c = M.cluster_bootstrap(big, seed=1)
    assert M.cluster_bootstrap(big, seed=2) != c and M.cluster_bootstrap(big, seed=1) == c
    naive = 1.96 * big["net_bp"].std() / math.sqrt(len(big))
    assert (c["hi"] - c["lo"]) / 2 > 3 * naive
    assert M.cluster_bootstrap(pd.DataFrame(columns=["ticker", "net_bp"])) is None


def test_equity_curve_orders_trades_in_time_and_drawdown_is_from_the_running_peak():
    e = M.equity(frame())
    assert list(e["n"]) == [1, 2, 3, 4, 5, 6] and e["status"].eq("closed").all()
    assert list(e["date"]) == ["2023-01-02", "2023-01-02", "2023-01-03", "2023-01-03", "2023-01-04", "2023-01-04"] and e["exit_t"].iloc[0] == 10.0   # date first, then exit time
    assert list(e["pnl_usd"]) == [20.0, -10.0, 4.0, -2.0, -2.0, 40.0]
    assert list(e["equity_usd"]) == [20.0, 10.0, 14.0, 12.0, 10.0, 50.0]
    assert list(e["drawdown_usd"]) == [0.0, -10.0, -6.0, -8.0, -10.0, 0.0]
    assert (e["drawdown_usd"] <= 1e-12).all()
    assert M.summarize(frame())["max_drawdown_usd"] == pytest.approx(e["drawdown_usd"].min())


def test_an_empty_or_all_open_set_is_summarised_without_error():
    assert M.summarize(pd.DataFrame())["n"] == 0
    s = M.summarize(frame().iloc[[6]])
    assert s["n"] == 1 and s["n_open"] == 1 and "win_rate" not in s
