"""Acceptance test 3 (PLAN_chart_engine.md): dedupe + repair union, against DuckDB as an independent oracle."""
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from Terminal.replay_terminal import config as C
from Terminal.replay_terminal.day_store import _read_side, session_window

CASES = [("CYCN", "2024-07-17"), ("ABOS", "2023-05-05"), ("GME", "2021-01-28"), ("AMC", "2021-06-02")]


def oracle(duck, tab, tk, date):
    lo, hi, t0400, t2000 = session_window(date)
    # restrict to ONE folder (event_date = date) so overlapping copies are not double counted
    return duck.execute(f"select count(*) from {tab} where ticker='{tk}' and event_date='{date}' "
                        f"and sip_timestamp between {t0400} and {t2000}").fetchone()[0]


@pytest.mark.parametrize("tk,date", CASES)
def test_counts_match_duckdb(store, duck, tk, date):
    d = store.get(tk, date)
    assert d.trades.n == oracle(duck, "filtered_trades", tk, date)
    assert d.quotes.n == oracle(duck, "filtered_quotes", tk, date)


def test_gme_is_deduped_not_summed(store):
    assert store.get("GME", "2021-01-28").trades.n == 2_097_757      # DuckDB over all folders returns 8,791,027


def test_sorted_and_in_window(store):
    for tk, date in CASES:
        d = store.get(tk, date)
        ts = d.trades.cols["ts"]
        assert (np.diff(ts) >= 0).all()
        assert ts[0] >= d.t0400 and ts[-1] <= d.t2000


def test_repair_rows_are_included(store, duck):
    # DRUG_2021-11-15 has trades_repair_1c.parquet (346 rows); DuckDB holds main + repair.
    d = store.get("DRUG", "2021-11-15")
    assert "trades_repair_1c.parquet" in d.meta["trades"]["files"]
    assert d.trades.n == oracle(duck, "filtered_trades", "DRUG", "2021-11-15")


def test_row_cap_flag(store):
    assert store.get("AMC", "2021-06-02").meta["trades"]["possible_row_cap"] is True    # exactly 3,600,000
    assert store.get("ABOS", "2023-05-05").meta["trades"]["possible_row_cap"] is False


def test_conditions_decoded(store):
    d = store.get("ABOS", "2023-05-05")
    assert d.trades.cols["cond"].dtype == np.uint64
    assert (d.trades.cols["cond"] != 0).any()


def test_degenerate_folder_does_not_crash(store):
    d = store.get("CAPS", "2022-04-08")          # 1-trade, trades-only, reduced columns
    assert d.trades.n == 1 and d.quotes.n == 0


def test_repair_file_with_a_different_size_type_loads(tmp_path, monkeypatch):
    """NCMI 2023-04-12: trades.parquet stores size as double, the repair file as int64."""
    d = tmp_path / "X"
    d.mkdir()
    for fn, ts, size in (("trades.parquet", 1, pa.array([100.0])), ("trades_repair_1c.parquet", 2, pa.array([7]))):
        pq.write_table(pa.table({"sip_timestamp": [ts], "size": size}), d / fn)
    monkeypatch.setattr(C, "FILTERED_DIR", str(tmp_path))
    t, used = _read_side("X", "trades", ["sip_timestamp", "size"], 0, 10)
    assert len(used) == 2 and t["size"].to_pylist() == [100.0, 7.0]


def test_repair_file_with_a_float_timestamp_loads(tmp_path, monkeypatch):
    """MKZR 2024-11-11: participant_timestamp is double in one file, int64 in the other (ns values do not fit a double)."""
    d = tmp_path / "X"
    d.mkdir()
    ns = 1_731_372_537_160_000_000
    for fn, ts, pts in (("trades.parquet", 1, pa.array([float(ns)])), ("trades_repair_1c.parquet", 2, pa.array([ns + 1]))):
        pq.write_table(pa.table({"sip_timestamp": [ts], "participant_timestamp": pts}), d / fn)
    monkeypatch.setattr(C, "FILTERED_DIR", str(tmp_path))
    t, _ = _read_side("X", "trades", ["sip_timestamp", "participant_timestamp"], 0, 10)
    assert t["participant_timestamp"].to_pylist() == [ns, ns + 1]
