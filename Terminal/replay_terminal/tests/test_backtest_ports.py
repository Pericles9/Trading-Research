"""The ported strategies (strategies/ ported from scanner-epg-momentum, hawkes-ofi-impact, the research folders and the research notes).

Each port's rules are checked on hand-built arrays through a stand-in context (so the decision logic is tested without a market), and the set is checked for what the ports owe the reader:
every port says where it came from and what it did NOT port, every one is offered (it passed the load-time replay-equivalence self-test) and none can go short."""
import numpy as np
import pytest

from Terminal.replay_terminal import backtest as BT
from Terminal.replay_terminal.indicators._feed import H, RTH_OPEN

PORTS = ("epg_momentum", "epg_rapid", "scanner_vwap", "hawkes_gate3", "alpha_momentum_v5", "bivariate_momentum", "phase4_baseline", "participation_exit", "absolute_floor_gate")
NAN = np.nan


class FakeCtx:
    """Just enough of Ctx: `ind(id, output, **params)` and `value(text)` read from dicts the test fills (a missing key is a NaN array, so a strategy that asks for something else fails loudly)."""

    def __init__(self, n=40, step_s=5.0, g0=0.0, context=None, ind=None, value=None, halted=None, rth=None):
        self.n, self.step_s = n, float(step_s)
        self.u = g0 + np.arange(n) * step_s * 1000.0
        self.g = self.u + 500.0
        self.context = dict(context or {})
        self._ind, self._val = dict(ind or {}), dict(value or {})
        self._halted = np.zeros(n, bool) if halted is None else np.asarray(halted, bool)
        self._rth = np.ones(n, bool) if rth is None else np.asarray(rth, bool)
        self.asked = []

    def ind(self, ind_id, output=None, **params):
        self.asked.append((ind_id, output))
        v = self._ind.get((ind_id, output), self._ind.get(ind_id))
        return np.full(self.n, NAN) if v is None else np.asarray(v, float)

    def value(self, text):
        self.asked.append(text)
        v = self._val.get(text)
        return np.full(self.n, NAN) if v is None else np.asarray(v, float)

    def halted(self):
        return self._halted

    def rth(self):
        return self._rth


def _plan(sid, ctx, **params):
    s = BT.get(sid)
    assert s is not None, BT.status()
    return s.signals(ctx, s.resolve(params))


def _runs(a):
    """Indices where a boolean array starts a run of True."""
    a = np.asarray(a, bool)
    return list(np.flatnonzero(a & ~np.concatenate(([False], a[:-1]))))


# ---------------------------------------------------------------- what every port owes the reader
def test_every_port_is_offered_says_where_it_came_from_and_what_it_did_not_port():
    BT.all_strategies()
    bad = {r["file"]: r["message"] for r in BT.status() if not r["ok"] and not r["file"].startswith("agent_")}      # an agent's strategy may need a fitted model, which the tests do not load
    assert not bad, bad
    for sid in PORTS:
        s = BT.get(sid)
        assert s is not None and s.category.startswith("Ported"), sid
        text = (BT.DIR / f"{s._file}.py").read_text(encoding="utf-8")
        head = text.split('"""')[1]
        assert "SOURCE" in head and "NOT PORTED" in head, f"{sid}: the docstring must say what it was ported from and what it was not"
        assert "long only" in head.lower() or "LONG ONLY" in head, sid
        assert s.doc and len(s.doc) > 20, sid


def test_no_port_can_go_short_or_reads_a_signing_indicator():
    """The Plan has no short side; and no port asks for a buy/sell-flow quantity (trade signing is not built, the research ruled it out): checked on the indicator ids and expressions each one requests."""
    import re
    banned = ("cvd", "ofi", "sell_ratio", "buy_sell", "lee_ready", "signed", "flow_zscore", "imbalance")
    for sid in PORTS:
        s = BT.get(sid)
        code = (BT.DIR / f"{s._file}.py").read_text(encoding="utf-8").split('"""', 2)[2]                    # past the docstring: the code itself
        asked = re.findall(r'ctx\.(?:ind|value)\(\s*f?"([^"]+)"', code)
        assert asked, sid
        assert not [a for a in asked if any(b in a.lower() for b in banned)], (sid, asked)
        assert "short" not in code.lower().replace("shortest", ""), sid


