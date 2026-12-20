"""Trading-halt detection (halts.py) and what the indicators do with a halt (the active clock, dropped rows, blanks, knowledge by the clock).

The detector is exercised on synthetic tapes that reproduce each signature found in the real tape (a limit-state precursor, the empty quote, the pause-state
quotes, the reopen cross, a late TRF report inside the pause, TRF prints at the instant of the auction, a thin name that is merely quiet, the 2025 tape with no
codes at all) and on four real sessions; the toolkit is checked by an invariance: a tape with a five-minute halt inserted measures every duration-based helper
exactly as the same tape with the halted five minutes cut out."""
import asyncio

import numpy as np
import pytest

from Terminal.replay_terminal import config as C
from Terminal.replay_terminal import halts as HL
from Terminal.replay_terminal import indicators as I
from Terminal.replay_terminal.indicators import _selftest as ST
from Terminal.replay_terminal.indicators._feed import DAY_MS, H, RTH_OPEN, S, Source, Warp, slot_start
from Terminal.replay_terminal.indicators.base import Indicator, Output

NS = 10**9
T0 = 1_700_000_000 * NS
RTH = (T0 + int(5.5 * 3600) * NS, T0 + int(12 * 3600) * NS)          # a 09:30-16:00 stand-in
MASK = lambda *codes: np.uint64(sum(1 << c for c in codes))


# ================================================================ synthetic tapes
class Tape:
    """Builds the trade and quote arrays of day_store from a list of events (times in seconds from T0)."""

    def __init__(self):
        self.tr, self.qu = [], []

    def trade(self, t, price=10.0, size=100, codes=(), lag_s=0.001, exch=4):
        ts = T0 + int(round(t * NS))
        self.tr.append((ts, price, size, exch, MASK(*codes) if codes else np.uint64(0), ts - int(lag_s * NS) if lag_s is not None else 0))

    def quote(self, t, bid=9.99, ask=10.01, bsz=100, asz=100, cond=(1,), ind=(1,)):
        self.qu.append((T0 + int(round(t * NS)), bid, ask, bsz, asz, MASK(*cond) if cond else np.uint64(0), MASK(*ind) if ind else np.uint64(0)))

    def arrays(self):
        tr = sorted(self.tr, key=lambda r: r[0])
        qu = sorted(self.qu, key=lambda r: r[0])
        a = lambda rows, i, dt: np.array([r[i] for r in rows], dtype=dt)
        trades = {"ts": a(tr, 0, np.int64), "price": a(tr, 1, np.float64), "size": a(tr, 2, np.int64), "exch": a(tr, 3, np.int16),
                  "cond": a(tr, 4, np.uint64), "pts": a(tr, 5, np.int64)}
        quotes = {"ts": a(qu, 0, np.int64), "bid": a(qu, 1, np.float64), "ask": a(qu, 2, np.float64), "bsz": a(qu, 3, np.int64), "asz": a(qu, 4, np.int64),
                  "cond": a(qu, 5, np.uint64), "ind": a(qu, 6, np.uint64)}
        return trades, quotes


def _flow(tp, t_from, t_to, every=2.0, **kw):
    """Ordinary trading: a print every `every` seconds and a quote every half second."""
    t = t_from
    while t < t_to:
        tp.trade(t, **kw)
        t += every
    t = t_from
    while t < t_to:
        tp.quote(t)
        t += 0.5


def _pause(tp, a, dur=300.2, codes=True, locked=0, burst=12, limit_state=True, pause_conds=3, zero=True, cross=True):
    """A pause that starts after the print at `a` and ends with the reopen at a + dur."""
    R = a + dur
    if limit_state:
        for k in range(8):
            tp.quote(a - 8 + k, ind=(7,))
    if zero:
        tp.quote(a + 0.05, bid=0.0, ask=0.0, bsz=0, asz=0, cond=(1,), ind=())
    for k in range(pause_conds):
        tp.quote(a + 0.2 + k * 5, cond=(20,) if codes else (), ind=())
    for k in range(locked):
        tp.quote(a + 1.0 + k, bid=10.0, ask=10.0, cond=(1,) if codes else (), ind=())
    if cross:
        tp.trade(R, price=10.4, size=250_000, codes=(18, 9, 41) if codes else (), exch=12, lag_s=0.00003)
    for k in range(burst):
        tp.quote(R + 0.0007 + k * 0.003)
    return R


