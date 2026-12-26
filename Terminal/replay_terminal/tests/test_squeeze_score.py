"""The live squeeze scorer: the stored model gives the fitted model's scores, the 25 inputs of a real day with trading pauses equal the research's, and nothing after the closed minute can matter."""
from pathlib import Path

import numpy as np
import pytest

from Terminal.replay_terminal.live import squeeze_score as Q

Z = np.load(Path(__file__).with_name("data_squeeze_score.npz"), allow_pickle=False)
RESEARCH_ONLY = {"n50"}                                        # needs the other stocks of the day: given, not computed, here


def test_the_stored_model_gives_the_fitted_models_scores():
    assert np.isnan(Z["X"]).any()                              # unknown inputs are part of the check
    np.testing.assert_allclose(Q.Model().score(Z["X"]), Z["p"], rtol=0, atol=1e-12)


def test_the_inputs_of_a_real_day_with_pauses_equal_the_researchs():
    """UCAR 2023-06-01."""
    pc, so, si, ftd, v3, fil, dil, ssr, hot5, serial = Z["slow"]
    s = Q.Stock(Q.SlowInputs(pc, so, si, ftd, v3, fil, dil, bool(ssr), hot5, serial))
    cols = Z["want_cols"].tolist()
    want = {int(r[cols.index("m")]): dict(zip(cols, r)) for r in Z["want"]}
    seen = 0
    for m in range(661):
        s.close(m, Q.Bar(*(float(Z[k][m]) for k in ("hi", "lo", "fp", "lp", "vo", "t0", "t1"))) if np.isfinite(Z["lp"][m]) else None, float(Z["sp"][m]))
        assert s.eligible(m) == (m in want), m
        if m in want:
            got = dict(zip(Q.FEATURES, s.inputs(m, want[m]["n50"])))
            for k in Q.FEATURES:
                assert got[k] == pytest.approx(want[m][k], rel=0.01 if k == "pain" else 2e-4, abs=2e-5, nan_ok=True), (m, k)      # pain: the research's rounding can count a one-price minute as below itself
            seen += 1
    assert seen == len(want) > 100 and max(w["nup"] for w in want.values()) >= 1


def _tape(seed, n=60_000):
    """A rising stock, a few thousand rows an hour, from 04:00 to 15:10."""
    r = np.random.default_rng(seed)
    t = np.sort(r.uniform(0, 670 * Q.MIN_MS, n))
    p = np.round(2.0 * np.exp(np.cumsum(r.normal(2.5e-5, 1e-3, n))), 4)
    v = r.integers(1, 900, n).astype(float)
    return (t, p, v), (t, p - 0.005, p + 0.005, np.full(n, 100.0), np.full(n, 100.0))


SLOW = {t: Q.SlowInputs(1.5, 5e6, 6e5, 3e3, 1e6, 1, 0, False, 4, 0.0) for t in ("AAA", "BBB")}


class Every(Q.Model):
    """Keeps every score, and lets everything join."""

    def __init__(self):
        super().__init__()
        self.cut, self.log = 0.0, []

    def score(self, X):
        out = super().score(X)
        self.log.append(out)
        return out


def _run(upto, cut_rows, pieces=1):
    m = Every()
    sc = Q.Scorer(SLOW, m)
    joins = []
    data = {t: _tape(i) for i, t in enumerate(SLOW)}
    for part in range(pieces):
        for t, (tr, qu) in data.items():
            for rows, put in ((tr, sc.trades), (qu, sc.quotes)):
                k = rows[0] < (upto * Q.MIN_MS if cut_rows else np.inf)
                ix = np.array_split(np.flatnonzero(k), pieces)[part]
                put(t, *(c[ix] for c in rows))
    for k in range(upto):
        joins += sc.close_minute(k)
    return joins, np.concatenate(m.log), sc


def test_rows_after_the_closed_minute_change_nothing():
    a, b = _run(450, True), _run(450, False)
    assert len(a[1]) > 150 and a[0] == b[0] and {j.ticker for j in a[0]} == {"AAA", "BBB"}
    np.testing.assert_array_equal(a[1], b[1])


def test_the_size_of_the_deliveries_does_not_matter():
    np.testing.assert_array_equal(_run(420, True)[1], _run(420, True, pieces=37)[1])


def test_the_last_quote_of_a_minute_counts_only_to_its_end():
    tp = Q.Tape()
    tp.qu.append(Q.Scorer._cols([0.0, 30_000.0, 90_000.0], [1.99, 1.0, 1.0], [2.01, 3.0, 3.0], [1, 1, 1], [1, 1, 1]))
    assert tp.close(0)[1] == pytest.approx((100.0 + 10_000.0) / 2)


def test_minutes_close_in_order_and_a_late_row_is_counted_not_used():
    sc = Q.Scorer(SLOW)
    sc.close_minute(0)
    with pytest.raises(ValueError):
        sc.close_minute(2)
    sc.trades("AAA", 30_000.0, 9.0, 100)                       # stamped in minute 0, which is over
    sc.close_minute(1)
    assert sc.late_rows == 1 and np.isnan(sc.stocks["AAA"].fill[1])


def test_a_stock_that_turns_up_late_catches_up():
    full = Q.Scorer(SLOW)
    late = Q.Scorer({"AAA": SLOW["AAA"]})
    for t, sc in (("AAA", full), ("BBB", full), ("AAA", late)):
        tr, qu = _tape(list(SLOW).index(t))
        sc.trades(t, *tr), sc.quotes(t, *qu)
    for k in range(400):
        full.close_minute(k), late.close_minute(k)
    late.add("BBB", SLOW["BBB"])
    tr, qu = _tape(1)
    late.trades("BBB", *tr), late.quotes("BBB", *qu)
    late.catch_up("BBB")
    a, b = full.close_minute(400), late.close_minute(400)
    assert a == b and full.scores["AAA"] == late.scores["AAA"] and full.scores["BBB"] == late.scores["BBB"]
