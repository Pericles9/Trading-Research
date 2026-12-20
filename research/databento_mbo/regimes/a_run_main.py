"""Agent A: the 36 tests on the real labels, per-level tables, coverage, null sweep on 'large', positive control.

    PYTHONPATH=E:/Trading Research .venv/Scripts/python.exe research/databento_mbo/regimes/a_run_main.py
Writes artifacts: tests_A_prelim.csv (p_perm added later by a_finalize.py), tests_A_sensitivity.csv, levels_A.csv, coverage_A.csv, a_sweep.csv, a_poscontrol.csv.
"""
from __future__ import annotations

import time

import numpy as np
import pandas as pd

from research.databento_mbo.regimes import a_lib as LB, a_pipeline as PL
from research.databento_mbo.regimes.a_lib import AXES, AXES_ALL, SENS_AXES

ART = LB.ART
B = LB.BOOT_B
SWEEP = [("usd", 1000.0, 0.25), ("usd", 2500.0, 0.25), ("usd", 5000.0, 0.25), ("usd", 10000.0, 0.25), ("usd", 25000.0, 0.25),
         ("rel", 5000.0, 0.10), ("rel", 5000.0, 0.25), ("rel", 5000.0, 0.50), ("rel", 5000.0, 1.00)]


def level_rows(ctx, ax, stat, o, label_axis=None):
    """Descriptive per-level rows from the estimate matrices of run_test(keep=True)."""
    col, kind, levels, _ = AXES_ALL[ax]
    rows = []
    D = ctx.D
    for (s, fs), (E, info) in o["res"].items():
        ct = PL.arm_tickers(info)
        for l, lv in enumerate(levels):
            d = E[1:, l]
            est = E[0, l]
            ok_ci = np.isfinite(est) and ct[l] >= LB.MIN_TICKERS_EST
            lo, hi = LB.ci(d) if ok_ci else (np.nan, np.nan)
            r = dict(stat=stat, axis=ax, level=lv, slice=("check_2023" if s else "develop_2020_22"), first_seen_only=bool(fs), estimate=est, ci_lo=lo, ci_hi=hi,
                     n_rows=int(info["n_rows"][l]), n_events=int(info["n_events"][l]), n_tickers=int(info["n_tickers"][l]),
                     n_tickers_arm_a=int(info["tick_a"][l]) if "tick_a" in info else np.nan, n_tickers_arm_b=int(info["tick_b"][l]) if "tick_b" in info else np.nan,
                     arm_a=info.get("arm_a", ""), arm_b=info.get("arm_b", ""), n_rows_arm_a=int(info["n_a"][l]) if "n_a" in info else np.nan, n_rows_arm_b=int(info["n_b"][l]) if "n_b" in info else np.nan)
            if s == 0 and not fs:
                if not np.isfinite(est):
                    r["eligible_for_test"], r["eligibility_note"] = False, "not estimable"
                elif o["lt"][l] < LB.MIN_TICKERS:
                    r["eligible_for_test"], r["eligibility_note"] = False, f"label level has {o['lt'][l]} develop tickers (<20): sign-check only"
                elif ct[l] < LB.MIN_TICKERS:
                    r["eligible_for_test"], r["eligibility_note"] = False, f"statistic cell has {int(ct[l])} develop tickers in the smaller arm (<20): sign-check only"
                else:
                    r["eligible_for_test"], r["eligibility_note"] = True, ""
            else:
                r["eligible_for_test"], r["eligibility_note"] = "", ("first-seen read with <20 tickers: sign-check only" if (fs and ct[l] < 20) else ("check slice first-seen: sign-check only" if (fs and s == 1) else ""))
            rows.append(r)
    return rows