def _detect(tp, rth=RTH, end=None):
    trades, quotes = tp.arrays()
    return HL.detect(trades, quotes, rth, end_ns=end)


def _a(t):
    return T0 + int(round(t * NS))


A0 = 6.5 * 3600                                                      # the last print before the pause, 6.5 h after T0 (inside the stand-in session)


def _luld_tape(**kw):
    tp = Tape()
    _flow(tp, 6.2 * 3600, A0 + 0.0001)
    tp.trade(A0)
    R = _pause(tp, A0, **kw)
    _flow(tp, R + 1.0, R + 600)
    return tp, R


# ================================================================ the detector
def test_a_reopen_anchored_pause_is_certain_and_carries_its_evidence():
    tp, R = _luld_tape()
    hs = _detect(tp)
    assert len(hs) == 1
    h = hs[0]
    assert h.tier == "certain" and h.kind == "luld" and h.excluded
    assert h.end_ns == _a(R) and h.reopen_ns == _a(R)
    assert h.start_ns == _a(A0 + 0.05) and h.known_ns == h.start_ns          # the first pause-state quote starts it and makes it knowable
    assert h.last_print_ns == _a(A0)
    assert h.duration_s == pytest.approx(300.15, abs=1e-6)
    ev = h.evidence
    assert ev["limit_state_pre"] == 8 and ev["zero"] == 1 and ev["pause_conds"] == 3 and ev["burst100"] >= 10


def test_visible_at_clips_a_running_halt_and_hides_an_unknown_one():
    tp, R = _luld_tape()
    h = _detect(tp)[0]
    assert h.visible_at(h.known_ns - 1) is None
    assert h.visible_at(h.known_ns + 10 * NS) == (h.start_ns, h.known_ns + 10 * NS)
    assert h.visible_at(h.end_ns + 5 * NS) == (h.start_ns, h.end_ns)


def test_a_late_report_inside_the_pause_does_not_split_it():
    """The WAL case: a TRF print executed before the pause (participant stamp 5 minutes old) is reported 4 s before the reopen."""
    tp, R = _luld_tape()
    tp.trade(R - 4.0, price=9.97, size=25, codes=(32, 37), lag_s=318.0)
    hs = _detect(tp)
    assert len(hs) == 1 and hs[0].last_print_ns == _a(A0) and hs[0].duration_s > 299.0 and hs[0].tier == "certain"


def test_trf_prints_at_the_instant_of_the_auction_do_not_end_the_silence():
    """The GME case: two TRF prints 20 ms before the cross, reported promptly."""
    tp, R = _luld_tape()
    tp.trade(R - 0.019, price=10.0, size=1, codes=(37,), lag_s=0.1)
    tp.trade(R - 0.017, price=10.0, size=1, codes=(37,), lag_s=0.06)
    hs = _detect(tp)
    assert len(hs) == 1 and hs[0].tier == "certain" and hs[0].last_print_ns == _a(A0)


def test_extended_hours_form_t_reports_inside_regular_hours_are_not_live_executions():
    tp, R = _luld_tape()
    tp.trade(R - 60.0, price=9.5, size=10, codes=(12, 37), lag_s=1.0)          # a Form T report of an earlier extended-hours trade
    h = _detect(tp)[0]
    assert h.last_print_ns == _a(A0)
    # but outside regular hours the same code is an ordinary print
    t, _ = tp.arrays()
    assert HL.timely_trades(t, RTH)[t["cond"] == MASK(12, 37)].sum() == 0
    assert HL.timely_trades(t, (RTH[1] + 3600 * NS, RTH[1] + 7200 * NS))[t["cond"] == MASK(12, 37)].sum() == 1


