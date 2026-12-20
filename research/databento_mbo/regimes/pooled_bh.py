"""Pooled Benjamini-Hochberg over the 72 declared regime tests (config/regimes.json: 6 statistics x 12 axes), q = 0.10.
Primary p = the pre-registered ticker-cluster bootstrap p on 2020-22 (p_boot_dev); not-estimable tests keep their slot with p = 1. The ruling on which p to pool was made
before this script ran. Sensitivities: the ticker-block permutation p (p_perm_dev) and, for the level-crossings tests, its magnitude companion. Reads the two agents' tests_*.csv only.
Usage: python research/databento_mbo/regimes/pooled_bh.py  -> results/databento_mbo/regimes/POOLED_BH.md"""
import numpy as np, pandas as pd
R = "results/databento_mbo/regimes/"
q, m = 0.10, 72
A = pd.read_csv(R + "artifacts/tests_A.csv")
B = pd.read_csv(R + "artifacts/tests_B.csv")
A["bc"] = A["flag_b_check"].astype(str).eq("yes") & A["flag_c_firstseen"].astype(str).eq("yes")
B["bc"] = B["passes_b_c"].astype(str).str.lower().isin(["true", "yes", "1"])
cols = ["stat", "axis", "kind", "develop_estimate", "develop_ci_lo", "develop_ci_hi", "p_boot_dev", "p_perm_dev", "check_estimate", "check_ci_lo", "check_ci_hi", "bc"]
d = pd.concat([A[cols], B[cols + []]], ignore_index=True)
d["p_perm_mag_dev"] = list(np.full(len(A), np.nan)) + list(B["p_perm_mag_dev"])
assert len(d) == m, len(d)
d["estimable"] = d["p_boot_dev"].notna()


def bh(p):
    p = np.where(np.isnan(p), 1.0, p)
    o = np.argsort(p, kind="stable"); r = np.empty(len(p), int); r[o] = np.arange(1, len(p) + 1)
    thr = r / len(p) * q; ok = p <= thr
    kmax = r[ok].max() if ok.any() else 0
    return r, thr, r <= kmax, kmax


d["rank"], d["bh_thr"], d["bh_pass"], k1 = bh(d["p_boot_dev"].to_numpy(float))
_, _, d["bh_pass_perm"], k2 = bh(d["p_perm_dev"].to_numpy(float))
pm = np.where(d["stat"].isin(["S4", "S5", "S6"]), d["p_perm_mag_dev"], d["p_perm_dev"])
_, _, d["bh_pass_permmag"], k3 = bh(pm.astype(float))
d["replicated_by_rule"] = d["bh_pass"] & d["bc"]
d = d.sort_values(["rank", "stat", "axis"]).reset_index(drop=True)
d.to_csv(R + "artifacts/pooled_bh_72.csv", index=False)


def f(v):
    if v is None or (isinstance(v, float) and v != v): return ""
    return f"{v:.4g}" if isinstance(v, (float, np.floating)) else str(v)


def md(t):
    h = "| " + " | ".join(t.columns) + " |"
    return "\n".join([h, "|" + "---|" * len(t.columns)] + ["| " + " | ".join(f(v) for v in r) + " |" for r in t.itertuples(index=False)])


show = d[["rank", "stat", "axis", "p_boot_dev", "bh_thr", "bh_pass", "p_perm_dev", "bh_pass_perm", "develop_estimate", "check_estimate", "bc", "replicated_by_rule"]]
txt = [f"# Pooled Benjamini-Hochberg over the 72 declared regime tests (q = {q}, m = {m})", "",
       "Computed by `research/databento_mbo/regimes/pooled_bh.py` from `artifacts/tests_A.csv` (S1-S3, resting orders) and `tests_B.csv` (S4-S6, level crossings); table in `artifacts/pooled_bh_72.csv`.",
       "**Ruling made before pooling:** the primary p is the pre-registered ticker-cluster bootstrap p on 2020-22 (`p_boot_dev`); the three not-estimable ETH-dominant rows per study (6 in all) keep their slot in the 72 with p = 1; the permutation p is a sensitivity.", "",
       f"- Estimable tests: {int(d.estimable.sum())} of {m}.",
       f"- Primary (bootstrap p): {int(k1)} of {m} pass BH at q = {q}.",
       f"- Sensitivity, ticker-block permutation p: {int(k2)} pass; with the magnitude companion for S4-S6: {int(k3)} pass.",
       f"- Replicated by the pre-registered rule (BH on 2020-22, plus 2023 same direction with CI excluding zero, plus first-seen sign): {int(d.replicated_by_rule.sum())}.", "",
       "Calibration (from the agents' label-shuffling controls): when regime labels are shuffled across events, the bootstrap p is below 0.10 in 15.2% (resting orders) and 13.7% (level crossings) of tests against a nominal 10%, and 20.0% for the nominal axes of the level-crossings tests. The bootstrap p is therefore anti-conservative here; a 3- to 5-level rank statistic also takes few values, so p at the floor does not mean a large effect.", "",
       "## All 72 tests, ordered by rank", "", md(show), ""]
open(R + "POOLED_BH.md", "w", encoding="utf-8").write("\n".join(txt))
print("\n".join(txt[:12])); print(); print(show[show.bh_pass | show.bc].to_string(index=False))
