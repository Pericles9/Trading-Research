"""The evening check: replay the recorded day, then compare the list, the buys, the orders and the fills with what happened live.

    python -m Terminal.replay_terminal.live.evening FOLDER     # a recorded day; exit code 1 when anything was found

A recorded day is a folder (`save_day`, `load_day`):
    morning.json      the file the day was run on (live/morning.py)            trades.parquet    ticker, ts, price, size               (ts: ms after 04:00 ET, the market's stamp)
    halts.json        {ticker: [[start, end, known], ...]}                     quotes.parquet    ticker, ts, bid, ask, bsz, asz
    journal.jsonl     every line the runner wrote                              statement.json    the broker's own report of the day: its orders, when each began and stopped working, and their fills

The journal is what WE think happened and the statement what the BROKER says happened: whether a stop was in place, how much was bought and whether anything was sold twice is judged on the statement alone.
Every finding has a `kind` from KINDS. `numbers` holds the figures that the paper test adds up over the days (research/squeeze_live/DEMO_RULES.md, pass marks 1 to 3)."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

from .orders import CLOSE, NOTIONAL
from .runner import play
from .squeeze_score import MIN_MS

KINDS = ("inputs", "join missing", "join not in the replay", "join in another minute", "buy missed", "buy without a signal", "wrong size", "buy late", "sold early", "sold late", "no stop", "sold twice", "held after the close",
         "books differ", "price", "alarm", "not finished")
LATE_BUY_MS, NAKED_MS, EXIT_MS, PRICE_BP = 5_000.0, 60_000.0, 60_000.0, 100.0


def _f(kind, ticker, text):
    assert kind in KINDS
    return dict(kind=kind, ticker=ticker, text=text)


def clock(ms):
    s = int(ms // 1000) + 4 * 3600
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def trades_of(statement) -> dict:
    """{ticker: [trade, ...]} from the broker's report: a trade runs from the first share bought to the last sold."""
    fills = sorted((t, 0 if o["side"] == "buy" else 1, o["ticker"], n, px, o["id"], o["began"]) for o in statement for t, n, px in o["fills"])
    out: dict = {}
    for t, sell, k, n, px, id, began in fills:
        d = out.setdefault(k, [])
        if not sell and (not d or d[-1]["left"] <= 0):
            d.append(dict(t_in=t, sent=began, bought=0, paid=0.0, sold=0, got=0.0, left=0, t_out=math.nan))
        if not d:
            d.append(dict(t_in=math.nan, sent=math.nan, bought=0, paid=0.0, sold=0, got=0.0, left=0, t_out=math.nan))
        x = d[-1]
        if sell:
            x.update(sold=x["sold"] + n, got=x["got"] + n * px, left=x["left"] - n, t_out=t)
        else:
            x.update(bought=x["bought"] + n, paid=x["paid"] + n * px, left=x["left"] + n)
    return out


def uncovered(statement, ticker, upto=CLOSE) -> tuple[float, float]:
    """(longest stretch in ms with shares held and not all of them under a working sale or stop, when it began), from the broker's report alone."""
    own = [o for o in statement if o["ticker"] == ticker]
    cuts = sorted({min(x, upto) for o in own for x in [o["began"], o["ended"] if o["ended"] is not None else upto] + [f[0] for f in o["fills"]]} | {upto})
    done = lambda o, t: sum(n for x, n, _ in o["fills"] if x <= t)
    worst, since, at = 0.0, None, math.nan
    for a, b in zip(cuts[:-1], cuts[1:]):
        held = sum(done(o, a) * (1 if o["side"] == "buy" else -1) for o in own)
        cover = sum(o["qty"] - done(o, a) for o in own if o["side"] == "sell" and o["status"] != "rejected" and o["began"] <= a and (o["ended"] is None or o["ended"] > a))
        if held > 0 and cover < held:
            since = a if since is None else since
            if b - since > worst:
                worst, at = b - since, since
        else:
            since = None
    return worst, at