# ---------------------------------------------------------------- epg_momentum
def test_epg_momentum_enters_on_the_gate_with_the_gap_met_queues_and_leaves_when_it_closes():
    n = 40
    gate = [NAN] * 5 + [0] * 5 + [1] * 10 + [0] * 5 + [1] * 10 + [0] * 5
    gap = [NAN] * 12 + [35.0] * 28                                         # the move reaches +30 % two points into the first window: the entry is queued to there
    price = np.concatenate((np.linspace(10, 11, 20), [10.9] * 5, [10.0] * 10, [9.9] * 5))
    c = FakeCtx(n, ind={("epg_gate", "gate"): gate, "gap_from_close": gap, ("setup_filter", "qualified"): [1] * n, ("luld_proximity", "down"): [NAN] * n}, value={"price": price})
    p = _plan("epg_momentum", c, watermark_pct=0.0)
    assert _runs(p.enter) == [12, 25], "queued first entry at the gap, then a re-entry at the next window"
    assert not p.enter[:12].any() and p.exit[20:25].all() and not p.exit[:5].any(), "a blank gate is not a close; a 0 is"
    # a later window needs the setup filter (Phase B)
    c = FakeCtx(n, ind={("epg_gate", "gate"): gate, "gap_from_close": gap, ("setup_filter", "qualified"): [0] * n}, value={"price": price})
    assert _runs(_plan("epg_momentum", c, watermark_pct=0.0).enter) == [12]
    assert _runs(_plan("epg_momentum", c, watermark_pct=0.0, reentry=False).enter) == [12]
    # gap gate off: the first point of the window
    c = FakeCtx(n, ind={("epg_gate", "gate"): gate, "gap_from_close": [NAN] * n, ("setup_filter", "qualified"): [1] * n}, value={"price": price})
    assert _runs(_plan("epg_momentum", c, gap_pct=0, watermark_pct=0.0).enter) == [10, 25]


def test_epg_momentum_watermark_blocks_an_entry_far_below_the_window_high_and_halts_block_all():
    n = 40
    gate = [NAN] * 5 + [0] * 5 + [1] * 10 + [0] * 5 + [1] * 10 + [0] * 5
    price = np.concatenate((np.linspace(10, 11, 20), [10.9] * 5, [10.0] * 10, [9.9] * 5))     # window 2 opens at 10.9 (0.9 % below its own first print? no: its first print IS its high)
    c = FakeCtx(n, ind={("epg_gate", "gate"): gate, "gap_from_close": [40.0] * n, ("setup_filter", "qualified"): [1] * n}, value={"price": price})
    # the watermark is the window's OWN running high, so a window's first print is never "below" it: both windows enter; it only bites mid-window (a queued entry after a fall)
    assert _runs(_plan("epg_momentum", c, watermark_pct=2.0).enter) == [10, 25]
    gap = [NAN] * 18 + [40.0] * 22                                           # the gap is met at 18, when the price is already off its high? no: still rising -> allowed
    px = np.concatenate((np.linspace(10, 11, 14), np.linspace(11, 10, 6), [10.0] * 20))       # the window (10-19) high 10.x falls to 10.0 by 19: a queued entry at 18 is ~4 % off it
    c = FakeCtx(n, ind={("epg_gate", "gate"): gate, "gap_from_close": gap, ("setup_filter", "qualified"): [1] * n}, value={"price": px})
    assert 18 in _runs(_plan("epg_momentum", c, watermark_pct=0.0).enter)
    assert 18 not in _runs(_plan("epg_momentum", c, watermark_pct=2.0).enter), "more than 2 % below the window high: blocked"
    h = np.zeros(n, bool)
    h[10:20] = True
    c = FakeCtx(n, ind={("epg_gate", "gate"): gate, "gap_from_close": [40.0] * n, ("setup_filter", "qualified"): [1] * n}, value={"price": price}, halted=h)
    assert not _plan("epg_momentum", c, watermark_pct=0.0).enter[10:20].any()


