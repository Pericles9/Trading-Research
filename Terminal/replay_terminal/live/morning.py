"""The morning step: before the open, one `SlowInputs` for every stock, each figure dated by when it became PUBLIC.

    src = Sources(root)                                        # the raw files (layout below)
    day = prepare(src, "2024-04-04", {"CADL": Known(cik="1841387", sessions=[...])}, doubles)
    save(day, path); slow = load(path)                         # -> {ticker: SlowInputs} for squeeze_score.Scorer

    python -m Terminal.replay_terminal.live.morning 2024-04-04 --out day.json      # a past day, from the project's archive (2025 is sealed and refused)

`as_of` (default 09:25 New York) is the clock. A filing counts from its acceptance time; a share count from the acceptance of the filing that carried it (or the day after its filing date when the time is not known);
short interest SI_DELAY days after settlement; a fails file FAILS_DELAY days after its half-month ends; a split from its effective date. A figure that cannot be found is NaN, never 0 and never yesterday's.

Raw files under `root` (what the project's download scripts write; this module downloads nothing):
    sec/submissions/{cik}.json   sec/companyfacts/{cik}.json   short_interest/{cik}.json   splits/{cik}.json   fails/cnsfails{YYYYMM}{a|b}.zip        (cik: 10 digits)
`problems` in the day file lists what looks stale or missing. Read it before trading: an old short-interest file does not fail by itself."""
from __future__ import annotations

import json
import math
import zipfile
from bisect import bisect_left
from collections import namedtuple
from dataclasses import asdict, dataclass, field
from datetime import date as Date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from .squeeze_score import NAN, SlowInputs

ET = ZoneInfo("America/New_York")
OPEN_CHECK = time(9, 25)
SI_DELAY, SI_STALE = 14, 45                                    # days from settlement to publication (7 business days, with room); older than this at as_of = a missed update
FAILS_DELAY, FAILS_STALE = 30, 60
OFFERING = {"424B1", "424B2", "424B3", "424B4", "424B5", "424B7", "424B8", "S-1", "S-1/A", "S-3", "S-3/A", "8-A12B", "8-A12G"}      # config/fundamentals_f1.json, plus 8-K item 3.02

Session = namedtuple("Session", "date close high low volume")  # one past session: last trade, high and low of regular hours; volume 04:00-20:00. As traded that day (not split-adjusted)
Filing = namedtuple("Filing", "accepted form items accession")


@dataclass
class Known:
    """What the caller knows about a stock: its SEC number and its last sessions, oldest first (at least 3 for the volume, 2 for the short-sale restriction)."""
    cik: str | None = None
    sessions: list = field(default_factory=list)


def session_of(day: str, bars) -> Session:
    """A Session from one-minute bars [(minute after 04:00, high, low, last, volume), ...] in time order."""
    rth = [b for b in bars if 330 <= b[0] < 720]
    return Session(day, rth[-1][3] if rth else NAN, max((b[1] for b in rth), default=NAN), min((b[2] for b in rth), default=NAN), float(sum(b[4] for b in bars)))


def _day(s) -> Date:
    return s if isinstance(s, Date) else Date.fromisoformat(str(s)[:10])