def compare(journal, statement, replay_journal, replay_statement, halts=None) -> tuple[list[dict], dict]:
    """(findings, numbers)."""
    pick = lambda j, what: [x for x in j if x["what"] == what]
    out, num = [], {}
    # ---------------------------------------------------------------- 1. the list
    a, b = ({x["ticker"]: x["minute"] for x in pick(j, "joined")} for j in (journal, replay_journal))
    for t in sorted(set(a) | set(b)):
        if t not in a:
            out.append(_f("join missing", t, f"joins at {clock((b[t] + 1) * MIN_MS)} in the replay, never did live"))
        elif t not in b:
            out.append(_f("join not in the replay", t, f"joined live at {clock((a[t] + 1) * MIN_MS)}"))
        elif a[t] != b[t]:
            out.append(_f("join in another minute", t, f"live {clock((a[t] + 1) * MIN_MS)}, replay {clock((b[t] + 1) * MIN_MS)}"))
    sa, sb = (set().union(*(x["scores"] for x in pick(j, "scored"))) for j in (journal, replay_journal))
    if not pick(journal, "scored"):
        out.append(_f("not finished", "", "the live run did not reach 15:01"))
    num.update(scored=len(sa | sb), same_list=len(sa | sb) - len(set(a) ^ set(b)), joins=len(set(a) & set(b)), same_minute=sum(a[t] == b[t] for t in set(a) & set(b)))
    # ---------------------------------------------------------------- 2. the buys, live against replay
    live, rep = trades_of(statement), trades_of(replay_statement)
    pairs = []
    sig = {(x["ticker"], x["minute"]) for x in pick(journal, "signal")}
    why = {(x["ticker"], round(x["now"])): x["why"] for x in pick(journal, "buy not sent")}
    for t in sorted(set(live) | set(rep)):
        L, R = [x for x in live.get(t, []) if x["bought"]], list(rep.get(t, []))
        for x in L:
            r = min(R, key=lambda r: abs(r["t_in"] - x["t_in"]), default=None)
            if r is None or abs(r["t_in"] - x["t_in"]) > 5 * MIN_MS:
                out.append(_f("buy without a signal", t, f"bought {x['bought']} at {clock(x['t_in'])}; the replay buys nothing then" + ("" if any(k[0] == t for k in sig) else ", and our journal has no signal")))
                continue
            R.remove(r)
            pairs.append((t, x, r))
        for r in R:
            m = [f"our journal: {v}" for (k, n), v in why.items() if k == t and abs(n - r["sent"]) < MIN_MS]
            out.append(_f("buy missed", t, f"the replay buys at {clock(r['t_in'])}; " + ("; ".join(m) if m else "no reason in our journal")))
    num.update(trades=len(pairs), slip_bp=[])
    # ---------------------------------------------------------------- 3. each trade
    for t, x, r in pairs:
        px, rx = x["paid"] / x["bought"], r["paid"] / r["bought"]
        if abs(x["bought"] / r["bought"] - 1) > 0.05 or x["bought"] * px > 1.1 * max(NOTIONAL, px):
            out.append(_f("wrong size", t, f"bought {x['bought']} shares, the replay {r['bought']}"))
        if x["sent"] - r["sent"] > LATE_BUY_MS:
            out.append(_f("buy late", t, f"sent {(x['sent'] - r['sent']) / 1000:.0f} s after the replay"))
        if x["sold"] and r["sold"]:
            d = x["t_out"] - r["t_out"]
            if abs(d) > EXIT_MS:
                out.append(_f("sold early" if d < 0 else "sold late", t, f"sold at {clock(x['t_out'])}, the replay at {clock(r['t_out'])}"))
            slip = ((px / rx - 1) - (x["got"] / x["sold"] / (r["got"] / r["sold"]) - 1)) * 1e4
            num["slip_bp"].append(slip)
            if slip > PRICE_BP:
                out.append(_f("price", t, f"{slip:.0f} bp worse than the replay, buy and sale together"))
    # ---------------------------------------------------------------- 4. the broker's report on its own
    for t in sorted({o["ticker"] for o in statement}):
        n, low = 0, 0
        for _, s, q in sorted((f[0], 0 if o["side"] == "buy" else 1, f[1] if o["side"] == "buy" else -f[1]) for o in statement if o["ticker"] == t for f in o["fills"]):
            n += q
            low = min(low, n)
        if low < 0:
            out.append(_f("sold twice", t, f"{-low} shares more sold than held"))
        if n > 0:
            shut = any(s < CLOSE and e >= CLOSE - 1000 for s, e, *_ in (halts or {}).get(t, []))
            out.append(_f("held after the close", t, f"{n} shares" + (" (halted into the close)" if shut else "")))
        w, at = uncovered(statement, t)
        if w > NAKED_MS:
            out.append(_f("no stop", t, f"{w / 1000:.0f} s from {clock(at)} with shares held and no stop or sale at the broker for all of them"))
    # ---------------------------------------------------------------- 5. our journal against the broker's report
    ours: dict = {}
    for x in pick(journal, "filled"):
        ours[x["id"]] = (x["shares"], x["price"])                # the last line of an order holds its total
    his = {o["id"]: (sum(f[1] for f in o["fills"]), sum(f[1] * f[2] for f in o["fills"]) / sum(f[1] for f in o["fills"])) for o in statement if o["fills"]}
    name = {o["id"]: o["ticker"] for o in statement}
    for i in sorted(set(ours) | set(his)):
        u, h = ours.get(i), his.get(i)
        if u is None or h is None or u[0] != h[0] or abs(u[1] / h[1] - 1) > 1e-4:
            say = lambda v: "nothing" if v is None else f"{v[0]} at {v[1]:.4f}"
            out.append(_f("books differ", name.get(i, i.split("-")[0]), f"order {i}: our journal has {say(u)}, the broker {say(h)}"))
    for x in pick(journal, "ALARM"):
        out.append(_f("alarm", x["ticker"], f"{clock(x['now'])} {x['text']}"))
    return out, num


