"""fwd_short_cross_bp (moonshot, 2026-12-21): a short sold at the bid at g + delay and covered at the ask at g + delay + h. Checked row by row against a plain loop
over the raw valid quotes on a real event, with and without retail fees."""
import numpy as np
import pytest

TK, DATE = "ABOS", "2023-05-05"


@pytest.fixture(scope="module")
def app():
    from Terminal.replay_terminal.plotting.load import Loader
    return Loader().app


def test_the_short_round_trip_label_matches_a_plain_loop_over_the_quotes(app):
    from Terminal.replay_terminal.indicators._feed import DAY_MS, H
    from Terminal.replay_terminal.models import _dataset as DS
    spec = DS.clean_spec({"name": "moon_ml_t", "features": ["spread_bps"], "step_s": 20,
                          "labels": [{"kind": "fwd_short_cross_bp", "horizon_s": 60}, {"kind": "fwd_short_cross_bp", "horizon_s": 120, "entry_delay_ms": 0, "fees": "retail"}]})
    assert [lb["col"] for lb in spec["labels"]] == ["fwd_short_cross_bp_60", "fwd_short_cross_bp_120_retail"] and spec["labels"][0]["entry_delay_ms"] == 500.0
    with pytest.raises(Exception):
        DS.clean_spec({"name": "moon_ml_t", "features": ["spread_bps"], "labels": [{"kind": "fwd_short_cross_bp", "horizon_s": 60, "fees": "bogus"}]})
    lay = app.multi.layout(TK, DATE)
    src = app.indicator_source(lay, 0.0, DAY_MS, 1, ())
    rows = DS.event_rows(spec, src, app.event_context(TK, DATE), {"ticker": TK, "date": DATE})
    q = src.feed(None, 0.0, None, app.event_context(TK, DATE)).quotes
    t, bid, ask = np.asarray(q.t), np.asarray(q.col("bid"), float), np.asarray(q.col("ask"), float)
    ok = (bid > 0) & (bid <= ask)
    t, bid, ask = t[ok], bid[ok], ask[ok]
    n = 0
    for lb in spec["labels"]:
        h, dly = lb["horizon_s"] * 1000.0, lb["entry_delay_ms"]
        cc = rows[lb["col"].replace("fwd_short_cross_bp", "fwd_short_cross_cents")]
        for g, v, c in zip(rows["t_ms"], rows[lb["col"]], cc):
            e = g + dly
            if np.floor((e + h) / (16 * H)) != np.floor(g / (16 * H)):
                assert np.isnan(v) and np.isnan(c)
                continue
            i = np.searchsorted(t, e, "right") - 1
            j = np.searchsorted(t, e + h, "right") - 1
            if i < 0:
                assert np.isnan(v)
                continue
            b0, a1 = bid[i], ask[j]
            want, wc = (b0 - a1) / b0 * 1e4, (b0 - a1) * 100
            if lb["fees"] == "retail":
                fee = 0.007 + 0.006 + 0.000166 + 27.8e-6 * b0
                want -= fee / b0 * 1e4
                wc -= fee * 100
            assert v == pytest.approx(want, abs=1e-9) and c == pytest.approx(wc, abs=1e-9), (lb["col"], g, v, want)
            n += 1
    assert n > 500