# ---------------------------------------------------------------- epg_rapid
def test_epg_rapid_enters_at_the_first_open_gate_inside_the_lag_once_and_never_before_the_scanner_hit():
    n = 60
    gate = [NAN] * 5 + [1] * 20 + [0] * 5 + [1] * 30
    c = FakeCtx(n, step_s=5, context={"tau_ms": 20 * 5000.0}, ind={("epg_gate", "gate"): gate})
    # gate is open from point 5, but the scanner hit is at 20 (the C0 floor): the first entry is at 20 (still open), a second window at 25 is a second entry only if allowed
    p = _plan("epg_rapid", c, warmup_s=0, max_entry_lag_s=300, max_trades=1)
    assert _runs(p.enter)[0] == 20 and p.max_trades == 1
    assert not p.enter[:20].any(), "nothing before the scanner hit"
    p = _plan("epg_rapid", c, warmup_s=0, max_entry_lag_s=60)
    assert p.enter[20:33].any() and not p.enter[33:].any(), "later than 60 s after the gate could open: skipped"
    p = _plan("epg_rapid", c, warmup_s=50, max_entry_lag_s=10)                    # the lag is counted from the crossing PLUS the warm-up (10 points of 5 s)
    assert p.enter[30:32].all() and not p.enter[32:].any(), "ready at 30 (hit + warm-up), 10 s of lag; decisions are 0.5 s after their grid point, so through 31"
    assert not _plan("epg_rapid", FakeCtx(n, context={}, ind={("epg_gate", "gate"): gate})).enter.any(), "no scanner crossing recorded: no entry"
    assert _plan("epg_rapid", c, max_trades=0).max_trades is None


# ---------------------------------------------------------------- scanner_vwap
def test_scanner_vwap_enters_on_the_first_minute_close_above_vwap_after_the_scanner_and_filter():
    n = 48
    g0 = 0.0
    px = np.array([10.0] * 6 + [10.2] * 6 + [10.4] * 12 + [9.8] * 12 + [10.1] * 12)
    vw = np.full(n, 10.1)
    gap = [5.0] * 6 + [31.0] * 42
    sf = [0] * 6 + [1] * 42
    c = FakeCtx(n, step_s=5, g0=g0, ind={"gap_from_close": gap, ("setup_filter", "qualified"): sf, ("vwap", None): vw}, value={"price": px})
    p = _plan("scanner_vwap", c, anchor="session")
    bars = np.isclose(np.mod(c.u, 60_000.0), 0.0)
    # first point that is a minute boundary with the scanner hit latched, the filter on, and the price above the VWAP
    want = [i for i in range(n) if bars[i] and gap[i] >= 30 and sf[i] and px[i] > 10.1][0]
    assert _runs(p.enter)[0] == want and p.max_trades == 1
    assert p.exits.stop_bp == pytest.approx(1200.0)
    pb = _plan("scanner_vwap", c, anchor="session", exit_mode="bar_close")
    assert pb.exit[bars & (px < 10.1)].all() and not pb.exit[~bars].any(), "bar-close mode: only on a minute boundary"
    pt = _plan("scanner_vwap", c, anchor="session", exit_mode="tick")
    assert pt.exit[px < 10.1].all()
    off = _plan("scanner_vwap", c, anchor="session", sf_gate="off")
    assert _runs(off.enter)[0] <= want


# ---------------------------------------------------------------- hawkes_gate3
def test_hawkes_gate3_needs_the_burst_the_gate_and_excitation_above_the_exit_level():
    n = 30
    bm = [0.1] * 10 + [0.5] * 10 + [0.1] * 10
    e = [2.0] * 14 + [1.0] * 6 + [2.0] * 10
    gate = [1] * n
    c = FakeCtx(n, step_s=1, ind={("epg_gate", "gate"): gate, "burst_magnitude": bm, ("hawkes_excitation", "e"): e, ("setup_filter", "qualified"): [1] * n})
    p = _plan("hawkes_gate3", c)
    assert list(np.flatnonzero(p.enter)) == list(range(10, 14)), "burst up for 10..19 but E is back below 1.2 from 14"
    assert not p.edge and p.exits.stop_bp == 75 and p.exits.max_hold_s == 90
    assert p.exit[14:20].all() and not p.exit[:14].any()
    assert _plan("hawkes_gate3", c, exit2=False).exit is None
    assert list(np.flatnonzero(_plan("hawkes_gate3", c, exit2=False).enter)) == list(range(10, 20))
    assert not _plan("hawkes_gate3", FakeCtx(n, step_s=1, ind={("epg_gate", "gate"): [0] * n, "burst_magnitude": bm, ("hawkes_excitation", "e"): e})).enter.any(), "the EPG window is closed"
    assert list(np.flatnonzero(_plan("hawkes_gate3", FakeCtx(n, step_s=1, ind={("epg_gate", "gate"): [0] * n, "burst_magnitude": bm, ("hawkes_excitation", "e"): e}), use_epg=False).enter)) == list(range(10, 14))


