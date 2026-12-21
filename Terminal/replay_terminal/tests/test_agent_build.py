"""The agent tools that build (agent/build.py) and test (agent/analysis.py): indicators installed only after the synthetic self-test AND a real-event look-ahead check, the human's files
never replaced, composites, the market panel's causal membership, datasets and walk-forward models (folds never see their own period or its tickers), strategy run hashes that follow
the indicators they use, sweeps, robustness and charts. Everything writes to temporary folders: user/, the indicator, model and strategy folders an agent writes to, the composites file."""
import json

import numpy as np
import pytest

TK, DATE = "ABOS", "2023-05-05"

ATTN = '''"""Panel names up 30%, and this name's share of the panel's dollars (agent test)."""
import numpy as np
from .base import S, Number, Output, indicator


@indicator(id="agent_attn", name="Agent attention", pane="sub", unit="names", category="Agent",
           outputs=(Output("up30", "names up 30%"), Output("share", "dollar share")),
           params=(Number("window_s", "Window (s)", 300, min=10, max=3600),))
def compute(feed, grid, p):
    """Names up 30% over their pre-event close, and this name's share of panel dollars over the window."""
    m = feed.market
    w = p["window_s"] * S
    tot = m.reduce("dollar", grid, how="sum", window_ms=w, include_self=True)
    own = feed.trades.sum("dollar", grid, window_ms=w)
    with np.errstate(invalid="ignore", divide="ignore"):
        share = np.where(tot > 0, own / tot, np.nan)
    return {"up30": m.reduce("ret_ref", grid, how="count", above=0.3), "share": share}
'''

PANEL_LEAK = '''"""How many names the panel will have by the end of the day: a look-ahead."""
import numpy as np
from .base import indicator


@indicator(id="agent_panel_leak", name="Agent panel leak")
def compute(feed, grid, p):
    """the panel's column count, whatever the time"""
    return np.full(len(grid), float(len(feed.market.names)))
'''

TAU_LEAK = '''"""Knows the day will cross +30%: a look-ahead."""
import numpy as np
from .base import indicator


@indicator(id="agent_tau_leak", name="Agent tau leak")
def compute(feed, grid, p):
    """1 all day when the event has a crossing time"""
    return np.full(len(grid), 1.0 if feed.context.get("tau_ms") is not None else 0.0)
'''

RATE = '''"""Prints per second (agent test, version {v})."""
from .base import S, indicator


@indicator(id="agent_rate", name="Agent rate", category="Agent")
def compute(feed, grid, p):
    """Prints per second over the last {w} s."""
    return feed.trades.count(grid, window_ms={w} * S) / {w}
'''

STRAT = '''"""Uses agent_rate (agent test)."""
from Terminal.replay_terminal.backtest.strategy import Exits, Plan, Size, strategy


@strategy(id="agent_uses_rate", name="Agent uses rate", category="Agent", settings={"session": "rth", "step_s": 5})
def signals(ctx, p):
    """Enter when agent_rate is above 1 print per second."""
    r = ctx.value("agent_rate")
    return Plan(enter=ctx.rth() & ~ctx.halted() & (r > 1.0), exits=Exits(stop_bp=150, max_hold_s=60), size=Size(notional=2000), min_gap_s=120, max_trades=5)
'''

MODEL = '''"""Ridge on the agent test dataset."""
from .base import model


@model(id="agent_ridge", name="Agent ridge", dataset="agent_ds", target="fwd_mid_bp_60", folds="year", embargo_days=5, min_train_rows=50)
def fit(X, y, info):
    """A ridge regression."""
    from sklearn.linear_model import Ridge
    return Ridge(alpha=10.0).fit(X, y)
'''

BATCHY = '''"""Predicts from the batch: each row minus the batch mean (must be refused by the fit's rowwise check)."""
import numpy as np
from .base import model


class _Demean:
    def predict(self, X):
        return X[:, 0] - X[:, 0].mean()


@model(id="agent_batchy", name="Agent batchy", dataset="agent_ds", target="fwd_mid_bp_60", folds="year", embargo_days=0, min_train_rows=20)
def fit(X, y, info):
    """No fit: a batch-dependent predictor."""
    return _Demean()
'''


