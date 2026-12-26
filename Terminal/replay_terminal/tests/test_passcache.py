"""A remembered self-test pass is only ever reused for the same code; the runs list is only re-read when a run changes."""
import json

import pytest

from Terminal.replay_terminal import indicators as IND
from Terminal.replay_terminal import passcache as PC
from Terminal.replay_terminal.backtest import store
from Terminal.replay_terminal.indicators import _selftest


@pytest.fixture
def counted(tmp_path, monkeypatch):
    calls = []
    real = _selftest.check
    monkeypatch.setattr(PC, "DIR", tmp_path / "st")
    monkeypatch.setattr(PC, "ENABLED", True)
    monkeypatch.setattr(IND, "SELFTEST", True)
    monkeypatch.setattr(_selftest, "check", lambda ind, *a, **k: calls.append(ind.id) or real(ind, *a, **k))
    return calls


def test_a_pass_is_remembered_until_the_code_or_the_machinery_changes(counted, monkeypatch):
    ind = IND.Indicator("tmp_ok", "ok", compute=lambda feed, grid, p: feed.trades.last("price", grid))
    assert IND._tested(ind, "a")[0] == [] and IND._tested(ind, "a")[0] == []
    assert counted == ["tmp_ok"]
    IND._tested(ind, "b")                                                       # its own code changed
    assert len(counted) == 2
    monkeypatch.setattr(PC, "machinery", lambda: {"other": 1})
    IND._tested(ind, "b")                                                       # the shared code changed
    assert len(counted) == 3


def test_a_failure_is_never_remembered(counted):
    peek = IND.Indicator("tmp_bad", "bad", compute=lambda feed, grid, p: grid * 0 + len(feed.trades))          # counts rows after the clock
    for _ in range(2):
        fails, _info = IND._tested(peek, "a")
        assert fails and "LOOK-AHEAD" in fails[0]
    assert len(counted) == 2


def test_snapshot_does_not_wait_for_a_load_in_another_thread():
    import threading
    import time
    IND.all_indicators()
    held, done = threading.Event(), threading.Event()

    def hold():
        with IND._lock:
            held.set(); done.wait(10)
    th = threading.Thread(target=hold); th.start(); held.wait(5)
    try:
        t = time.perf_counter(); s = IND.snapshot(); v = IND.get("vwap")
        assert time.perf_counter() - t < 2 and s["loading"] and v is not None and "vwap" in {i.id for i in s["indicators"]}
    finally:
        done.set(); th.join()
    assert IND.snapshot()["loading"] is False


def test_the_runs_list_follows_the_files(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DIR", tmp_path)

    def write(rh, mean):
        (tmp_path / rh).mkdir(exist_ok=True)
        (tmp_path / rh / "config.json").write_text(json.dumps({"strategy": "s", "created": 1}))
        (tmp_path / rh / "summary.json").write_text(json.dumps({"n": 3, "net_bp": {"mean": mean}}))
    write("aa", 1.0)
    assert [(r["hash"], r["mean_net_bp"]) for r in store.listing()] == [("aa", 1.0)]
    write("aa", 22.5); write("bb", 3.0)
    assert {r["hash"]: r["mean_net_bp"] for r in store.listing()} == {"aa": 22.5, "bb": 3.0}
    monkeypatch.setitem(store._HEADS, "dir", None)                              # a new process reads the saved list
    monkeypatch.setattr(store, "_head", lambda p: pytest.fail("re-read an unchanged run"))
    assert len(store.listing()) == 2
    import shutil
    shutil.rmtree(tmp_path / "bb")
    assert [r["hash"] for r in store.listing()] == ["aa"]


def test_the_server_prepares_the_strategies_after_the_indicators(monkeypatch):
    from Terminal.replay_terminal import backtest as BT
    order = []
    monkeypatch.setattr(PC, "ENABLED", False)
    monkeypatch.setattr(IND, "refresh", lambda: order.append("indicators"))
    monkeypatch.setattr(BT, "refresh", lambda: order.append("strategies"))
    PC.load_for_server()
    assert order == ["indicators", "strategies"]
