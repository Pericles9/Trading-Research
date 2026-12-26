"""Event catalog, per-day metadata and markers. Tick-derived values only (D4): the spine's OHLC/volume columns are
never read here. Labels (momentum_pct) are display-only; prior close and the +30% crossing come from the
attention-excursion B1 tick artifacts when they exist, otherwise are computed live from ticks and labelled so."""
from __future__ import annotations

import json
import os
from functools import lru_cache

import numpy as np
import pandas as pd

from . import config as C
from .day_store import Day, DayStore, NS, decode_mask, session_window

SEALED_FROM = "2025-01-01"                      # D40: 2025 (file2) is sealed for the book
CLOSING_CODES = (8, 15)                         # Closing Prints; Market Center Official Close (not an execution)
OPEN_CODE = 16                                  # Market Center Official Open
GAP_SECONDS = 300                               # >= 5 min without a print during regular hours
MIC_TO_EXCHANGE_ID = {"XNAS": 12, "XNYS": 10, "XASE": 1}      # census-inferred (config/attention_excursion_b1.json)
SNAPSHOT = C.REPO / "results" / "phase_1b" / "artifacts" / "ticker_reference_snapshot.parquet"


def _mom_key(m: float) -> int:
    return int(round(float(m) * 100))


def _event_id_parts(eid: str):
    t, d, m = eid.rsplit("_", 2)
    return t, d, _mom_key(float(m))


def split_adjusted(cat: pd.DataFrame, fund: pd.DataFrame | None) -> pd.DataFrame:
    """The prior close on the event day's own shares. The stored close is as traded, so a split that takes effect overnight reads as a price move (HOLO 2024-10-09, 1 for 20: a stock up 43% read as up
    28-fold). Where the last split took effect after the prior session, up to the event day, `prior_close_exact` is divided by its ratio; `prior_split` keeps the ratio (NaN = none) and `prior_close_traded` the
    price as traded. The split was announced before the open, so this is not hindsight."""
    cat = cat.copy()
    cat["prior_close_traded"], cat["prior_split"] = cat.prior_close_exact, np.nan
    if fund is None:
        return cat
    f = fund[["ticker", "date", "mk", "spl_last_split_ratio", "spl_last_split_ns"]].dropna().drop_duplicates(["ticker", "date", "mk"])
    m = cat[["ticker", "date", "mk", "prior_session_date"]].merge(f, on=["ticker", "date", "mk"], how="left")
    on = pd.to_datetime(m.spl_last_split_ns.astype("float64"), unit="ns").dt.strftime("%Y-%m-%d")
    k = (on.notna() & m.prior_session_date.notna() & (on > m.prior_session_date.astype(str)) & (on <= m.date) & (m.spl_last_split_ratio > 0)).to_numpy()
    r = m.spl_last_split_ratio.to_numpy(dtype=float)
    cat.loc[k, "prior_split"] = r[k]
    cat.loc[k, "prior_close_exact"] = cat.prior_close_exact.to_numpy(dtype=float)[k] / r[k]
    return cat