@pytest.fixture(scope="module")
def app():
    from Terminal.replay_terminal.plotting.load import Loader
    return Loader().app


@pytest.fixture()
def sandbox(tmp_path, monkeypatch):
    """Every folder an agent writes to, in tmp_path; the registries forget what the test loaded afterwards (their next refresh drops the temporary files)."""
    from Terminal.replay_terminal import config as C
    from Terminal.replay_terminal import backtest as B
    from Terminal.replay_terminal import indicators as IND
    from Terminal.replay_terminal import models as MD
    from Terminal.replay_terminal.backtest import library, store
    from Terminal.replay_terminal.indicators import _composite as CP
    from Terminal.replay_terminal.models import _dataset as DS
    for d in ("strategies", "indicators", "models", "user"):
        (tmp_path / d).mkdir()
    monkeypatch.setattr(C, "USER_DIR", tmp_path / "user")
    monkeypatch.setattr(store, "DIR", tmp_path / "user" / "backtests")
    monkeypatch.setattr(library, "PATH", tmp_path / "user" / "strategy_library.json")
    monkeypatch.setattr(B, "DIR", tmp_path / "strategies")
    monkeypatch.setattr(B, "_files", {})
    monkeypatch.setattr(B, "_registry", {})
    monkeypatch.setattr(IND, "AGENT_DIR", tmp_path / "indicators")
    monkeypatch.setattr(CP, "PATH", tmp_path / "user" / "composites.json")
    monkeypatch.setattr(DS, "DIR", tmp_path / "user" / "datasets")
    monkeypatch.setattr(MD, "ART", tmp_path / "user" / "models")
    monkeypatch.setattr(MD, "DIR", tmp_path / "models")
    monkeypatch.setattr(MD, "_files", {})
    monkeypatch.setattr(MD, "_registry", {})
    yield tmp_path
    monkeypatch.undo()
    IND.refresh()                                                                 # drop the temporary indicators, composites and model indicators now
    MD.refresh()


def _svc(app):
    from Terminal.replay_terminal.agent.service import Service
    return Service(app)


def _call(svc, name, **a):
    from Terminal.replay_terminal.agent import tools as T
    return T.call(svc, name, a)


def _refused(svc, name, code, **a):
    from Terminal.replay_terminal.agent.service import ToolError
    with pytest.raises(ToolError) as e:
        _call(svc, name, **a)
    assert e.value.code == code, (e.value.code, str(e.value), e.value.data)
    return e.value


# ---------------------------------------------------------------- the market panel
def test_the_market_panel_admits_a_name_only_once_its_selection_was_knowable():
    from Terminal.replay_terminal.indicators import _market as MK
    import pandas as pd
    from Terminal.replay_terminal import config as C
    from Terminal.replay_terminal.meta import _cal
    d = "2023-05-05"
    mem = MK.members(d)
    assert mem, "a busy date has panel names"
    cat = pd.read_parquet(C.EVENTS_CATALOG, columns=["ticker", "event_date_canonical", "in_scope"])
    cat = cat[cat.in_scope]
    later = set(cat[(cat.event_date_canonical > d) & (cat.event_date_canonical <= "2023-05-10")].ticker) - set(cat[(cat.event_date_canonical <= d) & (cat.event_date_canonical >= "2023-04-28")].ticker)
    assert later and not later & {m["ticker"] for m in mem}, "a name whose event is AFTER the date is never a member"
    for m in mem:
        if m["relation"] == "post_event":
            assert m["join_ms"] == 0.0 and m["event_date"] < d
        else:
            assert m["event_date"] == d and m["join_ms"] > 0, "an event-day name joins at its +30% crossing, not at 04:00"
    sess = [s.strftime("%Y-%m-%d") for s in _cal().sessions_in_range("2023-04-20", d)]
    assert all(m["event_date"] >= sess[-4] for m in mem), "post-event names are at most 3 sessions old"


