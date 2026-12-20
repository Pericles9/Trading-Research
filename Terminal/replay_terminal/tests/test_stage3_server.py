"""Stage 3 server pieces: calendar split, minute-bar price at the clock (vs ticks), readable fundamentals, layout storage."""
import numpy as np
import pytest

from Terminal.replay_terminal import dayinfo
from Terminal.replay_terminal.meta import Catalog


@pytest.fixture(scope="module")
def cat():
    return Catalog()


def test_calendar_splits_in_and_out_of_scope(cat):
    rows = cat.calendar(False, in_scope_only=False)
    assert rows and all(r["d"] < "2025-01-01" for r in rows)                    # sealed year hidden by default
    d = cat.visible(False)
    assert sum(r["n_in"] for r in rows) == int(d.in_scope.sum())
    assert sum(r["n_out"] for r in rows) == int((~d.in_scope).sum())
    assert all(r["n"] == r["n_in"] + r["n_out"] for r in rows)
    assert all(sum(r["seg"].values()) == r["n_in"] for r in rows)
    ins = cat.calendar(False, in_scope_only=True)
    assert all(r["n"] == r["n_in"] for r in ins)
    sealed_on = cat.calendar(True, in_scope_only=True)
    assert max(r["d"] for r in sealed_on) >= "2025-01-01"


def test_minute_bar_move_matches_ticks(cat, store):
    mb = dayinfo.MinuteBars()
    date, tk = "2023-05-05", "ABOS"
    ev = cat.event(tk, date)
    clock_ms = (11 * 3600 - 4 * 3600) * 1000 + 17_500                          # 11:00:17.5 ET
    res = mb.moves(date, clock_ms, {tk: ev["prior_close_exact"]})[tk]
    d = store.get(tk, date)
    minute_end_ns = d.t0400 + int((res["minute"] + 1) * 60 * 1e9) - 1
    k = int(np.searchsorted(d.trades.cols["ts"], minute_end_ns, "right")) - 1
    assert abs(res["price"] - d.trades.cols["price"][k]) < 1e-9                  # last price of that minute == last tick price
    assert abs(res["pct"] - (res["price"] / ev["prior_close_exact"] - 1) * 100) < 1e-9
    assert res["minute"] == int(clock_ms // 60000)


def test_moves_before_first_bar_is_none(cat):
    mb = dayinfo.MinuteBars()
    r = mb.moves("2023-05-05", 0.0, {"ABOS": 4.05})["ABOS"]
    assert r["price"] is None and r["pct"] is None


def test_readable_fundamentals_carries_caveats(cat):
    f = cat.fundamentals("ABOS", "2023-05-05")
    card = dayinfo.readable_fundamentals(f, "2023-05-05")
    assert card["short_interest"]["caveat"] and card["shares_outstanding"]["caveat"] and card["last_filing"]["caveat"]
    assert card["last_filing"]["form"] == "DEFA14A" and card["last_filing"]["accepted"].endswith("ET")
    assert dayinfo.readable_fundamentals(None, "2023-05-05") is None


def test_layout_storage_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(dayinfo, "LAYOUT_DIR", tmp_path)
    assert dayinfo.list_layouts() == {"names": [], "default": None}
    dayinfo.write_layout("My layout", {"dock": {"a": 1}, "panels": []})
    dayinfo.write_layout("second", {"x": 2})
    assert dayinfo.list_layouts()["names"] == ["My layout", "second"]
    assert dayinfo.read_layout("My layout") == {"dock": {"a": 1}, "panels": []}
    dayinfo.set_default_layout("second")
    assert dayinfo.list_layouts()["default"] == "second"
    assert dayinfo.delete_layout("second") and dayinfo.list_layouts()["default"] is None   # deleting the default clears it
    assert not dayinfo.delete_layout("nope")


@pytest.mark.parametrize("bad", ["", "../x", "a/b", "_default", ".hidden", "x" * 61])
def test_layout_names_cannot_escape_or_collide(bad):
    assert not dayinfo.valid_layout_name(bad)


def test_moves_completed_only_never_includes_the_minute_in_progress(cat):
    mb = dayinfo.MinuteBars()
    clock_ms = (11 * 3600 - 4 * 3600) * 1000 + 17_500                          # 11:00:17.5 ET -> minute 420 is in progress
    live = mb.moves("2023-05-05", clock_ms, {"ABOS": 4.05})["ABOS"]
    safe = mb.moves("2023-05-05", clock_ms, {"ABOS": 4.05}, completed_only=True)["ABOS"]
    assert live["minute"] == 420 and safe["minute"] < 420                       # strictly before the minute the clock is in