class Sources:
    """The raw files, read once per company."""

    def __init__(self, root=None, *, submissions=None, companyfacts=None, short_interest=None, splits=None, fails=None):
        r = Path(root) if root else None
        pick = lambda given, sub: Path(given) if given else r / sub
        self.dir = dict(submissions=pick(submissions, "sec/submissions"), companyfacts=pick(companyfacts, "sec/companyfacts"), short_interest=pick(short_interest, "short_interest"),
                        splits=pick(splits, "splits"))
        self.fails_dir = pick(fails, "fails")
        self._c: dict = {}
        self._fails: dict = {}

    def _json(self, kind, cik):
        try:
            return json.loads((self.dir[kind] / f"{int(cik):010d}.json").read_text(encoding="utf8"))
        except FileNotFoundError:
            return None

    def _memo(self, kind, cik, make):
        k = (kind, cik)
        if k not in self._c:
            self._c[k] = make()
        return self._c[k]

    def filings(self, cik) -> list | None:
        """Every filing with its acceptance time, oldest first; None when the company has no file."""
        def make():
            z = self._json("submissions", cik)
            if z is None:
                return None
            parts = [z["filings"]["recent"]] + [json.loads(p.read_text(encoding="utf8")) for p in sorted(self.dir["submissions"].glob(f"{int(cik):010d}__*.json"))]
            out = {}
            for r in parts:
                for a, t, f, i in zip(r["accessionNumber"], r["acceptanceDateTime"], r["form"], r["items"]):
                    if t:
                        out[a] = Filing(datetime.fromisoformat(t.replace("Z", "+00:00")).astimezone(timezone.utc), f, i or "", a)
            return sorted(out.values())
        return self._memo("filings", cik, make)

    def shares(self, cik) -> list:
        """[(known from, counted on, shares)], in the order they became known."""
        def make():
            z = self._json("companyfacts", cik)
            try:
                rows = z["facts"]["dei"]["EntityCommonStockSharesOutstanding"]["units"]["shares"]
            except (KeyError, TypeError):
                return []
            when = {f.accession: f.accepted for f in self.filings(cik) or ()}
            next_day = lambda s: datetime.combine(_day(s) + timedelta(days=1), time(0), ET).astimezone(timezone.utc)
            return sorted((when.get(r["accn"]) or next_day(r["filed"]), _day(r["end"]), float(r["val"])) for r in rows if r.get("val") is not None)
        return self._memo("shares", cik, make)

    def split_factor(self, cik, after: Date, upto: Date) -> float:
        """New shares per old one from splits taking effect after `after`, up to and including `upto`."""
        rows = self._memo("splits", cik, lambda: [(_day(r["execution_date"]), r["split_to"] / r["split_from"]) for r in self._json("splits", cik) or ()])
        return math.prod(q for d, q in rows if after < d <= upto)

    def short_interest(self, cik) -> list:
        """[(settled, shares)], oldest first."""
        return self._memo("si", cik, lambda: sorted((_day(r["settlement_date"]), float(r["short_interest"])) for r in self._json("short_interest", cik) or () if r.get("short_interest") is not None))

    def _fails_files(self):
        def make():
            out = []
            for p in self.fails_dir.glob("cnsfails*.zip"):
                y, m, h = int(p.stem[8:12]), int(p.stem[12:14]), p.stem[14]
                end = Date(y, m, 15) if h == "a" else Date(y + m // 12, m % 12 + 1, 1) - timedelta(days=1)
                out.append((end + timedelta(days=FAILS_DELAY), p))
            return sorted(out)
        return self._memo("fails", "", make)

    def fails(self, day: Date) -> tuple[Date | None, dict]:
        """(published on, {symbol: shares}) of the newest fails file public on `day`: the balance on its last settlement date. A symbol not in it had none."""
        f = self._fails_files()
        k = bisect_left(f, (day + timedelta(days=1), Path())) - 1
        if k < 0:
            return None, {}
        pub, p = f[k]
        if pub not in self._fails:
            with zipfile.ZipFile(p) as z:
                rows = [r.split("|") for r in z.read(z.namelist()[0]).decode("latin-1").splitlines()[1:]]
            rows = [(r[0], r[2].replace(".", ""), r[3]) for r in rows if len(r) >= 6 and r[0].isdigit()]
            last, bal = max((r[0] for r in rows), default=""), {}
            for s, sym, q in rows:
                if s == last:
                    bal[sym] = bal.get(sym, 0.0) + float(q)
            self._fails[pub] = bal
        return pub, self._fails[pub]


def slow_inputs(src: Sources, ticker: str, known: Known, as_of: datetime, doubled_5d: float, doubled_180d: bool) -> tuple[SlowInputs, list[str]]:
    """One stock's inputs from what was public at `as_of` (a time with a zone), and what is missing or stale."""
    now, day, cik, bad = as_of.astimezone(timezone.utc), as_of.astimezone(ET).date(), known.cik, []
    fac = lambda d: src.split_factor(cik, _day(d), day) if cik else 1.0
    ses = [Session(s.date, s.close / fac(s.date), s.high / fac(s.date), s.low / fac(s.date), s.volume * fac(s.date)) for s in known.sessions[-3:]]
    if any(_day(s.date) >= day for s in ses):
        raise ValueError(f"{ticker}: a session of {day} or later among its past sessions")
    out = SlowInputs(doubled_5d=float(doubled_5d), doubled_180d=float(doubled_180d))
    if ses:
        out.prior_close, out.volume_3d = ses[-1].close, sum(s.volume for s in ses) / len(ses)
        out.ssr_carried = len(ses) > 1 and ses[-1].low <= 0.9 * ses[-2].close
    if len(ses) < 3:
        bad.append(f"only {len(ses)} past sessions")
    pub, bal = src.fails(day)
    if pub is not None:
        out.fails = bal.get(ticker.replace(".", ""), 0.0)
    if cik is None:
        return out, bad + ["no SEC number: shares, short interest and filings unknown"]
    fl = src.filings(cik)
    if fl is None:
        bad.append("no filings file")
    else:
        k = bisect_left(fl, now, key=lambda f: f.accepted)
        seen = fl[:k]
        h24 = [f for f in seen[-200:] if f.accepted >= now - timedelta(hours=24)]
        h72 = [f for f in seen[-200:] if f.accepted >= now - timedelta(hours=72)]
        out.filings_24h = float(len(h24))
        out.offering = float(bool(seen and seen[-1].form in OFFERING) or any(f.form in OFFERING or (f.form == "8-K" and "3.02" in f.items.split(",")) for f in h72))
    sh = [r for r in src.shares(cik) if r[0] < now]
    if sh:
        _, counted, n = max(sh, key=lambda r: (r[0], r[1]))
        out.shares_outstanding = n * fac(counted) if n * fac(counted) >= 1e4 else NAN      # a count under 10,000 is a filing error
    if out.shares_outstanding != out.shares_outstanding:
        bad.append("shares outstanding unknown")
    si = [r for r in src.short_interest(cik) if r[0] + timedelta(days=SI_DELAY) < day]
    if si:
        settled, n = si[-1]
        out.short_interest = n * fac(settled)
        if (day - settled).days > SI_STALE:
            bad.append(f"short interest is from {settled}")
    else:
        bad.append("short interest unknown")
    return out, bad


def prepare(src: Sources, day: str, stocks: dict[str, Known], doubles, sessions_before, at: time = OPEN_CHECK) -> dict:
    """The day file. `doubles`: [(ticker, date)] of past days on which a stock's regular-hours high was at least twice its prior close; `sessions_before`: the dates of the 5 sessions before `day`."""
    d, as_of = _day(day), datetime.combine(_day(day), at, ET)
    past = [(t, _day(x)) for t, x in doubles if _day(x) < d]
    last5 = {_day(x) for x in sessions_before}
    if len(last5) != 5 or max(last5) >= d:
        raise ValueError("sessions_before must be the 5 sessions before the day")
    hot = sum(x in last5 for _, x in past)
    again = {t for t, x in past if (d - x).days <= 180}
    out, problems = {}, {}
    for t, k in stocks.items():
        s, bad = slow_inputs(src, t, k, as_of, hot, t in again)
        out[t] = asdict(s)
        if bad:
            problems[t] = bad
    pub, _ = src.fails(d)
    if pub is None or (d - pub).days > FAILS_STALE - FAILS_DELAY:
        problems["(all)"] = [f"delivery fails: newest file {'none' if pub is None else 'was published ' + str(pub)}"]
    return dict(day=str(d), as_of=as_of.isoformat(), stocks=out, problems=problems)


def save(day: dict, path) -> None:
    clean = {t: {k: (None if isinstance(v, float) and math.isnan(v) else v) for k, v in s.items()} for t, s in day["stocks"].items()}
    p = Path(path)
    tmp = p.with_name(p.name + ".part")
    tmp.write_text(json.dumps({**day, "stocks": clean}, indent=1), encoding="utf8")
    tmp.replace(p)


def load(path, day: str | None = None) -> dict[str, SlowInputs]:
    """The stocks of a day file. Pass today's date as `day`: yesterday's file is then refused."""
    z = json.loads(Path(path).read_text(encoding="utf8"))
    if day is not None and z["day"] != str(day):
        raise ValueError(f"{path} is for {z['day']}, not {day}")
    return {t: SlowInputs(**{k: (NAN if v is None else v) for k, v in s.items()}) for t, s in z["stocks"].items()}


# ---------------------------------------------------------------- past days, from the project's archive
def archive_sources() -> Sources:
    from src.data.paths import resolve_duckdb_path
    raw = Path(resolve_duckdb_path()).parents[1] / "raw"
    f, v = raw / "fundamentals/sec/2026-09-12", raw / "fundamentals/massive/2026-09-12"
    return Sources(submissions=f / "submissions", companyfacts=f / "companyfacts", short_interest=v / "short_interest", splits=v / "splits", fails=raw / "sec_fails")


class Archive:
    """The stocks, sessions and doubles of past event days (common stocks and ADRs of the archive, 2020-2024). Only the names the archive kept: a live morning needs every stock."""

    def __init__(self):
        import duckdb
        import exchange_calendars as xc

        from src.data.paths import resolve_duckdb_path
        self.data = Path(resolve_duckdb_path()).parents[1]
        self.db = duckdb.connect(str(resolve_duckdb_path()), read_only=True)
        self.db.execute("set threads=4; set memory_limit='1GB'")
        self.cal = [x.date() for x in xc.get_calendar("XNYS", start="2019-06-01", end="2025-01-01").sessions]
        q = f"""select ticker, max(cik) cik from read_parquet('{(self.data / 'fundamentals/event_fundamentals.parquet').as_posix()}') where cik is not null group by 1"""
        self.cik = dict(self.db.execute(q).fetchall())
        self._ses = None

    def before(self, day: Date, n=5) -> list:
        k = bisect_left(self.cal, day)
        return self.cal[k - n:k]

    def _load(self):
        """Sessions 3 before to the day itself, for every event day; the days a stock doubled."""
        if self._ses is None:
            rows = self.db.execute("""with ev as (select distinct ticker, cast(event_date_canonical as date) d from momentum_events_canonical where in_scope and cast(event_date_canonical as date) < date '2025-01-01')
                select ev.ticker, ev.d, session_offset k, arg_max(last_price, minute_index) filter (minute_index between 330 and 719) c, max(high) filter (minute_index between 330 and 719) h,
                       min(low) filter (minute_index between 330 and 719) l, sum(volume)::double v
                from event_minute_bars_v2 b join ev on b.ticker = ev.ticker and cast(b.event_date_canonical as date) = ev.d where session_offset between -3 and 0 group by 1, 2, 3""").fetchall()
            ses: dict = {}
            for t, d, k, c, h, l, v in rows:
                ses.setdefault((t, d), {})[int(k)] = tuple(NAN if x is None else x for x in (c, h, l, v))
            self._ses = ses
            self.doubles = [(t, d) for (t, d), s in ses.items() if 0 in s and -1 in s and s[0][1] / s[-1][0] >= 2.0]
            self.doubles += self.db.execute("""select ticker, cast(event_date_canonical as date) from momentum_events_canonical where not in_scope and instrument_class in ('common', 'common_adr')
                and cast(event_date_canonical as date) between date '2023-01-01' and date '2024-12-31' and momentum_pct >= 100""").fetchall()      # the extreme days in_scope leaves out have no stored bars
        return self._ses

    def stocks(self, day: Date) -> dict[str, Known]:
        if day >= Date(2025, 1, 1):
            raise ValueError("2025 is sealed")
        ses, back = self._load(), self.before(day, 3)
        return {t: Known(self.cik.get(t), [Session(back[3 + k], *s[k]) for k in (-3, -2, -1) if k in s]) for (t, d), s in ses.items() if d == day}


def main(argv=None):
    import argparse
    a = argparse.ArgumentParser(description="Prepare the slow inputs of a past day from the archive.")
    a.add_argument("day")
    a.add_argument("--out", required=True)
    a = a.parse_args(argv)
    d, arc = _day(a.day), Archive()
    day = prepare(archive_sources(), a.day, arc.stocks(d), arc.doubles, arc.before(d))
    save(day, a.out)
    print(f"{day['day']}: {len(day['stocks'])} stocks, {len(day['problems'])} with something missing or stale -> {a.out}")
    for t, b in sorted(day["problems"].items()):
        print(f"  {t}: {'; '.join(b)}")


if __name__ == "__main__":
    main()
