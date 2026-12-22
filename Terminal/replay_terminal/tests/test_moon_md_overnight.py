"""Overnight holds and later sessions (Settings.hold_sessions / hold_exit / day_offset, backtest/moon_md_sessions.py), checked against a plain-loop reference on multi-session synthetic tapes,
plus: the options are invisible when unused (same hash, same trades), Replay equivalence across the night, borrow per calendar day, and one real event re-anchored on T+1."""
import numpy as np
import pytest

from Terminal.replay_terminal.backtest.engine import DAY_MS, NEW_SETTINGS_DEFAULTS, SESSIONS, Market, Settings, simulate
from Terminal.replay_terminal.backtest.strategy import Exits, Plan, Size, flat_at_ms
from Terminal.replay_terminal.indicators._feed import H, RTH_CLOSE, RTH_OPEN

from test_backtest_engine import Fake

SEC = 1000.0


def two_day_tape(seed, n_slots=3):
    """Quotes over 04:00-20:00 of n_slots consecutive slots (a thin night book: post / pre quotes are wide and sparse), prints at the mids."""
    rng = np.random.default_rng(seed)
    qts, mids, halfs = [], [], []
    m = 5.0
    for k in range(n_slots):
        for lo, hi, n, w in ((0.0, RTH_OPEN, 150, 0.02), (RTH_OPEN, RTH_CLOSE, 3000, 0.003), (RTH_CLOSE, 16 * H, 150, 0.02)):
            t = np.sort(rng.uniform(lo, hi, n)) + k * DAY_MS
            path = m * np.exp(np.cumsum(rng.normal(0, 0.002, n)))
            m = float(path[-1])
            qts.append(t), mids.append(path), halfs.append(path * rng.uniform(0.2, 1.0, n) * w)
        if k == 0:
            m *= float(rng.choice([0.85, 1.15]))                     # an overnight gap
    qt, mid, half = np.concatenate(qts), np.concatenate(mids), np.concatenate(halfs)
    bid, ask = np.round(mid - half, 4), np.round(mid + half, 4)
    z = np.full(qt.size, 500.0)
    return qt, bid, ask, z, z, np.ones(qt.size, bool), qt.copy(), mid, z


def ref_trades(arrs, g, enter, side, st, exits):
    """Plain loop: one position at a time, entry at the touch of the last quote <= decision + latency (skip if stale), exits = the first in-window quote crossing stop/target (closing side), else the
    hold exit time; the exit fills at the last quote <= trigger + latency, or the first quote after it when that one is from an earlier session."""
    qt, bid, ask = arrs[0], arrs[1], arrs[2]
    lo, hi = SESSIONS[st.session]
    t_hi = st.hold_sessions * DAY_MS + (flat_at_ms(st.hold_exit) if st.hold_exit else hi)
    lat = st.order_latency_ms
    out, free = [], -np.inf
    short = side == "short"
    for i in range(g.size):
        if not enter[i] or not (lo <= g[i] < hi) or g[i] < free or g[i] + lat >= hi:
            continue
        ts = g[i] + lat
        j = int(np.searchsorted(qt, ts, "right")) - 1
        if j < 0 or ts - qt[j] > st.max_stale_ms:
            continue
        px = bid[j] if short else ask[j]
        t_in = ts
        T, why = t_hi, "session_end"
        for q in range(j + 1, qt.size):
            if qt[q] > t_hi:
                break
            loc = qt[q] - np.floor(qt[q] / DAY_MS) * DAY_MS
            if st.hold_sessions and not (lo <= loc < hi):
                continue
            c = ask[q] if short else bid[q]
            sgn = -1.0 if short else 1.0
            if exits.stop_bp and sgn * c <= sgn * px * (1 - sgn * exits.stop_bp / 1e4):
                T, why = qt[q], "stop"
                break
            if exits.target_bp and sgn * c >= sgn * px * (1 + sgn * exits.target_bp / 1e4):
                T, why = qt[q], "target"
                break
        tx = T + lat
        k = int(np.searchsorted(qt, tx, "right")) - 1
        if st.hold_sessions and np.floor(qt[k] / DAY_MS) < np.floor(tx / DAY_MS):
            k += 1
        xp = ask[k] if short else bid[k]
        out.append({"entry_t": t_in, "entry_px": px, "exit_px": xp, "exit_reason": why, "exit_t": max(tx, qt[k])})
        free = out[-1]["exit_t"]
    return out