# ---------------------------------------------------------------- alpha_momentum_v5
def test_alpha_v5_needs_catalyst_alpha_and_frequency_and_leaves_on_an_alpha_collapse():
    n = 30
    gap = [10.0] * 5 + [35.0] * 25
    br = [0.5] * 12 + [0.2] * 18
    fr = [1.0] * 8 + [3.0] * 22
    c = FakeCtx(n, step_s=2, ind={"gap_from_close": gap, ("hawkes_branching", "n"): br, "excitation_ratio": fr})
    p = _plan("alpha_momentum_v5", c)
    assert list(np.flatnonzero(p.enter)) == list(range(8, 12)), "gap from 5, frequency from 8, alpha above 0.35 until 11"
    assert p.exit[12:].all() and not p.exit[:12].any(), "alpha below 0.30 is a collapse"
    assert p.exits.stop_bp == 1000 and p.exits.trail_bp == 500 and p.exits.max_hold_s == 600


# ---------------------------------------------------------------- bivariate_momentum
def test_bivariate_enters_only_inside_a_live_catalyst_with_the_price_held_and_a_high_intensity():
    n = 60
    lam = np.concatenate((np.full(10, 1.0), np.linspace(5, 8, 10), np.linspace(8, 3, 40)))
    price = np.concatenate((np.full(10, 10.0), np.full(50, 10.05)))
    price[30:] = 9.7                                                             # falls below 98 % of the catalyst price from 30
    zl, zr = np.zeros(n), np.zeros(n)
    zl[10], zr[10] = 6.0, 6.0                                                    # one joint spike at 10
    v = {"price": price, "kalman_intensity.lam": lam, "rz(kalman_intensity.lam, 900)": zl, "rz(roc_price{w_min=1}, 900)": zr, "rpct(kalman_intensity.lam, 900)": np.full(n, 0.8),
         "roc_price{w_min=1}": np.full(n, 0.1), "diff(kalman_intensity.lam, 10)": np.full(n, 0.0)}
    c = FakeCtx(n, step_s=1, value=v)
    p = _plan("bivariate_momentum", c)                                           # catalyst live 60 s (assumed)
    idx = np.flatnonzero(p.enter)
    assert idx.min() == 10 and idx.max() == 29, "from the spike until the price falls under 98 % of the catalyst price"
    assert p.exits.max_hold_s == 120
    # the intensity decays 25 % from its peak since the catalyst: peak 8 at index 19, 6.0 at ~ index 27
    assert p.exit[:20].sum() == 0 and p.exit[40:].all()
    v2 = {**v, "rpct(kalman_intensity.lam, 900)": np.full(n, 0.3)}
    assert not _plan("bivariate_momentum", FakeCtx(n, step_s=1, value=v2)).enter.any(), "intensity not in the top half"
    v3 = {**v, "roc_price{w_min=1}": np.full(n, -0.1), "diff(kalman_intensity.lam, 10)": np.full(n, -1.0)}
    assert not _plan("bivariate_momentum", FakeCtx(n, step_s=1, value=v3)).enter.any(), "backside: falling price and declining intensity"


# ---------------------------------------------------------------- phase4_baseline
def test_phase4_baseline_enters_after_the_flip_with_an_atr_stop_and_flat_at_the_end():
    # the grid starts at the open; 15 minutes later is point 180 (g = u + 500 ms, one point every 5 s)
    c = FakeCtx(300, step_s=5, g0=RTH_OPEN, ind={"atr_bars": np.full(300, 1.5)}, value={"price": np.full(300, 10.0)})
    p = _plan("phase4_baseline", c)
    assert p.max_trades == 1 and list(np.flatnonzero(p.enter))[0] == 180 and not p.enter[:180].any()
    assert p.exits.stop_bp == pytest.approx(2.0 * 1.5 * 100.0), "2 x the ATR (1.5 % of the close) in basis points"
    assert p.exits.flat_at == "10:30"
    assert _plan("phase4_baseline", FakeCtx(300, step_s=5, g0=RTH_OPEN, ind={"atr_bars": np.full(300, NAN)}, value={"price": np.full(300, 10.0)})).exits.stop_bp is None, "no ATR yet: no stop is invented"


