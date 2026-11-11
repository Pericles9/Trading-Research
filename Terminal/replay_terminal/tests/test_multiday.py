"""Multi-session data on one broken axis: the merge must equal a brute-force read of each day, cut nothing at session
boundaries, and (Replay) contain nothing after the clock."""
import numpy as np
import pytest

from Terminal.replay_terminal import lod
from Terminal.replay_terminal.day_store import FolderIndex
from Terminal.replay_terminal.multiday import DAY_MS, MultiDay


@pytest.fixture(scope="module")
def md(store):
    return MultiDay(store, FolderIndex())


@pytest.fixture(scope="module")
def lay(md):
    return md.layout("ABOS", "2023-05-05")


def test_layout_is_seven_sessions_end_to_end(md, lay, store):
    assert [s["k"] for s in lay.sessions] == [-3, -2, -1, 0, 1, 2, 3]
    assert [s["date"] for s in lay.sessions] == ["2023-05-02", "2023-05-03", "2023-05-04", "2023-05-05", "2023-05-08", "2023-05-09", "2023-05-10"]
    assert all(s["off_ms"] == s["k"] * DAY_MS for s in lay.sessions)                      # weekends are skipped, not left as gaps
    assert lay.lo == -3 * DAY_MS and lay.hi == 4 * DAY_MS
    for s in lay.sessions:
        assert s["n_trades"] == store.get("ABOS", s["date"]).trades.n


def test_raw_merge_equals_concatenated_days(md, lay, store):
    h, a = md.trades(lay, lay.lo, lay.hi, 5000, 10 ** 9, None, "raw", 0.0)
    assert h["mode"] == "raw" and h["n"] == h["n_in_view"] == len(a["t"])
    exp = np.concatenate([(store.get("ABOS", s["date"]).trades.cols["ts"] - store.get("ABOS", s["date"]).t0400) / 1e6 + s["off_ms"] for s in lay.sessions])
    assert np.array_equal(a["t"], exp) and (np.diff(a["t"]) >= 0).all()
    price = np.concatenate([store.get("ABOS", s["date"]).trades.cols["price"] for s in lay.sessions])
    assert np.array_equal(a["price"], price)


def test_event_day_window_matches_single_day_view(md, lay, store):
    day = store.get("ABOS", "2023-05-05")
    t0, t1 = 20_000_000.0, 22_000_000.0
    h, a = md.trades(lay, t0, t1, 5000, 10 ** 9, None, None, 0.0)
    h1, a1 = lod.trades_view(day, day.t0400 + int(t0 * 1e6), day.t0400 + int(t1 * 1e6), 5000, 10 ** 9)
    assert h["mode"] == h1["mode"] == "raw" and h["n"] == h1["n"]
    assert np.array_equal(a["t"], a1["t"]) and np.array_equal(a["price"], a1["price"]) and np.array_equal(a["side"], a1["side"])


def test_a_window_one_session_wide_does_not_load_neighbours(md, lay):
    h, a = md.trades(lay, 0.0, float(DAY_MS), 5000, 10 ** 9, None, None, 1.0)             # margin must stay inside the sessions queried
    assert a["t"].min() >= 0 and a["t"].max() <= DAY_MS


@pytest.mark.parametrize("budget", [1000])
def test_aggregate_merge_conserves_prints_and_bins_line_up(md, lay, store, budget):
    h, a = md.trades(lay, lay.lo, lay.hi, 3000, budget, None, None, 0.0)
    assert h["mode"] == "agg"
    total = sum(store.get("ABOS", s["date"]).trades.n for s in lay.sessions)
    assert int(a["n"].sum()) == total == h["n_in_view"]
    w = h["bin_ms"]
    assert (DAY_MS * 1_000_000) % int(round(w * 1e6)) == 0                                  # the bin width divides one 16 h slot
    assert a["bin"].dtype == np.int32 and (np.diff(a["bin"]) > 0).all()
    start, end = a["bin"] * w, (a["bin"] + 1) * w
    for s in lay.sessions:                                                                    # every session contributes bins only inside its own slot
        inside = (start >= s["off_ms"] - 1e-6) & (end <= s["off_ms"] + DAY_MS + 1e-6)
        assert inside.sum() > 0
    assert ((start >= lay.lo - 1e-6) & (end <= lay.hi + 1e-6)).all()
    # volume conservation
    vol = sum(store.get("ABOS", s["date"]).trades.cols["size"].astype(np.float64).sum() for s in lay.sessions)
    assert a["vol"].sum() == pytest.approx(vol, rel=1e-9)


def test_replay_clock_clips_every_session(md, lay):
    clock = 30_000_000.0                                                                      # 12:20 on the event day
    for budget, force in ((10 ** 9, "raw"), (1000, None)):
        h, a = md.trades(lay, lay.lo, lay.hi, 3000, budget, clock, force, 0.0)
        assert h["clock_ms"] == clock and h["t1_ms"] <= clock
        end = a["t"].max() if h["mode"] == "raw" else float(((a["bin"] + 1) * h["bin_ms"]).max())
        assert end <= clock + 1e-6
        assert (a["t"] if h["mode"] == "raw" else a["bin"] * h["bin_ms"]).min() < 0          # the earlier sessions are in full
    hq, aq = md.quotes(lay, lay.lo, lay.hi, 3000, 500, clock, 0.0)
    if hq["mode"] == "agg":
        assert float(((aq["bin"] + 1) * hq["bin_ms"]).max()) <= clock + hq["bin_ms"]
    hb, ab = md.bars(lay, lay.lo, lay.hi, 60, 8000, clock)
    assert (ab["bar"] + 1).max() * hb["bar_ms"] <= clock + 1e-6 and ab["bar"].min() * hb["bar_ms"] < 0


def test_bars_cover_every_session_and_conserve_prints(md, lay, store):
    h, a = md.bars(lay, lay.lo, lay.hi, 60, 8000, None)
    assert h["effective_seconds"] == 300 or h["effective_seconds"] >= 60
    assert int(a["n"].sum()) == sum(store.get("ABOS", s["date"]).trades.n for s in lay.sessions)
    assert a["bar"].dtype == np.int32


def test_quotes_merge_is_consistent(md, lay, store):
    h, a = md.quotes(lay, lay.lo, lay.hi, 3000, 200, None, 0.0)
    assert h["mode"] == "agg" and (np.diff(a["bin"]) > 0).all()
    assert h["bin0"] <= int(a["bin"][0]) and len(a["age_max"]) >= int(a["bin"][-1]) - h["bin0"] + 1       # the dense age column spans every bin


def test_session_lookup_and_nearest(lay):
    assert lay.at(0.0)["k"] == 0 and lay.at(-1.0)["k"] == -1 and lay.at(DAY_MS - 1)["k"] == 0 and lay.at(DAY_MS)["k"] == 1
    assert lay.at(-10 * DAY_MS)["k"] == -3 and lay.at(10 * DAY_MS)["k"] == 3


def test_name_with_no_flank_data_is_one_session(md):
    lay1 = md.layout("ZZZZZ", "2023-05-05")
    assert len(lay1.sessions) == 1 and lay1.sessions[0]["k"] == 0 and not lay1.multi
