"""MBO layer: the incremental book rebuild equals a plain brute-force loop; the view never returns rows after the clock."""
import numpy as np
import pytest

from Terminal.replay_terminal import mbo_store as M


def brute(act, side, px, sz, oid, ts):
    """Reference: recompute every best from the full open-order list after every message. Same row-emission rule, no tracking."""
    orders, rows, last = {}, [], None
    for a, sd, p, s, o, t in zip(act, side, px, sz, oid, ts):
        if a == "A":
            orders[o] = [sd == "A", p, s]
        elif a == "C" and o in orders:
            orders[o][2] -= s
            if orders[o][2] <= 0:
                del orders[o]
        elif a == "M":
            r = orders.setdefault(o, [sd == "A", p, 0]); r[1], r[2] = p, s
        elif a == "R":
            orders.clear()
        else:
            continue
        lv = {True: {}, False: {}}
        for k, pp, ss in orders.values():
            if ss > 0:
                lv[k][pp] = lv[k].get(pp, 0) + ss
        b, k_ = lv[False], lv[True]
        bb = max(b) if b else 0
        ba = min(k_) if k_ else M.NO_ASK
        rb = max((q for q, v in b.items() if v >= M.ROUND_LOT), default=0)
        ra = min((q for q, v in k_.items() if v >= M.ROUND_LOT), default=M.NO_ASK)
        cur = (bb, ba, rb, ra, b.get(bb, 0) if bb else 0, k_.get(ba, 0) if ba != M.NO_ASK else 0)
        if cur != last:
            last = cur; rows.append((t, *cur))
    return rows


def synth(n, seed):
    rng = np.random.default_rng(seed)
    act, side, px, sz, oid, ts = [], [], [], [], [], []
    live, nid, t = {}, 1, 10**18
    for _ in range(n):
        t += int(rng.integers(1, 5000))
        x = rng.random()
        if x < 0.45 or not live:
            s = "A" if rng.random() < 0.5 else "B"
            p = (100_00 + int(rng.integers(0, 4)) * (1 if s == "A" else -1) + (1 if s == "A" else 0)) * 10**7
            sz_ = int(rng.choice([10, 50, 100, 100, 200, 500]))
            act.append("A"); side.append(s); px.append(p); sz.append(sz_); oid.append(nid); ts.append(t); live[nid] = [s, p, sz_]; nid += 1
        elif x < 0.8:
            o = int(rng.choice(list(live))); s, p, rem = live[o]; c = int(rng.integers(1, rem + 1))
            act.append("C"); side.append(s); px.append(p); sz.append(c); oid.append(o); ts.append(t)
            live[o][2] -= c
            if live[o][2] <= 0: del live[o]
        elif x < 0.9:
            o = int(rng.choice(list(live))); s, p, _ = live[o]; p2 = p + int(rng.integers(-2, 3)) * 10**7; sz2 = int(rng.choice([50, 100, 300]))
            act.append("M"); side.append(s); px.append(p2); sz.append(sz2); oid.append(o); ts.append(t); live[o][1:] = [p2, sz2]
        elif x < 0.985:
            act.append("T"); side.append("BAN"[int(rng.integers(0, 3))]); px.append((100_00 + int(rng.integers(0, 4))) * 10**7); sz.append(int(rng.choice([1, 100, 250])))
            oid.append(0); ts.append(t)
        else:
            act.append("R"); side.append("N"); px.append(0); sz.append(0); oid.append(0); ts.append(t); live.clear()
    return act, side, px, sz, oid, ts


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_matches_brute_force(seed):
    d = synth(3000, seed)
    tr = M.build_track(*d)
    ref = brute(*d)
    assert len(ref) == len(tr["t_ns"])
    assert [r[0] for r in ref] == tr["t_ns"].tolist()
    f = lambda L, none: np.where(np.asarray(L, dtype=np.int64) == none, np.nan, np.asarray(L, dtype=np.float64) / 1e9)
    for j, (name, none) in enumerate([("bid", 0), ("ask", M.NO_ASK), ("rbid", 0), ("rask", M.NO_ASK)], start=1):
        np.testing.assert_array_equal(tr[name], f([r[j] for r in ref], none))
    assert tr["bsz"].tolist() == [r[5] for r in ref] and tr["asz"].tolist() == [r[6] for r in ref]
    assert int(tr["unknown_ids"]) == 0