@pytest.mark.parametrize("side", ["short", "long"])
@pytest.mark.parametrize("hold,hold_exit", [(1, "09:35"), (1, None), (2, "10:00")])
def test_overnight_hold_matches_plain_loop(side, hold, hold_exit):
    for seed in range(4):
        arrs = two_day_tape(seed, n_slots=hold + 1)
        g = np.arange(RTH_OPEN, RTH_CLOSE, 30 * SEC)
        rng = np.random.default_rng(100 + seed)
        enter = rng.random(g.size) < 0.002
        enter[g.size - 20] = True                                    # at least one late entry that carries overnight
        exits = Exits(stop_bp=float(rng.choice([800, 1500])), target_bp=float(rng.choice([1000, 2500])))
        st = Settings.from_dict({"step_s": 30.0, "hold_sessions": hold, "hold_exit": hold_exit, "fees": "none"})
        mk = Market(Fake(*arrs), [])
        got, _ = simulate(Plan(enter=enter, exits=exits, size=Size(shares=100), side=side), g, mk, st)
        ref = ref_trades(arrs, g, enter, side, st, exits)
        assert len(got) == len(ref) and len(got) >= 1
        for a, b in zip(got, ref):
            assert a["status"] == "closed"
            assert np.isclose(a["entry_px"], b["entry_px"]) and np.isclose(a["exit_px"], b["exit_px"]), (a, b)
            assert a["exit_reason"] == b["exit_reason"]
        assert any(t["crosses_session"] for t in got)


def test_night_quotes_never_trigger_a_stop():
    """A spike in the post-market of slot 0 would stop a short out under the old rule; with hold_sessions it is outside the window and the stop waits for the next session's RTH."""
    qt = np.array([RTH_CLOSE - 120 * SEC, RTH_CLOSE - 60 * SEC, RTH_CLOSE + 600 * SEC, DAY_MS + RTH_OPEN - 600 * SEC, DAY_MS + RTH_OPEN + 60 * SEC, DAY_MS + RTH_OPEN + 3600 * SEC])
    bid = np.array([9.99, 9.99, 14.0, 12.0, 9.0, 8.0])
    ask = np.array([10.00, 10.00, 15.0, 13.0, 9.01, 8.01])
    z = np.full(qt.size, 100.0)
    mk = Market(Fake(qt, bid, ask, z, z, np.ones(qt.size, bool), qt.copy(), (bid + ask) / 2, z), [])
    g = np.array([RTH_CLOSE - 100 * SEC])
    st = Settings.from_dict({"hold_sessions": 1, "hold_exit": "11:00", "order_latency_ms": 0.0})
    tr, _ = simulate(Plan(enter=np.array([True]), exits=Exits(stop_bp=2000), size=Size(shares=100), side="short"), g, mk, st)
    assert tr[0]["exit_reason"] == "session_end" and tr[0]["exit_px"] == 8.01 and tr[0]["crosses_session"]
    st0 = Settings.from_dict({"order_latency_ms": 0.0, "session": "all"})          # the old single-session rule on the 'all' window: the night spike stops it
    tr0, _ = simulate(Plan(enter=np.array([True]), exits=Exits(stop_bp=2000), size=Size(shares=100), side="short"), g, mk, st0)
    assert tr0[0]["exit_reason"] == "stop"


def test_stale_exit_waits_for_a_fresh_quote():
    qt = np.array([RTH_CLOSE - 120 * SEC, DAY_MS + RTH_OPEN + 300 * SEC])               # nothing on the next morning until 09:35: last night's quote is not a fill
    bid, ask = np.array([9.99, 7.00]), np.array([10.0, 7.02])
    z = np.full(2, 100.0)
    mk = Market(Fake(qt, bid, ask, z, z, np.ones(2, bool), qt.copy(), (bid + ask) / 2, z), [])
    st = Settings.from_dict({"hold_sessions": 1, "hold_exit": "09:31", "order_latency_ms": 0.0})
    tr, _ = simulate(Plan(enter=np.array([True]), exits=Exits(), size=Size(shares=100), side="short"), np.array([RTH_CLOSE - 100 * SEC]), mk, st)
    assert tr[0]["exit_px"] == 7.02 and tr[0]["exit_t"] == qt[1] and tr[0]["exit_reopen"]


def test_borrow_charged_per_calendar_day():
    qt = np.array([RTH_CLOSE - 120 * SEC, DAY_MS + RTH_OPEN + 10 * SEC, DAY_MS + RTH_OPEN + 60 * SEC])
    bid, ask = np.array([9.99, 9.99, 9.99]), np.array([10.0, 10.0, 10.0])
    z = np.full(3, 100.0)
    st = Settings.from_dict({"hold_sessions": 1, "hold_exit": "09:31", "order_latency_ms": 0.0, "borrow_apr": 3.65, "locate_cents": 2.0})
    for dates, days in (({0: "2022-03-04", 1: "2022-03-07"}, 3), ({0: "2022-03-08", 1: "2022-03-09"}, 1)):
        mk = Market(Fake(qt, bid, ask, z, z, np.ones(3, bool), qt.copy(), (bid + ask) / 2, z), [])
        mk.slot_dates = dates
        tr, _ = simulate(Plan(enter=np.array([True]), exits=Exits(), size=Size(shares=100), side="short"), np.array([RTH_CLOSE - 100 * SEC]), mk, st)
        borrow = 3.65 * 9.99 * days / 365.0 * 100.0
        assert np.isclose(tr[0]["net_cents"], -1.0 - 2.0 - borrow), (tr[0]["net_cents"], days)