class Catalog:
    def __init__(self):
        cat = pd.read_parquet(C.EVENTS_CATALOG, columns=[
            "ticker", "event_date_canonical", "momentum_pct", "source_file", "in_scope", "trades_ingested",
            "quotes_ingested", "coverage_class", "flag_eth_dominant_t0", "instrument_class"])
        cat = cat.rename(columns={"event_date_canonical": "date"})
        cat["mk"] = cat.momentum_pct.map(_mom_key)
        cat["event_id"] = cat.ticker + "_" + cat.date + "_" + cat.momentum_pct.map(lambda m: f"{m:.2f}")
        pc = pd.read_parquet(C.PRIOR_CLOSE, columns=["event_id", "prior_close_exact", "prior_close_source", "prior_close_ts",
                                                      "prior_session_date", "prior_close_available"])
        tau = pd.read_parquet(C.TAU, columns=["event_id", "tau_ns", "tau_price", "tau_available", "tau_reason",
                                              "tau_session_segment", "flag_cross_session_extreme"])
        for df in (pc, tau):
            p = df.event_id.map(_event_id_parts)
            df["ticker"] = [x[0] for x in p]; df["date"] = [x[1] for x in p]; df["mk"] = [x[2] for x in p]
        key = ["ticker", "date", "mk"]
        cat = cat.merge(pc.drop(columns="event_id"), on=key, how="left").merge(tau.drop(columns="event_id"), on=key, how="left")
        try:
            f = pd.read_parquet(C.FUNDAMENTALS, columns=[
                "event_id", "shs_shares_outstanding", "shs_asof_ns", "shs_source_form", "flg_last_form", "flg_last_accepted_ns",
                "flg_dilution_form_before_t0", "spl_reverse_split_365d", "spl_last_split_ratio", "spl_last_split_ns",
                "spl_n_splits_365d", "si_shares_short", "si_settlement_date", "t0_ns", "t0_source",
                "fin_revenue", "fin_net_income", "fin_cash_and_equivalents", "fin_total_assets", "fin_total_liabilities",
                "fin_stockholders_equity", "fin_period_end", "fin_timeframe", "fin_accepted_ns"])
            p = f.event_id.map(_event_id_parts)
            f["ticker"] = [x[0] for x in p]; f["date"] = [x[1] for x in p]; f["mk"] = [x[2] for x in p]
            self.fund = f
            cat = cat.merge(f[key + ["shs_shares_outstanding", "flg_last_form", "spl_reverse_split_365d"]], on=key, how="left")
        except Exception:                                          # fundamentals are optional for charting
            self.fund = None
        self.df = split_adjusted(cat, self.fund)
        self.dates = sorted(cat.date.dropna().unique())
        self._snap = None

    # -- sealed years (D40)
    @staticmethod
    def sealed(date: str) -> bool:
        return date >= SEALED_FROM

    def visible(self, show_sealed: bool) -> pd.DataFrame:
        return self.df if show_sealed else self.df[self.df.date < SEALED_FROM]

    def calendar(self, show_sealed: bool, in_scope_only: bool = True) -> list[dict]:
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

    def events(self, date: str, show_sealed: bool, in_scope_only: bool = False) -> list[dict]:
        d = self.visible(show_sealed)
        d = d[d.date == date]
        if in_scope_only:
            d = d[d.in_scope]
        cols = ["ticker", "momentum_pct", "in_scope", "coverage_class", "trades_ingested", "quotes_ingested", "tau_ns",
                "tau_price", "tau_session_segment", "prior_close_exact", "prior_close_source", "shs_shares_outstanding",
                "flg_last_form", "spl_reverse_split_365d", "flag_eth_dominant_t0", "source_file"]
        d = d[cols].sort_values(["in_scope", "momentum_pct"], ascending=[False, False])
        recs = json.loads(d.to_json(orient="records"))
        t0400 = session_window(date)[2]
        for r in recs:                      # crossing time in the clock's unit (ms since 04:00 ET); ns ints are lossy in JS
            r["tau_ms"] = None if r.get("tau_ns") is None else (int(r["tau_ns"]) - t0400) / 1e6
        return recs

    def event(self, ticker: str, date: str) -> dict | None:
        d = self.df[(self.df.ticker == ticker) & (self.df.date == date)]
        if d.empty:
            return None
        d = d.sort_values("in_scope", ascending=False).iloc[0]
        return json.loads(d.to_json())

    def listing_exchange_id(self, ticker: str) -> int | None:
        if self._snap is None:
            try:
                s = pd.read_parquet(SNAPSHOT, columns=["ticker", "primary_exchange"]).drop_duplicates("ticker")
                self._snap = dict(zip(s.ticker, s.primary_exchange))
            except Exception:
                self._snap = {}
        return MIC_TO_EXCHANGE_ID.get(self._snap.get(ticker))

    def fundamentals(self, ticker: str, date: str) -> dict | None:
        if self.fund is None:
            return None
        f = self.fund[(self.fund.ticker == ticker) & (self.fund.date == date)]
        return None if f.empty else json.loads(f.iloc[0].to_json())


# ---------------------------------------------------------------- calendar helpers
@lru_cache(maxsize=1)
def _cal():
    import exchange_calendars as xcals
    return xcals.get_calendar("XNYS")


def rth_bounds(date: str) -> tuple[int, int] | None:
    cal = _cal()
    if not cal.is_session(date):
        return None
    return int(cal.session_open(date).value), int(cal.session_close(date).value)


def prior_session(date: str) -> str | None:
    cal = _cal()
    try:
        return cal.previous_session(date).strftime("%Y-%m-%d")
    except Exception:
        return None


