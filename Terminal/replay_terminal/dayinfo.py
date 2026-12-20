"""Per-date, per-event helpers for the event list: price at the replay clock from the tick-derived minute bars, and
readable fundamentals. Layout storage lives here too (user/layouts/*.json). Read-only on the dataset."""
from __future__ import annotations

import json
import re
import threading
from collections import OrderedDict
from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np

from . import config as C

ET = ZoneInfo(C.ET_NAME)


# ---------------------------------------------------------------- minute bars (price at the clock, minute resolution)
class MinuteBars:
    """event_minute_bars_v2 (tick-derived, session_offset 0 = the event day) for one date at a time, LRU-cached.

    Minute resolution: the value at clock c is the last price of the last minute bar that STARTED at or before c, so it can
    include prints up to 59.9 s after c inside that minute. It is a navigation aid for the event list, not a measurement.
    Only the 15,763 in-scope 2020-2024 events have bars; others show no value."""

    def __init__(self, max_dates: int = 8):
        self._lock = threading.Lock()
        self._con = None
        self._cache: OrderedDict[str, dict] = OrderedDict()
        self._max = max_dates

    def _conn(self):
        if self._con is None:
            from src.data.db import get_connection
            self._con = get_connection(read_only=True)
        return self._con

    def warm(self) -> None:
        """The first DuckDB query on this database costs ~30 s; pay it in the background at startup."""
        try:
            with self._lock:
                self._conn().execute("select 1 from event_minute_bars_v2 limit 1").fetchall()
        except Exception:
            pass

    def day(self, date: str) -> dict:
        with self._lock:
            if date in self._cache:
                self._cache.move_to_end(date)
                return self._cache[date]
            df = self._conn().cursor().execute(
                "select ticker, minute_index, last_price, volume from event_minute_bars_v2 "
                "where event_date_canonical = ? and session_offset = 0 order by ticker, minute_index", [date]).df()
            out = {}
            for tk, g in df.groupby("ticker"):
                out[tk] = (g.minute_index.to_numpy(np.int32), g.last_price.to_numpy(np.float64), g.volume.to_numpy(np.float64))
            self._cache[date] = out
            while len(self._cache) > self._max:
                self._cache.popitem(last=False)
            return out

    def moves(self, date: str, clock_ms: float, priors: dict[str, float], completed_only: bool = False) -> dict:
        """{ticker: {price, pct, minute}} at the clock (ms since 04:00 ET). pct is vs the tick-derived prior close.

        completed_only (Replay mode): use the last minute that has FINISHED before the clock, so no print after the clock
        can enter; hindsight uses the minute containing the clock."""
        minute = int(clock_ms // 60000) - (1 if completed_only else 0)
        res = {}
        for tk, (mi, last, vol) in self.day(date).items():
            k = int(np.searchsorted(mi, minute, "right")) - 1
            if k < 0:
                res[tk] = {"price": None, "pct": None, "minute": None, "volume": 0.0}
                continue
            pc = priors.get(tk)
            res[tk] = {"price": float(last[k]), "pct": (float(last[k]) / pc - 1) * 100 if pc else None, "minute": int(mi[k]),
                       "volume": float(vol[: k + 1].sum())}
        return res


# ---------------------------------------------------------------- readable fundamentals
def _et(ns) -> str | None:
    if ns is None or (isinstance(ns, float) and np.isnan(ns)):
        return None
    return datetime.fromtimestamp(int(ns) / 1e9, ET).strftime("%Y-%m-%d %H:%M:%S ET")


def readable_fundamentals(f: dict | None, event_date: str) -> dict | None:
    """Turn the raw F1 row into display fields with the caveats attached (D28-D33, the short-interest note)."""
    if not f:
        return None
    def num(k):
        v = f.get(k)
        return None if v is None or (isinstance(v, float) and np.isnan(v)) else v
    out = {
        "shares_outstanding": {"value": num("shs_shares_outstanding"), "as_of": _et(num("shs_asof_ns")), "form": f.get("shs_source_form"),
                               "caveat": "as filed, no split adjustment (D31)"},
        "reverse_split": {"in_365d": bool(f.get("spl_reverse_split_365d")) if f.get("spl_reverse_split_365d") is not None else None,
                          "n_splits_365d": num("spl_n_splits_365d"), "last_ratio": num("spl_last_split_ratio"), "last_split": _et(num("spl_last_split_ns"))},
        "short_interest": {"shares_short": num("si_shares_short"), "settlement_date": f.get("si_settlement_date"),
                           "caveat": "dated by SETTLEMENT; FINRA publishes about 10 sessions later, so for most events this was not public at the event"},
        "last_filing": {"form": f.get("flg_last_form"), "accepted": _et(num("flg_last_accepted_ns")), "dilution_form_before_t0": f.get("flg_dilution_form_before_t0"),
                        "n_filings_24h": num("flg_n_filings_24h"), "n_filings_72h": num("flg_n_filings_72h"),
                        "caveat": "only the most recent filing before t0 and the counts are on disk; the full filing list is not"},
        "t0": {"ns": _et(num("t0_ns")), "source": f.get("t0_source")},
        "financials": {k.replace("fin_", ""): num(k) for k in ("fin_revenue", "fin_net_income", "fin_cash_and_equivalents", "fin_total_assets",
                                                                 "fin_total_liabilities", "fin_stockholders_equity")},
        "financials_period": {"period_end": f.get("fin_period_end"), "timeframe": f.get("fin_timeframe"), "accepted": _et(num("fin_accepted_ns"))},
    }
    return out


# ---------------------------------------------------------------- layouts (user/layouts/<name>.json)
LAYOUT_DIR = C.USER_DIR / "layouts"
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.\-]{0,59}$")


def valid_layout_name(name: str) -> bool:
    return bool(_NAME.match(name)) and not name.startswith("_")


def list_layouts() -> dict:
    LAYOUT_DIR.mkdir(parents=True, exist_ok=True)
    names = sorted(p.stem for p in LAYOUT_DIR.glob("*.json") if not p.stem.startswith("_"))
    default = None
    dp = LAYOUT_DIR / "_default.json"
    if dp.exists():
        try:
            default = json.loads(dp.read_text(encoding="utf-8")).get("name")
        except Exception:
            default = None
    return {"names": names, "default": default if default in names else None}


def read_layout(name: str) -> dict | None:
    p = LAYOUT_DIR / f"{name}.json"
    return json.loads(p.read_text(encoding="utf-8")) if valid_layout_name(name) and p.exists() else None


def write_layout(name: str, data: dict) -> None:
    LAYOUT_DIR.mkdir(parents=True, exist_ok=True)
    (LAYOUT_DIR / f"{name}.json").write_text(json.dumps(data, indent=1), encoding="utf-8")


def delete_layout(name: str) -> bool:
    p = LAYOUT_DIR / f"{name}.json"
    if valid_layout_name(name) and p.exists():
        p.unlink()
        lst = list_layouts()
        dp = LAYOUT_DIR / "_default.json"
        if dp.exists() and lst["default"] is None:
            dp.unlink()
        return True
    return False


def set_default_layout(name: str | None) -> None:
    LAYOUT_DIR.mkdir(parents=True, exist_ok=True)
    dp = LAYOUT_DIR / "_default.json"
    if name is None:
        if dp.exists():
            dp.unlink()
    else:
        dp.write_text(json.dumps({"name": name}), encoding="utf-8")
