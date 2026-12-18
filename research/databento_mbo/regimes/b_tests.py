"""b_tests.py: the heterogeneity tests of agent B (36 = 3 statistics x 12 axes; S5 versions ii / iii are extra rows, not counted).

    python b_tests.py            # runs everything for the real labels, writes tests_B.csv, tests_B_extra.csv, levels_B.csv (resumable cache)
"""
from __future__ import annotations

import json
import sys
import time
import warnings

import numpy as np
import pandas as pd

import b_data as D
import b_engine as E
import b_samples as S

STAT_KEYS = {"S4": ("S4", "i"), "S5": ("S5", "i"), "S5_matched": ("S5", "ii"), "S5_abs": ("S5", "iii"), "S6": ("S6", "i")}
COUNTED = ("S4", "S5", "S6")
OUT = D.ART


# ------------------------------------------------------------------------------------------------ test specification
def make_spec(kind, use, pt):
    use = list(use)
    if len(use) < 2:
        return None
    if kind == "ordinal":
        return dict(type="spearman", use=use, nmin=min(3, len(use)))
    vals = [pt[i] for i in use]
    hi, lo = use[int(np.argmax(vals))], use[int(np.argmin(vals))]
    if hi == lo:
        lo = [u for u in use if u != hi][0]
    return dict(type="pair", use=use, hi=hi, lo=lo)


def apply_spec(spec, Em):
    if spec["type"] == "spearman":
        return E.spearman_rows(Em[:, spec["use"]], spec["nmin"])
    return Em[:, spec["hi"]] - Em[:, spec["lo"]]


def ext_diff(spec, Em):
    """Level-difference companion: ordinal = highest-index minus lowest-index used level; nominal = chosen hi minus lo."""
    if spec["type"] == "spearman":
        return Em[:, spec["use"][-1]] - Em[:, spec["use"][0]]
    return Em[:, spec["hi"]] - Em[:, spec["lo"]]


def perm_stat(spec, pt_row):
    """Selection-aware statistic used for the permutation null (|rho| for >= 3 ordinal levels, |diff| for 2-level axes, range for >= 3 nominal levels)."""
    u = spec["use"]
    v = pt_row[u]
    f = np.isfinite(v)
    if spec["type"] == "spearman":
        if len(u) >= 3:
            r = E.spearman_rows(pt_row[None, u], spec["nmin"])[0]
            return abs(r) if np.isfinite(r) else np.nan
        return abs(v[1] - v[0]) if f.all() else np.nan
    if len(u) == 2:
        return abs(v[1] - v[0]) if f.all() else np.nan
    return float(v[f].max() - v[f].min()) if f.sum() >= 2 else np.nan


def perm_stat_mag(spec, pt_row):
    """Magnitude-aware companion for the permutation null: ordinal = |highest-index used level minus lowest-index used level|; nominal = as perm_stat."""
    u = spec["use"]
    if spec["type"] == "spearman":
        a, b = pt_row[u[-1]], pt_row[u[0]]
        return abs(a - b) if (np.isfinite(a) and np.isfinite(b)) else np.nan
    return perm_stat(spec, pt_row)


def _ci(x):
    x = x[np.isfinite(x)]
    return (float(np.percentile(x, 2.5)), float(np.percentile(x, 97.5))) if len(x) > 20 else (np.nan, np.nan)


# ------------------------------------------------------------------------------------------------ per-axis computation on one sample
def level_block(samp: S.Samp, axis_id: str, lv=None):
    levels = S.AXIS[axis_id][4]
    L = len(levels)
    lv = samp.lvl(axis_id) if lv is None else lv
    pt = samp.est(lv, L, samp.W1)[0]
    Eb = samp.est(lv, L)
    return dict(levels=levels, L=L, lv=lv, pt=pt, Eb=Eb)


def dev_test(samp, axis_id, lv=None, blk=None):
    kind = S.AXIS[axis_id][1]
    blk = blk or level_block(samp, axis_id, lv)
    use = [i for i, l in enumerate(blk["levels"]) if not S.thin_all(axis_id, l) and np.isfinite(blk["pt"][i])]
    spec = make_spec(kind, use, blk["pt"])
    res = dict(blk=blk, use=use, spec=spec)
    if spec is None:
        return res
    sp = apply_spec(spec, blk["pt"][None, :])[0]
    sb = apply_spec(spec, blk["Eb"])
    p, Bv = E.boot_p(sb)
    lo, hi = _ci(sb)
    d_pt = float(ext_diff(spec, blk["pt"][None, :])[0])
    d_lo, d_hi = _ci(ext_diff(spec, blk["Eb"]))
    res.update(stat=float(sp), lo=lo, hi=hi, p=p, B=Bv, diff=d_pt, diff_lo=d_lo, diff_hi=d_hi)
    return res