def test_phase4_baseline_vector_check_waits_for_the_price_above_the_vwap_inside_its_window():
    above_from = lambda k: np.concatenate((np.full(k, 9.9), np.full(300 - k, 10.1)))        # noqa: E731
    mk = lambda k: FakeCtx(300, step_s=5, g0=RTH_OPEN, ind={"atr_bars": np.full(300, 1.5), ("vwap", None): np.full(300, 10.0)}, value={"price": above_from(k)})    # noqa: E731
    assert list(np.flatnonzero(_plan("phase4_baseline", mk(190), vector_check=True, window_min=5).enter))[0] == 190
    assert not _plan("phase4_baseline", mk(200), vector_check=True, window_min=1).enter.any(), "a 1-minute window ends at point 191: the price is above only from 200, the event is skipped"
    assert _plan("phase4_baseline", mk(200), vector_check=False).enter[180], "without the check the entry is at the flip regardless"


# ---------------------------------------------------------------- participation_exit
def test_participation_exit_confirms_a_decay_only_after_it_has_held_and_exits_a_on_the_gate():
    n = 120
    gate = [NAN] * 10 + [1] * 40 + [0] * 70
    pb = [5.0] * 30 + [2.0] * 90                                                   # participation drops to <= 3x from 30 and stays
    c = FakeCtx(n, step_s=30, ind={("epg_gate", "gate"): gate, "gap_from_close": [40.0] * n, "participation_block": pb})
    b = _plan("participation_exit", c, confirm_min=10)                             # 10 min = 20 points of 30 s: confirmed at 30 + 19 = 49
    assert _runs(b.enter) == [10] and b.max_trades == 1
    assert list(np.flatnonzero(b.exit))[0] == 49 and b.exit[49:].all() and not b.exit[:49].any()
    a = _plan("participation_exit", c, exit_mode="window")
    assert list(np.flatnonzero(a.exit))[0] == 50, "exit A: the gate closes at 50"
    pb2 = [5.0] * 30 + [2.0] * 10 + [5.0] * 5 + [2.0] * 75                         # the decay is interrupted at 40: the count restarts
    c2 = FakeCtx(n, step_s=30, ind={("epg_gate", "gate"): gate, "gap_from_close": [40.0] * n, "participation_block": pb2})
    assert list(np.flatnonzero(_plan("participation_exit", c2, confirm_min=10).exit))[0] == 45 + 19
    assert BT.get("participation_exit").sessions_back == 3


# ---------------------------------------------------------------- absolute_floor_gate
def test_absolute_floor_fails_on_any_one_condition_and_the_price_filter_is_separate():
    n = 30
    ok = {"gap_from_close": [40.0] * n, ("epg_gate", "gate"): [NAN] * 5 + [1] * 15 + [0] * 10, "trades_per_min": [10.0] * n, "dollar_volume": [3000.0] * n,
          "quote_refresh": [3.0] * n, "spread_roll": [100.0] * n, ("touch_depth", "bid"): [80.0] * n, ("touch_depth", "ask"): [80.0] * n}
    v = {"price": np.full(n, 5.0)}
    base = _plan("absolute_floor_gate", FakeCtx(n, step_s=5, ind=ok, value=v), window_s=600)
    assert _runs(base.enter) == [5] and base.max_trades == 1 and base.exit[20:].all()
    for key, bad in (("trades_per_min", [1.0] * n), ("dollar_volume", [100.0] * n), ("quote_refresh", [0.5] * n), ("spread_roll", [5000.0] * n), (("touch_depth", "bid"), [1.0] * n)):
        assert not _plan("absolute_floor_gate", FakeCtx(n, step_s=5, ind={**ok, key: bad}, value=v), window_s=600).enter.any(), key
    cheap = {"price": np.full(n, 1.0)}                                            # below $2.512
    assert not _plan("absolute_floor_gate", FakeCtx(n, step_s=5, ind=ok, value=cheap), window_s=600).enter.any()
    assert _plan("absolute_floor_gate", FakeCtx(n, step_s=5, ind=ok, value=cheap), window_s=600, price_filter=False).enter.any(), "the price filter is its own switch"
    blank = {**ok, "spread_roll": [NAN] * n}
    assert not _plan("absolute_floor_gate", FakeCtx(n, step_s=5, ind=blank, value=v), window_s=600).enter.any(), "a blank measurement fails the floor, it is not a pass"
