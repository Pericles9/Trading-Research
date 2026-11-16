"""Robustness numerics (backtest/robust.py) on synthetic trades: Monte Carlo properties checked against what must hold, leave-out against hand arithmetic, grid and neighbourhood tables, and walk-forward:
folds in time, ticker-blocked test sets, the chosen cell is the train argmax, nothing from the test window reaches the choice, a planted edge is found out of sample and a null grid is not."""
import numpy as np
import pandas as pd
import pytest

from Terminal.replay_terminal.backtest import robust as R


def trades(n=200, tickers=20, seed=0, edge=0.0, start="2021-01-04", span_days=1400, sd=60.0):
    rng = np.random.default_rng(seed)
    d0 = pd.Timestamp(start)
    tk = rng.integers(0, tickers, n)
    day = np.sort(rng.integers(0, span_days, n))
    net = rng.normal(edge, sd, n)
    px = rng.uniform(1, 8, n)
    sh = np.maximum(1, (2000 / px).astype(int))
    return pd.DataFrame({"status": "closed", "ticker": [f"T{k}" for k in tk], "date": [str((d0 + pd.Timedelta(days=int(x))).date()) for x in day], "exit_t": rng.uniform(0, 1e7, n), "net_bp": net,
                         "net_stack_bp": net - 30, "gross_bp": net + 20, "entry_px": px, "shares": sh, "pnl_usd": net / 1e4 * px * sh})


def test_monte_carlo_is_deterministic_and_each_mode_keeps_what_it_must():
    t = trades()
    a, b = R.monte_carlo(t, reps=300, seed=7), R.monte_carlo(t, reps=300, seed=7)
    assert a["modes"]["iid"]["final"] == b["modes"]["iid"]["final"] and a["modes"]["cluster"]["maxdd"] == b["modes"]["cluster"]["maxdd"]
    assert a["modes"]["iid"]["final"] != R.monte_carlo(t, reps=300, seed=8)["modes"]["iid"]["final"]
    act = a["actual"]
    assert act["final"] == pytest.approx(t.pnl_usd.sum()) and act["path"][-1] == pytest.approx(act["final"]) and act["maxdd"] <= 0
    # a shuffle keeps the final P&L exactly; only the path (the drawdown) moves, and the actual drawdown is one such path
    sh = a["modes"]["shuffle"]
    assert np.allclose(sh["final"], act["final"])
    assert np.ptp(sh["maxdd"]) > 0
    # skipping 20% of trades scales the final P&L by about 0.8; extra slippage lowers the mean by about the slippage
    assert np.mean(a["modes"]["skip"]["final"]) == pytest.approx(0.8 * act["final"], abs=abs(act["final"]) * 0.15 + 50)
    assert np.mean(a["modes"]["slippage"]["mean_bp"]) == pytest.approx(act["mean_bp"] - 10.0, abs=2.0)
    # the cluster bootstrap is wider than the iid one when trades on a name are alike (a strong ticker effect)
    t2 = t.copy()
    eff = {f"T{k}": np.random.default_rng(k).normal(0, 80) for k in range(20)}
    t2["net_bp"] = t2["ticker"].map(eff) + np.random.default_rng(1).normal(0, 10, len(t2))
    t2["pnl_usd"] = t2["net_bp"] / 1e4 * t2["entry_px"] * t2["shares"]
    m = R.monte_carlo(t2, reps=400, seed=1)["modes"]
    assert np.std(m["cluster"]["mean_bp"]) > 1.5 * np.std(m["iid"]["mean_bp"])
    assert a["fan"]["q"] and len(a["fan"]["q"]) == 5 and len(a["fan"]["q"][0]) == len(a["fan"]["x"])
    q = np.array(a["fan"]["q"])
    assert (q[0] <= q[2] + 1e-9).all() and (q[2] <= q[4] + 1e-9).all()                                      # the bands are ordered
    assert a["limit_usd"] > 0 and 0 <= a["modes"]["iid"]["p_dd_limit"] <= 1
    assert R.monte_carlo(t.iloc[:1]) == {}


def test_a_positive_edge_gives_a_small_chance_of_loss_and_no_edge_about_half():
    good = R.monte_carlo(trades(n=400, edge=40, seed=3), reps=400, seed=0)["modes"]["iid"]
    z = trades(n=400, edge=0, seed=3)                                                                       # a bootstrap centres on the sample's own mean: make that mean exactly 0
    z["net_bp"] = z["net_bp"] - z["net_bp"].mean()
    z["pnl_usd"] = z["net_bp"] / 1e4 * z["entry_px"] * z["shares"]
    none = R.monte_carlo(z, reps=400, seed=0)["modes"]["iid"]
    assert good["p_final_lt0"] < 0.05 and good["p_mean_gt0"] > 0.95
    assert 0.2 < none["p_final_lt0"] < 0.8