def test_the_market_view_is_cut_at_the_clock_and_never_counts_a_name_before_it_joins():
    from Terminal.replay_terminal.indicators import _market as MK
    from Terminal.replay_terminal.indicators._feed import H
    prov = MK.SyntheticProvider([0.0])
    full, cut = MK.Market(prov, [0.0], None, 0.0, prov.own_ticker), MK.Market(prov, [0.0], 7.0 * H, 0.0, prov.own_ticker)
    g = np.arange(0.0, 7.0 * H, 60_000.0)
    for f in ("n", "dollar", "last", "high", "ret_ref", "age_ms"):
        a, b = full.reduce(f, g, "sum"), cut.reduce(f, g, "sum")
        assert np.allclose(np.nan_to_num(a), np.nan_to_num(b)), f
    joins = sorted(c["join_ms"] for c in full.names if not c["is_self"])
    n = full.n_names(g)
    for t, k in zip(g, n):
        assert k == sum(j <= t for j in joins)
    assert len(cut.names) < len(full.names), "names that join after the clock are not in the cut panel"


# ---------------------------------------------------------------- indicators
def test_an_indicator_is_installed_only_after_the_synthetic_and_the_real_event_checks(sandbox, app):
    svc = _svc(app)
    e = _refused(svc, "write_indicator", "selftest_failed", indicator="agent_panel_leak", source=PANEL_LEAK)
    assert any("LOOK-AHEAD" in p for p in e.data["problems"])
    e = _refused(svc, "write_indicator", "selftest_failed", indicator="agent_tau_leak", source=TAU_LEAK)
    assert any("CONTEXT look-ahead" in p for p in e.data["problems"])
    assert not list((sandbox / "indicators").glob("*.py")), "nothing installed, nothing staged left behind"
    r = _call(svc, "write_indicator", indicator="agent_attn", source=ATTN, verify_event=f"{TK}:{DATE}")
    assert r["installed"] and r["indicators"][0]["reads"] == ["ticks", "market"]
    assert r["real_event_check"]["agent_attn"]["event"] == f"{TK}:{DATE}"
    assert (sandbox / "indicators" / "agent_attn.py").is_file()
    p = _call(svc, "probe", ticker=TK, date=DATE, exprs=["agent_attn.up30", "agent_attn.share"], points=3)
    assert all("error" not in v and v["n"] > 0 for v in p["values"]), p
    _refused(svc, "write_indicator", "exists", indicator="agent_attn", source=ATTN)
    _refused(svc, "write_indicator", "human_file", indicator="vwap", source=ATTN, overwrite=True)
    g = _call(svc, "get_indicator", indicator="agent_attn")
    assert g["kind"] == "plugin" and g["authored_by_agent"] and "feed.market" in g["source"]
    c = _call(svc, "save_composite", definition={"id": "agent_comp", "name": "Agent comp", "expr": "rz(agent_attn.share, 600)", "step_s": 5})
    assert c["saved"] and c["deps"] == ["agent_attn"]
    assert "agent_comp" in json.loads((sandbox / "user" / "composites.json").read_text())
    _refused(svc, "save_composite", "exists", definition={"id": "agent_comp", "name": "Agent comp", "expr": "agent_attn.share"})
    _refused(svc, "save_composite", "bad_definition", definition={"id": "agent_fwd", "name": "x", "expr": "fwd(price, 60)"})