def main():
    t0 = time.time()
    D = LB.Data()
    assert D.lab_missing == 0 and not D.sha_mismatch, (D.lab_missing, D.sha_mismatch)
    ctx = PL.Ctx(D)
    print("loaded", round(time.time() - t0), "s; label sha1 mismatches:", D.sha_mismatch, "; label events:", D.n_lab_events, flush=True)
    rows, lv_rows, cov_rows, outs_keep = [], [], [], {}
    for ax in list(AXES) + list(SENS_AXES):
        for st in LB.STATS:
            o = PL.run_test(ctx, ax, st, D.codes[ax], B, want_fs=True, keep=True)
            row = o["row"]; row["sensitivity"] = ax in SENS_AXES
            rows.append(row); outs_keep[(ax, st)] = o
            lr = level_rows(ctx, ax, st, o)
            if st == "S3":      # raw-outcome coefficient beside the winsorized one (descriptive)
                for (s, fs), (E, info) in o["res"].items():
                    Er, _ = PL.stat_est(ctx, ax, st, s, fs, D.codes[ax], B, raw=True)
                    for r in lr:
                        if r["slice"] == ("check_2023" if s else "develop_2020_22") and r["first_seen_only"] == bool(fs):
                            l = AXES_ALL[ax][2].index(r["level"])
                            r["estimate_raw_outcome"] = Er[0, l]
                            r["ci_lo_raw_outcome"], r["ci_hi_raw_outcome"] = LB.ci(Er[1:, l]) if np.isfinite(Er[0, l]) and r["n_tickers"] >= LB.MIN_TICKERS_EST else (np.nan, np.nan)
            lv_rows += lr
            for (s, fs), (E, info) in o["res"].items():
                if not fs:
                    for l, lv in enumerate(AXES_ALL[ax][2]):
                        pass
                    cov_rows.append(dict(stat=st, axis=ax, slice=("check_2023" if s else "develop_2020_22"), rows_entering_statistic=info["total_rows"], rows_unlabelled_excluded=info["unlab_rows"]))
        print(ax, round(time.time() - t0), "s", flush=True)
    # pooled reference rows (no regime): regular-session population, and all-phase population (for R1)
    for ax, allph in (("POOLED", False), ("POOLED", True)):
        for st in LB.STATS:
            for s in (0, 1):
                for fs in (False, True):
                    E, info = PL.stat_est(ctx, ax, st, s, fs, np.zeros((D.n_ev, LB.NSNAP), dtype=np.int8), B, pooled_allph=allph)
                    lo, hi = LB.ci(E[1:, 0])
                    lv_rows.append(dict(stat=st, axis=("POOLED_ALL_PHASES" if allph else "POOLED_REGULAR_SESSION"), level="pooled", slice=("check_2023" if s else "develop_2020_22"), first_seen_only=bool(fs),
                                        estimate=E[0, 0], ci_lo=lo, ci_hi=hi, n_rows=int(info["n_rows"][0]), n_events=int(info["n_events"][0]), n_tickers=int(info["n_tickers"][0]),
                                        n_tickers_arm_a=int(info["tick_a"][0]) if "tick_a" in info else np.nan, n_tickers_arm_b=int(info["tick_b"][0]) if "tick_b" in info else np.nan,
                                        arm_a=info.get("arm_a", ""), arm_b=info.get("arm_b", ""), eligible_for_test="", eligibility_note="reference"))
    tests = pd.DataFrame(rows)
    main_t = tests[~tests["sensitivity"]]
    assert len(main_t) == 36
    extra = ["p_check_boot", "flag_b_check", "flag_c_firstseen", "p_floor", "extreme_hi", "extreme_lo", "n_levels_eligible", "n_boot_valid", "sensitivity"]
    main_t[TEST_ORDER(extra)].to_csv(ART / "tests_A_prelim.csv", index=False)
    tests[tests["sensitivity"]][TEST_ORDER(extra)].to_csv(ART / "tests_A_sensitivity.csv", index=False)
    pd.DataFrame(lv_rows).to_csv(ART / "levels_A.csv", index=False)
    pd.DataFrame(cov_rows).to_csv(ART / "coverage_A.csv", index=False)
    print("tests written", round(time.time() - t0), "s", flush=True)
    # ------------------------------------------------ null-parameter sweep on 'large' (S2), every axis, both slices, point estimates
    sw = []
    for ax in AXES:
        o = outs_keep[(ax, "S2")]
        elig = o["elig"]; levels = AXES_ALL[ax][2]
        base_trend = {}
        for (kind_, usd, rel) in SWEEP:
            for s in (0, 1):
                E, info = LB.q1_est(D, ax, "S2", s, codes=D.codes[ax], B=0, large=(usd, rel))
                ct = PL.arm_tickers(info)
                use = [l for l in elig if np.isfinite(E[0, l])]
                tr = float(LB.trend_stat(E[:1], use)[0]) if (len(use) >= 2 and AXES_ALL[ax][1] == "ordinal") else np.nan
                for l, lv in enumerate(levels):
                    sw.append(dict(axis=ax, sweep=kind_, usd_threshold=usd, rel_flow_threshold=rel, slice=("check_2023" if s else "develop_2020_22"), level=lv, estimate=E[0, l], n_rows_approaching=int(info["n_a"][l]), n_rows_flat=int(info["n_b"][l]),
                                   tickers_arm_min=int(ct[l]), baseline_eligible=bool(l in elig), trend_rho_over_baseline_eligible=tr, n_levels_in_trend=len(use)))
    pd.DataFrame(sw).to_csv(ART / "a_sweep.csv", index=False)
    print("sweep written", round(time.time() - t0), "s", flush=True)
    # ------------------------------------------------ positive control: aged-order pull hazard falls with age in every session phase
    pc = []
    ev_slice = D.events["slice_i"].to_numpy()
    agg = D.agg.copy(); agg["slice"] = ev_slice[agg["ev"].astype(int)]
    names = ["pre", "open", "mid", "late"]
    for s in (0, 1):
        for ph in range(4):
            a = agg[(agg["slice"] == s) & (agg["ph"] == ph)]
            prev = np.inf
            mono = True
            for ab in range(6):
                x = a[a["ab"] == ab]
                r = x["wy"].sum() / x["w"].sum() if x["w"].sum() > 0 else np.nan
                tk = len(np.unique(D.events["tid"].to_numpy()[x["ev"].astype(int)[x["n"] > 0]]))
                pc.append(dict(slice=("check_2023" if s else "develop_2020_22"), phase=names[ph], age_bin=["[0,10)", "[10,30)", "[30,120)", "[120,600)", "[600,3600)", "[3600,inf)"][ab], pull_hazard_pct=100 * r, n_rows=int(x["n"].sum()), n_tickers=tk))
                if np.isfinite(r):
                    mono &= r <= prev + 1e-12
                    prev = r
            pc[-1]["monotone_non_increasing_in_age_in_this_phase"] = bool(mono)
    pd.DataFrame(pc).to_csv(ART / "a_poscontrol.csv", index=False)
    print("done", round(time.time() - t0), "s")


def TEST_ORDER(extra):
    return PL.TEST_COLS + extra


if __name__ == "__main__":
    main()
