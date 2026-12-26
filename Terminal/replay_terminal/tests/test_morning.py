"""The morning step dates every figure by when it became public (made-up company files; no real data needed)."""
import json
import zipfile
from datetime import date, datetime

import numpy as np
import pytest

from Terminal.replay_terminal.live import morning as W

CIK = "77"
FILINGS = [("a1", "2024-02-01T21:00:00.000Z", "10-K", ""), ("a2", "2024-03-12T13:20:00.000Z", "8-K", "8.01"), ("a3", "2024-03-12T13:30:00.000Z", "424B5", "")]     # 09:20 and 09:30 New York


@pytest.fixture
def src(tmp_path):
    def put(sub, obj):
        p = tmp_path / sub / f"{int(CIK):010d}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(obj))
    put("sec/submissions", {"filings": {"recent": dict(zip(("accessionNumber", "acceptanceDateTime", "form", "items"), map(list, zip(*FILINGS))))}})
    put("sec/companyfacts", {"facts": {"dei": {"EntityCommonStockSharesOutstanding": {"units": {"shares": [
        {"end": "2024-01-30", "val": 9_000_000, "accn": "a1", "filed": "2024-02-01"}, {"end": "2024-03-08", "val": 12_000_000, "accn": "a3", "filed": "2024-03-12"},
        {"end": "2024-03-01", "val": 11_000_000, "accn": "zz", "filed": "2024-03-13"}]}}}}})
    put("short_interest", [{"settlement_date": "2024-02-15", "short_interest": 400_000}, {"settlement_date": "2024-02-29", "short_interest": 900_000}])
    put("splits", [{"execution_date": "2024-03-14", "split_from": 10, "split_to": 1}])
    (tmp_path / "fails").mkdir()
    for half, rows in (("202401b", "20240130|X|ABC|5|N|1\n20240131|X|ABC|700|N|1\n20240131|X|XYZ|9|N|1\n"), ("202402a", "20240215|X|XYZ|3|N|1\n")):
        with zipfile.ZipFile(tmp_path / "fails" / f"cnsfails{half}.zip", "w") as z:
            z.writestr("f.txt", "SETTLEMENT DATE|CUSIP|SYMBOL|QUANTITY (FAILS)|DESCRIPTION|PRICE\n" + rows)
    return W.Sources(tmp_path)


SES = [W.Session("2024-03-07", 1.0, 1.1, 0.9, 1000.0), W.Session("2024-03-08", 1.0, 1.2, 0.9, 2000.0), W.Session("2024-03-11", 0.95, 1.0, 0.88, 3000.0)]


def _at(src, day, hh=9, mm=25, cik=CIK, ses=SES):
    return W.slow_inputs(src, "ABC", W.Known(cik, ses), datetime.combine(date.fromisoformat(day), W.time(hh, mm), W.ET), 4, True)


def test_a_filing_counts_from_the_minute_it_was_accepted(src):
    a, b = _at(src, "2024-03-12")[0], _at(src, "2024-03-12", 9, 31)[0]
    assert (a.filings_24h, a.offering, a.shares_outstanding) == (1.0, 0.0, 9_000_000)
    assert (b.filings_24h, b.offering, b.shares_outstanding) == (2.0, 1.0, 12_000_000)


def test_short_interest_waits_for_its_publication(src):
    assert _at(src, "2024-03-12")[0].short_interest == 400_000                # the newer figure is settled but not out
    assert _at(src, "2024-03-15", ses=[])[0].short_interest == pytest.approx(90_000)        # out, and a 1-for-10 took effect the day before


def test_an_overnight_split_moves_the_past_onto_todays_shares(src):
    a, b = _at(src, "2024-03-13")[0], _at(src, "2024-03-14")[0]
    assert a.prior_close == pytest.approx(0.95) and b.prior_close == pytest.approx(9.5)
    assert a.volume_3d == pytest.approx(2000.0) and b.volume_3d == pytest.approx(200.0)
    assert a.ssr_carried and b.ssr_carried                                    # low 0.88 against a close of 1.00


def test_fails_come_from_the_newest_published_file(src):
    assert _at(src, "2024-03-12")[0].fails == 700.0                           # January's second half, its last date only
    assert _at(src, "2024-03-18")[0].fails == 0.0                             # February's first half is out on 16 March: not in it = none
    assert np.isnan(_at(src, "2024-02-20", ses=[])[0].fails)


def test_what_is_missing_is_unknown_and_said(src):
    s, bad = _at(src, "2024-03-12", cik=None, ses=SES[-1:])
    assert all(np.isnan(x) for x in (s.shares_outstanding, s.short_interest, s.filings_24h, s.offering)) and len(bad) == 2
    s, bad = _at(src, "2024-03-12", cik="78")
    assert np.isnan(s.filings_24h) and "no filings file" in bad


def test_a_session_of_today_among_the_past_ones_is_refused(src):
    with pytest.raises(ValueError):
        _at(src, "2024-03-11")


def test_the_day_file_goes_round_and_yesterdays_is_refused(src, tmp_path):
    back = ["2024-03-05", "2024-03-06", "2024-03-07", "2024-03-08", "2024-03-11"]
    dbl = [("ABC", "2024-03-06"), ("Q", "2024-03-11"), ("Q", "2024-01-02"), ("ABC", "2024-03-12")]          # the last is today: not known yet
    d = W.prepare(src, "2024-03-12", {"ABC": W.Known(CIK, SES), "NEW": W.Known(None, [])}, dbl, back)
    W.save(d, tmp_path / "day.json")
    s = W.load(tmp_path / "day.json", "2024-03-12")
    assert s["ABC"].doubled_5d == 2.0 and s["ABC"].doubled_180d == 1.0 and s["NEW"].doubled_180d == 0.0 and np.isnan(s["NEW"].prior_close)
    assert s["ABC"].prior_close == 0.95 and set(d["problems"]) == {"NEW"}
    with pytest.raises(ValueError):
        W.load(tmp_path / "day.json", "2024-03-13")
    with pytest.raises(ValueError):
        W.prepare(src, "2024-03-12", {}, dbl, back[1:] + ["2024-03-12"])


def test_a_session_from_minute_bars_uses_regular_hours_for_prices_and_all_for_volume():
    s = W.session_of("2024-03-11", [(100, 9.0, 8.0, 8.5, 10), (330, 5.0, 4.0, 4.5, 20), (719, 5.5, 4.2, 5.1, 30), (800, 7.0, 3.0, 6.0, 40)])
    assert s == W.Session("2024-03-11", 5.1, 5.5, 4.0, 100.0)


def test_2025_is_refused():
    with pytest.raises(ValueError, match="sealed"):
        W.Archive.stocks(object.__new__(W.Archive), date(2025, 1, 2))