def test_extension_in_five_minute_steps_is_still_a_luld_pause():
    tp, R = _luld_tape(dur=600.4)
    h = _detect(tp)[0]
    assert h.kind == "luld" and h.duration_s == pytest.approx(600.35, abs=1e-6)
    tp2, _ = _luld_tape(dur=840.0)
    assert _detect(tp2)[0].kind == "halt"                                       # not a multiple of five minutes: a news / regulatory / market-wide halt


def test_a_pause_with_no_quote_trace_is_certain_but_known_only_at_the_reopen():
    """NYSE-listed: nothing on the quote tape for the whole pause, so the halt cannot be known before the reopen print."""
    tp, R = _luld_tape(limit_state=False, zero=False, pause_conds=0, burst=0)
    h = _detect(tp)[0]
    assert h.tier == "certain" and h.start_ns == _a(A0) and h.known_ns == h.end_ns


def test_a_thin_name_that_is_merely_quiet_is_possible_never_excluded():
    tp = Tape()
    _flow(tp, 6.2 * 3600, 6.5 * 3600)
    _flow(tp, 6.5 * 3600 + 400, 6.9 * 3600)                                     # 400 s with no prints, quotes normal throughout
    for k in range(200):
        tp.quote(6.5 * 3600 + 1 + 2 * k)
    hs = _detect(tp)
    assert len(hs) == 1 and hs[0].tier == "possible" and not hs[0].excluded


def test_a_quiet_stretch_outside_regular_hours_is_not_reported():
    tp = Tape()
    _flow(tp, 1.0 * 3600, 1.5 * 3600)
    _flow(tp, 1.5 * 3600 + 3000, 1.9 * 3600)
    assert _detect(tp) == []


def test_the_2025_tape_without_any_code_still_finds_a_pause_from_silence_empty_quotes_locked_quotes_and_the_burst():
    tp, R = _luld_tape(codes=False, dur=300.03, limit_state=False, pause_conds=0, locked=62, burst=190)
    t, q = tp.arrays()
    for k in ("cond", "pts"):
        t[k][:] = 0                                                              # no condition codes, no participant timestamps
    q["cond"][:] = 0
    q["ind"][:] = 0
    assert not HL.codes_available(t)
    hs = HL.detect(t, q, RTH)
    assert len(hs) == 1 and hs[0].tier == "probable" and hs[0].kind == "luld" and hs[0].excluded and hs[0].score >= HL.PROBABLE_SCORE
    # the same silence with nothing on the quote tape is only a silence
    tp2, _ = _luld_tape(codes=False, dur=300.03, limit_state=False, pause_conds=0, locked=0, burst=0, zero=False)
    t2, q2 = tp2.arrays()
    t2["cond"][:] = 0
    t2["pts"][:] = 0
    q2["cond"][:] = 0
    q2["ind"][:] = 0
    assert HL.detect(t2, q2, RTH)[0].tier == "possible"


def test_empty_quotes_in_a_thin_name_do_not_make_a_halt():
    """A stock with five prints in the five minutes before a quiet stretch and chronically empty NBBO (the PCTTU case)."""
    tp = Tape()
    for k in range(3):
        tp.trade(6.5 * 3600 - 250 + k * 90)
    for k in range(20):
        tp.quote(6.5 * 3600 + 10 + 20 * k, bid=0.0, ask=0.0, bsz=0, asz=0, cond=(20,), ind=())
    tp.trade(6.5 * 3600 + 540)
    hs = _detect(tp)
    assert all(h.tier != "probable" and h.tier != "certain" for h in hs)


