"""feed.mbo (indicators/_mbo.py): the per-second Nasdaq book agrees with mbo_store.py's independent rebuild, and the feed's cut never shows a row stamped after the clock."""
import numpy as np
import pandas as pd
import pytest

from Terminal.replay_terminal.indicators import _mbo as MB

TK, DATE = "CPSS", "2020-04-16"


@pytest.mark.skipif(not MB.available(TK, DATE), reason="MBO file not bought")
def test_best_bid_and_ask_match_the_independent_rebuild_at_every_second():
    from Terminal.replay_terminal import mbo_store as MS
    r = MB.build_day(TK, DATE)
    d = MS.read_mbo_csv(MB.raw_path(TK, DATE))
    tr = MS.build_track(d["action"], d["side"], d["price"], d["size"], d["order_id"], d["ts_event"])
    t0 = pd.Timestamp(f"{DATE} 04:00", tz="America/New_York").value
    tt = (np.asarray(tr["t_ns"], float) - t0) / 1e6
    j = np.searchsorted(tt, r["t"], "right") - 1
    ok = (j >= 0) & np.isfinite(r["bid1"]) & np.isfinite(r["ask1"])
    assert ok.sum() > 1000
    assert np.allclose(np.asarray(tr["bid"], float)[j[ok]], r["bid1"][ok], atol=1e-4)
    assert np.allclose(np.asarray(tr["ask"], float)[j[ok]], r["ask1"][ok], atol=1e-4)
    assert np.all(r["t"] % 1000 == 0) and np.all(np.diff(r["t"]) > 0)


def test_the_feed_cut_shows_only_rows_stamped_at_or_before_the_clock_minus_the_lag():
    from Terminal.replay_terminal.indicators._selftest import synthetic
    src = synthetic()
    full = src.feed(None, 500.0).mbo
    clock = float(np.median(full.t))
    cut = src.feed(clock, 500.0).mbo
    assert cut.t.size and cut.t.max() <= clock
    g = np.array([clock - 60_000.0, clock])
    assert np.allclose(cut.last("db2", g), full.last("db2", g), equal_nan=True)
