"""Agent A: the 36-test pipeline (3 statistics x 12 axes) as a function of a label-code set, so the real labels, a cross-day derangement and a ticker-block
permutation all run through the same code. See results/databento_mbo/regimes/a_PLAN.md."""
from __future__ import annotations

import numpy as np
import pandas as pd

from research.databento_mbo.regimes import a_lib as LB
from research.databento_mbo.regimes.a_lib import AXES, AXES_ALL, NSNAP

TEST_COLS = ["stat", "axis", "kind", "levels_eligible", "develop_estimate", "develop_ci_lo", "develop_ci_hi", "p_boot_dev", "B", "check_estimate", "check_ci_lo", "check_ci_hi",
             "firstseen_dev_sign", "firstseen_check_sign", "n_dev_rows", "n_dev_events", "n_dev_tickers", "n_check_rows", "n_check_events", "n_check_tickers", "note"]


class Ctx:
    """Holds Data plus the four S3 snapshot designs (slice x first-seen-only)."""

    def __init__(self, D: LB.Data):
        self.D = D
        self.pops = {(s, fs): LB.S3Pop(D, s, allph=True, fs_only=fs) for s in (0, 1) for fs in (False, True)}
        # label-level ticker counts in develop (all snapshots of develop event-days, as the stage-1 coverage table counts them)
        self.ev_tl = D.events["tid"].to_numpy()
        self.dev_ev = np.flatnonzero(D.events["slice_i"].to_numpy() == 0)

    def label_tickers_dev(self, codes: np.ndarray, L: int) -> np.ndarray:
        out = np.zeros(L, dtype=int)
        sub = codes[self.dev_ev]
        for l in range(L):
            evs = self.dev_ev[(sub == l).any(1)]
            out[l] = len(np.unique(self.ev_tl[evs]))
        return out


def stat_est(ctx: Ctx, ax: str, stat: str, s: int, fs: bool, codes: np.ndarray, B: int, large=(5000.0, 0.25), raw=False, pooled_allph=None):
    D = ctx.D
    if stat in ("S1", "S2"):
        return LB.q1_est(D, ax, stat, s, codes=codes, fs_only=fs, B=B, large=large, pop_all_phases=pooled_allph)
    col, kind, levels, _ = AXES_ALL[ax]
    L = len(levels); T = len(D.univ[s])
    pop = ctx.pops[(s, fs)]
    lev = codes.reshape(-1)[pop.gs].astype(np.int16)
    allph = (ax == "R1_session_phase") if pooled_allph is None else pooled_allph
    if not allph:
        lev = np.where(D.s_ph[pop.idx] == 0, -1, lev)
    cnt = LB.make_cnt(T, B, LB.SEEDS[s], D.fs_t[s] if fs else None)
    return LB.s3_est(pop, lev, L, T, cnt, D.n_ev, yi=10 if raw else 9)


def arm_tickers(info) -> np.ndarray:
    if "tick_a" in info:
        return np.minimum(info["tick_a"], info["tick_b"])
    return info["n_tickers"]


