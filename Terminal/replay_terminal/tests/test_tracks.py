"""Per-second tracks must equal a brute-force read of the day store, be cached invisibly, and never include a print from
after the end of the second they are read at. Since v4 they also carry the PRIOR session from its regular close at negative
seconds (16:00 yesterday = -14400); that prefix must equal a brute-force read of the prior day, and the event-day part must equal
the event day once the prefix totals are taken off."""
import time

import numpy as np
import pytest

from Terminal.replay_terminal.day_store import NS, FolderIndex, session_window
from Terminal.replay_terminal.meta import prior_session, rth_bounds
from Terminal.replay_terminal.tracks import TrackBuilder


@pytest.fixture(scope="module")
def folders():
    return FolderIndex()


@pytest.mark.parametrize("tk,date", [("ABOS", "2023-05-05"), ("DRUG", "2021-11-15"), ("GME", "2021-01-28")])
def test_track_matches_brute_force(tmp_path, store, folders, tk, date):
    tr = TrackBuilder(folders, cache_dir=tmp_path).get(tk, date)
    d = store.get(tk, date); ts, px, sz = d.trades.cols["ts"], d.trades.cols["price"], d.trades.cols["size"]
    cum = np.cumsum(sz.astype(np.float64)); dcum = np.cumsum(px.astype(np.float64) * sz.astype(np.float64))
    assert tr is not None and tr["price"].dtype == np.float32
    ds0 = tr["ds0"]; assert ds0 == int((ts[0] - d.t0400) // NS)                         # first second of the event day's own prints
    kd = ds0 - tr["s0"]                                                                  # index of that second
    base_v = float(tr["vol"][kd - 1]) if kd > 0 else 0.0                                  # prefix totals (prior session after its close)
    base_d = float(tr["dol"][kd - 1]) if kd > 0 else 0.0
    base_c = int(tr["cnt"][kd - 1]) if kd > 0 else 0
    n = len(tr["price"]); rng = np.random.default_rng(7)
    for k in rng.integers(kd, n, 400):
        s = tr["s0"] + int(k)
        end = d.t0400 + (s + 1) * NS                               # last print strictly before the end of second s
        j = int(np.searchsorted(ts, end, "left")) - 1
        assert j >= 0
        assert tr["price"][k] == pytest.approx(px[j], rel=1e-6) and tr["vol"][k] - base_v == pytest.approx(cum[j], rel=1e-5, abs=1), (tk, s)
        assert tr["dol"][k] - base_d == pytest.approx(dcum[j], rel=1e-9, abs=1e-6)
        assert int(tr["cnt"][k]) - base_c == j + 1
    assert tr["vol"][-1] - base_v == pytest.approx(cum[-1], rel=1e-5) and int(tr["cnt"][-1]) - base_c == d.trades.n
    assert (np.diff(tr["vol"]) >= 0).all() and (np.diff(tr["dol"]) >= 0).all() and (np.diff(tr["cnt"].astype(np.int64)) >= 0).all()
    assert tr["dol"].dtype == np.float64 and tr["cnt"].dtype == np.uint32


@pytest.mark.parametrize("tk,date", [("ABOS", "2023-05-05"), ("GME", "2021-01-28"), ("DRMA", "2022-12-30")])
def test_prefix_is_the_prior_session_after_its_regular_close(tmp_path, store, folders, tk, date):
    tr = TrackBuilder(folders, cache_dir=tmp_path).get(tk, date)
    prior = prior_session(date); close = rth_bounds(prior)[1]; p2000 = session_window(prior)[3]
    pd_ = store.get(tk, prior); ts, px, sz = pd_.trades.cols["ts"], pd_.trades.cols["price"], pd_.trades.cols["size"]
    m = (ts >= close) & (ts < p2000)
    if not m.any():
        assert tr["s0"] >= 0
        return
    tsm, pxm, szm = ts[m], px[m], sz[m].astype(np.float64)
    assert tr["s0"] == int((tsm[0] - p2000) // NS) and tr["s0"] >= -(p2000 - close) // NS        # 16:00 yesterday = -14400 at the earliest
    kd = tr["ds0"] - tr["s0"]
    for k in range(0, kd, max(1, kd // 300)):
        s = tr["s0"] + k
        j = int(np.searchsorted(tsm, p2000 + (s + 1) * NS, "left")) - 1
        assert tr["price"][k] == pytest.approx(pxm[j], rel=1e-6) and tr["vol"][k] == pytest.approx(szm[: j + 1].sum(), rel=1e-5) and int(tr["cnt"][k]) == j + 1, (tk, s)
    assert int(tr["cnt"][kd - 1]) == int(m.sum())                                    # every prior print after the close, none before it


def test_cache_roundtrip_and_speed(tmp_path, folders):
    b = TrackBuilder(folders, cache_dir=tmp_path)
    t = time.perf_counter(); a = b.get("GME", "2021-01-28"); cold = time.perf_counter() - t
    t = time.perf_counter(); c = TrackBuilder(folders, cache_dir=tmp_path).get("GME", "2021-01-28"); warm = time.perf_counter() - t
    print(f"GME track source {cold:.2f}s, cache {warm*1000:.1f} ms, {a['price'].nbytes / 1e3:.0f} kB")
    assert a["s0"] == c["s0"] and a["ds0"] == c["ds0"] and np.array_equal(a["price"], c["price"], equal_nan=True) and np.array_equal(a["vol"], c["vol"])
    assert warm < cold


def test_missing_ticker_is_none(tmp_path, folders):
    assert TrackBuilder(folders, cache_dir=tmp_path).get("ZZZZZ", "2023-05-05") is None