def session_start(date: str) -> dict:
    """Where the day starts when 'start at end of yesterday' is on: the prior regular session's close (16:00 ET; 13:00 on an early
    close), as ms on the chart axis (0 = 04:00 ET of `date`; the prior session's 20:00 end sits at 0 because sessions are laid end to end).
    Uses the pinned XNYS calendar only. No prior session in the calendar -> the usual 16:00 (-4 h)."""
    from .day_store import session_window
    ps = prior_session(date)
    rb = rth_bounds(ps) if ps else None
    if ps is None or rb is None:
        return {"start_ms": -4 * 3600 * 1000.0, "prior_date": ps, "prior_close_et": "16:00"}
    t2000 = session_window(ps)[3]
    from datetime import datetime as _dt
    from zoneinfo import ZoneInfo
    close_et = _dt.fromtimestamp(rb[1] / 1e9, tz=ZoneInfo(C.ET_NAME)).strftime("%H:%M")
    return {"start_ms": -(t2000 - rb[1]) / 1e6, "prior_date": ps, "prior_close_et": close_et}


# ---------------------------------------------------------------- day metadata
def prior_close_for(cat: Catalog, store: DayStore, ticker: str, date: str) -> dict:
    """Stored tick-derived close when the (ticker, date) is an event day in B1; else computed live from the prior
    session's ticks with the same rule (listing-venue code 8, then 15) and labelled; last RTH print as fallback."""
    ev = cat.event(ticker, date)
    if ev and ev.get("prior_close_available") and ev.get("prior_close_exact") is not None and not pd.isna(ev.get("prior_close_exact")):
        return {"price": ev["prior_close_exact"], "source": f"b1:{ev['prior_close_source']}" + (f", split {ev['prior_split']:g}" if ev.get("prior_split") else ""), "ts": ev.get("prior_close_ts"),
                "session": ev.get("prior_session_date")}
    ps = prior_session(date)
    if ps is None:
        return {"price": None, "source": "none", "note": "no prior session"}
    try:
        pd_ = store.get(ticker, ps)
    except Exception:
        return {"price": None, "source": "none", "note": "prior session ticks unavailable"}
    if pd_.trades.n == 0:
        return {"price": None, "source": "none", "note": "prior session has no ticks"}
    c = pd_.trades.cols
    lx = cat.listing_exchange_id(ticker)
    for code in CLOSING_CODES:
        m = (c["cond"] & np.uint64(1 << code)) != 0
        if lx is not None:
            mm = m & (c["exch"] == lx)
            if mm.any():
                i = np.flatnonzero(mm)[-1]
                return {"price": float(c["price"][i]), "source": f"live:code{code}@listing", "ts": int(c["ts"][i]), "session": ps}
    b = rth_bounds(ps)
    if b:
        m = (c["ts"] >= b[0]) & (c["ts"] <= b[1])
        if m.any():
            i = np.flatnonzero(m)[-1]
            return {"price": float(c["price"][i]), "source": "live:last_rth_print", "ts": int(c["ts"][i]), "session": ps}
    return {"price": None, "source": "none", "note": "no regular-hours print in prior session"}


def _fmt_dur(s: float) -> str:
    s = int(round(s))
    return f"{s // 3600}h{(s % 3600) // 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def halt_markers(day: Day, halts) -> list[dict]:
    """Markers for the halts of halts.py. certain / probable -> kind 'halt' (drawn red, taken out of indicator calculations); a bare silence of 5+
    minutes in regular hours ('possible') stays kind 'gap' (grey: it may only be a thin name). `known_ns` is when the halt is first knowable."""
    out = []
    c = day.trades.cols
    for h in halts:
        i = int(np.searchsorted(c["ts"], h.last_print_ns, "right")) - 1
        price = float(c["price"][max(i, 0)]) if c["ts"].size else None
        ev = h.evidence
        bits = []
        if h.reopen_ns:
            bits.append("reopen cross recorded (condition 18)")
        if ev.get("limit_state_pre"):
            bits.append(f"limit-state indicator on {ev['limit_state_pre']} quotes just before")
        if ev.get("zero"):
            bits.append(f"{ev['zero']} empty (0 x 0) quotes")
        if ev.get("pause_conds"):
            bits.append(f"{ev['pause_conds']} pause-state quotes")
        if ev.get("locked", 0) >= 5:
            bits.append(f"{ev['locked']} locked indicative quotes")
        if ev.get("burst100", 0) >= 3:
            bits.append(f"{ev['burst100']} quotes in the first 100 ms after")
        halting = h.tier in ("certain", "probable")
        kind_word = {"luld": "LULD pause", "halt": "halt", "open": "halt, no reopen"}.get(h.kind, "halt")
        label = f"{kind_word} {_fmt_dur(h.duration_s)}" if h.tier == "certain" else (f"{kind_word}? {_fmt_dur(h.duration_s)}" if halting else f"gap {h.duration_s / 60:.1f} min")
        detail = (f"{h.tier}: silence from the last timely print; " + ("; ".join(bits) or "no quote-tape evidence") if halting
                  else "no prints for >= 5 min during regular hours, and nothing else says halt: a thin name looks the same")
        out.append({"kind": "halt" if halting else "gap", "t_ns": h.start_ns, "t_end_ns": h.end_ns, "known_ns": h.known_ns, "price": price, "tier": h.tier,
                    "halt_kind": h.kind, "score": round(h.score, 2), "label": label, "detail": detail})
    return out