def run_test(ctx: Ctx, ax: str, stat: str, codes: np.ndarray, B: int, want_fs=True, keep=False):
    """One heterogeneity test. Returns a dict with the TEST_COLS plus extras; keep=True also returns the estimate matrices for the level tables."""
    col, kind, levels, _ = AXES_ALL[ax]
    L = len(levels)
    res = {}
    for s in (0, 1):
        for fs in ((False, True) if want_fs else (False,)):
            res[(s, fs)] = stat_est(ctx, ax, stat, s, fs, codes, B)
    E0, i0 = res[(0, False)]
    lt = ctx.label_tickers_dev(codes, L)
    cell_t = arm_tickers(i0)
    elig = [l for l in range(L) if lt[l] >= LB.MIN_TICKERS and cell_t[l] >= LB.MIN_TICKERS and np.isfinite(E0[0, l])]
    row = dict(stat=stat, axis=ax, kind=kind, levels_eligible="|".join(levels[l] for l in elig), B=int(len(E0) - 1), note="")
    out = dict(row=row, elig=elig, res=res, lt=lt, cell_t=cell_t)
    nan = np.nan
    row.update(develop_estimate=nan, develop_ci_lo=nan, develop_ci_hi=nan, p_boot_dev=nan, check_estimate=nan, check_ci_lo=nan, check_ci_hi=nan, p_check_boot=nan,
               firstseen_dev_sign="", firstseen_check_sign="", flag_b_check="", flag_c_firstseen="", extreme_hi="", extreme_lo="", n_boot_valid=0, p_floor=1.0 / (len(E0)),
               n_dev_rows=0, n_dev_events=0, n_dev_tickers=0, n_check_rows=0, n_check_events=0, n_check_tickers=0, n_levels_eligible=len(elig))
    if len(elig) < 2:
        row["note"] = "not testable: fewer than 2 eligible develop levels (treat p = 1)"
        return (out if keep else row) if not keep else out
    if kind == "ordinal":
        stat_fn = lambda E, use: LB.trend_stat(E, use)
        if len(elig) == 2:
            row["note"] = "degenerate_2_levels (rank trend is +-1; p is a sign-flip test of the difference)"
        use = elig
        dev = stat_fn(E0, use)
        pair = None
    else:
        hi = max(elig, key=lambda l: E0[0, l]); lo = min(elig, key=lambda l: E0[0, l])
        pair = (hi, lo)
        row["extreme_hi"] = levels[hi]; row["extreme_lo"] = levels[lo]
        dev = E0[:, hi] - E0[:, lo]
        use = [hi, lo]
    row["develop_estimate"] = float(dev[0])
    row["develop_ci_lo"], row["develop_ci_hi"] = LB.ci(dev[1:])
    row["p_boot_dev"], row["n_boot_valid"] = LB.boot_p(dev[1:])
    # counts over the levels entering the test
    def counts(info, lv):
        ev = set(); tk = set(); nr = 0
        for l in lv:
            nr += int(info["n_rows"][l]); ev |= set(info["ev_sets"][l].tolist()); tk |= set(info["tk_sets"][l].tolist())
        return nr, len(ev), len(tk)
    row["n_dev_rows"], row["n_dev_events"], row["n_dev_tickers"] = counts(i0, use)
    # check slice
    E1, i1 = res[(1, False)]
    ct1 = arm_tickers(i1)
    use_c = [l for l in use if np.isfinite(E1[0, l]) and ct1[l] >= LB.MIN_TICKERS_EST]
    chk = None
    if kind == "ordinal":
        if len(use_c) >= 2:
            chk = LB.trend_stat(E1, use_c)
            if len(use_c) < len(use):
                row["note"] = (row["note"] + "; " if row["note"] else "") + f"check trend over {len(use_c)} of {len(use)} levels"
    else:
        if len(use_c) == 2:
            chk = E1[:, pair[0]] - E1[:, pair[1]]
        elif ax == "R5_year":
            row["note"] = "R5: develop extremes are 2020-22 levels that do not exist in the check slice; check n/a (2023 level reported in levels_A)"
        else:
            row["note"] = (row["note"] + "; " if row["note"] else "") + "check n/a: a chosen extreme is not estimable in 2023"
    if chk is not None:
        row["check_estimate"] = float(chk[0]); row["check_ci_lo"], row["check_ci_hi"] = LB.ci(chk[1:])
        row["p_check_boot"] = LB.boot_p(chk[1:])[0]
        row["n_check_rows"], row["n_check_events"], row["n_check_tickers"] = counts(i1, use_c)
    # first-seen signs (point estimates only)
    if want_fs:
        for s, key in ((0, "firstseen_dev_sign"), (1, "firstseen_check_sign")):
            Ef, _ = res[(s, True)]
            if kind == "ordinal":
                uf = [l for l in use if np.isfinite(Ef[0, l])]
                v = LB.trend_stat(Ef[:1], uf)[0] if len(uf) >= 2 else nan
            else:
                v = Ef[0, pair[0]] - Ef[0, pair[1]] if np.isfinite(Ef[0, pair[0]]) and np.isfinite(Ef[0, pair[1]]) else nan
            row[key] = LB.sign(v)
        # rule (b) and (c) by the letter
        if np.isfinite(row["check_estimate"]) and np.isfinite(row["develop_estimate"]):
            same = np.sign(row["check_estimate"]) == np.sign(row["develop_estimate"]) and row["develop_estimate"] != 0
            excl = (row["check_ci_lo"] > 0) or (row["check_ci_hi"] < 0)
            row["flag_b_check"] = "yes" if (same and excl) else "no"
        else:
            row["flag_b_check"] = "n/a"
        row["flag_c_firstseen"] = ("n/a" if row["firstseen_dev_sign"] == "" else ("yes" if row["firstseen_dev_sign"] == LB.sign(row["develop_estimate"]) else "no"))
    out["pair"] = pair; out["use"] = use; out["dev_draws"] = dev
    return out if keep else row


