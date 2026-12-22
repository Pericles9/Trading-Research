p='Terminal/replay_terminal/backtest/engine.py'
s=open(p,encoding='utf-8').read()
def rep(a,b):
    global s
    assert s.count(a)==1, a[:80]
    s=s.replace(a,b)
rep('''NEW_SETTINGS_DEFAULTS = {"limit_fill": "through", "fees": "none", "locate_cents": 0.0, "borrow_apr": 0.0}''','''NEW_SETTINGS_DEFAULTS = {"limit_fill": "through", "fees": "none", "locate_cents": 0.0, "borrow_apr": 0.0, "day_offset": 0, "hold_sessions": 0, "hold_exit": None}
MAX_SESSIONS_AHEAD = 3                                          # the collection window ends at T+3''')
rep('''    borrow_apr: float = 0.0             # short only: borrow rate per year (1.0 = 100%), charged per calendar day for a position held across a session
''','''    borrow_apr: float = 0.0             # short only: borrow rate per year (1.0 = 100%), charged per calendar day for a position held across a session
    day_offset: int = 0                 # trade the session this many XNYS sessions AFTER the event day (0 = the event day; 1..3 = T+1..T+3), see backtest/moon_md_sessions.py
    hold_sessions: int = 0              # a position may be held overnight into this many later sessions; it is closed at `hold_exit` (or the end of the `session` window) of the last one
    hold_exit: str | None = None        # 'HH:MM' Eastern in the last held session (hold_sessions > 0 only); None = the end of the `session` window
''')
rep('''        if self.fees not in FEES:
            out.append(f"fees must be one of {tuple(FEES)}")
        return out''','''        if self.fees not in FEES:
            out.append(f"fees must be one of {tuple(FEES)}")
        for k in ("day_offset", "hold_sessions"):
            v = getattr(self, k)
            if not (isinstance(v, (int, np.integer)) and not isinstance(v, bool) and 0 <= v <= MAX_SESSIONS_AHEAD):
                out.append(f"{k} must be an integer 0..{MAX_SESSIONS_AHEAD}")
        if isinstance(self.day_offset, (int, np.integer)) and isinstance(self.hold_sessions, (int, np.integer)) and self.day_offset + self.hold_sessions > MAX_SESSIONS_AHEAD:
            out.append(f"day_offset + hold_sessions must be <= {MAX_SESSIONS_AHEAD} (the archive ends at T+3)")
        if self.hold_exit is not None:
            if not self.hold_sessions:
                out.append("hold_exit needs hold_sessions > 0")
            elif flat_at_ms(self.hold_exit) is None:
                out.append(f"hold_exit must be 'HH:MM' or 'HH:MM:SS' Eastern (got {self.hold_exit!r})")
        return out

    def trade_hi(self, hi: float) -> float:
        """The axis time a trade entered on slot 0 is closed by ('session_end'): the entry window's end, or with hold_sessions the hold_exit (or window end) of slot hold_sessions."""
        if not self.hold_sessions:
            return float(hi)
        return float(self.hold_sessions * DAY_MS + (flat_at_ms(self.hold_exit) if self.hold_exit is not None else hi))''')
rep('''from ..indicators._feed import H, RTH_CLOSE, RTH_OPEN, slot_start''','''from ..indicators._feed import DAY_MS, H, RTH_CLOSE, RTH_OPEN, slot_start''')
rep('''        self.hs, self.he, self.hk = h[:, 0], h[:, 1], h[:, 2]

    @staticmethod''','''        self.hs, self.he, self.hk = h[:, 0], h[:, 1], h[:, 2]
        self.slot_dates: dict[int, str] = {}                        # slot index -> session date (set by moon_md_sessions for overnight holds: borrow is charged per calendar day)

    @staticmethod''')
rep('''    def fill(self, t_send: float, side: str, st: Settings, entry: bool):
        """A fill for an order arriving at t_send: dict(price, t, qi, stale_ms, reopen) or None (no quote, a stale quote on entry, or no print)."""
        j, reopen = self._prevailing(t_send)
        if j is None:
            return {"pending": True} if reopen else None            # the reopen is not in the data (yet): in Replay the order simply has not filled
        tq = float(self.qt[j])''','''    def fill(self, t_send: float, side: str, st: Settings, entry: bool):
        """A fill for an order arriving at t_send: dict(price, t, qi, stale_ms, reopen) or None (no quote, a stale quote on entry, or no print).
        With hold_sessions > 0 an EXIT whose prevailing quote is older than max_stale_ms (e.g. last night's quote at the next morning) waits for the first quote after it arrives instead."""
        j, reopen = self._prevailing(t_send)
        if j is None:
            return {"pending": True} if reopen else None            # the reopen is not in the data (yet): in Replay the order simply has not filled
        if not entry and not reopen and st.hold_sessions and t_send - float(self.qt[j]) > st.max_stale_ms:
            jn = int(np.searchsorted(self.qt, t_send, "right"))
            if jn >= self.qt.size:
                return {"pending": True}
            j, reopen = jn, True                                     # filled at the first fresh quote, like a reopen
        tq = float(self.qt[j])''')
rep('''        tr = _run_trade(plan, g, int(i), gi, r["t_send"], r["f"], market, st, clock_ms, flat_ms, hi)
        trades.append(tr)''','''        tr = _run_trade(plan, g, int(i), gi, r["t_send"], r["f"], market, st, clock_ms, flat_ms, st.trade_hi(hi))
        trades.append(tr)''')
rep('''    def quote_trigger(reason, mask):
        k = _first(mask)''','''    if st.hold_sessions and qtt.size:                            # overnight: price exits are watched only inside the `session` window of each session (no stop fills on a thin night book)
        wlo, whi = SESSIONS[st.session]
        loc = qtt - slot_start(qtt)
        in_win = (loc >= wlo) & (loc < whi)
    else:
        in_win = None

    def quote_trigger(reason, mask):
        if in_win is not None:
            mask = mask & in_win
        k = _first(mask)''')
rep('''        if crosses and st.borrow_apr:
            days = max(1.0, np.ceil((t_end - base["entry_t"]) / 86_400_000.0))''','''        if crosses and st.borrow_apr:
            d0, d1 = (mk.slot_dates.get(int(round(float(slot_start(x)) / DAY_MS))) for x in (base["entry_t"], t_end))
            if d0 and d1:                                        # calendar days held (a weekend costs three)
                import datetime as _dt
                days = max(1.0, float((_dt.date.fromisoformat(d1) - _dt.date.fromisoformat(d0)).days))
            else:
                days = max(1.0, np.ceil((t_end - base["entry_t"]) / 86_400_000.0))''')
open(p,'w',encoding='utf-8').write(s)
# null.py: trade hi
p='Terminal/replay_terminal/backtest/null.py'
s=open(p,encoding='utf-8').read()
rep('''        tr = _run_trade(plan, g, int(i), gi, r["t_send"], f, market, st, None, flat_ms, hi)''','''        tr = _run_trade(plan, g, int(i), gi, r["t_send"], f, market, st, None, flat_ms, st.trade_hi(hi))''')
open(p,'w',encoding='utf-8').write(s)
print("ok")