def other_test(samp, axis_id, spec, lv=None):
    """Apply a develop-chosen spec to another sample (check slice or first-seen). Returns dict or None when not estimable."""
    if spec is None:
        return None
    blk = level_block(samp, axis_id, lv)
    pt, Eb = blk["pt"], blk["Eb"]
    if spec["type"] == "spearman":
        ok = [i for i in spec["use"] if np.isfinite(pt[i])]
        if len(ok) < spec["nmin"]:
            return dict(blk=blk, stat=np.nan, n_levels=len(ok))
    else:
        if not (np.isfinite(pt[spec["hi"]]) and np.isfinite(pt[spec["lo"]])):
            return dict(blk=blk, stat=np.nan, n_levels=0)
    sp = apply_spec(spec, pt[None, :])[0]
    sb = apply_spec(spec, Eb)
    lo, hi = _ci(sb)
    p, Bv = E.boot_p(sb)
    d_pt = float(ext_diff(spec, pt[None, :])[0])
    d_lo, d_hi = _ci(ext_diff(spec, Eb))
    return dict(blk=blk, stat=float(sp), lo=lo, hi=hi, p=p, B=Bv, diff=d_pt, diff_lo=d_lo, diff_hi=d_hi, n_levels=len(spec["use"]))


def sgn(x):
    return np.nan if (x is None or not np.isfinite(x)) else float(np.sign(x))


def counts(samp, lv, ids):
    m = np.isin(lv, ids)
    d = samp.d
    return int(m.sum()), int(d[m].drop_duplicates(["ticker", "date"]).shape[0]), int(d.ticker[m].nunique())