def test_a_halt_that_runs_into_the_close_is_found_without_a_reopen_code():
    """VSEE / NVNI: paused at 15:5x, the stock reopens in the closing cross (codes 8 + 9 + 41), which is not a reopen code."""
    tp = Tape()
    a = (RTH[1] - T0) / NS - 600.0
    _flow(tp, a - 600, a + 0.0001)
    tp.trade(a)
    for k in range(10):
        tp.quote(a - 10 + k, ind=(7,))
    tp.quote(a + 0.05, bid=0.0, ask=0.0, bsz=0, asz=0, cond=(1,), ind=())
    for k in range(40):
        tp.quote(a + 1 + k * 3, cond=(20,), ind=())
    tp.trade(a + 600.02, price=10.2, size=80_000, codes=(8, 9, 41), exch=12)
    h = _detect(tp)[0]
    assert h.reopen_ns == 0 and h.tier == "probable" and h.excluded and h.end_ns == _a(a + 600.02)


def test_a_short_reopen_silence_is_reported_certain_even_below_a_pause():
    tp, R = _luld_tape(dur=72.3, limit_state=False)
    h = _detect(tp)[0]
    assert h.tier == "certain" and h.duration_s == pytest.approx(72.25, abs=1e-6)


def test_a_reopen_print_after_no_silence_is_ignored():
    tp = Tape()
    _flow(tp, 6.2 * 3600, 6.6 * 3600)
    tp.trade(6.3 * 3600 + 0.7, price=10.5, size=5000, codes=(18, 41), exch=12)
    assert _detect(tp) == []


def test_a_silence_to_the_end_of_the_data_is_an_open_halt_only_with_strong_evidence():
    tp = Tape()
    a = 6.5 * 3600
    _flow(tp, a - 600, a + 0.0001)
    tp.trade(a)
    for k in range(10):
        tp.quote(a - 10 + k, ind=(7,))
    tp.quote(a + 0.05, bid=0.0, ask=0.0, bsz=0, asz=0, cond=(1,), ind=())
    for k in range(5):
        tp.quote(a + 1 + k * 3, cond=(20,), ind=())
    hs = _detect(tp, end=_a(a + 3000))
    assert len(hs) == 1 and hs[0].kind == "open" and hs[0].tier == "probable" and hs[0].end_ns == _a(a + 3000)


def test_duration_signature():
    assert all(HL.duration_signature(300 * k + x) for k in (1, 2, 3, 6) for x in (-0.2, 0.0, 0.4, 5.9))
    assert not HL.duration_signature(299.0) and not HL.duration_signature(310.0) and not HL.duration_signature(450.0) and not HL.duration_signature(10.0)


# ================================================================ the active clock
def test_warp_is_the_identity_without_halts_and_freezes_inside_a_halt():
    w = Warp()
    x = np.array([1.0, 2.0, 5.0])
    assert w.A(x) is not None and np.array_equal(w.A(x), x) and not w.inside(x).any()
    w = Warp([1000.0, 5000.0], [1600.0, 5400.0])
    x = np.array([0.0, 999.0, 1000.0, 1300.0, 1600.0, 1601.0, 4000.0, 5000.0, 5200.0, 5400.0, 9000.0])
    assert np.allclose(w.A(x), [0.0, 999.0, 1000.0, 1000.0, 1000.0, 1001.0, 3400.0, 4400.0, 4400.0, 4400.0, 8000.0])
    assert list(w.inside(x)) == [False, False, False, True, True, False, False, False, True, True, False]
    # inverse: the earliest real time the active clock reads y
    y = np.array([0.0, 999.0, 1000.0, 1001.0, 3400.0, 3401.0, 7000.0])
    assert np.allclose(w.inv(y), [0.0, 999.0, 1000.0, 1601.0, 4000.0, 4001.0, 8000.0])


def test_warp_restarts_in_every_session_slot():
    w = Warp([1000.0, DAY_MS + 1000.0], [1600.0, DAY_MS + 1300.0])
    assert w.A(DAY_MS + 500.0) == DAY_MS + 500.0                                # the second session has no halt before this time: the first one's halted time is not carried
    assert w.A(DAY_MS + 2000.0) == DAY_MS + 2000.0 - 300.0
    assert slot_start(w.A(DAY_MS + 2000.0)) == DAY_MS


# ================================================================ the toolkit around a halt
L = 300_000.0                                                                   # the halt, ms
H0 = 6.2 * H                                                                    # starts here (axis ms)


