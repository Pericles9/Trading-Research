"""E2 freeze step: choose X from the BOOK COLUMNS of 2020-22 only (no outcome is computed or read anywhere in this file or in e2_common.lattice_arrays), and write
results/databento_mbo/book_cost_risk/E2_FROZEN.md and e2_artifacts/e2_frozen.json. Refuses to run if the 2020-22 stage-A cache is incomplete (every listed event-day must be cached or logged failed)."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import e2_common as C   # noqa: E402


def main(dry=False):
    sl = C.load_slice("develop")
    ev = C.B.events("develop")
    log = [json.loads(l) for l in open(C.ART / "e2_build_log_develop.jsonl")]
    failed_logged = {r["ev"]: r["err"] for r in log if r["status"] == "failed"}
    missing = [x for x in sl["failed"] if x not in failed_logged]
    assert dry or not missing,f"stage A incomplete: {missing[:5]} ... ({len(missing)})"
    st = C.stack(sl)
    A, S, valid = st["A"], st["S"], st["valid"]
    n_lat = len(valid)
    n_valid = int(valid.sum())
    a = A[valid]
    grid = []
    for X in range(1, 101):
        grid.append((X, float((a <= -X / 100.0 + 1e-12).mean())))
    # closest to 5%; tie -> larger X
    best = min(grid, key=lambda t: (abs(t[1] - 0.05), -t[0]))
    X, rate = best
    # spread-widening alarm (positive control), spread columns only
    s = S[np.isfinite(S)]
    tau = float(np.quantile(s, 0.95))
    if (s >= tau).mean() > 0.06:                                    # degenerate ties at the quantile: smallest value whose exceedance rate is <= 5%
        u = np.unique(s)
        cand = [v for v in u if (s >= v).mean() <= 0.05]
        tau = float(min(cand)) if cand else float(s.max())
    s_rate = float((s >= tau).mean())
    # trailing-vol frozen threshold at the book alarm's 2020-22 rate (sensitivity only; primary re-matches the rate on each slice)
    rv = st["rv60"][valid]
    order = np.lexsort((st["sig"][valid], rv))
    m = int(round(rate * n_valid))
    rv_thr = float(rv[order][::-1][m - 1])
    ev_df = sl["events"]
    per_ev = []
    for i in range(len(sl["rows"])):
        v = st["valid"][i * C.NLAT:(i + 1) * C.NLAT]
        aa = st["A"][i * C.NLAT:(i + 1) * C.NLAT]
        per_ev.append(float((aa[v] <= -X / 100.0 + 1e-12).mean()) if v.sum() else np.nan)
    res = dict(X=int(X), alarm_rate_2020_22=rate, n_lattice_points=n_lat, n_valid=n_valid, n_event_days=int(len(ev_df)), n_tickers=int(ev_df.ticker.nunique()),
               spread_tau=tau, spread_rate=s_rate, n_spread_defined=int(len(s)), rv60_threshold_2020_22=rv_thr,
               gate=sl["gate"], failed_event_days=failed_logged, rate_grid=grid,
               per_event_alarm_rate_quantiles=[float(q) for q in np.nanquantile(per_ev, [0.1, 0.25, 0.5, 0.75, 0.9])],
               frozen_at=time.strftime("%Y-%m-%d %H:%M:%S"))
    print(json.dumps({k: v for k, v in res.items() if k not in ("rate_grid", "gate")}, indent=1))
    print("grid near 5%:", [g for g in grid if 0.02 <= g[1] <= 0.10])
    if dry:
        return res
    C.FROZEN_JSON.write_text(json.dumps(res, indent=1))
    g = res["gate"]
    md = f"""# E2 FROZEN detector (2020-22)

**Written {res['frozen_at']}, BEFORE any E2 outcome (O_minexc, O_rvratio, O_spreadw, any forward mid or spread window) was computed or read.** X was chosen using only the Nasdaq near-band book
columns (and, for the two comparator thresholds below, the consolidated spread and the trailing 1-minute mid volatility as of u) on the 2020-22 develop slice. No 2023 file had been built or read.
No other detector variant was tried; any variant is a new family, logged separately and not counted among the 14.

## The frozen definition
- Lattice: 09:30:00 to 15:59:50 ET every 10 s (2,340 points per event-day), the resting-order study's regular-session snapshots. Decision time t = u + 0.5 s; outcome reference tau0 = u + 1 s.
- sigma-minute = sigma_bp(u) * sqrt(60); sigma_bp = std of 1 s consolidated-mid log changes over the 300 s ending at the second of u (>= 60 finite changes).
- Near-band depth D(u) = Nasdaq resting USD within 1 sigma-minute of the consolidated mid (own side; through-the-mid orders count), both sides summed = `bid_b0_usd + bid_b1_usd + ask_b0_usd + ask_b1_usd` of the committed replay,
  with the sigma-minute and mid of its own time. Replay re-run on a 5 s grid with the unchanged kernel; the 10 s lattice values equal the committed cache exactly on the two event-days checked (max abs diff 0.0).
- A(u) = D(u) / D(u - 5 s) - 1 (needs D(u - 5 s) > 0). **Alarm(u) = A(u) <= -X%.**

## X
**X = {res['X']}%** (alarm rate on valid 2020-22 lattice points: **{rate:.4%}**, n alarm points = {int(round(rate * n_valid)):,} of {n_valid:,} valid points; closest whole-percent X to 5%).
Alarm rate by X near the target (valid 2020-22 points; book columns only):

| X (%) | alarm rate |
|---|---|
""" + "\n".join(f"| {x} | {r:.4%} |" for x, r in grid if 0.03 <= r <= 0.08) + f"""

Per-event-day alarm rate (10/25/50/75/90th percentile over {res['n_event_days']} event-days): {', '.join(f'{q:.3%}' for q in res['per_event_alarm_rate_quantiles'])}.

## Slice and gate (2020-22, regular session)
- Event-days built: {res['n_event_days']} ({res['n_tickers']} tickers) of {len(ev)} unique listed; failed in the stage-A build and excluded: {', '.join(f'{k} ({v[:80]})' for k, v in failed_logged.items()) or 'none'}.
- Lattice points {n_lat:,}; valid after the gate {n_valid:,} ({n_valid / n_lat:.1%}). Removed by reason (overlapping; a point can fail several): no mid or sigma {g['no_mid_or_sigma']:,}; no Nasdaq touch on a side {g['no_touch']:,};
  |Nasdaq mid - consolidated mid| > 100 bp {g['qdev_gt_gate']:,}; no spread at u {g['no_spread']:,}; no valid near-band depth at u - 5 s {g['no_prev_depth']:,}; no 1-minute realised vol {g['no_rv60']:,}.

## Comparator and control thresholds frozen with the detector (no outcome used)
- Same-alarm-rate trailing-volatility-only detector: score = rv60(u) (RMS of the 60 one-second log mid changes ending at the second of u, bp per sqrt(s)); alarm = top fraction of rv60 equal to the book alarm's rate **within the slice being evaluated**
  (primary). Frozen-threshold sensitivity: rv60 >= {rv_thr:.4f} bp/sqrt(s) (the value giving {rate:.4%} on 2020-22), applied unchanged.
- Spread-widening alarm (positive control): S(u) = spread(u) / spread(u - 5 s) >= **{tau:.6f}**, giving {s_rate:.4%} of the {len(s):,} points with a defined S on 2020-22.
"""
    (C.RES / "E2_FROZEN.md").write_text(md, encoding="utf-8")
    print("wrote E2_FROZEN.md")
    return res


if __name__ == "__main__":
    main(dry=("--dry" in sys.argv))
