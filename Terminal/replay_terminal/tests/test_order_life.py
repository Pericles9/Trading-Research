"""order_life.py against a plain-loop replay, against the two independent book rebuilds on a real day, and under the Replay clock; legs.py for causality."""
import json

import numpy as np
import pytest

from Terminal.replay_terminal import legs as LG, mbo_store as M, order_life as OL

T0 = 1_700_000_000_000_000_000


def tape(seed=0, n=3000):
    """A random but legal message tape: adds, fills (F then C), moves (C then A at one stamp), pulls, partial cancels, hidden prints, one clear."""
    r = np.random.default_rng(seed); rows = []; live = {}; t = T0 + 10 ** 9; oid = 1
    for i in range(n):
        t += int(r.integers(1, 400_000_000)); u = r.random()
        def add():
            nonlocal oid
            ask = bool(r.random() < .5); px = 1000 + (int(r.integers(1, 30)) if ask else -int(r.integers(1, 30))); s = int(r.integers(1, 900))
            live[oid] = [ask, px, s]; rows.append((t, "A", "A" if ask else "B", px, s, oid)); oid += 1; return ask
        if u < .5 or not live:
            add()
        elif i == n // 2:
            rows.append((t, "R", "N", 0, 0, 0)); live.clear()
        elif u < .55:
            rows.append((t, "T", "N", 1000, 50, 0))
        else:
            k = list(live)[int(r.integers(len(live)))]; ask, px, s = live[k]; q = s if r.random() < .6 else int(r.integers(1, s + 1)); sd = "A" if ask else "B"
            if u < .7:
                rows += [(t, "T", "B" if ask else "A", px, q, 0), (t, "F", sd, px, q, k)]
            rows.append((t, "C", sd, px, q, k)); live[k][2] -= q
            if live[k][2] == 0: del live[k]
            if u > .88 and q == s:
                ask2 = ask; p2 = px + (1 if ask else -1); live[oid] = [ask2, p2, s]; rows.append((t, "A", sd, p2, s, oid)); oid += 1
    ts, a, s, p, z, o = map(list, zip(*rows))
    return {"ts": np.array(ts), "action": np.array(a), "side": np.array(s), "price": np.array(p, np.int64) * 10 ** 7, "size": np.array(z, np.int64), "order_id": np.array(o, np.int64)}


