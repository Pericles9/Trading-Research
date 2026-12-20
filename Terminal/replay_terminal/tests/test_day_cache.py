"""The processed-day disk cache must be invisible: identical arrays and meta, and never trusted when the source changed."""
import json
import os
import time

import numpy as np
import pytest

from Terminal.replay_terminal.day_store import DayStore, FolderIndex


@pytest.fixture(scope="module")
def folders():
    return FolderIndex()


@pytest.mark.parametrize("tk,date", [("ABOS", "2023-05-05"), ("DRUG", "2021-11-15"), ("CAPS", "2022-04-08")])
def test_cache_roundtrip_is_identical(tmp_path, folders, tk, date):
    a = DayStore(folders, cache_dir=str(tmp_path)).get(tk, date)              # source load, writes the cache
    assert not a.meta.get("from_cache")
    b = DayStore(folders, cache_dir=str(tmp_path)).get(tk, date)              # fresh store: must come from disk
    assert b.meta.get("from_cache") is True
    for side in ("trades", "quotes"):
        sa, sb = getattr(a, side), getattr(b, side)
        assert sa.n == sb.n and sa.spill == sb.spill and sa.n_outside_window == sb.n_outside_window
        for k in sa.cols:
            if k in ("side", "qage"):
                continue
            assert np.array_equal(sa.cols[k], sb.cols[k]) and sa.cols[k].dtype == sb.cols[k].dtype, (side, k)
    ma, mb = dict(a.meta), dict(b.meta)
    mb.pop("from_cache")
    assert ma == mb


def test_stale_signature_is_not_trusted(tmp_path, folders):
    DayStore(folders, cache_dir=str(tmp_path)).get("ABOS", "2023-05-05")
    mp = tmp_path / "2023-05-05" / "ABOS_meta.json"
    m = json.loads(mp.read_text())
    m["sig"]["trades"]["files"][0][1] += 1                                    # pretend the source file changed size
    mp.write_text(json.dumps(m))
    d = DayStore(folders, cache_dir=str(tmp_path)).get("ABOS", "2023-05-05")
    assert not d.meta.get("from_cache")                                      # rebuilt from source


def test_cache_is_faster_on_a_big_day(tmp_path, folders):
    t = time.perf_counter(); DayStore(folders, cache_dir=str(tmp_path)).get("GME", "2021-01-28"); cold = time.perf_counter() - t
    t = time.perf_counter(); d = DayStore(folders, cache_dir=str(tmp_path)).get("GME", "2021-01-28"); warm = time.perf_counter() - t
    print(f"GME source {cold:.2f}s, cache {warm:.2f}s")
    assert d.meta.get("from_cache") and d.trades.n == 2_097_757
    assert warm < cold
