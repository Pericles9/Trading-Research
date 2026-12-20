"""One-off patch (kept as history): add quote_context() (side + quote age per print) to lod.py and ship `qage` with raw prints."""
from pathlib import Path

p = Path(__file__).resolve().parents[1] / "lod.py"
s = p.read_text(encoding="utf-8")
a = s.index("def classify_side(day: Day) -> np.ndarray:")
b = s.index("def _clip(")
new = '''def quote_context(day: Day) -> tuple[np.ndarray, np.ndarray]:
    """Per print: (side, quote_age_ms), cached on the day.

    side: +1 at/above the prevailing ask, -1 at/below the bid, 0 between or no valid quote.
    quote_age_ms: print ts minus the ts of the prevailing quote record (NaN when no quote precedes the print).
    Prevailing quote = last quote with ts <= print ts (same-timestamp ordering is not resolvable; tape colouring only)."""
    c = day.trades.cols
    if "side" in c:
        return c["side"], c["qage"]
    n = day.trades.n
    side = np.zeros(n, dtype=np.int8)
    qage = np.full(n, np.nan, dtype=np.float32)
    q = day.quotes.cols
    if n and day.quotes.n:
        qi = np.searchsorted(q["ts"], c["ts"], side="right") - 1
        has = qi >= 0
        qi = np.where(has, qi, 0)
        qage = np.where(has, (c["ts"] - q["ts"][qi]) / 1e6, np.nan).astype(np.float32)
        bid, ask = q["bid"][qi], q["ask"][qi]
        ok = has & (bid > 0) & (ask > 0) & (ask >= bid)
        p = c["price"]
        side = np.where(ok & (p >= ask), 1, np.where(ok & (p <= bid), -1, 0)).astype(np.int8)
    c["side"], c["qage"] = side, qage
    return side, qage


def classify_side(day: Day) -> np.ndarray:
    return quote_context(day)[0]


'''
s = s[:a] + new + s[b:]
s = s.replace('"side": classify_side(day)[sl], "cond_lo": lo, "cond_hi": hi}', '"side": classify_side(day)[sl], "qage": quote_context(day)[1][sl],\n               "cond_lo": lo, "cond_hi": hi}')
p.write_text(s, encoding="utf-8")
print("patched", p)