def test_a_strategy_run_hash_follows_the_indicators_it_uses(sandbox, app):
    from Terminal.replay_terminal import backtest as B
    from Terminal.replay_terminal.backtest.engine import Settings
    svc = _svc(app)
    _call(svc, "write_indicator", indicator="agent_rate", source=RATE.format(v=1, w=30), verify_event=f"{TK}:{DATE}")
    _call(svc, "write_strategy", strategy="agent_uses_rate", source=STRAT)
    s = B.get("agent_uses_rate")
    pl1 = svc.jobs.prepare(s, {}, Settings.from_dict(s.settings), {"kind": "list", "events": [f"{TK}:{DATE}"]})
    assert "agent_rate" in pl1["cfg"]["deps"]
    _call(svc, "write_indicator", indicator="agent_rate", source=RATE.format(v=2, w=60), overwrite=True, verify_event=f"{TK}:{DATE}")
    pl2 = svc.jobs.prepare(s, {}, Settings.from_dict(s.settings), {"kind": "list", "events": [f"{TK}:{DATE}"]})
    assert pl1["cfg"]["deps"]["agent_rate"] != pl2["cfg"]["deps"]["agent_rate"]
    assert pl1["run_hash"] != pl2["run_hash"], "an edited indicator is a new configuration"
    assert list((sandbox / "user" / "agent" / "indicator_backups").glob("agent_rate.*.py")), "the replaced version is backed up"


# ---------------------------------------------------------------- datasets and models
def test_dataset_fit_and_model_indicator_are_walk_forward_and_ticker_blocked(sandbox, app):
    import pandas as pd
    from Terminal.replay_terminal import models as MD
    svc = _svc(app)
    dev = svc.list_events({"kind": "dev"}, limit=100)["events"]
    evs = {"kind": "dev"}
    t = _call(svc, "build_dataset", spec={"name": "agent_ds", "features": ["rz(trades_per_min, 600)", "touch_share"], "labels": [{"kind": "fwd_mid_bp", "horizon_s": 60},
              {"kind": "fwd_cross_bp", "horizon_s": 120}], "step_s": 60}, events=evs, workers=0, wait_s=600)
    assert t["status"] == "done", t
    d = _call(svc, "describe_dataset", dataset="agent_ds")
    assert d["n_events"] == len(dev) and {"x0", "x1", "fwd_mid_bp_60", "fwd_cross_bp_120", "fwd_cross_cents_120"} <= set(d["columns"])
    _call(svc, "write_model", model="agent_batchy", source=BATCHY)
    f = _call(svc, "fit_model", model="agent_batchy", wait_s=600)
    assert f["status"] == "error" and "ROWWISE" in f["message"], f
    _call(svc, "write_model", model="agent_ridge", source=MODEL)
    f = _call(svc, "fit_model", model="agent_ridge", wait_s=600)
    assert f["status"] == "done" and f["result"]["indicator_ok"], f
    man = MD.current("agent_ridge")
    cat = app.catalog.df[app.catalog.df.in_scope.astype(bool)]
    trained = [x for x in man["folds"] if x["trained"]]
    assert trained and not man["folds"][0]["trained"], "the first period has nothing before it to learn from"
    for fold in trained:
        assert fold["train_max_date"] < fold["train_cut"] <= fold["start"]
        period_tickers = set(cat[(cat.date >= fold["start"]) & (cat.date <= fold["end"])].ticker)
        assert not period_tickers & set(fold["train_tickers"]), "no ticker with an event in the test period is in its training rows"
    first = sorted(dev, key=lambda e: e["date"])[0]
    p = _call(svc, "probe", ticker=first["ticker"], date=first["date"], exprs=["model_agent_ridge"], points=3)
    assert p["values"][0]["n_blank"] == p["values"][0]["n"], "an event in an untrained period gets no prediction"
    late = [e for e in dev if any(x["start"] <= e["date"] <= x["end"] for x in trained)][-1]
    p = _call(svc, "probe", ticker=late["ticker"], date=late["date"], exprs=["model_agent_ridge", "rz(trades_per_min, 600)"], points=3)
    assert p["values"][0]["n_blank"] < p["values"][0]["n"], p
    g = _call(svc, "get_model", model="agent_ridge")
    assert g["fit"]["oos"]["n"] > 0 and g["indicator"]["ok"] and all("train_tickers" not in x for x in g["fit"]["folds"])
    assert pd.read_parquet(sandbox / "user" / "datasets" / "agent_ds" / "data.parquet")["date"].max() < "2025-01-01"


