"""One-off patch (kept as history): Stage 3 server pieces in meta.py and server.py."""
from pathlib import Path

root = Path(__file__).resolve().parents[1]


def patch(path, pairs):
    p = root / path
    s = p.read_text(encoding="utf-8")
    for old, new in pairs:
        assert s.count(old) == 1, (path, old[:60])
        s = s.replace(old, new)
    p.write_text(s, encoding="utf-8")


# ---- meta.py: calendar with the in-scope / out-of-scope split; more fundamentals columns
patch("meta.py", [
    ('''    def calendar(self, show_sealed: bool, in_scope_only: bool = True) -> list[dict]:
        d = self.visible(show_sealed)
        if in_scope_only:
            d = d[d.in_scope]
        d = d.assign(seg=d.tau_session_segment.fillna("none"))
        g = d.groupby(["date", "seg"]).size().unstack(fill_value=0)
        out = []
        for date, row in g.iterrows():
            out.append({"d": date, "n": int(row.sum()), "seg": {k: int(v) for k, v in row.items() if v}})
        return out
''', '''    def calendar(self, show_sealed: bool, in_scope_only: bool = True) -> list[dict]:
        """One row per date: n_in (in-scope events), n_out, and the in-scope events split by the session of the +30%
        crossing (premarket / rth / post / none = no stored crossing). `n` is n_in, or n_in + n_out when in_scope_only is False."""
        d = self.visible(show_sealed)
        ins = d[d.in_scope].assign(seg=lambda x: x.tau_session_segment.fillna("none"))
        seg = ins.groupby(["date", "seg"]).size().unstack(fill_value=0)
        n_out = d[~d.in_scope].groupby("date").size()
        dates = sorted(set(seg.index) | set(n_out.index)) if not in_scope_only else sorted(seg.index)
        out = []
        for date in dates:
            row = seg.loc[date] if date in seg.index else None
            n_in = int(row.sum()) if row is not None else 0
            no = int(n_out.get(date, 0))
            out.append({"d": date, "n": n_in if in_scope_only else n_in + no, "n_in": n_in, "n_out": no,
                        "seg": {k: int(v) for k, v in row.items() if v} if row is not None else {}})
        return out
'''),
    ('''"spl_n_splits_365d", "si_shares_short", "si_settlement_date", "t0_ns", "t0_source"])''',
     '''"spl_n_splits_365d", "si_shares_short", "si_settlement_date", "t0_ns", "t0_source",
                "fin_revenue", "fin_net_income", "fin_cash_and_equivalents", "fin_total_assets", "fin_total_liabilities",
                "fin_stockholders_equity", "fin_period_end", "fin_timeframe", "fin_accepted_ns"])'''),
])

# ---- server.py
patch("server.py", [
    ("from . import replay\n", "from . import replay\nfrom . import dayinfo\n"),
    ('''        self.cond_names = conditions_dictionary()
''', '''        self.cond_names = conditions_dictionary()
        self.minute_bars = dayinfo.MinuteBars()
        threading.Thread(target=self.minute_bars.warm, daemon=True).start()      # first DuckDB query costs ~30 s; pay it off the request path
'''),
    ("import asyncio\nimport json\n", "import asyncio\nimport json\nimport threading\n"),
    ('''    @routes.get("/api/fundamentals")
    async def fundamentals(req):
        tk, date = day_args(req)
        return _json({"fundamentals": A.catalog.fundamentals(tk, date)})
''', '''    @routes.get("/api/fundamentals")
    async def fundamentals(req):
        tk, date = day_args(req)
        f = A.catalog.fundamentals(tk, date)
        return _json({"ticker": tk, "date": date, "card": dayinfo.readable_fundamentals(f, date), "available": f is not None})

    @routes.get("/api/moves")
    async def moves(req):
        """% move vs the tick-derived prior close at the clock for every event on a date (minute resolution)."""
        date = q(req, "date")
        if A.sealed_blocked(date):
            return _json({"error": "sealed"}, 403)
        clock = q(req, "clock", float, 0.0)

        def work():
            evs = A.catalog.events(date, A.settings["show_sealed_2025"])
            priors = {e["ticker"]: e["prior_close_exact"] for e in evs if e.get("prior_close_exact") is not None}
            return A.minute_bars.moves(date, clock, priors)
        return _json({"date": date, "clock_ms": clock, "moves": await run(work)})

    # ---- layouts (user/layouts/*.json): saved by name, one default, export/import are plain JSON
    @routes.get("/api/layouts")
    async def layouts(req):
        return _json(dayinfo.list_layouts())

    @routes.get("/api/layouts/{name}")
    async def layout_get(req):
        d = dayinfo.read_layout(req.match_info["name"])
        return _json(d, 200) if d is not None else _json({"error": "not found"}, 404)

    @routes.put("/api/layouts/{name}")
    async def layout_put(req):
        name = req.match_info["name"]
        if not dayinfo.valid_layout_name(name):
            return _json({"error": "invalid layout name"}, 400)
        dayinfo.write_layout(name, await req.json())
        return _json(dayinfo.list_layouts())

    @routes.delete("/api/layouts/{name}")
    async def layout_delete(req):
        ok = dayinfo.delete_layout(req.match_info["name"])
        return _json(dayinfo.list_layouts(), 200 if ok else 404)

    @routes.post("/api/layouts-default")
    async def layout_default(req):
        body = await req.json()
        name = body.get("name")
        if name is not None and dayinfo.read_layout(name) is None:
            return _json({"error": "not found"}, 404)
        dayinfo.set_default_layout(name)
        return _json(dayinfo.list_layouts())
'''),
])
print("stage 3 server patched")
