"""LULD price bands (Limit Up / Limit Down), reconstructed from the Plan's published parameters; regular hours of the event day only.

The band is reference price +/- percentage x reference. The reference is the mean of the day's regular-hours prints over the last five minutes, re-evaluated every
30 s and replaced only when the new mean is at least 1% from the current reference (before that, the prior close). The percentage depends on the prior close
(docs/data/luld_plan_reference.md, D34): Tier 2: 10% above $3.00, 20% from $0.75 to $3.00, below $0.75 the lesser of $0.15 or 75%; Tier 1: 5% above $3.00. From
2020-02-24 (Amendment 18) the percentage doubles 15:35-16:00 for Tier 1 and for a reference at or below $3.00 (the $3.00 boundary itself doubles); before it, in both
09:30-09:45 and 15:35-16:00 for every security. Reconstructed, not the SIP's own published bands: it uses every print (the Plan excludes some), recomputes on a 30 s lattice,
does not round to the penny, and treats a sub-$0.75 doubled band as a plain doubling. A display; the quote-based LULD exit research was abandoned (a limit-state
detector is blind to the discretionary halts that dominate this universe)."""
import numpy as np

from .base import RTH_CLOSE, RTH_OPEN, S, Choice, Output, indicator

A18 = "2020-02-24"
DOUBLE_AT = RTH_CLOSE - 25 * 60 * S                      # 15:35


def pct_for(prior_close, ref, tier, tod, post_a18):
    if prior_close < 0.75:
        base = None                                      # lesser of $0.15 or 75% of the reference
    elif prior_close <= 3.0:
        base = 0.20
    else:
        base = 0.05 if tier == "1" else 0.10
    double = False
    if tod >= DOUBLE_AT:
        double = (not post_a18) or tier == "1" or ref <= 3.0
    elif not post_a18 and tod < RTH_OPEN + 15 * 60 * S:
        double = True
    k = 2.0 if double else 1.0
    return (min(0.15 / ref, 0.75) * k) if base is None else base * k


@indicator(id="luld_bands", name="LULD bands (reconstructed)", pane="price", unit="$", color="#e07a7a", category="Halts", halts="show",
           outputs=(Output("upper", "upper band"), Output("ref", "reference", dash=True), Output("lower", "lower band")),
           params=(Choice("tier", "Tier", "2", [("2", "Tier 2 (most small caps)"), ("1", "Tier 1")]),))
def compute(feed, grid, p):
    """Reference price and its upper / lower band at each time of the regular session."""
    return bands_at(feed, grid, p["tier"])


def bands_at(feed, grid, tier):
    """{upper, ref, lower} at each grid time (the body of the `luld_bands` indicator, for others that read the bands)."""
    p = {"tier": tier}
    nan = np.full(len(grid), np.nan)
    pc = feed.prior_close
    if not pc or 0.0 not in set(feed.sessions.tolist()):
        return {"upper": nan, "ref": nan, "lower": nan}
    dates = dict(zip(feed.sessions.tolist(), feed.dates))
    post = dates.get(0.0, "9999") >= A18
    lat = feed.lattice(30 * S, slots=[0.0])
    mean5 = feed.trades.mean("price", lat.grid, window_ms=5 * 60 * S, since=RTH_OPEN)
    ref, up, lo = np.full(len(lat), np.nan), np.full(len(lat), np.nan), np.full(len(lat), np.nan)
    cur = float(pc)
    for i in range(len(lat)):
        tod = lat.u[i] - lat.slot[i]
        if not RTH_OPEN <= tod < RTH_CLOSE:
            continue
        m = mean5[i]
        if m == m and abs(m / cur - 1.0) >= 0.01:
            cur = float(m)
        pct = pct_for(pc, cur, p["tier"], tod, post)
        ref[i], up[i], lo[i] = cur, cur * (1 + pct), cur * (1 - pct)
    return {"upper": lat.at(up, grid), "ref": lat.at(ref, grid), "lower": lat.at(lo, grid)}