def _stream_tape(rng, n_tr=5000, n_q=9000, t_from=5.0 * H, t_to=8.0 * H):
    t = np.sort(np.round(rng.uniform(t_from, t_to, n_tr)))
    price = 5.0 * np.exp(np.cumsum(rng.normal(0, 0.003, n_tr)))
    size = rng.choice([1, 50, 100, 200, 1000], n_tr).astype(np.int64)
    qt = np.sort(np.round(rng.uniform(t_from, t_to, n_q)))
    mid = np.interp(qt, t, price)
    half = np.round(mid * rng.uniform(0.0005, 0.01, n_q), 4)
    return ({"t": t, "price": price, "size": size},
            {"t": qt, "bid": np.round(mid - half, 4), "ask": np.round(mid + half, 4), "bsz": rng.integers(1, 40, n_q) * 100, "asz": rng.integers(1, 40, n_q) * 100})


def _with_halt(trades, quotes, h0=H0, length=L):
    """The same tape with a halt inserted at h0: everything after it shifts by `length`; junk inside it (a cross, late prints, pause-state quotes)."""
    def shift(d):
        t = np.where(d["t"] >= h0, d["t"] + length, d["t"])
        return {**d, "t": t}
    tr, qu = shift(trades), shift(quotes)
    inside = np.array([h0 + 5_000.0, h0 + 140_000.0, h0 + length])
    tr = {"t": np.concatenate([tr["t"], inside]), "price": np.concatenate([tr["price"], [99.0, 99.0, 12.0]]),
          "size": np.concatenate([tr["size"], [10, 10, 900_000]]).astype(np.int64)}
    qin = np.array([h0 + 100.0, h0 + 60_000.0, h0 + 200_000.0])
    qu = {"t": np.concatenate([qu["t"], qin]), "bid": np.concatenate([qu["bid"], [0.0, 0.0, 1.0]]), "ask": np.concatenate([qu["ask"], [0.0, 0.0, 50.0]]),
          "bsz": np.concatenate([qu["bsz"], [0, 0, 100]]).astype(np.int64), "asz": np.concatenate([qu["asz"], [0, 0, 100]]).astype(np.int64)}
    o, oq = np.argsort(tr["t"], kind="stable"), np.argsort(qu["t"], kind="stable")
    return {k: v[o] for k, v in tr.items()}, {k: v[oq] for k, v in qu.items()}


@pytest.fixture(scope="module")
def pair():
    rng = np.random.default_rng(5)
    base_t, base_q = _stream_tape(rng)
    ht, hq = _with_halt(base_t, base_q)
    base = Source(base_t, base_q, [0.0])
    halted = Source(ht, hq, [0.0], halts=[(H0, H0 + L, H0)])
    return base, halted


def _map(g):
    """Grid time in the halt-free tape -> the same moment in the halted tape (after the halt: shifted by its length)."""
    return np.where(g >= H0, g + L, g)


def test_rows_inside_a_halt_are_not_in_the_source(pair):
    base, halted = pair
    assert halted.tr.n == base.tr.n and halted.qu.n == base.qu.n
    assert not ((halted.tr.t >= H0) & (halted.tr.t <= H0 + L)).any() and not ((halted.qu.t >= H0) & (halted.qu.t <= H0 + L)).any()
    assert np.array_equal(halted.tr.ta, base.tr.t) and np.array_equal(halted.qu.ta, base.qu.t)             # on the active clock the two tapes are the same tape