def reference(d):
    """Plain loops: lives, and per-second rows recomputed from the set of live orders."""
    n = len(d["ts"]); L = []; cur = {}; secs = {}; pend = {}
    best = lambda ask: (min if ask else max)((o["px"] for o in L if o["end"] == 0 and o["ask"] == ask), default=None)
    near = lambda px, ask: (lambda b: True if b is None else (px <= b * 1.01 if ask else px >= b * .99))(best(ask))
    order = []
    for i in range(n):
        t, a, sd, z, k = int(d["ts"][i]), d["action"][i], d["side"][i], int(d["size"][i]), int(d["order_id"][i]); px = d["price"][i] / 1e9; ask = sd == "A"
        sec = -((T0 - t) // 10 ** 9)
        if sec not in secs:
            if order: snap(secs[order[-1]], L, order[-1])
            secs[sec] = dict.fromkeys(OL.SEC_COLS, 0.0); order.append(sec)
        S = secs[sec]; S["msgs"] += 1; x = "a" if ask else "b"
        if a == "A":
            if near(px, ask): S["add_" + x] += z * px
            L.append(dict(ask=ask, px=px, sz=z, left=z, t0=t, t1=None, fill=0, end=0, ahead=sum(o["left"] for o in L if o["end"] == 0 and o["ask"] == ask and o["px"] == px))); cur[k] = L[-1]
        elif a == "F": pend[k] = pend.get(k, 0) + z
        elif a == "C":
            o = cur[k]; kind = 1 if pend.get(k, 0) > 0 else 2 if i + 1 < n and d["action"][i + 1] == "A" and d["ts"][i + 1] == t and d["side"][i + 1] == sd else 3
            if kind == 1: pend[k] -= z; o["fill"] += z
            if kind == 1 or near(px, ask): S[{1: "fill_", 2: "move_", 3: "pull_"}[kind] + x] += z * px
            o["left"] -= z
            if o["left"] == 0: o["t1"] = t; o["end"] = kind
        elif a == "T": S["prt"] += z * px; S["hid"] += z * px * (sd == "N")
        elif a == "R":
            for o in L:
                if o["end"] == 0: o["t1"] = t; o["end"] = 3
    snap(secs[order[-1]], L, order[-1])
    return L, order, secs


def snap(S, L, sec):
    te = T0 + sec * 10 ** 9
    for ask, x in ((False, "b"), (True, "a")):
        q = [o for o in L if o["end"] == 0 and o["ask"] == ask]
        b = (min if ask else max)((o["px"] for o in q), default=np.nan); S["ask" if ask else "bid"] = b
        q = [o for o in q if (o["px"] <= b * 1.01 if ask else o["px"] >= b * .99)]
        S["dep_" + x] = sum(o["left"] * o["px"] for o in q); S["n_" + x] = len(q); S["big_" + x] = max((o["left"] * o["px"] for o in q), default=0)
        S["old_" + x] = sum(o["left"] * o["px"] for o in q if o["t0"] <= te - OL.OLD_NS)


@pytest.mark.parametrize("seed", [0, 1, 2])
def test_tables_equal_a_plain_loop_replay(seed):
    d = tape(seed); got = OL.build(d, T0); L, order, secs = reference(d)
    assert got["o_t0"].size == len(L)
    for c, k in (("o_ask", "ask"), ("o_px", "px"), ("o_sz", "sz"), ("o_t0", "t0"), ("o_fill", "fill"), ("o_end", "end"), ("o_ahead", "ahead")):
        np.testing.assert_allclose(got[c].astype(float), [float(o[k]) for o in L], err_msg=c)
    np.testing.assert_array_equal([o["t1"] for o in L if o["end"]], got["o_t1"][got["o_end"] > 0])
    np.testing.assert_array_equal(got["t"], np.array(order) * 1000.0)
    for c in OL.SEC_COLS:
        np.testing.assert_allclose(got[c], [secs[s][c] for s in order], atol=1e-6, err_msg=c)
    assert set(np.unique(got["o_end"])) == {0, 1, 2, 3}


class _Inv:
    def inventory(self): return {("X", "2023-03-01"): {"sha256": "0" * 64, "file": "none"}}


def store(d):
    s = OL.OrderStore(_Inv()); s._days[("X", "2023-03-01", "0" * 12)] = {**OL.build(d, T0), "t0400": T0}; return s


def cut(d, clock_ms):
    m = d["ts"] <= T0 + int(clock_ms * 1e6); return {k: v[m] for k, v in d.items()}


def test_every_view_at_a_clock_equals_the_view_of_a_tape_that_stops_there():
    """The replay-equivalence check: nothing after the clock (how an order ended, a later fill) can reach the screen."""
    d = tape(4); full = store(d); args = ("X", "2023-03-01")
    for clock in (90_000.5, 201_234.0, 333_333.0):
        part = store(cut(d, clock))
        for show in ("all", "filled", "pulled", "moved", "resting"):
            (h1, a), (h2, b) = (s.orders(*args, 20_000, 500_000, 0, 99, clock, show=show, min_life_ms=50) for s in (full, part))
            assert h1 == h2 and h1["n"] > 0
            for k in a: np.testing.assert_array_equal(a[k], b[k], err_msg=f"{show} {k}")
        # the bin under the clock holds only whole seconds stamped at or before it
        (h1, a), (h2, b) = (s.queue(*args, 500_000, 8, clock) for s in (full, part))
        assert h1 == h2
        for k in a: np.testing.assert_array_equal(a[k], b[k], err_msg=k)
        (h1, a), (h2, b) = (s.flow(*args, 0, 500_000, clock) for s in (full, part))
        assert h1 == h2 and h1["n"] > 0
        for k in a: np.testing.assert_array_equal(a[k], b[k], err_msg=k)
        assert full.legs(*args, clock) == part.legs(*args, clock)


def test_a_partly_filled_order_that_is_still_resting_shows_only_the_fill_so_far():
    d = {"ts": T0 + np.array([1, 2, 2, 2, 9, 9, 9]) * 10 ** 9, "action": np.array(list("ATFCTFC")), "side": np.array(list("ABAABAA")), "price": np.full(7, 10 ** 10),
         "size": np.array([500, 100, 100, 100, 400, 400, 400]), "order_id": np.array([7, 0, 7, 7, 0, 7, 7])}
    s = store(d); _, a = s.orders("X", "2023-03-01", 0, 20_000, 0, 99, 5_000)
    assert a["end"].tolist() == [OL.RESTING] and a["fill"].tolist() == [100] and a["t1"].tolist() == [5_000.0]
    _, a = s.orders("X", "2023-03-01", 0, 20_000, 0, 99, None)
    assert a["end"].tolist() == [OL.FILLED] and a["fill"].tolist() == [500]
    _, q = s.queue("X", "2023-03-01", 5_000, 5, None)
    assert q["o_left"].tolist() == [400]


def test_the_budget_keeps_the_orders_with_most_shares_times_time_and_says_how_many_it_left_out():
    h, a = store(tape(5)).orders("X", "2023-03-01", 0, 900_000, 0, 99, None, budget=100)
    assert h["n"] == 100 < h["n_match"]


DAYS = sorted((r["ticker"], r["date"]) for r in map(json.loads, filter(str.strip, M.MANIFEST.read_text(encoding="utf-8").splitlines())) if r.get("status") == "bought" and r["date"][:4] == "2023" and 10_000 < r["records"] < 40_000
              and M.raw_file(r).exists())[::400][:3] if M.MANIFEST.exists() else []


@pytest.mark.skipif(not DAYS, reason="no 2023 order files on this machine")
@pytest.mark.parametrize("tk,date", DAYS)
def test_real_day_agrees_with_the_feed_book_and_the_chart_book(tk, date):
    from Terminal.replay_terminal.day_store import session_window
    from Terminal.replay_terminal.indicators import _mbo as MB
    t0 = session_window(date)[2]; g = OL.build(OL.read_raw(MB.raw_path(tk, date), recv=True), t0); r = MB.build_day(tk, date)
    _, i, j = np.intersect1d(g["t"], r["t"], return_indices=True)
    late = 54_000_000                                          # the feed also has rows for the 19:00 snapshot, which this reader drops
    assert np.setdiff1d(r["t"][r["t"] < late], g["t"]).size == 0 and i.size > 500
    np.testing.assert_allclose(g["bid"][i], r["bid1"][j], atol=1e-6); np.testing.assert_allclose(g["ask"][i], r["ask1"][j], atol=1e-6)
    np.testing.assert_allclose(g["fill_b"][i], r["fill_b"][j], rtol=1e-6, atol=1e-6); np.testing.assert_allclose(g["fill_a"][i], r["fill_a"][j], rtol=1e-6, atol=1e-6)
    # the queue's shares per level equal the ladder's, mid-session
    st = M.MboStore(); q = OL.OrderStore(st); T = 6.5 * 3_600_000
    _, a = q.queue(tk, date, T, 8, T); _, b = st.ladder(tk, date, T, 8, T)
    tot = np.array([a["o_left"][o:o + c].sum() for o, c in zip(a["off"], a["cnt"])])
    np.testing.assert_allclose(a["px"][a["ask"] == 0], b["bpx"]); np.testing.assert_array_equal(tot[a["ask"] == 0], b["bsz"]); np.testing.assert_array_equal(tot[a["ask"] == 1], b["asz"]); np.testing.assert_array_equal(a["cnt"][a["ask"] == 1], b["an"])


# ---------------------------------------------------------------- legs
def test_a_drawn_path_gets_the_labels_a_person_would_give_it():
    seg = lambda a, b, n: np.linspace(a, b, n, endpoint=False)
    m = np.r_[np.full(100, 10.0), seg(10, 11, 120), seg(11, 10.8, 40), seg(10.8, 10.9, 60), seg(10.9, 11.6, 60), np.full(100, 11.5), seg(11.5, 10.9, 60), np.full(50, 10.9)]
    _, s, p = LG.run(m)
    assert [LG.NAMES[int(k)] for k in s[:, 0]][:5] == ["leg", "pause", "leg", "pause", "pullback"]
    assert [LG.EXIT[int(e)] for e in p[:, 4]] == ["up", "down"]
    assert abs(p[0, 1] - 220) <= 1 and p[0, 2] - p[0, 1] == 60


def test_the_state_at_a_second_never_depends_on_later_prices():
    r = np.random.default_rng(3)
    for k in range(6):
        m = 5 * np.exp(np.cumsum(r.normal(0, .002, 6000))); st, _, pz = LG.run(m)
        assert set(np.unique(st)) == {0, 1, 2, 3} or len(pz) > 3
        for c in r.integers(700, 6000, 5):
            st2, _, pz2 = LG.run(m[:c]); np.testing.assert_array_equal(st[:c], st2)
            np.testing.assert_array_equal(pz[pz[:, 2] < c][:, :3], pz2[:, :3])
            done = pz2[:, 4] > 0; np.testing.assert_array_equal(pz2[done], pz[:len(pz2)][done])
