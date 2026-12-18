"""Pooled Benjamini-Hochberg over the 14 declared tests of config/book_cost_risk.json (E1 6 + E2 6 + E3 2), then the family's replication screen.
Reads only the experiments' own result files; computes nothing new from data. Usage: python pooled_bh.py  (writes results/databento_mbo/book_cost_risk/POOLED_BH.md)"""
import json, pandas as pd
R = "results/databento_mbo/book_cost_risk/"
q, m = 0.10, 14
rows = []
e1 = pd.read_csv(R + "e1_artifacts/e1_verdicts.csv")
for _, r in e1.iterrows():
    rows.append(dict(exp="E1", test=r.test, p=r.p_dev, d23=r.dr2_2023, lo23=r.ci_lo, hi23=r.ci_hi, fs_dev=r.fs_dev_dr2, fs_23=r.fs_2023_dr2,
                     own_fail=bool(r.FAILS), note="stat = change in out-of-sample R2 (2023)"))
e2 = json.load(open(R + "e2_artifacts/e2_results.json"))
dirp = {d["test"]: d["raw_p_one_sided_lift_gt_0"] for d in e2["bh_2020_22_directional"]}
for t in ("T1", "T2", "T3", "T4", "T5", "T6"):
    rr = [x for x in e2["rows"] if x.get("test") == t] if isinstance(e2["rows"], list) else []
    rows.append(dict(exp="E2", test=t, p=dirp[t], d23=None, lo23=None, hi23=None, fs_dev=None, fs_23=None, own_fail=None, note="p one-sided (lift > 0); values in REPORT_E2"))
e3 = json.load(open(R + "e3_artifacts/e3_results.json"))["primary"]
for t in ("P_range5", "P_opencost"):
    rows.append(dict(exp="E3", test=t, p=e3[t]["dev"]["p_le0"], d23=e3[t]["chk"]["d_r2"], lo23=e3[t]["chk"]["d_r2_ci_testonly"][0], hi23=e3[t]["chk"]["d_r2_ci_testonly"][1],
                     fs_dev=e3[t]["dev_fs"]["d_r2"], fs_23=None, own_fail=None, note="registered lists; 2023 valid n=43 < 100 so descriptive only"))
def md(t):
    """Markdown table without the optional tabulate dependency (offline)."""
    f = lambda v: "" if v is None or (isinstance(v, float) and v != v) else (f"{v:.5g}" if isinstance(v, float) else str(v))
    h = "| " + " | ".join(t.columns) + " |"
    return "\n".join([h, "|" + "---|" * len(t.columns)] + ["| " + " | ".join(f(v) for v in r) + " |" for r in t.itertuples(index=False)])


d = pd.DataFrame(rows).sort_values("p", kind="stable").reset_index(drop=True)
d["rank"] = d.index + 1
d["bh_threshold"] = d["rank"] / m * q
ok = d[d.p <= d.bh_threshold]
kmax = int(ok["rank"].max()) if len(ok) else 0
d["bh_reject"] = d["rank"] <= kmax
out = ["# Pooled Benjamini-Hochberg over the 14 declared tests (q = 0.10, m = 14)", "",
       "Computed by `research/databento_mbo/book_cost_risk/pooled_bh.py` from each experiment's own result files. p-values are the 2020-22 out-of-fold bootstrap p-values in the direction each test claims (a gain: R2 increase, AUC lift above 0). **Every p that is small sits at the bootstrap floor (0.00025 or 0.0005), so the ranking among them carries no information; the screen is a floor test, not a measure of strength.**", "",
       md(d[["rank", "exp", "test", "p", "bh_threshold", "bh_reject", "d23", "lo23", "hi23", "fs_dev", "fs_23", "own_fail"]]), "",
       f"Rejections at q=0.10: {kmax} of {m}. This is stage (a) of the pre-registered replication rule only; (b) the 2023 interval and (c) the first-seen sign are in the columns and in each report. E2's 2023 numbers are in REPORT_E2 (the family file stores them per test), E3's registered lists give 2023 n=43 (descriptive only)."]
open(R + "POOLED_BH.md", "w", encoding="utf-8").write("\n".join(out) + "\n")
print("\n".join(out))