@pytest.mark.parametrize("name", ["count", "sum", "mean", "rate", "ema", "decayed", "tw", "adaptive", "kernel_rate", "kernel_neff", "kernel_conc", "kernel_gap", "std", "max"])
def test_every_duration_helper_measures_a_halt_as_no_time_at_all(pair, name):
    base, halted = pair
    g = np.concatenate([np.linspace(5.2 * H, H0 - 1.0, 40), np.linspace(H0, H0 + 20 * 60_000.0, 60), np.linspace(H0 + 20 * 60_000.0, 7.9 * H, 80)])
    gh = _map(g)
    fb, fh = base.feed(None, 0.0), halted.feed(None, 0.0)
    f = {"count": lambda x, g_: x.trades.count(g_, window_ms=120_000.0), "sum": lambda x, g_: x.trades.sum("size", g_, window_ms=600_000.0),
         "mean": lambda x, g_: x.trades.mean("price", g_, window_ms=900_000.0, weights="size"), "rate": lambda x, g_: x.trades.rate(g_, 300_000.0),
         "ema": lambda x, g_: x.trades.ema("price", g_, 60_000.0), "decayed": lambda x, g_: x.trades.decayed_sum("dollar", g_, 120_000.0),
         "tw": lambda x, g_: x.quotes.tw_mean("spread_bps", g_, 600_000.0), "adaptive": lambda x, g_: x.trades.adaptive_rate(g_, k=20),
         "kernel_rate": lambda x, g_: x.trades.kernel_rate(g_, 30_000.0, min_neff=0), "kernel_neff": lambda x, g_: x.trades.kernel_neff(g_, 60_000.0),
         "kernel_conc": lambda x, g_: x.trades.kernel_concentration(g_, 20_000.0, min_neff=0),
         "kernel_gap": lambda x, g_: x.trades.kernel_mean(g_, 40_000.0, "log_gap", where="distinct", min_neff=0),
         "std": lambda x, g_: x.trades.std("price", g_, window_ms=600_000.0), "max": lambda x, g_: x.trades.max("price", g_, window_ms=600_000.0)}[name]
    a, b = f(fb, g), f(fh, gh)
    ok = np.isfinite(a)
    assert ok.sum() > 100 and np.array_equal(ok, np.isfinite(b)), name
    assert np.allclose(a[ok], b[ok], rtol=1e-9, atol=1e-9), (name, np.nanmax(np.abs(a - b)))
    # the same numbers in a halt-free source would have been different: the halt matters to the unaware clock
    unaware = Source({"t": halted.tr.t, "price": halted.tr.cols["price"], "size": halted.tr.cols["size"]},
                     {"t": halted.qu.t, "bid": halted.qu.cols["bid"], "ask": halted.qu.cols["ask"], "bsz": halted.qu.cols["bsz"], "asz": halted.qu.cols["asz"]}, [0.0])
    if name in ("count", "rate", "adaptive", "kernel_rate"):
        c = f(unaware.feed(None, 0.0), gh)
        assert not np.allclose(c[ok], a[ok], rtol=1e-6, equal_nan=True)


def test_feed_helpers_back_since_start_and_active(pair):
    base, halted = pair
    fh = halted.feed(None, 0.0)
    g = np.array([H0 - 10_000.0, H0 + L + 10_000.0, H0 + L + 400_000.0])
    assert np.allclose(fh.active(g), [H0 - 10_000.0, H0 + 10_000.0, H0 + 400_000.0])
    assert np.allclose(fh.since_start(g), fh.active(g))
    b = fh.back(g, 60_000.0)
    assert np.allclose(fh.active(b), fh.active(g) - 60_000.0)
    assert b[1] < H0 and np.isclose(b[1], H0 - 50_000.0) and np.isclose(b[0], H0 - 70_000.0)
    lag = halted.feed(None, 2_000.0)
    assert np.allclose(lag.active(lag.u(g)), fh.active(g - 2_000.0)) and np.allclose(lag.back(g, 60_000.0), fh.back(g - 2_000.0, 60_000.0) + 2_000.0)