def all_tests(ctx: Ctx, codes_by_axis: dict, B: int, axes=None, stats=LB.STATS, want_fs=True, keep=False):
    rows, outs = [], []
    for ax in (axes or list(AXES)):
        for st in stats:
            o = run_test(ctx, ax, st, codes_by_axis[ax], B, want_fs=want_fs, keep=True)
            rows.append(o["row"]); outs.append(o)
    return (rows, outs) if keep else rows


# ------------------------------------------------------------------------------------------------ label manipulation
def derange_any_src(D: LB.Data, seed: int) -> np.ndarray:
    """Variant (declared deviation): every event-day takes the labels of a different event-day of the SAME SLICE, any ticker (the committed study's own cross-day
    placebo construction; the same-ticker derangement loses the 328 single-event-day tickers)."""
    rng = np.random.default_rng(seed)
    src = np.full(D.n_ev, -1, dtype=np.int64)
    for s in (0, 1):
        idx = D.events.loc[D.events["slice_i"] == s, "ev"].to_numpy()
        p = rng.permutation(idx)
        for i in range(len(p)):
            src[p[i]] = p[(i + 1) % len(p)]
    return src


def r1_time_shift(D: LB.Data, codes_r1: np.ndarray, seed: int) -> np.ndarray:
    """R1 is the clock, so a label permutation across event-days changes nothing. Blindness null for R1: a random circular shift of the label day per ticker block."""
    rng = np.random.default_rng(seed + 7)
    out = codes_r1.copy()
    for (s, tid), g in D.events.groupby(["slice_i", "tid"]):
        off = int(rng.integers(1, NSNAP))
        for e in g["ev"].to_numpy():
            out[e] = np.roll(codes_r1[e], off)
    return out


def derange_src(D: LB.Data, seed: int) -> np.ndarray:
    """Cross-day derangement: for every ticker with >= 2 event-days in the slice, event-day i takes the labels of a different event-day of the same ticker
    (cyclic over a seeded random order). Single-event tickers get -1 (dropped)."""
    rng = np.random.default_rng(seed)
    src = np.full(D.n_ev, -1, dtype=np.int64)
    ev = D.events
    for (s, tid), g in ev.groupby(["slice_i", "tid"]):
        idx = g["ev"].to_numpy()
        if len(idx) < 2:
            continue
        p = rng.permutation(idx)
        for i in range(len(p)):
            src[p[i]] = p[(i + 1) % len(p)]
    return src


def block_perm_src(D: LB.Data, seed: int) -> np.ndarray:
    """Ticker-block permutation within each slice: a ticker's event-days (sorted by date) receive the label arrays of another ticker's event-days (cycled)."""
    rng = np.random.default_rng(seed)
    src = np.full(D.n_ev, -1, dtype=np.int64)
    ev = D.events
    for s in (0, 1):
        g = ev[ev["slice_i"] == s]
        tick = sorted(g["tid"].unique())
        byt = {t: g[g["tid"] == t].sort_values("date")["ev"].to_numpy() for t in tick}
        perm = rng.permutation(len(tick))
        for i, t in enumerate(tick):
            srcs = byt[tick[perm[i]]]
            mine = byt[t]
            for k, e in enumerate(mine):
                src[e] = srcs[k % len(srcs)]
    return src


def apply_src(codes: dict, src: np.ndarray) -> dict:
    out = {}
    for ax, c in codes.items():
        n = np.full_like(c, -1)
        ok = src >= 0
        n[ok] = c[src[ok]]
        out[ax] = n
    return out