def test_a_dataset_too_big_to_save_is_refused_before_any_event_is_read(sandbox, app):
    from Terminal.replay_terminal.backtest import events as EV
    from Terminal.replay_terminal.models import ModelError, _dataset as DS
    es = EV.resolve({"kind": "filter", "date_to": "2022-12-31"}, app.catalog)
    with pytest.raises(ModelError, match="step_s of at least"):
        DS.build({"name": "agent_big", "features": ["price"], "step_s": 5}, es, 0, app=None)      # app=None: reading an event would fail differently


# ---------------------------------------------------------------- robustness and charts
def test_sweep_robustness_and_charts(sandbox, app):
    svc = _svc(app)
    _call(svc, "write_indicator", indicator="agent_rate", source=RATE.format(v=1, w=30), verify_event=f"{TK}:{DATE}")
    _call(svc, "write_strategy", strategy="agent_uses_rate", source=STRAT)
    dev = svc.list_events({"kind": "dev"}, limit=100)["events"]
    evs = {"kind": "list", "events": [f"{e['ticker']}:{e['date']}" for e in dev[:4]] + [f"{TK}:{DATE}"]}
    sw = _call(svc, "start_sweep", strategy="agent_uses_rate", vary={"kind": "setting", "key": "signal_lag_ms", "values": [500, 2000]}, events=evs, workers=0)
    for j in sw["jobs"]:
        assert _call(svc, "job_status", job_id=j["id"], wait_s=600)["status"] == "done"
    st = _call(svc, "sweep_status", sweep_id=sw["sweep"])
    assert st["n_saved"] == 2 and {p["value"] for p in st["points"]} == {500, 2000}
    rh = st["points"][0]["hash"]
    from Terminal.replay_terminal.backtest import store
    if store.load(rh)["summary"].get("n_closed", 0) >= 5:
        r = _call(svc, "robustness", run_hash=rh, reps=100)
        assert {"iid", "cluster"} <= set(r["summary"]["modes"])
    _refused(svc, "start_sweep", "sealed", strategy="agent_uses_rate", vary={"kind": "param", "key": "x", "values": [1, 2]}, events={"kind": "list", "events": ["ABOS:2025-03-03"]})
    c = _call(svc, "event_chart", ticker=TK, date=DATE, exprs=["agent_rate"], run_hash=rh)
    assert c["file"].endswith(".html") and (sandbox / "user" / "agent" / "charts").is_dir()
    pl = _call(svc, "plot", view="dist", x="agent_rate", events={"kind": "list", "events": [f"{TK}:{DATE}"]}, step_s=30)
    assert pl["n"] > 0 and pl["file"].endswith(".html") and pl["caption"]


