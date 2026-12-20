"""The cards of a run (backtest/figures.py) on synthetic trades: every card has its contract fields and n, awkward samples (one trade, one ticker, no first-seen ticker, all one exit reason) still draw, no trade is
silently dropped from a figure, and the metrics' slices (group_stats / event_table) are consistent with the trades."""
import json

import numpy as np
import pandas as pd
import pytest

from Terminal.replay_terminal.backtest import figures, metrics, store


def _run(n=200, tickers=8, years=(2021, 2022, 2023), seed=0, one_reason=False, first_seen=True):
    rng = np.random.default_rng(seed)
    tk = rng.integers(0, tickers, n)
    yr = rng.choice(years, n)
    gross = rng.normal(5, 80, n)
    spread = np.abs(rng.normal(40, 25, n)) + 5
    net = gross - spread
    px = rng.uniform(1, 8, n)
    sh = np.maximum(1, (2000 / px).astype(int))
    t = pd.DataFrame({
        "status": "closed", "ticker": [f"T{k}" for k in tk], "date": [f"{y}-0{1 + k % 9}-1{k % 9}" for y, k in zip(yr, tk)], "year": yr, "first_seen": (rng.random(n) < 0.3) if first_seen else False,
        "segment": rng.choice(["premarket", "rth", "post"], n), "i": np.arange(n), "entry_t": rng.uniform(5.5 * 3.6e6, 12 * 3.6e6, n), "hold_s": rng.exponential(120, n) + 0.5,
        "gross_bp": gross, "net_bp": net, "net_stack_bp": gross - 70.98, "gross_cents": gross * px / 100, "net_cents": net * px / 100, "net_stack_cents": gross * px / 100 - 2.512,
        "pnl_usd": net / 1e4 * px * sh, "mfe_bp": np.abs(rng.normal(60, 60, n)), "mae_bp": -np.abs(rng.normal(60, 60, n)),
        "exit_reason": "max_hold" if one_reason else rng.choice(["stop", "target", "trail", "max_hold", "flat_at"], n)})
    t["exit_t"] = t["entry_t"] + t["hold_s"] * 1000
    cfg = {"run_hash": "abc123def456", "config_hash": "0123456789ab", "tier": "dev", "strategy": "x", "strategy_name": "X <b>", "sha": "deadbeef0000", "params": {"z": 1.0},
           "settings": {"signal_lag_ms": 500.0, "order_latency_ms": 500.0, "fill_model": "touch", "step_s": 1.0, "session": "rth"}, "events_desc": "synthetic",
           "cost_stack": {"round_trip_bp": 70.98, "round_trip_cents": 2.512}}
    return {"config": cfg, "summary": {"events": {"n": 9, "n_ok": 9}, "n_closed": n, "n_open": 0}, "trades": t}


IDS = ["equity", "dist_bp", "dist_cents", "reasons", "hold", "mfe", "tod", "years", "costs", "cost_multiple", "concentration"]


@pytest.mark.parametrize("kw", [dict(), dict(n=1, tickers=1, years=(2022,)), dict(n=7, tickers=1, years=(2022,), one_reason=True), dict(n=40, first_seen=False), dict(n=5000, tickers=60)])
def test_every_card_draws_with_its_contract_fields_for_awkward_samples(kw):
    run = _run(**kw)
    cards = figures.cards(run)
    assert [c["id"] for c in cards] == IDS
    n = len(run["trades"])
    for c in cards:
        assert c["question"] and c["failure"] and c["title"] and c["n"] > 0
        assert "abc123def456" in c["caption"] and "0123456789ab" in c["caption"] and "&lt;b&gt;" in c["caption"]         # the config hash is on the picture; a strategy name is escaped
        assert c["figure"]["data"] and json.dumps(c["figure"])                                                           # real JSON
    assert {c["id"]: c["n"] for c in cards}["equity"] == n and {c["id"]: c["n"] for c in cards}["dist_bp"] == n


def test_open_trades_are_not_scored_and_a_run_without_closed_trades_has_no_cards():
    run = _run(n=30)
    run["trades"].loc[:9, "status"] = "open"
    run["trades"].loc[:9, ["net_bp", "net_cents", "pnl_usd"]] = np.nan
    cards = figures.cards(run)
    assert {c["id"]: c["n"] for c in cards}["dist_bp"] == 20
    run["trades"]["status"] = "open"
    assert figures.cards(run) == []