def markers_for(cat: Catalog, day: Day, prior: dict, halts=None) -> list[dict]:
    """Crossing (+30% of prior close), halts (halts.py; without `halts` the old rule: >=5 min regular-hours gaps), closing / official prints."""
    out: list[dict] = []
    c = day.trades.cols
    if day.trades.n == 0:
        return out
    ev = cat.event(day.ticker, day.date)
    tau = None
    if ev and ev.get("tau_available") is True and ev.get("tau_ns") not in (None, 0) and not pd.isna(ev.get("tau_ns")):
        t = int(ev["tau_ns"])                                   # stored value is float64-rounded to 256 ns (DATA_NOTES s6)
        win = (c["ts"] >= t - 256) & (c["ts"] <= t + 256) & (np.abs(c["price"] - float(ev["tau_price"])) < 1e-9)
        if win.any():
            t = int(c["ts"][np.flatnonzero(win)[0]])             # snap to the real print
        tau = {"kind": "cross30", "t_ns": t, "price": float(ev["tau_price"]), "label": "+30% crossing",
               "detail": "b1 t2_tau (tick-derived)"}
    elif ev and prior.get("price") and ev.get("in_scope"):
        m = c["price"] >= 1.30 * prior["price"]
        if m.any():
            i = int(np.flatnonzero(m)[0])
            tau = {"kind": "cross30", "t_ns": int(c["ts"][i]), "price": float(c["price"][i]), "label": "+30% crossing",
                   "detail": "computed live: first print >= 1.30 x prior close"}
    if tau and day.meta.get("trades", {}).get("possible_row_cap") and abs(tau["t_ns"] - int(c["ts"][0])) < NS:
        tau["label"] = "+30% crossing (at first print)"
        tau["detail"] += ". Trades are row-capped: the session start is missing, so the true crossing may be earlier."
    if tau:
        out.append(tau)
    b = rth_bounds(day.date)
    if halts is not None:
        out += halt_markers(day, halts)
    elif b:
        ts = c["ts"]
        i0, i1 = np.searchsorted(ts, b[0], "left"), np.searchsorted(ts, b[1], "right")
        if i1 - i0 > 1:
            seg = ts[i0:i1]
            gaps = np.flatnonzero(np.diff(seg) >= GAP_SECONDS * NS)
            for g in gaps:
                a, z = int(seg[g]), int(seg[g + 1])
                out.append({"kind": "gap", "t_ns": a, "t_end_ns": z, "price": float(c["price"][i0 + g]),
                            "label": f"gap {(z - a) / NS / 60:.1f} min", "detail": "no prints for >= 5 min during regular hours: a halt, or just a thin name"})
    for code, kind in ((8, "close"), (15, "official_close"), (OPEN_CODE, "official_open")):
        m = (c["cond"] & np.uint64(1 << code)) != 0
        for i in np.flatnonzero(m)[:40]:
            out.append({"kind": kind, "t_ns": int(c["ts"][i]), "price": float(c["price"][i]), "size": int(c["size"][i]),
                        "exchange": int(c["exch"][i]), "label": {8: "closing print (8)", 15: "official close (15)",
                                                                 16: "official open (16)"}[code]})
    out.sort(key=lambda x: x["t_ns"])
    return out


def conditions_dictionary() -> dict:
    try:
        d = json.load(open(C.CONDITIONS_JSON, encoding="utf-8"))
    except Exception:
        return {}
    out = {}
    for k, v in {**d.get("codes", {}), **{k: v for k, v in d.get("codes_named_without_full_attributes", {}).items() if not k.startswith("_")}}.items():
        out[k] = v.get("name")
    return out
