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


@pytest.mark.parametrize("tk,date", [("ABOS", "2023-05-05"), ("AMC", "2023-07-24"), ("CYCN", "2024-07-17")])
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
    t = time.perf_counter(); DayStore(folders, cache_dir=str(tmp_path)).get("AMC", "2024-05-14"); cold = time.perf_counter() - t
    t = time.perf_counter(); d = DayStore(folders, cache_dir=str(tmp_path)).get("AMC", "2024-05-14"); warm = time.perf_counter() - t
    print(f"AMC source {cold:.2f}s, cache {warm:.2f}s")
    assert d.meta.get("from_cache") and d.trades.n >= 300_000
    assert warm < cold


# ---------------------------------------------------------------- the source folder is gone (2020-2022 are no longer in data/filtered): the processed copy is the only one left
class _Gone:
    """A folder index that knows no folder at all."""
    by_ticker: dict = {}

    def pick(self, *a, **k):
        return None


def _files(d):
    return {p.name: (p.stat().st_size, p.stat().st_mtime_ns) for p in d.iterdir()}


def test_a_cached_day_survives_the_loss_of_its_source(tmp_path, folders):
    a = DayStore(folders, cache_dir=str(tmp_path)).get("ABOS", "2023-05-05")
    before = _files(tmp_path / "2023-05-05")
    st = DayStore(_Gone(), cache_dir=str(tmp_path))
    b = st.get("ABOS", "2023-05-05")
    assert b.meta["source_missing"] and b.trades.n == a.trades.n and np.array_equal(a.trades.cols["price"], b.trades.cols["price"]) and b.quotes.n == a.quotes.n
    assert _files(tmp_path / "2023-05-05") == before                          # nothing was rewritten
    assert st.has_ticks("ABOS", "2023-05-05") and not st.has_ticks("ABOS", "2023-05-08")
    n, first, last = st.cached_span("ABOS", "2023-05-05")
    assert (n, first, last) == (a.trades.n, int(a.trades.cols["ts"][0]), int(a.trades.cols["ts"][-1]))


def test_a_header_blanked_by_the_old_bug_is_read_back_from_the_data_files(tmp_path, folders):
    a = DayStore(folders, cache_dir=str(tmp_path)).get("ABOS", "2023-05-05")
    mp = tmp_path / "2023-05-05" / "ABOS_meta.json"
    m = json.loads(mp.read_text())
    m["sig"] = {"v": m["sig"]["v"], "trades": {"folder": None, "files": []}, "quotes": {"folder": None, "files": []}}
    m["sides"] = {s: {"empty": True, "source": "", "n_outside": 0, "spill": {}} for s in ("trades", "quotes")}
    mp.write_text(json.dumps(m))
    before = _files(tmp_path / "2023-05-05")
    b = DayStore(_Gone(), cache_dir=str(tmp_path)).get("ABOS", "2023-05-05")
    assert b.meta["salvaged"] and b.meta["trades"]["n"] == a.trades.n
    for k in a.trades.cols:
        if k not in ("side", "qage"):
            assert np.array_equal(a.trades.cols[k], b.trades.cols[k]), k
    assert _files(tmp_path / "2023-05-05") == before


def test_a_day_with_no_source_and_no_copy_is_empty_and_leaves_no_file(tmp_path):
    d = DayStore(_Gone(), cache_dir=str(tmp_path)).get("ABOS", "2023-05-05")
    assert d.trades.n == 0 and not list(tmp_path.rglob("*"))