def test_replay_equivalence_across_the_night():
    arrs = two_day_tape(7, n_slots=2)
    g = np.arange(RTH_OPEN, RTH_CLOSE, 30 * SEC)
    enter = np.random.default_rng(3).random(g.size) < 0.004
    st = Settings.from_dict({"step_s": 30.0, "hold_sessions": 1, "hold_exit": "10:30"})
    plan = Plan(enter=enter, exits=Exits(stop_bp=1500), size=Size(shares=100), side="short")
    whole, _ = simulate(plan, g, Market(Fake(*arrs), []), st)
    qt = arrs[0]
    for clock in (RTH_CLOSE - 1800 * SEC, RTH_CLOSE + 3600 * SEC, DAY_MS + RTH_OPEN + 60 * SEC, DAY_MS + 7 * H):
        k = int(np.searchsorted(qt, clock, "right"))
        cut = tuple(a[:k] for a in arrs[:6]) + tuple(a[: int(np.searchsorted(arrs[6], clock, "right"))] for a in arrs[6:])
        part, _ = simulate(plan, g, Market(Fake(*cut), []), st, clock_ms=clock)
        closed = [t for t in part if t["status"] == "closed"]
        assert all(t["exit_t"] <= clock for t in closed)
        for a, b in zip(closed, whole):
            assert a["entry_t"] == b["entry_t"] and a["exit_t"] == b["exit_t"] and np.isclose(a["net_cents"], b["net_cents"])
        assert len(closed) == sum(1 for t in whole if t["exit_t"] <= clock)


def test_unused_options_change_nothing():
    st = Settings.from_dict({})
    hd = st.hash_dict()
    for k in ("day_offset", "hold_sessions", "hold_exit"):
        assert k in NEW_SETTINGS_DEFAULTS and k not in hd
    assert Settings.from_dict({"hold_sessions": 1}).hash_dict()["hold_sessions"] == 1
    assert st.trade_hi(SESSIONS["rth"][1]) == SESSIONS["rth"][1]
    for bad in ({"hold_sessions": 4}, {"day_offset": 2, "hold_sessions": 2}, {"hold_exit": "09:35"}, {"hold_sessions": 1, "hold_exit": "25:00"}, {"day_offset": -1}):
        with pytest.raises(ValueError):
            Settings.from_dict(bad)


def test_real_event_t_plus_1_is_reanchored():
    """A real dev event: day_offset=1 trades the next XNYS session, which is slot 0; the event day is slot -1 and tau moves with it."""
    from Terminal.replay_terminal.backtest import events as EV
    from Terminal.replay_terminal.backtest import moon_md_sessions as MS
    from Terminal.replay_terminal.multiday import window_dates
    from Terminal.replay_terminal.plotting.load import Loader
    L = Loader()
    A = L.app
    for e in EV.dev_sample()[:6]:
        st = Settings.from_dict({"day_offset": 1, "hold_sessions": 1})
        src, mkt, ctx, pl = MS.sources(A, e["ticker"], e["date"], 2, st)
        if src is None:
            continue
        cal = window_dates(e["date"], 3)
        i = cal.index(e["date"])
        assert pl["dates"] == cal[i + 1: i + 3] and ctx["trade_date"] == cal[i + 1]
        assert ctx["event_off_ms"] == -DAY_MS
        base = A.event_context(e["ticker"], e["date"])
        if base.get("tau_ms") is not None:
            assert np.isclose(ctx["tau_ms"], base["tau_ms"] - DAY_MS)
        fq = mkt.feed(None, 0.0, None, ctx).quotes.t
        assert fq.size and np.nanmax(fq) >= DAY_MS                    # the market holds slot 1
        fd = src.feed(None, 0.0, None, ctx).quotes.t
        assert np.nanmax(fd) < DAY_MS                                 # the decisions never see it
        return
    pytest.skip("no dev event with T+1 and T+2 sessions on disk")


def test_folder_pick_prefers_a_folder_that_can_hold_the_date():
    """LVRO 2023-03-21 (T+1 of its 2023-03-20 event): the larger 2023-03-14 folder ends at 03-17; the pick must be the 2023-03-20 folder, which holds 03-21. Dates the old rule served are unchanged."""
    from Terminal.replay_terminal.day_store import FolderIndex
    F = FolderIndex()
    if "LVRO" not in F.by_ticker:
        pytest.skip("LVRO folders not on disk")
    assert F.pick("LVRO", "2023-03-21", "trades") == "LVRO_2023-03-20_31.54"
    assert F.pick("LVRO", "2023-03-16", "trades") == "LVRO_2023-03-14_43.62"
    assert F.pick("LVRO", "2023-03-20", "trades") == "LVRO_2023-03-20_31.54"