def test_view_never_returns_rows_after_the_clock():
    st = M.MboStore()
    tr = M.build_track(*synth(2000, 5))
    tr["t_ms"] = (tr["t_ns"] - tr["t_ns"][0]) / 1e6
    st._tracks[("X", "2024-01-02", "k")] = tr
    st.track = lambda tk, d: tr
    clock = float(tr["t_ms"][len(tr["t_ms"]) // 2]) + 0.0001
    assert len(tr["t_ms"]) > 40                      # enough top-of-book churn for the budget below to bite
    for budget in (10**6, 10):
        h, a = st.view("X", "2024-01-02", 0.0, float(tr["t_ms"][-1]), clock, budget=budget)
        assert h["n"] > 0 and (a["t"] <= clock).all()
        assert h["mode"] == ("raw" if budget > 1000 else "sampled")


# ------------------------------------------------------------------ heatmap raster
def snapshots(act, side, px, sz, oid, ts):
    """Brute force: after every message, the resting size and order count per (price, is_ask), recomputed from the open-order list (no tracking)."""
    orders, snaps = {}, []
    for a, sd, p, s_, o, t in zip(act, side, px, sz, oid, ts):
        if a == "A":
            orders[o] = [sd == "A", p, s_]
        elif a == "C" and o in orders:
            orders[o][2] -= s_
            if orders[o][2] <= 0:
                del orders[o]
        elif a == "M":
            r = orders.setdefault(o, [sd == "A", p, 0]); r[1], r[2] = p, s_
        elif a == "R":
            orders.clear()
        cur = {}
        for k, pp, ss in orders.values():
            if ss > 0:
                z = cur.get((pp, k), (0, 0)); cur[(pp, k)] = (z[0] + ss, z[1] + 1)
        snaps.append(cur)
    return snaps


def state_at(snaps, ts, t):
    i = int(np.searchsorted(np.asarray(ts), t, side="right")) - 1
    return snaps[i] if i >= 0 else {}


def raster_ref(msgs, t_lo, bin_ns, nx, end_ns, p0, h, ny, peak):
    """Brute force: per bin, the state is sampled at the bin start and at every distinct message time inside the bin (state = all messages with ts <= that
    time); a state counts for the duration until the next sample. Peak = the largest size over samples (positive durations only); mean = time-weighted."""
    snaps = snapshots(*msgs)
    ts = np.asarray(msgs[5])
    out = np.zeros((ny, nx), np.uint8)
    nvalid = 0
    for col in range(nx):
        bs = t_lo + col * bin_ns
        if bs >= end_ns:
            break
        be = min(bs + bin_ns, end_ns); nvalid += 1
        times = [bs] + sorted({int(t) for t in ts if bs < t < be})
        area, mx = {}, {}
        for j, t in enumerate(times):
            dur = (times[j + 1] if j + 1 < len(times) else be) - t
            for key, (size, _) in state_at(snaps, ts, t).items():
                area[key] = area.get(key, 0.0) + size * float(dur)
                mx[key] = max(mx.get(key, 0), size)
        for (pxi, isask), ar in area.items():
            v = float(mx[(pxi, isask)]) if peak else ar / float(be - bs)
            if v > 0:
                row = int((pxi / 1e9 - p0) / h + 1e-6)
                if 0 <= row < ny:
                    out[row, col] = max(out[row, col], 2 * M.q_of(v) + int(isask))
    return out, nvalid


def _raster_inputs(seed):
    d = synth(3000, seed)
    tr = M.build_track(*d)
    t_first, t_last = int(tr["ev_t"][0]), int(tr["ev_t"][-1])
    bin_ns = max((t_last - t_first) // 23, 1)
    lo = t_first + (t_last - t_first) // 7
    return d, tr, lo, bin_ns


def _grid(tr):
    px = tr["lvl_px"]; p0 = float(px.min()) - 0.004; h = 0.015
    return p0, h, int(np.ceil((px.max() - p0) / h)) + 1


@pytest.mark.parametrize("seed", [1, 2, 3, 4])
@pytest.mark.parametrize("peak", [True, False])
def test_raster_matches_brute_force(seed, peak):
    d, tr, lo, bin_ns = _raster_inputs(seed)
    p0, h, ny = _grid(tr)
    for end in (lo + 40 * bin_ns, lo + 11 * bin_ns + bin_ns // 3):                  # a long end, and a clock inside a bin
        got, nv = M._raster_nb(tr["ev_t"], tr["ev_key"], tr["ev_sz"], tr["lvl_px"], np.int64(lo), np.int64(bin_ns), 24, np.int64(end), p0, h, ny, M.SMAX_LOG, peak)
        ref, nvr = raster_ref(d, lo, bin_ns, 24, end, p0, h, ny, peak)
        assert nv == nvr
        np.testing.assert_array_equal(got, ref)
        assert got.max() > 0 and (got & 1).any() and (~got[got > 0] & 1).any()       # both sides appear


def test_peak_shows_a_flash_the_mean_washes_out():
    # one 500-share ask exists for 1 us inside a 1 ms bin: the mean is ~0.5 share (q=2), the peak is the full 500 (q=q_of(500))
    t = 10**18
    d = (["A", "C"], ["A", "A"], [100 * 10**9] * 2, [500, 500], [1, 1], [t + 100_000, t + 101_000])
    tr = M.build_track(*d)
    args = (tr["ev_t"], tr["ev_key"], tr["ev_sz"], tr["lvl_px"], np.int64(t), np.int64(1_000_000), 1, np.int64(t + 1_000_000), 99.99, 0.02, 2, M.SMAX_LOG)
    pk, _ = M._raster_nb(*args, True); mn, _ = M._raster_nb(*args, False)
    assert pk.max() == 2 * M.q_of(500) + 1 and mn.max() == 2 * M.q_of(0.5 + 0.0) + 1 and pk.max() > mn.max()


@pytest.mark.parametrize("seed", [1, 2, 5])
@pytest.mark.parametrize("peak", [True, False])
def test_raster_at_a_clock_equals_the_raster_built_from_the_messages_before_it(seed, peak):
    """No look-ahead, the strong form: with the clock set, the picture equals the one built from only the messages with ts <= clock."""
    d, tr, lo, bin_ns = _raster_inputs(seed)
    p0, h, ny = _grid(tr)
    ts = np.asarray(d[5])
    for clock in (lo + 9 * bin_ns + bin_ns // 2, lo + 5 * bin_ns, int(ts[len(ts) // 2])):
        k = int(np.searchsorted(ts, clock, side="right"))
        cut = M.build_track(*[x[:k] for x in d])
        a, nva = M._raster_nb(cut["ev_t"], cut["ev_key"], cut["ev_sz"], cut["lvl_px"], np.int64(lo), np.int64(bin_ns), 24, np.int64(clock + 1), p0, h, ny, M.SMAX_LOG, peak)
        full, nvb = M._raster_nb(tr["ev_t"], tr["ev_key"], tr["ev_sz"], tr["lvl_px"], np.int64(lo), np.int64(bin_ns), 24, np.int64(clock + 1), p0, h, ny, M.SMAX_LOG, peak)
        assert nva == nvb
        np.testing.assert_array_equal(a, full)                          # the future messages change nothing at or before the clock
        assert not full[:, nvb:].any()                                  # and nothing is drawn past it


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_book_snapshot_matches_brute_force(seed):
    d = synth(1500, seed)
    tr = M.build_track(*d)
    snaps = snapshots(*d); ts = np.asarray(d[5])
    px = tr["lvl_px"]
    for t in (ts[0] - 1, ts[10], ts[len(ts) // 3] + 1, ts[-1], ts[-1] + 10**9, int(ts[400])):
        sz, cn = M._snap_nb(tr["ev_t"], tr["ev_key"], tr["ev_sz"], tr["ev_n"], np.int64(t), px.size * 2)
        ref = state_at(snaps, ts, t)
        got = {(int(round(px[k >> 1] * 1e9)), bool(k & 1)): (int(sz[k]), int(cn[k])) for k in np.flatnonzero(sz)}
        assert got == ref
        assert not cn[sz == 0].any()                                    # no orders where nothing rests


def _store_with(seed, n=3000):
    from Terminal.replay_terminal.day_store import session_window
    st = M.MboStore(); date = "2024-01-02"; t0400 = session_window(date)[2]
    tr = M.build_track(*synth(n, seed))
    shift = t0400 + 10**9 - tr["ev_t"][0]
    for k in ("ev_t", "t_ns", "tr_t"):
        tr[k] = tr[k] + shift
    tr["t_ms"] = (tr["t_ns"] - t0400) / 1e6
    st.track = lambda tk, d: tr
    return st, tr, date, t0400


def test_heat_header_shape_and_clock():
    st, tr, date, t0400 = _store_with(4)
    span_ms = (tr["ev_t"][-1] - t0400) / 1e6 + 1.0
    p0, p1 = float(tr["lvl_px"].min()) - 0.01, float(tr["lvl_px"].max()) + 0.01
    for agg in ("peak", "mean"):
        h, a = st.heat("X", date, 999.0, span_ms, p0, p1, None, px_ms=(span_ms - 999.0) / 64, rows_px=32, agg=agg)
        assert h["mode"] == "heat" and a["c"].dtype == np.uint8 and a["c"].size == h["nx"] * h["ny"] == h["n"]
        assert h["bin_ms"] * 1e6 == h["bin_ns"] and h["bin_ms"] <= (span_ms - 999.0) / 64 + 1e-9        # a column is never wider than a pixel
        assert h["n_cols_done"] == h["nx"] and a["c"].max() > 0 and h["p0"] <= p0 + 1e-9 and h["p0"] + h["ny"] * h["h"] >= p1 - 1e-9
        clock = 999.0 + (span_ms - 999.0) * 0.4                           # a replay clock inside the day: later columns empty, earlier ones identical
        h2, a2 = st.heat("X", date, 999.0, span_ms, p0, p1, clock, px_ms=(span_ms - 999.0) / 64, rows_px=32, agg=agg)
        assert h2["clock_ms"] == clock and h2["bin_ns"] == h["bin_ns"] and h2["col0"] == h["col0"] and h2["nx"] < h["nx"]
        assert h2["n_cols_done"] == h2["nx"] - 1 or h2["n_cols_done"] == h2["nx"]
        k = h2["n_cols_done"]
        np.testing.assert_array_equal(a2["c"].reshape(h2["ny"], h2["nx"])[:, :k], a["c"].reshape(h["ny"], h["nx"])[:, :k])


def test_heat_strip_on_the_held_grid_equals_the_same_columns_of_the_full_picture():
    """The client extends what it holds with a strip on the grid it holds; that must equal re-fetching everything."""
    st, tr, date, t0400 = _store_with(6)
    span_ms = (tr["ev_t"][-1] - t0400) / 1e6 + 1.0
    p0, p1 = float(tr["lvl_px"].min()) - 0.01, float(tr["lvl_px"].max()) + 0.01
    h, a = st.heat("X", date, 999.0, span_ms, p0, p1, None, px_ms=(span_ms - 999.0) / 64, rows_px=20)
    full = a["c"].reshape(h["ny"], h["nx"])
    c_a, c_b = 10, 40
    t0 = h["t_lo_ms"] + c_a * h["bin_ms"] + 0.25 * h["bin_ms"]; t1 = h["t_lo_ms"] + c_b * h["bin_ms"] - 0.25 * h["bin_ms"]          # inside the first and the last strip column
    h2, a2 = st.heat("X", date, t0, t1, h["p0"], h["p0"] + h["ny"] * h["h"], None, bin_ns=h["bin_ns"], h=h["h"], ny=h["ny"])
    assert h2["col0"] == h["col0"] + c_a and h2["nx"] == c_b - c_a and h2["ny"] == h["ny"] and h2["p0"] == h["p0"]
    np.testing.assert_array_equal(a2["c"].reshape(h2["ny"], h2["nx"]), full[:, c_a:c_b])


def test_heat_row_height_is_whole_ticks_and_never_below_a_pixel():
    st, tr, date, t0400 = _store_with(3)
    for rows_px in (8, 30, 400):
        h, _ = st.heat("X", date, 999.0, 2e5, 99.9, 100.2, None, px_ms=100.0, rows_px=rows_px)
        k = h["h"] / 0.01
        assert abs(k - round(k)) < 1e-6 and round(k) >= 1
        assert h["ny"] <= max(rows_px, 8) + 1


def test_nice_floor_is_the_largest_125_not_above():
    for x, want in [(0.3, 1), (1, 1), (1.9, 1), (2, 2), (4.99, 2), (5, 5), (9.9, 5), (10, 10), (24, 20), (49_999.0, 20_000), (50_000.0, 50_000)]:
        assert M.nice_floor_ns(x) == want


# ------------------------------------------------------------------ Nasdaq trades and the book probe
def trades_ref(d, lo, hi):
    act, side, px, sz, oid, ts = d
    return [(t, p / 1e9, s_, {"B": 1, "A": -1}.get(sd, 0)) for a, sd, p, s_, o, t in zip(act, side, px, sz, oid, ts) if a == "T" and lo <= t <= hi]


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_trades_raw_match_the_messages_and_never_pass_the_clock(seed):
    from Terminal.replay_terminal.day_store import session_window
    d = synth(3000, seed)
    st, tr, date, t0400 = _store_with(seed)
    shift = tr["tr_t"][0] - [t for a, t in zip(d[0], d[5]) if a == "T"][0]
    ts_all = np.asarray(d[5]) + shift
    lo, hi = int(ts_all[len(ts_all) // 5]), int(ts_all[len(ts_all) * 3 // 5])
    h, a = st.trades("X", date, (lo - t0400) / 1e6, (hi - t0400) / 1e6, None, budget=10**6)
    d2 = (d[0], d[1], d[2], d[3], d[4], list(ts_all))
    ref = trades_ref(d2, lo, hi)
    assert h["mode"] == "raw" and h["n"] == len(ref) > 0
    np.testing.assert_allclose(a["t"] * 1e6 + t0400, [r[0] for r in ref], atol=1.0)
    np.testing.assert_array_equal(a["price"], [r[1] for r in ref]); np.testing.assert_array_equal(a["size"], [r[2] for r in ref]); np.testing.assert_array_equal(a["side"], [r[3] for r in ref])
    clock = (int(ts_all[len(ts_all) // 3]) - t0400) / 1e6
    h2, a2 = st.trades("X", date, (lo - t0400) / 1e6, (hi - t0400) / 1e6, clock, budget=10**6)
    assert (a2["t"] <= clock + 1e-9).all() and h2["n"] == int(((np.asarray([r[0] for r in ref]) - t0400) / 1e6 <= clock).sum())
    assert h2["t1_ms"] == clock


@pytest.mark.parametrize("seed", [1, 2])
def test_trades_aggregated_conserve_shares_and_the_clock_applies_before_summing(seed):
    st, tr, date, t0400 = _store_with(seed)
    t_end = (tr["tr_t"][-1] - t0400) / 1e6 + 1.0
    kw = dict(budget=5, bin_ns=int(t_end * 1e6 // 17) or 1, row_h=0.02)
    h, a = st.trades("X", date, 0.0, t_end, None, **kw)
    assert h["mode"] == "agg" and a["size"].sum() == tr["tr_sz"].sum() and a["n"].sum() == tr["tr_t"].size
    assert (np.diff(a["t"]) >= 0).all()
    clock = (tr["tr_t"][len(tr["tr_t"]) // 2] - t0400) / 1e6
    h2, a2 = st.trades("X", date, 0.0, t_end, clock, **kw)
    keep = tr["tr_t"] <= t0400 + int(clock * 1e6)
    assert a2["size"].sum() == tr["tr_sz"][keep].sum() and a2["n"].sum() == keep.sum()          # the summing never sees a later print
    for side in (-1, 0, 1):                                                                       # per-side totals too
        assert a["size"][a["side"] == side].sum() == tr["tr_sz"][tr["tr_side"] == side].sum()


@pytest.mark.parametrize("seed", [1, 2])
def test_book_endpoint_returns_the_book_at_t_and_stops_at_the_clock(seed):
    st, tr, date, t0400 = _store_with(seed, 1500)
    t_mid = (tr["ev_t"][len(tr["ev_t"]) // 2] - t0400) / 1e6
    lo, hi = float(tr["lvl_px"].min()) - 1, float(tr["lvl_px"].max()) + 1
    h, a = st.book("X", date, t_mid, lo, hi, None)
    sz, cn = M._snap_nb(tr["ev_t"], tr["ev_key"], tr["ev_sz"], tr["ev_n"], np.int64(t0400 + int(t_mid * 1e6)), tr["lvl_px"].size * 2)
    assert a["bsz"].dtype == np.int32 and a["asz"].dtype == np.int32       # BigInt64Array is awkward in JS
    assert a["bsz"].sum() == sz[0::2].sum() and a["asz"].sum() == sz[1::2].sum() and a["bn"].sum() == cn[0::2].sum() and a["an"].sum() == cn[1::2].sum()
    assert h["best_bid"] is None or h["best_bid"] == a["px"][a["bsz"] > 0].max()
    assert h["best_ask"] is None or h["best_ask"] == a["px"][a["asz"] > 0].min()
    h2, a2 = st.book("X", date, t_mid + 1e6, lo, hi, t_mid)                     # asked for the future of the clock: the book at the clock
    np.testing.assert_array_equal(a2["bsz"], a["bsz"]); np.testing.assert_array_equal(a2["asz"], a["asz"]); assert h2["t_ms"] == t_mid


def test_heat_never_returns_more_columns_than_the_cap_and_steps_the_ladder_up():
    st, tr, date, t0400 = _store_with(2)
    h, a = st.heat("X", date, 0.0, 5e7, 99.9, 100.2, None, px_ms=0.001, rows_px=40)       # a microsecond column over most of a day: would be 5e13 columns
    assert h["nx"] <= 14000 and a["c"].size == h["nx"] * h["ny"]
    k = np.log10(h["bin_ns"] / (10 ** np.floor(np.log10(h["bin_ns"]))))                    # still a 1-2-5 width
    assert round(10 ** k) in (1, 2, 5)


def test_concurrent_cold_requests_build_a_track_once(monkeypatch, tmp_path):
    """The chart asks for heat, prints, book and lines at once on a cold day: one build, one cache file, every caller gets the same track."""
    import threading
    day = ("ZZZ", "2021-03-03")
    monkeypatch.setattr(M, "CACHE", tmp_path)
    st = M.MboStore()
    csv = tmp_path / "x.csv"; csv.write_text("x")
    monkeypatch.setattr(st, "inventory", lambda: {day: {"sha256": "ab" * 32, "file": "x.csv"}})
    monkeypatch.setattr(M.C, "REPO", tmp_path)
    d = synth(800, 7)
    calls = []

    def fake_read(path):
        calls.append(1)
        import time; time.sleep(0.2)                                    # long enough for every thread to be waiting
        return {"ts_event": np.asarray(d[5]), "action": np.asarray(d[0]), "side": np.asarray(d[1]), "price": np.asarray(d[2]), "size": np.asarray(d[3]), "order_id": np.asarray(d[4])}
    monkeypatch.setattr(M, "read_mbo_csv", fake_read)
    out = []
    ths = [threading.Thread(target=lambda: out.append(st.track(*day))) for _ in range(4)]
    [t.start() for t in ths]; [t.join() for t in ths]
    assert len(calls) == 1 and len(out) == 4 and all(o is out[0] for o in out)
    assert len(list(tmp_path.glob("*.npz"))) == 1 and not list(tmp_path.glob("*.tmp.npz"))


# ---------------------------------------------------------------- L2 from L3 (the L2 panel's feed)
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_ladder_is_the_l3_book_summed_per_price_level(seed):
    """Every level's size and order count equals a brute-force sum over the open orders; sides are ordered nearest the touch first; totals cover the whole book."""
    st, tr, date, t0400 = _store_with(seed, 1500)
    ev_t = tr["ev_t"]
    for frac in (0.1, 0.4, 0.8, 1.0):
        t_ms = (ev_t[int(frac * (len(ev_t) - 1))] - t0400) / 1e6
        h, a = st.ladder("X", date, t_ms, 400, None)
        sz, cn = M._snap_nb(ev_t, tr["ev_key"], tr["ev_sz"], tr["ev_n"], np.int64(t0400 + int(round(t_ms * 1e6))), tr["lvl_px"].size * 2)
        px = tr["lvl_px"]
        want_b = {float(px[k]): (int(sz[2 * k]), int(cn[2 * k])) for k in range(px.size) if sz[2 * k] > 0}
        want_a = {float(px[k]): (int(sz[2 * k + 1]), int(cn[2 * k + 1])) for k in range(px.size) if sz[2 * k + 1] > 0}
        assert {float(p): (int(s), int(n)) for p, s, n in zip(a["bpx"], a["bsz"], a["bn"])} == want_b
        assert {float(p): (int(s), int(n)) for p, s, n in zip(a["apx"], a["asz"], a["an"])} == want_a
        assert (np.diff(a["bpx"]) < 0).all() and (np.diff(a["apx"]) > 0).all()                      # nearest the touch first
        assert h["bid_total"] == sum(s for s, _ in want_b.values()) and h["ask_total"] == sum(s for s, _ in want_a.values())
        assert h["n_bid_levels"] == len(want_b) and h["n_ask_levels"] == len(want_a)
        assert h["best_bid"] == (max(want_b) if want_b else None) and h["best_ask"] == (min(want_a) if want_a else None)
        rb = [p for p, (s, _) in want_b.items() if s >= M.ROUND_LOT]; ra = [p for p, (s, _) in want_a.items() if s >= M.ROUND_LOT]
        assert h["rbid"] == (max(rb) if rb else None) and h["rask"] == (min(ra) if ra else None)


def test_ladder_depth_caps_each_side_and_keeps_the_nearest_levels():
    st, tr, date, t0400 = _store_with(2, 1500)
    t_ms = (tr["ev_t"][-1] - t0400) / 1e6
    full_h, full = st.ladder("X", date, t_ms, 400, None)
    h, a = st.ladder("X", date, t_ms, 2, None)
    assert a["bpx"].size <= 2 and a["apx"].size <= 2 and h["n"] == a["bpx"].size + a["apx"].size
    np.testing.assert_array_equal(a["bpx"], full["bpx"][:2]); np.testing.assert_array_equal(a["asz"], full["asz"][:2])
    assert h["n_bid_levels"] == full_h["n_bid_levels"]                      # totals are about the whole book, not the rows sent


def test_ladder_playback_is_incremental_and_equals_a_cold_snapshot_in_any_order():
    """Forward steps advance a running snapshot, a seek back restarts it: every answer equals one computed from nothing."""
    st, tr, date, t0400 = _store_with(3, 2500)
    ev_t = tr["ev_t"]; order = [0.3, 0.31, 0.5, 0.2, 0.9, 0.9, 0.05, 1.0, 0.6]
    for f in order:
        t_ms = (ev_t[int(f * (len(ev_t) - 1))] - t0400) / 1e6
        h, a = st.ladder("X", date, t_ms, 400, None)
        cold = M._Snap(tr["lvl_px"].size * 2)
        sz, cn, _ = cold.at(tr, np.int64(t0400 + int(round(t_ms * 1e6))), lambda s, c, j: (s.copy(), c.copy(), j))
        assert int(a["bsz"].sum()) == int(sz[0::2].sum()) and int(a["asz"].sum()) == int(sz[1::2].sum())
        assert int(a["bn"].sum()) == int(cn[0::2].sum()) and int(a["an"].sum()) == int(cn[1::2].sum())


def test_ladder_never_applies_a_message_after_the_clock_and_has_nothing_before_the_open():
    st, tr, date, t0400 = _store_with(1, 1500)
    ev_t = tr["ev_t"]; t_mid = (ev_t[len(ev_t) // 2] - t0400) / 1e6
    h, a = st.ladder("X", date, t_mid, 400, None)
    h2, a2 = st.ladder("X", date, t_mid + 5e6, 400, t_mid)                  # asked for the future of the clock: the book at the clock
    for k in a:
        np.testing.assert_array_equal(a[k], a2[k])
    assert h2["t_ms"] == t_mid and h2["n_events"] == h["n_events"]
    hb, ab = st.ladder("X", date, -1000.0, 400, None)                        # before the first message (and before the 04:00 axis origin): nothing rests
    assert hb["has"] and hb["n"] == 0 and hb["n_events"] == 0 and hb["best_bid"] is None and ab["bpx"].size == 0
    h0, a0 = st.ladder("X", date, 0.0, 400, None)                             # before the first message of the track
    assert h0["n_events"] == 0 and a0["apx"].size == 0 and h0["first_ms"] > 0


def test_ladder_last_print_is_the_last_nasdaq_trade_at_or_before_the_instant():
    st, tr, date, t0400 = _store_with(4, 3000)
    tt = tr["tr_t"]; i = len(tt) // 2
    h, _ = st.ladder("X", date, (tt[i] - t0400) / 1e6, 400, None)
    assert h["last"] is not None and abs(h["last"]["t_ms"] - (tt[i] - t0400) / 1e6) < 1e-9 and h["last"]["px"] == tr["tr_px"][i] and h["last"]["sz"] == int(tr["tr_sz"][i])
    hb, _ = st.ladder("X", date, (tt[0] - t0400) / 1e6 - 1.0, 400, None)
    assert hb["last"] is None