def test_the_take_profit_label_matches_a_plain_loop_over_the_quotes(app):
    """fwd_take_bp: buy at the ask at g + delay; +take if the bid reaches ask * (1 + take) in (e, e + h], else bid at e + h over the entry ask. Checked row by row
    against a plain loop over the raw valid quotes, on a real event (one with no halt, so active time is clock time)."""
    from Terminal.replay_terminal.indicators._feed import DAY_MS, H
    from Terminal.replay_terminal.models import _dataset as DS
    spec = DS.clean_spec({"name": "agent_take", "features": ["spread_bps"], "step_s": 20,
                          "labels": [{"kind": "fwd_take_bp", "horizon_s": 60, "take_bp": 100}, {"kind": "fwd_take_bp", "horizon_s": 120, "take_bp": 300, "entry_delay_ms": 0},
                                     {"kind": "fwd_take_bp", "horizon_s": 60, "take_bp": 100, "fees": "retail"}]})
    assert [lb["col"] for lb in spec["labels"]] == ["fwd_take_bp_60_t100", "fwd_take_bp_120_t300", "fwd_take_bp_60_t100_retail"] and spec["labels"][0]["entry_delay_ms"] == 500.0
    with pytest.raises(Exception):
        DS.clean_spec({"name": "agent_take", "features": ["spread_bps"], "labels": [{"kind": "fwd_take_bp", "horizon_s": 60}]})
    lay = app.multi.layout(TK, DATE)
    src = app.indicator_source(lay, 0.0, DAY_MS, 1, ())
    rows = DS.event_rows(spec, src, app.event_context(TK, DATE), {"ticker": TK, "date": DATE})
    q = src.feed(None, 0.0, None, app.event_context(TK, DATE)).quotes
    t, bid, ask = np.asarray(q.t), np.asarray(q.col("bid"), float), np.asarray(q.col("ask"), float)
    ok = (bid > 0) & (bid <= ask)
    t, bid, ask = t[ok], bid[ok], ask[ok]
    n_checked = 0
    for lb in spec["labels"]:
        h, take, dly = lb["horizon_s"] * 1000.0, lb["take_bp"], lb["entry_delay_ms"]
        for g, v in zip(rows["t_ms"], rows[lb["col"]]):
            e = g + dly
            if np.floor((e + h) / (16 * H)) != np.floor(g / (16 * H)):
                assert np.isnan(v)
                continue
            i = np.searchsorted(t, e, "right") - 1
            j = np.searchsorted(t, e + h, "right") - 1
            if i < 0:
                assert np.isnan(v)
                continue
            a0 = ask[i]
            w = bid[i + 1: j + 1]
            hit = w.size and w.max() >= a0 * (1 + take / 1e4)
            want = take if hit else (bid[j] / a0 - 1) * 1e4
            if lb["fees"] == "retail":                                           # $0.0035 x 2 commission, $0.003 taker entry (+ exit unless the take filled), TAF, SEC on the sale
                px = a0 * (1 + take / 1e4) if hit else bid[j]
                want -= (0.007 + 0.003 + (0 if hit else 0.003) + 0.000166 + 27.8e-6 * px) / a0 * 1e4
            assert v == pytest.approx(want, abs=1e-9), (lb["col"], g, v, want)
            n_checked += 1
    assert n_checked > 500



def test_a_windowed_dataset_is_the_full_days_rows_inside_the_crossing_window(app):
    """window {"anchor": "tau", start_s, end_s}: exactly the unwindowed rows with tau + start <= g <= tau + end, every column equal (the window drops rows, it changes
    no value); a window that would start before the crossing is refused, and an event with no crossing gives no row."""
    from Terminal.replay_terminal.indicators._feed import DAY_MS
    from Terminal.replay_terminal.models import ModelError, _dataset as DS
    base = {"name": "agent_win", "features": ["spread_bps", "rz(trades_per_min, 600)"], "step_s": 5, "session": "all",
            "labels": [{"kind": "fwd_mid_bp", "horizon_s": 60}, {"kind": "fwd_take_bp", "horizon_s": 30, "take_bp": 10000}]}
    full = DS.clean_spec(base)
    win = DS.clean_spec({**base, "window": {"anchor": "tau", "start_s": 0, "end_s": 1800}})
    assert win["window"] == {"anchor": "tau", "start_s": 0.0, "end_s": 1800.0} and "window" not in full
    for bad in ({"anchor": "tau", "start_s": -60, "end_s": 600}, {"anchor": "open", "end_s": 600}, {"anchor": "tau", "start_s": 600, "end_s": 600}, {"start_s": 0}):
        with pytest.raises(ModelError):
            DS.clean_spec({**base, "window": bad})
    ctx = app.event_context(TK, DATE)
    tau = ctx.get("tau_ms")
    assert tau is not None, "the test event needs a crossing time"
    lay = app.multi.layout(TK, DATE)
    src = app.indicator_source(lay, 0.0, DAY_MS, 1, ())
    a = DS.event_rows(full, src, ctx, {"ticker": TK, "date": DATE})
    b = DS.event_rows(win, src, ctx, {"ticker": TK, "date": DATE})
    keep = (a["t_ms"] >= tau) & (a["t_ms"] <= tau + 1800 * 1000.0)
    assert keep.sum() > 100 and np.array_equal(b["t_ms"], a["t_ms"][keep])
    for col in a:
        if col in ("ticker", "date"):
            continue
        np.testing.assert_array_equal(np.asarray(b[col], float), np.asarray(a[col], float)[keep], err_msg=col)
    none = DS.event_rows(win, src, {**ctx, "tau_ms": None}, {"ticker": TK, "date": DATE})
    assert none["t_ms"].size == 0

