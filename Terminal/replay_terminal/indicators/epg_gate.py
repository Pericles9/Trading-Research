"""EPG participation gate: a decayed dollar-volume intensity against its own running peak, with an open / close hysteresis (scanner-epg-momentum).

lambda_V(t) is dollars per second with each trade decayed by a half-life (default 300 s). From the anchor the gate tracks the highest lambda_V seen
(the peak only ratchets up) and reads the ratio lambda_V / peak. After a warm-up it is PASS once the ratio reaches `p_open` (0.65) and FAIL again when
it falls below `p_close` (0.30); the research's best asymmetric setting. Anchor: the first +30% crossing from the prior close (the stored tick-derived
time, `feed.context['tau_ms']`), not the Hawkes crossing the original fires on (that needs a per-event Hawkes fit); or the day's first print.
Event day only. Sampled every 5 s, so the peak is a sampled peak. The gate was never validated against outcomes here; it is shown, not endorsed."""
import numpy as np

from .base import S, Choice, Int, Number, Output, indicator, Overlay


@indicator(id="epg_gate", overlays=(Overlay("gate", "above", 0.5, "EPG gate PASS", "#3fbf7f"), Overlay("gate", "up", 0.5, "gate opens", "#3fbf7f"), Overlay("gate", "down", 0.5, "gate closes", "#ef5b57"),), name="EPG participation gate", pane="sub", unit="x peak", color="#5cc0ff", category="Participation", selftest="light",
           outputs=(Output("ratio", "lambda_V / peak"), Output("gate", "gate", style="step", dash=True)), levels=(0.3, 0.65), y_range=(-0.05, 1.1),
           params=(Number("hl_s", "Half-life tau (seconds)", 300.0, min=10, max=3600, step=10), Number("p_open", "Open at ratio", 0.65, min=0.1, max=1.0, step=0.05),
                   Number("p_close", "Close below ratio", 0.30, min=0.0, max=0.95, step=0.05), Int("warmup_s", "Warm-up (seconds)", 300, min=0, max=1800),
                   Choice("anchor", "Anchor", "tau", [("tau", "first +30% crossing"), ("first", "first print of the day")])))
def compute(feed, grid, p):
    """lambda_V / its running peak since the anchor, and the PASS (1) / FAIL (0) state after the warm-up."""
    nan = np.full(len(grid), np.nan)
    if 0.0 not in set(feed.sessions.tolist()):
        return {"ratio": nan, "gate": nan}
    tau = feed.context.get("tau_ms") if p["anchor"] == "tau" else None
    if p["anchor"] == "tau" and tau is None:
        return {"ratio": nan, "gate": nan}
    T = np.asarray(feed.trades.times())
    if p["anchor"] != "tau":
        ev = T[T >= 0.0]
        if not ev.size:
            return {"ratio": nan, "gate": nan}
        tau = float(ev[0])
    lat = feed.lattice(5 * S, slots=[0.0])
    hl = p["hl_s"] * S
    lam = feed.trades.decayed_sum("dollar", lat.grid, hl) * (np.log(2.0) / (hl / S))        # dollars per second
    ratio, gate = np.full(len(lat), np.nan), np.full(len(lat), np.nan)
    ua, ta0 = feed.active(lat.u), float(feed.active(tau))                       # the warm-up is ACTIVE time
    peak, state = 0.0, 0
    for i in range(len(lat)):
        if lat.u[i] < tau or lam[i] != lam[i] or not lat.active[i]:
            continue
        peak = max(peak, lam[i])
        if peak <= 0:
            continue
        r = lam[i] / peak
        ratio[i] = r
        if ua[i] < ta0 + p["warmup_s"] * S:
            continue
        if state == 0 and r >= p["p_open"]:
            state = 1
        elif state == 1 and r < p["p_close"]:
            state = 0
        gate[i] = state
    return {"ratio": lat.at(ratio, grid), "gate": lat.at(gate, grid)}
