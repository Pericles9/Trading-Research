"""One made-up day through the runner and the evening check: clean when untouched, also after a trip through the folder; each planted error found under its own name; the broker's report judged on its own."""
import importlib.util
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pytest

from Terminal.replay_terminal.live import evening as E
from Terminal.replay_terminal.live import squeeze_score as Q
from Terminal.replay_terminal.live.orders import CLOSE, FLAT
from Terminal.replay_terminal.live.runner import play

MIN = 60_000.0
MODEL = Q.Model()
MODEL.cut = 0.0                                                # everything scored joins
SLOW = {t: Q.SlowInputs(1.5, 5e6, 6e5, 3e3, 1e6, 1, 0, False, 4, 0.0) for t in ("AAA", "BBB")}


def _tape(breaks):
    """3.00 from 04:00 and, when it breaks, 3.10 from 10:40, 3.60 from 11:40, 2.60 from 12:40."""
    t = np.arange(0, CLOSE, 5_000.0) + 1_000.0
    m = t // MIN
    p = np.where(m >= 520, 2.60, np.where(m >= 460, 3.60, np.where(m >= 400, 3.10, 3.00))) if breaks else np.full(len(t), 3.0)
    one = np.full(len(t), 100.0)
    return (t, p, np.full(len(t), 1_000.0)), (t, p - 0.005, p + 0.005, one, one)


TAPES = {"AAA": _tape(True), "BBB": _tape(False)}


@pytest.fixture(scope="module")
def day():
    j, b = play(SLOW, TAPES, {}, model=MODEL)
    return j, b.statement()


def test_the_day_buys_once_and_sells_on_the_trail(day):
    t = E.trades_of(day[1])
    assert set(t) == {"AAA"} and len(t["AAA"]) == 1
    x = t["AAA"][0]
    assert x["t_in"] == 401 * MIN + 1_000 and x["bought"] == x["sold"] == int(2000 // 3.105) and x["left"] == 0 and 520 * MIN < x["t_out"] < 520 * MIN + 3_000


def test_an_untouched_day_is_clean_also_from_the_folder(day, tmp_path):
    out, n = E.check(SLOW, TAPES, {}, *day, model=MODEL)
    assert out == [] and n["scored"] == n["same_list"] == n["joins"] == n["same_minute"] == 2 and n["trades"] == 1 and n["slip_bp"] == [pytest.approx(0)]
    E.save_day(tmp_path / "d", dict(day="d", as_of="d", stocks={t: asdict(s) for t, s in SLOW.items()}, problems={}), TAPES, {"AAA": [(1.0, 2.0, 1.0)]}, *day)
    slow, tapes, halts, j, s = E.load_day(tmp_path / "d")
    assert slow == SLOW and halts == {"AAA": [(1.0, 2.0, 1.0)]} and all(np.array_equal(a, b) for t in TAPES for x, y in zip(TAPES[t], tapes[t]) for a, b in zip(x, y))
    assert E.check(slow, tapes, {}, j, s, model=MODEL)[0] == []
    with pytest.raises(FileExistsError):
        E.save_day(tmp_path / "d", {}, {}, {}, [], [])         # a recorded day is never written over


def test_each_planted_error_is_found_under_its_own_name(day):
    p = Path(__file__).resolve().parents[3] / "research/squeeze_live/evening_check.py"
    import sys
    sys.path.insert(0, str(p.parent))
    try:
        spec = importlib.util.spec_from_file_location("evening_check", p)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
    finally:
        sys.path.remove(str(p.parent))
    planted = m.errors(*day)
    assert len(planted) == 10
    for kind, (j, s) in planted.items():
        assert kind in {x["kind"] for x in E.compare(j, s, *day)[0]}, kind


def test_other_inputs_and_an_unfinished_day_are_found(day):
    j = [x for x in day[0] if x["what"] != "scored"]
    k = {x["kind"] for x in E.check(SLOW, TAPES, {}, j, day[1], inputs={"model": ("a", "b"), "list": ("x", "x")}, model=MODEL)[0]}
    assert {"inputs", "not finished"} <= k


def test_a_missed_buy_says_why(day):
    j = [x for x in day[0] if x["what"] in ("joined", "scored")] + [dict(now=401 * MIN + 500, what="buy not sent", ticker="AAA", why="no data")]
    out = [x for x in E.compare(j, [], *day)[0] if x["kind"] == "buy missed"]
    assert len(out) == 1 and "no data" in out[0]["text"]


def test_a_halt_message_does_not_disturb_the_clock():
    j, b = play(SLOW, TAPES, {"BBB": [(500 * MIN + 123.4, 505 * MIN + 77.7, 500 * MIN + 123.4)]}, model=MODEL, stops_awake=False)
    assert E.trades_of(b.statement())["AAA"][0]["sold"] and all(x["now"] % 500 == 0 for x in j if x["what"] == "signal")


def test_held_into_a_halted_close():
    j, b = play(SLOW, TAPES, {"AAA": [(450 * MIN, CLOSE + 1.0, 450 * MIN)]}, model=MODEL)
    out, _ = E.compare(j, b.statement(), j, b.statement(), {"AAA": [(450 * MIN, CLOSE + 1.0, 450 * MIN)]})
    assert any(x["kind"] == "held after the close" and "halted" in x["text"] for x in out) and FLAT < CLOSE