THROUGH = '''"""Ridge on a dataset that ends in 2022, predicting through 2023 (agent test)."""
from .base import model


@model(id="agent_through", name="Agent through", dataset="agent_short", target="fwd_mid_bp_60", folds="year", embargo_days=5, min_train_rows=20,
       predict_through="2023-12-31")
def fit(X, y, info):
    """Ridge."""
    from sklearn.linear_model import Ridge
    return Ridge(alpha=1.0).fit(X, y)
'''


def test_predict_through_adds_folds_past_the_dataset_that_read_no_later_label(sandbox, app):
    """A dataset of 2021-2022 rows and predict_through 2023-12-31: the 2023 fold is trained on the dataset's rows (before 2023 minus the embargo, tickers with no 2023 event),
    has no test rows and no out-of-sample metrics, and is the fold that predicts a 2023 event."""
    import pandas as pd
    from Terminal.replay_terminal import models as MD
    from Terminal.replay_terminal.models import _dataset as DS
    svc = _svc(app)
    cat = app.catalog.df[app.catalog.df.in_scope.astype(bool)]
    t23 = set(cat[(cat.date >= "2023-01-01") & (cat.date <= "2023-12-31")].ticker)
    pool = cat[(cat.date >= "2021-01-01") & (cat.date <= "2022-12-31")][["ticker", "date"]].drop_duplicates().head(40)
    rng = np.random.default_rng(0)
    rows = pd.DataFrame([{"ticker": r.ticker, "date": r.date, "t_ms": 6 * 3600e3 + 5e3 * k, "x0": rng.normal(), "fwd_mid_bp_60": rng.normal()}
                         for r in pool.itertuples() for k in range(10)])
    rows["year"] = rows.date.str[:4].astype(int)
    d = DS.DIR / "agent_short"
    d.mkdir(parents=True)
    rows.to_parquet(d / "data.parquet", index=False)
    (d / "meta.json").write_text(json.dumps({"name": "agent_short", "hash": "synthetic000", "version": 1, "tier": "adhoc",
                                             "spec": {"name": "agent_short", "features": ["spread_bps"], "labels": [], "step_s": 5.0, "lag_ms": 500.0, "session": "rth"},
                                             "features": [{"col": "x0", "expr": "spread_bps"}], "labels": [{"kind": "fwd_mid_bp", "horizon_s": 60.0, "col": "fwd_mid_bp_60"}]}))
    _call(svc, "write_model", model="agent_through", source=THROUGH)
    f = _call(svc, "fit_model", model="agent_through", wait_s=600)
    assert f["status"] == "done", f
    man = MD.current("agent_through")
    by = {x["key"]: x for x in man["folds"]}
    assert set(by) == {"2021", "2022", "2023"} and man["predict_through"] == "2023-12-31"
    f23 = by["2023"]
    assert f23["trained"] and f23["n_test"] == 0 and "oos" not in f23 and f23["train_max_date"] < f23["train_cut"] <= "2023-01-01"
    assert not set(f23["train_tickers"]) & t23
    tk23 = sorted(t23)[0]                                                    # a 2023 event's ticker: blocked from the 2023 fold's training rows, so that fold predicts it
    assert MD.fold_for(man, "2023-06-01", tk23)["key"] == "2023" and MD.fold_for(man, "2024-06-01", tk23) is None