# ------------------------------------------------------------------------------------------------ one statistic key over the 12 axes
def run_key(df, key, cuts):
    stat, var = STAT_KEYS[key]
    sm = {(sl, fs): S.Samp(df, stat, sl, var, cuts=cuts, first_seen_only=fs) for sl in ("S1", "S2") for fs in (False, True)}
    rows_t, rows_l = [], []
    store = {}
    for ax in S.AXES:
        axis_id, kind, base, tv, levels = ax
        L = len(levels)
        dv = dev_test(sm[("S1", False)], axis_id)
        blkD = dv["blk"]
        spec = dv["spec"]
        ck = other_test(sm[("S2", False)], axis_id, spec) if spec else None
        fsd = other_test(sm[("S1", True)], axis_id, spec) if spec else None
        fsc = other_test(sm[("S2", True)], axis_id, spec) if spec else None
        # R5: the check slice holds only the 2023 level, so the contrast between the develop-chosen extremes cannot be tested there
        store[axis_id] = dict(dv=dv, ck=ck, fsd=fsd, fsc=fsc, spec=spec)
        use = dv["use"]
        note = []
        n_unl = int((blkD["lv"] < 0).sum())
        thin = [l for l in levels if S.thin_all(axis_id, l)]
        if thin:
            note.append("sign-check only (<20 develop tickers), not in test: " + "; ".join(thin))
        notest = [levels[i] for i in range(L) if i not in use and levels[i] not in thin and not np.isfinite(blkD["pt"][i])]
        if notest:
            note.append("not estimable / absent in develop: " + "; ".join(notest))
        rec = dict(stat=key, axis=axis_id, kind=kind, levels_eligible="|".join(levels[i] for i in use), label_col=S.label_col(axis_id, stat),
                   n_dev_unlabeled_rows=n_unl, n_dev_sample_rows=int(len(sm[("S1", False)].d)))
        if spec is None:
            rec.update(note="; ".join(note + ["NOT ESTIMABLE: fewer than 2 eligible estimable levels"]), p_floor=1 / (E.REPS + 1))
            n = counts(sm[("S1", False)], blkD["lv"], use) if use else (0, 0, 0)
            nc = counts(sm[("S2", False)], level_block(sm[("S2", False)], axis_id)["lv"], use) if use else (0, 0, 0)
            rec.update(n_dev_rows=n[0], n_dev_events=n[1], n_dev_tickers=n[2], n_check_rows=nc[0], n_check_events=nc[1], n_check_tickers=nc[2])
        else:
            n = counts(sm[("S1", False)], blkD["lv"], use)
            lvC = ck["blk"]["lv"] if ck else sm[("S2", False)].lvl(axis_id)
            nc = counts(sm[("S2", False)], lvC, use)
            if axis_id == "R5_year":
                note.append("check slice has only the 2023 level: contrast between the develop extremes not estimable in 2023 (clause b cannot be met)")
            if kind == "ordinal" and len(use) == 2:
                note.append("only 2 eligible levels: Spearman is +-1 (see diff_ext columns)")
            if spec["type"] == "pair":
                note.append(f"extremes chosen on develop: {levels[spec['hi']]} minus {levels[spec['lo']]}")
            chk_est = ck["stat"] if ck else np.nan
            same_dir = (np.sign(chk_est) == np.sign(dv["stat"])) if np.isfinite(chk_est) and dv["stat"] != 0 else np.nan
            excl0 = bool(ck["lo"] > 0 or ck["hi"] < 0) if ck and np.isfinite(chk_est) and np.isfinite(ck.get("lo", np.nan)) else np.nan
            fs_same = (sgn(fsd["stat"]) == sgn(dv["stat"])) if fsd and np.isfinite(fsd["stat"]) else np.nan
            fsc_same = (sgn(fsc["stat"]) == sgn(dv["stat"])) if fsc and np.isfinite(fsc["stat"]) else np.nan
            rec.update(develop_estimate=dv["stat"], develop_ci_lo=dv["lo"], develop_ci_hi=dv["hi"], p_boot_dev=dv["p"], B=dv["B"], p_floor=1 / (dv["B"] + 1),
                       check_estimate=chk_est, check_ci_lo=(ck or {}).get("lo", np.nan), check_ci_hi=(ck or {}).get("hi", np.nan), check_p_boot=(ck or {}).get("p", np.nan),
                       firstseen_dev_sign=sgn(fsd["stat"]) if fsd else np.nan, firstseen_check_sign=sgn(fsc["stat"]) if fsc else np.nan,
                       firstseen_dev_estimate=fsd["stat"] if fsd else np.nan, firstseen_dev_ci_lo=(fsd or {}).get("lo", np.nan), firstseen_dev_ci_hi=(fsd or {}).get("hi", np.nan),
                       firstseen_dev_n_tickers=int(sm[("S1", True)].d.ticker[np.isin(sm[("S1", True)].lvl(axis_id), use)].nunique()),
                       firstseen_dev_sign_check_only=bool(sm[("S1", True)].d.ticker[np.isin(sm[("S1", True)].lvl(axis_id), use)].nunique() < 20),
                       n_dev_rows=n[0], n_dev_events=n[1], n_dev_tickers=n[2], n_check_rows=nc[0], n_check_events=nc[1], n_check_tickers=nc[2],
                       diff_ext_dev=dv["diff"], diff_ext_dev_lo=dv["diff_lo"], diff_ext_dev_hi=dv["diff_hi"],
                       diff_ext_check=(ck or {}).get("diff", np.nan), diff_ext_check_lo=(ck or {}).get("diff_lo", np.nan), diff_ext_check_hi=(ck or {}).get("diff_hi", np.nan),
                       check_same_dir=same_dir, check_ci_excludes0=excl0, firstseen_same_sign=fs_same, firstseen_check_same_sign=fsc_same,
                       passes_b_c=(bool(same_dir) and bool(excl0) and bool(fs_same)) if (isinstance(same_dir, (bool, np.bool_)) and isinstance(excl0, (bool, np.bool_)) and isinstance(fs_same, (bool, np.bool_))) else False,
                       bh_pending=True, note="; ".join(note))
        rows_t.append(rec)
        # ---------------- per-level descriptive rows
        for (sl, fs), s_ in sm.items():
            if (sl, fs) == ("S1", False):
                blk = blkD
            elif (sl, fs) == ("S2", False) and ck:
                blk = ck["blk"]
            elif (sl, fs) == ("S1", True) and fsd:
                blk = fsd["blk"]
            elif (sl, fs) == ("S2", True) and fsc:
                blk = fsc["blk"]
            else:
                blk = level_block(s_, axis_id)
            lo, hi = E.pct_ci(blk["Eb"])
            for i, l in enumerate(levels):
                m = blk["lv"] == i
                d = s_.d
                elig = "eligible" if (i in use) else ("sign-check only (thin: <20 develop tickers)" if S.thin_all(axis_id, l) else ("not estimable in develop" if not np.isfinite(blkD["pt"][i]) else "not estimable"))
                rows_l.append(dict(stat=key, axis=axis_id, level=l, slice=("develop 2020-22" if sl == "S1" else "check 2023"), first_seen_only=fs, estimate=float(blk["pt"][i]), ci_lo=float(lo[i]), ci_hi=float(hi[i]),
                                   n_rows=int(m.sum()), n_events=int(d[m].drop_duplicates(["ticker", "date"]).shape[0]) if m.any() else 0, n_tickers=int(d.ticker[m].nunique()) if m.any() else 0,
                                   n_arm1=int((s_.hv & m).sum()), n_arm2=int((s_.em & m).sum()), eligibility=elig, thin_first_seen=S.thin_first(axis_id, l, stat), label_col=S.label_col(axis_id, stat),
                                   n_sample_rows_unlabeled=int((blk["lv"] < 0).sum())))
    return pd.DataFrame(rows_t), pd.DataFrame(rows_l), store, sm


def main():
    t0 = time.time()
    df = D.get()
    cuts = S.get_cuts(df)
    tests, levels, extra = [], [], []
    for key in STAT_KEYS:
        tt, ll, store, sm = run_key(df, key, cuts)
        (tests if key in COUNTED else extra).append(tt)
        levels.append(ll)
        print(key, "done", round(time.time() - t0), "s")
    T = pd.concat(tests, ignore_index=True)
    X = pd.concat(extra, ignore_index=True)
    Lv = pd.concat(levels, ignore_index=True)
    T.to_csv(OUT / "tests_B_noperm.csv", index=False)
    X.to_csv(OUT / "tests_B_extra_noperm.csv", index=False)
    Lv.to_csv(OUT / "levels_B.csv", index=False)
    print("wrote", len(T), len(X), len(Lv))


if __name__ == "__main__":
    warnings.filterwarnings("ignore")
    main()
