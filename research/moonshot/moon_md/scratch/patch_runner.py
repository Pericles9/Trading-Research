def patch(p, pairs):
    s=open(p,encoding='utf-8').read()
    for a,b in pairs:
        assert s.count(a)==1,(p,a[:70])
        s=s.replace(a,b)
    open(p,'w',encoding='utf-8').write(s)
patch('Terminal/replay_terminal/backtest/runner.py',[
('''              control: dict | None = None) -> dict:''','''              control: dict | None = None, market_src=None, slot_dates: dict | None = None) -> dict:'''),
('''    `control` ({reps, seed}): also run the random-entry control (null.py) on this event; adds `control`: per replicate [n, sum net bp, sum gross bp, sum P&L, sum stack bp]."""''','''    `control` ({reps, seed}): also run the random-entry control (null.py) on this event; adds `control`: per replicate [n, sum net bp, sum gross bp, sum P&L, sum stack bp].
    `market_src` (moon_md_sessions, overnight holds): the Source the simulator plays when it differs from the decision Source (later sessions the decisions must not see); `slot_dates`: {slot: date}."""'''),
('''    market = Market(src.feed(clock_ms, 0.0, None, context), getattr(src, "halts", None))''','''    msrc = src if market_src is None else market_src
    market = Market(msrc.feed(clock_ms, 0.0, None, context), getattr(msrc, "halts", None))
    if slot_dates:
        market.slot_dates = dict(slot_dates)'''),
])
patch('Terminal/replay_terminal/backtest/jobs.py',[
('''        src, ctx = _loader(task.get("exclude_halts")).source(task["ticker"], task["date"], strat.sessions_back)
        return _do(''','''        st = Settings.from_dict(task["settings"])
        if _MS.uses(st):                                            # a later session / an overnight hold (moon_md_sessions); unused, nothing below changes
            r = _MS.run(_loader(task.get("exclude_halts")).app, strat, task["ticker"], task["date"], task["params"], st, {"ticker": task["ticker"], "date": task["date"]}, task.get("control"))
            return {"ok": True, "error": None, "trades": r["trades"], "diag": r["diag"], "n_grid": r["n_grid"], "compute_ms": r["compute_ms"], "control": r.get("control")}
        src, ctx = _loader(task.get("exclude_halts")).source(task["ticker"], task["date"], strat.sessions_back)
        return _do('''),
('''            A = self.A
            lay = A.multi.layout(task["ticker"], task["date"])''','''            A = self.A
            st = Settings.from_dict(task["settings"])
            if _MS.uses(st):
                r = _MS.run(A, strat, task["ticker"], task["date"], task["params"], st, {"ticker": task["ticker"], "date": task["date"]}, task.get("control"))
                return {"ok": True, "error": None, "trades": r["trades"], "diag": r["diag"], "n_grid": r["n_grid"], "compute_ms": r["compute_ms"], "control": r.get("control")}
            lay = A.multi.layout(task["ticker"], task["date"])'''),
('''from . import events as EV, metrics, store''','''from . import events as EV, metrics, store
from . import moon_md_sessions as _MS'''),
])
patch('Terminal/replay_terminal/agent/service.py',[
('''            lay = A.multi.layout(tk, d)
            hi = DAY_MS if clock_ms is None else min(DAY_MS, float(clock_ms))
            src = A.indicator_source(lay, 0.0, hi, s.sessions_back, ())
            try:
                r = run_event(src, s, p, st, context=A.event_context(tk, d), clock_ms=None if clock_ms is None else float(clock_ms), meta={"ticker": tk, "date": d})''','''            from ..backtest import moon_md_sessions as _MS
            try:
                if _MS.uses(st):                                         # a later session / an overnight hold
                    r = _MS.run(A, s, tk, d, p, st, {"ticker": tk, "date": d}, None, None if clock_ms is None else float(clock_ms))
                else:
                    lay = A.multi.layout(tk, d)
                    hi = DAY_MS if clock_ms is None else min(DAY_MS, float(clock_ms))
                    src = A.indicator_source(lay, 0.0, hi, s.sessions_back, ())
                    r = run_event(src, s, p, st, context=A.event_context(tk, d), clock_ms=None if clock_ms is None else float(clock_ms), meta={"ticker": tk, "date": d})'''),
])
print('ok')