def check(slow, tapes, halts, journal, statement, inputs=None, model=None) -> tuple[list[dict], dict]:
    """Replay the day and compare. `inputs`: {name: (what the live run used, what is recorded)}: anything unequal is a finding."""
    j, b = play(slow, tapes, halts, model=model)
    out, num = compare(journal, statement, j, b.statement(), halts)
    return [_f("inputs", "", f"{k}: the live run used {u}, recorded is {v}") for k, (u, v) in (inputs or {}).items() if u != v] + out, num


# ---------------------------------------------------------------- the folder
def save_day(folder, morning: dict, tapes, halts, journal, statement) -> None:
    import pyarrow as pa
    import pyarrow.parquet as pq

    from .morning import save
    p = Path(folder)
    p.mkdir(parents=True, exist_ok=False)
    save(morning, p / "morning.json")
    for k, (name, cols) in enumerate((("trades", ("ts", "price", "size")), ("quotes", ("ts", "bid", "ask", "bsz", "asz")))):
        with pq.ParquetWriter(p / f"{name}.parquet", pa.schema([("ticker", pa.string())] + [(c, pa.float64()) for c in cols])) as w:
            for t in sorted(tapes):
                c = tapes[t][k]
                if len(c[0]):
                    w.write_table(pa.table({"ticker": [t] * len(c[0]), **{n: np.asarray(x, dtype=np.float64) for n, x in zip(cols, c)}}))
    clean = lambda x: json.loads(json.dumps(x, default=float))
    (p / "halts.json").write_text(json.dumps(clean(halts)), encoding="utf8")
    (p / "journal.jsonl").write_text("".join(json.dumps(clean(x)) + "\n" for x in journal), encoding="utf8")
    (p / "statement.json").write_text(json.dumps(clean(statement), indent=1), encoding="utf8")


def load_day(folder):
    """(slow, tapes, halts, journal, statement)"""
    import pyarrow.parquet as pq

    from .morning import load
    p = Path(folder)
    slow = load(p / "morning.json")
    got = {}
    for name, cols in (("trades", ("ts", "price", "size")), ("quotes", ("ts", "bid", "ask", "bsz", "asz"))):
        t = pq.read_table(p / f"{name}.parquet", columns=["ticker", *cols])
        who = np.asarray(t["ticker"].to_pandas(), dtype=object)
        cut = np.concatenate([[0], np.flatnonzero(who[1:] != who[:-1]) + 1, [len(who)]]) if len(who) else np.zeros(1, int)
        c = [t[x].to_numpy() for x in cols]
        got[name] = {who[a]: tuple(x[a:b] for x in c) for a, b in zip(cut[:-1], cut[1:])}
    none = lambda n: tuple(np.zeros(0) for _ in range(n))
    tapes = {t: (got["trades"].get(t, none(3)), got["quotes"].get(t, none(5))) for t in slow}
    halts = {t: [tuple(x) for x in h] for t, h in json.loads((p / "halts.json").read_text(encoding="utf8")).items()}
    journal = [json.loads(x) for x in (p / "journal.jsonl").read_text(encoding="utf8").splitlines() if x.strip()]
    return slow, tapes, halts, journal, json.loads((p / "statement.json").read_text(encoding="utf8"))


def main(argv=None) -> int:
    a = argv if argv is not None else sys.argv[1:]
    if len(a) != 1:
        print(__doc__)
        return 2
    slow, tapes, halts, journal, statement = load_day(a[0])
    out, n = check(slow, tapes, halts, journal, statement)
    s = n["slip_bp"]
    print(f"{a[0]}: {len(slow)} stocks, {n['scored']} scored; same list {n['same_list']} of {n['scored']}; joins in the same minute {n['same_minute']} of {n['joins']}; trades in both {n['trades']}"
          + (f"; worse than the replay by {', '.join(f'{x:.0f}' for x in s)} bp" if s else ""))
    for x in out:
        print(f"  {x['kind'].upper():<24} {x['ticker']:<6} {x['text']}")
    print("nothing found: the live day and the replay agree" if not out else f"{len(out)} findings")
    return int(bool(out))


if __name__ == "__main__":
    sys.exit(main())
