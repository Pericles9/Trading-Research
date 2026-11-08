"""Per-second tracks must equal a brute-force read of the day store, be cached invisibly, and never include a print from
after the end of the second they are read at."""
import time

import numpy as np
import pytest

from apps.replay_terminal.day_store import NS, FolderIndex
from apps.replay_terminal.tracks import TrackBuilder


@pytest.fixture(scope="module")
def folders():
    return FolderIndex()


@pytest.mark.parametrize("tk,date", [("ABOS", "2023-05-05"), ("DRUG", "2021-11-15"), ("GME", "2021-01-28")])
def test_track_matches_brute_force(tmp_path, store, folders, tk, date):
    tr = TrackBuilder(folders, cache_dir=tmp_path).get(tk, date)
    d = store.get(tk, date); ts, px, sz = d.trades.cols["ts"], d.trades.cols["price"], d.trades.cols["size"]
    cum = np.cumsum(sz.astype(np.float64))
    assert tr is not None and tr["price"].dtype == np.float32
    n = len(tr["price"]); rng = np.random.default_rng(7)
    for k in rng.integers(0, n, 400):
        s = tr["s0"] + int(k)
        end = d.t0400 + (s + 1) * NS                               # last print strictly before the end of second s
        j = int(np.searchsorted(ts, end, "left")) - 1
        assert j >= 0
        assert tr["price"][k] == pytest.approx(px[j], rel=1e-6) and tr["vol"][k] == pytest.approx(cum[j], rel=1e-6), (tk, s)
    # first print second and the total
    assert tr["s0"] == int((ts[0] - d.t0400) // NS) and tr["vol"][-1] == pytest.approx(cum[-1], rel=1e-6)
    assert (np.diff(tr["vol"]) >= 0).all()
    dcum = np.cumsum(px.astype(np.float64) * sz.astype(np.float64))      # dollar volume
    assert tr["dol"].dtype == np.float64 and (np.diff(tr["dol"]) >= 0).all() and tr["dol"][-1] == pytest.approx(dcum[-1], rel=1e-9)
    for k in rng.integers(0, n, 100):
        j = int(np.searchsorted(ts, d.t0400 + (tr["s0"] + int(k) + 1) * NS, "left")) - 1
        assert tr["dol"][k] == pytest.approx(dcum[j], rel=1e-9)
    assert tr["cnt"].dtype == np.uint32 and int(tr["cnt"][-1]) == d.trades.n and (np.diff(tr["cnt"].astype(np.int64)) >= 0).all()
    for k in rng.integers(0, n, 100):                               # cumulative print count == prints before the end of that second
        end = d.t0400 + (tr["s0"] + int(k) + 1) * NS
        assert int(tr["cnt"][k]) == int(np.searchsorted(ts, end, "left"))


def test_cache_roundtrip_and_speed(tmp_path, folders):
    b = TrackBuilder(folders, cache_dir=tmp_path)
    t = time.perf_counter(); a = b.get("GME", "2021-01-28"); cold = time.perf_counter() - t
    t = time.perf_counter(); c = TrackBuilder(folders, cache_dir=tmp_path).get("GME", "2021-01-28"); warm = time.perf_counter() - t
    print(f"GME track source {cold:.2f}s, cache {warm*1000:.1f} ms, {a['price'].nbytes / 1e3:.0f} kB")
    assert a["s0"] == c["s0"] and np.array_equal(a["price"], c["price"], equal_nan=True) and np.array_equal(a["vol"], c["vol"])
    assert warm < cold


def test_missing_ticker_is_none(tmp_path, folders):
    assert TrackBuilder(folders, cache_dir=tmp_path).get("ZZZZZ", "2023-05-05") is None