def test_halted_times_are_blank_and_a_halts_show_plugin_is_left_alone(pair):
    base, halted = pair
    g = np.linspace(H0 - 120_000.0, H0 + L + 120_000.0, 97)
    inside = (g > H0) & (g <= H0 + L)
    r = I.run(I.get("trades_per_min"), halted, g, {})
    v = r["lines"]["value"]
    assert np.isnan(v[inside]).all() and np.isfinite(v[~inside]).all()
    show = Indicator(id="px_show", name="px", compute=lambda feed, grid, p: feed.trades.last("price", grid), halts="show", outputs=(Output("value", "px"),))
    blank = Indicator(id="px_blank", name="px", compute=lambda feed, grid, p: feed.trades.last("price", grid), outputs=(Output("value", "px"),))
    assert np.isfinite(I.run(show, halted, g, {})["lines"]["value"]).all()
    assert np.isnan(I.run(blank, halted, g, {})["lines"]["value"][inside]).all()
    assert "halts" in show.spec() and show.spec()["halts"] == "show" and blank.spec()["halts"] == "blank"


def test_a_halt_is_only_applied_once_it_is_knowable():
    """known = the reopen: a feed cut inside the halt does not know it; one cut after it does. A halt knowable from its start runs to the cut."""
    rng = np.random.default_rng(6)
    t, q = _stream_tape(rng)
    ht, hq = _with_halt(t, q)
    src = Source(ht, hq, [0.0], halts=[(H0, H0 + L, H0 + L), (H0 + 3 * 60_000.0 * 10, H0 + 3 * 60_000.0 * 10 + 1.0, H0 + 3 * 60_000.0 * 10)])
    f_in = src.feed(H0 + 100_000.0, 0.0)
    assert len(f_in.halts) == 0 and not f_in.halted(np.array([H0 + 50_000.0])).any()
    f_after = src.feed(H0 + L + 1_000.0, 0.0)
    assert len(f_after.halts) == 1 and f_after.halted(np.array([H0 + 50_000.0])).all()
    # known from its start, still running at the clock: it ends at the clock
    src2 = Source(ht, hq, [0.0], halts=[(H0, H0 + L, H0)])
    f_run = src2.feed(H0 + 100_000.0, 0.0)
    assert len(f_run.halts) == 1 and f_run.halts[0][1] == H0 + 100_000.0 and f_run.halted(np.array([H0 + 100_000.0])).all()


def test_replay_equals_hindsight_outside_halts_on_a_tape_with_halts():
    src = ST.synthetic(halts=True)
    g = np.linspace(-0.5 * DAY_MS, 0.0 + 12 * H, 400)
    for ind_id in ("trades_per_min", "scale_rate", "spread_tw", "excitation_ratio", "accel_ladder"):
        for clock in (5.5 * H + 700_000.0, 9.05 * H, 9.2 * H):
            r = I.run(I.get(ind_id), src, g, {}, clock_ms=clock, context=ST.CONTEXT, verify=True)
            assert r["peek_free"] is True, (ind_id, clock)


def test_halts_shorten_nothing_when_there_are_none():
    """No halts: the same arrays, the same numbers (the whole existing suite relies on it; this is the direct statement)."""
    src = ST.synthetic()
    assert src.warp.n == 0 and src.tr.ta is src.tr.t and src.qu.ta is src.qu.t
    fd = src.feed(None, 0.0)
    assert fd.active is not None and np.array_equal(fd.active(np.array([1.0, 2.0])), [1.0, 2.0]) and len(fd.halts) == 0


def test_the_lattice_marks_the_points_inside_a_halt(pair):
    base, halted = pair
    lat = halted.feed(None, 0.0).lattice(5 * S, slots=[0.0])
    inside = (lat.u > H0) & (lat.u <= H0 + L)
    assert np.array_equal(~lat.active, inside) and inside.sum() == 60


# ================================================================ real sessions
REAL = [("MLGO", "2024-02-08"), ("WAL", "2023-03-15"), ("JTAI", "2025-02-19"), ("CVNA", "2023-02-02")]


def _real(store, tk, date):
    from Terminal.replay_terminal.meta import rth_bounds
    d = store.get(tk, date)
    return d, HL.detect(d.trades.cols, d.quotes.cols if d.quotes.n else None, rth_bounds(date), end_ns=d.t2000)


def _et(ns):
    import pandas as pd
    return pd.Timestamp(int(ns), tz="UTC").tz_convert("America/New_York").strftime("%H:%M:%S")