def test_leave_out_matches_hand_arithmetic():
    t = pd.DataFrame({"ticker": ["A", "A", "B", "C", "C", "D"], "date": ["2021-01-04"] * 3 + ["2021-01-05"] * 3, "net_bp": [100.0, 50.0, -10.0, -20.0, -30.0, 5.0],
                      "pnl_usd": [10.0, 5.0, -1.0, -2.0, -3.0, 0.5], "status": "closed"})
    lo = R.leave_out(t, kmax=2)
    assert lo["mean_net_bp"] == pytest.approx(95 / 6)
    dt = {r["k"]: r for r in lo["drop_tickers"]}
    assert dt[0]["mean_net_bp"] == pytest.approx(95 / 6) and dt[1]["mean_net_bp"] == pytest.approx((-10 - 20 - 30 + 5) / 4) and dt[1]["n_trades"] == 4          # A (P&L 15) is the best ticker
    assert dt[2]["n_trades"] == 3 and dt[2]["dropped"] == ["D"]                                                                                                 # then D (0.5)
    loto = {r["ticker"]: r for r in lo["loto"]}
    assert loto["A"]["mean_net_bp"] == pytest.approx(-55 / 4) and loto["D"]["mean_net_bp"] == pytest.approx(90 / 5)
    dtr = {r["pct"]: r for r in lo["drop_trades"]}
    assert dtr[0]["n_trades"] == 6 and dtr[10]["k"] == 1 and dtr[10]["mean_net_bp"] == pytest.approx((95 - 100) / 5)                                              # the best 10% of 6 trades = 1 trade


def _cells(edges, n=60, seed=0):
    """One saved cell per entry of `edges` (mean net bp of the cell's trades on the same 60 events)."""
    rng = np.random.default_rng(seed)
    base = pd.DataFrame({"ticker": [f"T{i}" for i in range(n)], "date": [str((pd.Timestamp("2020-02-03") + pd.Timedelta(days=int(30 * i))).date()) for i in range(n)]})
    cells = []
    for k, e in enumerate(edges):
        t = base.copy()
        reps = 3
        t = pd.concat([t] * reps, ignore_index=True)
        t["net_bp"] = rng.normal(e, 40, len(t))
        t["pnl_usd"] = t["net_bp"] / 10
        t["net_stack_bp"] = t["net_bp"] - 30
        t["status"] = "closed"
        t["exit_t"] = 1.0
        cells.append({"label": f"c{k}", "coords": [k], "hash": f"h{k}", "trades": t})
    return cells, base


def test_walk_forward_folds_are_in_time_ticker_blocked_and_choose_the_train_argmax():
    cells, ev = _cells([-30, 10, 60, 0])
    # repeat some tickers so blocking has something to do
    ev.loc[40:49, "ticker"] = ev.loc[0:9, "ticker"].to_numpy()
    for c in cells:
        c["trades"] = c["trades"].copy()
        c["trades"].loc[:, "ticker"] = np.tile(ev["ticker"].to_numpy(), 3)
    wf = R.walk_forward(cells, ev, train_months=12, test_months=12, step_months=12, mode="anchored", min_trades=10, reps=200, seed=1)
    assert wf["n_folds_used"] >= 3
    for f in wf["folds"]:
        assert f["train_to"] == f["test_from"] and f["train_from"] < f["train_to"] < f["test_to"]
        assert f["n_test_events"] + f["n_test_blocked"] == f["n_test_events_raw"]
    assert sum(f["n_test_blocked"] for f in wf["folds"]) > 0                                               # the repeated tickers were dropped from the test side
    # the chosen cell is the argmax of the train criterion among the eligible ones, recomputed by hand
    for f in wf["folds"]:
        if not f["chosen"]:
            continue
        trn = ev[(pd.to_datetime(ev.date) >= f["train_from"]) & (pd.to_datetime(ev.date) < f["train_to"])]
        keys = set(zip(trn.ticker, trn.date))
        crit = []
        for c in cells:
            a = c["trades"][[(a_, b_) in keys for a_, b_ in zip(c["trades"].ticker, c["trades"].date)]]
            crit.append(a.net_bp.mean() if len(a) >= 10 else -np.inf)
        assert f["chosen_index"] == int(np.argmax(crit)) and f["train_mean_net_bp"] == pytest.approx(max(crit))
        # blocked test: no ticker on both sides
        tst = ev[(pd.to_datetime(ev.date) >= f["test_from"]) & (pd.to_datetime(ev.date) < f["test_to"]) & ~ev.ticker.isin(set(trn.ticker))]
        assert f["n_test_events"] == len(tst)
    assert wf["oos"]["n"] > 0 and len(wf["fixed"]) == 4 and wf["null"]["reps"] == 200