def _vals(a):
    """A figure's array as numbers: Plotly 6 writes numpy arrays as {dtype, bdata} (base64), which Plotly.js reads back the same way."""
    if isinstance(a, dict) and "bdata" in a:
        import base64
        return np.frombuffer(base64.b64decode(a["bdata"]), dtype=np.dtype({"f8": "<f8", "f4": "<f4", "i4": "<i4", "i8": "<i8", "i2": "<i2", "u1": "u1"}[a["dtype"]]))
    return np.asarray(a if a is not None else [], dtype=float)


def test_outliers_are_kept_in_the_figure_and_the_caption_says_how_many_lie_outside_the_opening_view():
    run = _run(n=300)
    run["trades"].loc[0, "net_bp"] = -9000.0                                                                # one wild trade
    c = {x["id"]: x for x in figures.cards(run)}["dist_bp"]
    ys = np.concatenate([_vals(tr.get("y")) for tr in c["figure"]["data"] if tr.get("y") is not None])
    assert ys.min() == -9000.0                                                                               # not clipped
    assert any("outside the opening view" in n for n in c["notes"])
    assert c["figure"]["layout"]["yaxis"]["range"][0] > -9000.0                                              # opens on the percentile window


def test_group_stats_and_event_table_agree_with_the_trades_and_a_one_ticker_slice_has_no_interval():
    run = _run(n=400, tickers=6)
    closed = run["trades"]
    g = metrics.group_stats(closed, "year")
    assert sum(r["n"] for r in g) == len(closed) and [r["key"] for r in g] == sorted(closed.year.unique().tolist())
    for r in g:
        sub = closed[closed.year == r["key"]]
        assert r["mean_net_bp"] == pytest.approx(sub.net_bp.mean()) and r["n_tickers"] == sub.ticker.nunique() and r["win_rate"] == pytest.approx((sub.net_bp > 0).mean())
        assert (r["ci_net_bp"] is None) == (sub.ticker.nunique() < 2)
        if r["ci_net_bp"]:
            assert r["ci_net_bp"]["lo"] <= r["mean_net_bp"] <= r["ci_net_bp"]["hi"] and r["ci_net_bp"]["n_clusters"] == sub.ticker.nunique()
    one = closed[closed.ticker == "T0"]
    assert metrics.group_stats(one, "year")[0]["ci_net_bp"] is None
    ev = metrics.event_table(closed)
    assert ev.n.sum() == len(closed) and ev.pnl_usd.sum() == pytest.approx(closed.pnl_usd.sum())


def test_a_run_saves_atomically_reloads_equal_and_a_half_written_run_is_not_listed(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DIR", tmp_path / "bt")
    run = _run(n=25)
    t = run["trades"].assign(exit_pending=None, note=["a", None] * 12 + ["c"])            # an all-None column and a mixed one must survive parquet
    ev = pd.DataFrame({"ticker": ["T1"], "date": ["2022-01-10"], "ok": [True], "error": [None]})
    store.save("abc123def456", {**run["config"], "created": 1.0}, t, ev, {"n": 25})
    back = store.load("abc123def456")
    assert len(back["trades"]) == 25 and back["summary"]["n"] == 25 and back["config"]["config_hash"] == "0123456789ab"
    assert np.allclose(back["trades"].net_bp, t.net_bp)
    (tmp_path / "bt" / "ffffffffffff").mkdir()                                                           # a folder without summary.json is an unfinished run
    assert [r["hash"] for r in store.listing()] == ["abc123def456"] and not store.exists("ffffffffffff")
    with pytest.raises(KeyError):
        store.path("../x")
    with pytest.raises(KeyError):
        store.load("ffffffffffff")
    h1 = store.config_hash("s", "sha", {"a": 1, "b": 2}, {"x": 1}, "1")
    assert h1 == store.config_hash("s", "sha", {"b": 2, "a": 1}, {"x": 1}, "1") and h1 != store.config_hash("s", "sha2", {"a": 1, "b": 2}, {"x": 1}, "1")
