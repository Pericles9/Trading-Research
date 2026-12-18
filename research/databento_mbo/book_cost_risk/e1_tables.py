"""E1: verdicts under the pre-registered failure criterion, BH reading, control tables (markdown) from e1_results_all.csv."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.dont_write_bytecode = True
OUT = Path("E:/Trading Research/results/databento_mbo/book_cost_risk/e1_artifacts")
TESTS = ["C_half_h10", "C_half_h60", "C_walk5k_h10", "C_walk5k_h60", "C_walk20k_h10", "C_walk20k_h60"]


def f(x, d=4):
    return "" if pd.isna(x) else f"{x:.{d}f}"


def ci(r, a="dr2", d=4):
    return f"{f(r[a], d)} [{f(r[a + '_lo'], d)}, {f(r[a + '_hi'], d)}]"


def get(r, tag, sl):
    x = r[(r.tag == tag) & (r.slice == sl)]
    return x.iloc[0] if len(x) else None


def main():
    r = pd.read_csv(OUT / "e1_results_all.csv")
    L = []
    # ---- main table + verdicts
    ver = []
    L.append("### Main table: dR2 (candidate terms added to the baseline), ticker-cluster 95% CI; dMAE in bp (positive = candidate terms help)\n")
    L.append("| test | slice | n rows | tickers | R2 base | R2 full | dR2 [95% CI] | dMAE bp [95% CI] | MAE base bp | one-sided p |\n|---|---|---|---|---|---|---|---|---|---|")
    for t in TESTS:
        for sl in ("develop_oof", "develop_oof_first_seen", "check_2023", "check_2023_first_seen"):
            x = get(r, f"{t}|primary", sl)
            L.append(f"| {t} | {sl} | {x.n:,} | {x.tickers} | {f(x.r2_base)} | {f(x.r2_full)} | {ci(x)} | {f(x.dmae, 2)} [{f(x.dmae_lo, 2)}, {f(x.dmae_hi, 2)}] | {f(x.mae_base, 1)} | {f(x.p_one_sided, 4)} |")
        c = get(r, f"{t}|primary", "check_2023"); fs = get(r, f"{t}|primary", "develop_oof_first_seen"); f23 = get(r, f"{t}|primary", "check_2023_first_seen")
        A = (c.dr2 < 0.02) and (c.dr2_lo <= 0 <= c.dr2_hi)
        B = (fs.dr2 <= 0) or (fs.dr2 < 0.5 * c.dr2) or (np.sign(f23.dr2) != np.sign(c.dr2))
        ver.append(dict(test=t, dr2_2023=c.dr2, ci_lo=c.dr2_lo, ci_hi=c.dr2_hi, below_0_02=c.dr2 < 0.02, A_fires=A, fs_dev_dr2=fs.dr2, fs_2023_dr2=f23.dr2, B_fires=B, FAILS=A or B,
                        p_dev=get(r, f"{t}|primary", "develop_oof").p_one_sided))
    V = pd.DataFrame(ver)
    V.to_csv(OUT / "e1_verdicts.csv", index=False)
    L.append("\n### Pre-registered failure criterion, applied literally\n")
    L.append("A = dR2(2023) < 0.02 and the 2023 CI includes 0; B = on 2020-22 first-seen (out-of-fold) dR2 <= 0 or < half the 2023 point estimate, or the 2023 first-seen dR2 has the opposite sign. FAILS = A or B.\n")
    L.append("| test | dR2 2023 [CI] | dR2 >= 0.02? | A fires | dR2 2020-22 first-seen OOF | dR2 2023 first-seen | B fires | FAILS |\n|---|---|---|---|---|---|---|---|")
    for _, v in V.iterrows():
        L.append(f"| {v.test} | {f(v.dr2_2023)} [{f(v.ci_lo)}, {f(v.ci_hi)}] | {'yes' if v.dr2_2023 >= 0.02 else 'no'} | {v.A_fires} | {f(v.fs_dev_dr2)} | {f(v.fs_2023_dr2)} | {v.B_fires} | {v.FAILS} |")
    # ---- BH with m = 14, my 6 ranked, assuming the siblings' 8 p-values are all larger
    P = V.sort_values("p_dev").reset_index(drop=True)
    P["rank"] = np.arange(1, len(P) + 1)
    P["bh_threshold_m14_q0.10"] = P["rank"] / 14 * 0.10
    P["reject_if_siblings_all_larger"] = P["p_dev"] <= P["bh_threshold_m14_q0.10"]
    # step-up: reject all up to the largest k with p_(k) <= threshold
    k = P.loc[P["reject_if_siblings_all_larger"], "rank"].max()
    P["bh_rejected"] = P["rank"] <= (0 if pd.isna(k) else k)
    P.to_csv(OUT / "e1_bh.csv", index=False)
    L.append("\n### Benjamini-Hochberg, family size fixed at 14, q = 0.10, on the 2020-22 out-of-fold one-sided p; siblings' 8 p-values unknown (assumed all larger than mine)\n")
    L.append("| rank | test | p (2020-22 OOF, one-sided; bootstrap floor = 1/4001) | threshold rank/14 x 0.10 | rejected (step-up) |\n|---|---|---|---|---|")
    for _, v in P.iterrows():
        L.append(f"| {v['rank']} | {v.test} | {f(v.p_dev, 5)} | {f(v['bh_threshold_m14_q0.10'], 5)} | {v.bh_rejected} |")
    # ---- controls
    L.append("\n### Controls (dR2 [CI]; n rows / tickers in brackets)\n")
    L.append("Negative: candidate terms replaced by the same ticker's other event-day (same lattice index; only tickers with >= 2 event-days) and, as an extra, by another ticker's event-day. 'real' = the real candidate terms on exactly the same rows.\n")
    L.append("| test | control | slice | real terms dR2 | placebo terms dR2 | n / tickers |\n|---|---|---|---|---|---|")
    for t in TESTS:
        for lab in ("negctl_same_ticker_other_day", "negctl_cross_ticker"):
            for sl in ("develop_oof", "check_2023"):
                a = get(r, f"{t}|{lab}|real_terms_same_rows", sl); b = get(r, f"{t}|{lab}|placebo_terms", sl)
                L.append(f"| {t} | {lab} | {sl} | {ci(a)} | {ci(b)} | {a.n:,} / {a.tickers} |")
    L.append("\nPositive control: baseline + ln(1 + Nasdaq bid USD within 2% of the mid) on the walk outcomes.\n")
    L.append("| test | slice | dR2 [CI] | dMAE bp [CI] | n / tickers |\n|---|---|---|---|---|")
    pc = []
    for t in TESTS[2:]:
        for sl in ("develop_oof", "check_2023", "develop_oof_first_seen", "check_2023_first_seen"):
            x = get(r, f"{t}|positive_control_lndepth2", sl)
            L.append(f"| {t} | {sl} | {ci(x)} | {f(x.dmae, 2)} [{f(x.dmae_lo, 2)}, {f(x.dmae_hi, 2)}] | {x.n:,} / {x.tickers} |")
    L.append("\nTautology check (ii): walk outcomes with only the flow candidates (add30, can30) added.\n")
    L.append("| test | slice | dR2 [CI] | dMAE bp | n / tickers |\n|---|---|---|---|---|")
    for t in TESTS[2:]:
        for sl in ("develop_oof", "check_2023", "develop_oof_first_seen", "check_2023_first_seen"):
            x = get(r, f"{t}|sec_flows_only", sl)
            L.append(f"| {t} | {sl} | {ci(x)} | {f(x.dmae, 2)} | {x.n:,} / {x.tickers} |")
    L.append("\nSecondary a: outcome winsorised at the 1st / 99th percentile of the 2020-22 outcome (fit and evaluation).\n")
    L.append("| test | slice | dR2 [CI] | dMAE bp | n / tickers |\n|---|---|---|---|---|")
    for t in TESTS:
        for sl in ("develop_oof", "check_2023", "develop_oof_first_seen", "check_2023_first_seen"):
            x = get(r, f"{t}|sec_winsorised_1_99", sl)
            L.append(f"| {t} | {sl} | {ci(x)} | {f(x.dmae, 3)} | {x.n:,} / {x.tickers} |")
    L.append("\nSecondary b: C_half with the decision-time gate only (no fill-time gate).\n")
    L.append("| test | slice | dR2 [CI] | n / tickers |\n|---|---|---|---|")
    for t in TESTS[:2]:
        for sl in ("develop_oof", "check_2023"):
            x = get(r, f"{t}|sec_G1_only", sl)
            L.append(f"| {t} | {sl} | {ci(x)} | {x.n:,} / {x.tickers} |")
    # ---- coefficients, splits
    c = pd.read_csv(OUT / "e1_coefficients_develop.csv")
    L.append("\n### Coefficients of the full model fitted on 2020-22 (outcome bp per 1 SD of the term; ticker-cluster bootstrap, 300 resamples; descriptive, partial effects)\n")
    L.append("| test | term | coef per SD [95% CI] | n / tickers |\n|---|---|---|---|")
    for _, x in c.iterrows():
        L.append(f"| {x.test} | {x.term} | {f(x.coef_per_sd, 2)} [{f(x.lo, 2)}, {f(x.hi, 2)}] | {int(x.n):,} / {int(x.tickers)} |")
    s = pd.read_csv(OUT / "e1_check_2023_splits.csv")
    L.append("\n### 2023 splits (same predictions as the main table; descriptive; spread terciles from the 2020-22 gated spread distribution)\n")
    L.append("| test | subset | n / tickers | dR2 [CI] |\n|---|---|---|---|")
    for _, x in s.iterrows():
        L.append(f"| {x.test} | {x.subset} | {int(x.n):,} / {int(x.tickers)} | {ci(x)} |")
    (OUT / "e1_tables.md").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L[:0]))
    print(V.round(4).to_string())
    print(P.round(5).to_string())


if __name__ == "__main__":
    main()