def test_a_planted_edge_is_found_out_of_sample_and_a_null_grid_is_not():
    cells, ev = _cells([-30, 0, 60, 5], n=120, seed=4)
    wf = R.walk_forward(cells, ev, train_months=24, test_months=12, step_months=12, min_trades=15, reps=500, seed=2)
    assert wf["oos"]["mean_net_bp"] > 30 and wf["null"]["p_ge"] < 0.2                                       # the edge cell wins in train and holds in test; random choice does worse
    assert all(f["chosen"] == "c2" for f in wf["folds"] if f["chosen"])
    flat, ev2 = _cells([0, 0, 0, 0], n=120, seed=5)
    w2 = R.walk_forward(flat, ev2, train_months=24, test_months=12, step_months=12, min_trades=15, reps=500, seed=2)
    assert abs(w2["oos"]["mean_net_bp"]) < 25 and w2["null"]["p_ge"] > 0.05                                 # with nothing there, selection earns nothing beyond a random pick


def test_the_choice_cannot_see_the_test_window():
    """Change only the TEST-window trades of one cell: the chosen cells and their train numbers must not move."""
    cells, ev = _cells([0, 10, 20, 30], n=100, seed=8)
    a = R.walk_forward(cells, ev, train_months=24, test_months=12, step_months=12, min_trades=10, reps=50)
    cut = pd.Timestamp(a["folds"][0]["test_from"])
    c2 = [dict(c) for c in cells]
    t = c2[0]["trades"].copy()
    m = pd.to_datetime(t["date"]) >= cut
    t.loc[m, "net_bp"] = 5000.0                                                                              # a huge future win in cell 0
    c2[0]["trades"] = t
    b = R.walk_forward(c2, ev, train_months=24, test_months=12, step_months=12, min_trades=10, reps=50)
    assert a["folds"][0]["chosen"] == b["folds"][0]["chosen"] and a["folds"][0]["train_mean_net_bp"] == b["folds"][0]["train_mean_net_bp"]


def test_walk_forward_reports_why_a_fold_is_skipped_and_refuses_bad_options():
    cells, ev = _cells([0, 10], n=30)
    wf = R.walk_forward(cells, ev, train_months=6, test_months=6, step_months=6, min_trades=10_000, reps=20)
    assert wf["n_folds_used"] == 0 and all(f["reason"] for f in wf["folds"]) and "oos" not in wf
    with pytest.raises(ValueError):
        R.walk_forward(cells, ev, criterion="sharpe")
    with pytest.raises(ValueError):
        R.walk_forward(cells, ev, mode="expanding")
    rolling = R.walk_forward(cells, ev, train_months=12, test_months=6, step_months=6, mode="rolling", min_trades=5, reps=20)
    assert all(pd.Timestamp(f["train_to"]) - pd.Timestamp(f["train_from"]) <= pd.Timedelta(days=366) for f in rolling["folds"])


def test_grid_table_and_neighbourhood_flag_a_spike():
    ax = [{"kind": "param", "key": "a", "values": [3, 1, 2]}, {"kind": "setting", "key": "b", "values": [10, 20, 30]}]
    means = {(a, b): -20.0 for a in (1, 2, 3) for b in (10, 20, 30)}
    means[(2, 20)] = 80.0                                                                                    # one spike in the middle
    cells = []
    for (a, b), m in means.items():
        n = 10
        cells.append({"coords": [a, b], "hash": f"{a}{b}", "trades": pd.DataFrame({"status": "closed", "ticker": [f"T{i % 4}" for i in range(n)], "date": ["2021-01-04"] * n, "net_bp": [m] * n,
                                                                                    "net_stack_bp": [m - 30] * n, "pnl_usd": [m / 10] * n})})
    gt = R.grid_table(cells, ax)
    assert gt["axes"][0]["values"] == [1, 2, 3] and np.array(gt["mean"]).shape == (3, 3) and gt["mean"][1][1] == 80.0 and np.array(gt["n"]).sum() == 90
    nb = {(r["i"], r["j"]): r for r in R.neighbourhood(gt)}
    assert nb[(1, 1)]["n_neighbours"] == 8 and nb[(1, 1)]["neighbour_mean"] == pytest.approx(-20.0) and nb[(1, 1)]["same_sign"] == 0       # the spike disagrees with every neighbour
    assert nb[(0, 0)]["n_neighbours"] == 3 and nb[(0, 0)]["same_sign"] == 2