def test_real_nasdaq_pause_mlgo(store):
    d, hs = _real(store, "MLGO", "2024-02-08")
    h = [x for x in hs if x.tier == "certain" and _et(x.end_ns) == "09:54:00"]
    assert len(h) == 1 and h[0].kind == "luld" and h[0].duration_s == pytest.approx(300.0, abs=0.05)
    assert h[0].evidence["limit_state_pre"] > 0 and h[0].evidence["pause_conds"] > 0 and h[0].known_ns < h[0].end_ns


def test_real_nyse_pause_with_a_late_report_wal(store):
    d, hs = _real(store, "WAL", "2023-03-15")
    h = [x for x in hs if x.tier == "certain" and _et(x.end_ns) == "09:37:50"]
    assert len(h) == 1 and _et(h[0].start_ns) in ("09:32:44", "09:32:43", "09:32:45") and h[0].duration_s > 300.0     # the 09:37:45 print is a 5-minute-old report
    assert h[0].last_print_ns < h[0].end_ns - 300 * NS


def test_real_2025_tape_has_no_codes_but_the_pauses_are_found(store):
    d, hs = _real(store, "JTAI", "2025-02-19")
    assert not HL.codes_available(d.trades.cols)
    pr = [x for x in hs if x.tier == "probable"]
    assert len(pr) == 2 and all(x.kind == "luld" and abs(x.duration_s - 300.0) < 0.1 for x in pr)


def test_real_day_with_pauses_ending_in_known_form_cvna(store):
    d, hs = _real(store, "CVNA", "2023-02-02")
    assert sum(1 for x in hs if x.tier == "certain") >= 3
    assert all(x.start_ns < x.end_ns and x.known_ns <= x.end_ns for x in hs)
    for a, b in zip(hs, hs[1:]):
        assert a.end_ns <= b.start_ns or b.tier == "possible" or a.tier == "possible"


# ================================================================ over HTTP
def _with_client(coro):
    from aiohttp.test_utils import TestClient, TestServer
    from Terminal.replay_terminal.server import make_app

    async def go():
        async with TestClient(TestServer(make_app())) as cl:
            return await coro(cl)
    return asyncio.run(go())


@pytest.fixture()
def settings_dir(tmp_path, monkeypatch):
    from Terminal.replay_terminal import server
    monkeypatch.setattr(C, "USER_DIR", tmp_path)
    monkeypatch.setattr(server, "SETTINGS_PATH", tmp_path / "settings.json")


def test_http_halts_markers_and_the_exclude_setting(settings_dir):
    async def body(cl):
        j = await (await cl.get("/api/halts?ticker=MLGO&date=2024-02-08")).json()
        assert j["codes_available"] is True
        cert = [h for h in j["halts"] if h["tier"] == "certain"]
        assert len(cert) >= 4 and all(h["excluded"] for h in cert)
        h = cert[0]
        day = await (await cl.get("/api/day?ticker=MLGO&date=2024-02-08")).json()
        halts = [m for m in day["markers"] if m["kind"] == "halt"]
        assert len(halts) >= 4 and all("known_ms" in m and m["known_ms"] <= m["t_end_ms"] for m in halts)
        assert not any(m["kind"] == "gap" and any(m["t_ms"] <= x["t_ms"] <= m["t_end_ms"] for x in halts) for m in day["markers"])      # a halt is not also a grey gap
        # print_gap, drawn at a time inside a halt: blank with the setting on, a number of seconds with it off
        mid = (h["start_ms"] + h["end_ms"]) / 2
        q = f"/api/indicator?id=print_gap&ticker=MLGO&date=2024-02-08&t0={mid - 1000}&t1={mid + 1000}&n=3&p_rth_only=0"
        on = await (await cl.get(q)).json()
        assert all(v is None for v in on["v"])
        await cl.post("/api/settings", json={"exclude_halts": False})
        off = await (await cl.get(q)).json()
        assert all(v is not None and v > 30 for v in off["v"])
        await cl.post("/api/settings", json={"exclude_halts": True})
    _with_client(body)
