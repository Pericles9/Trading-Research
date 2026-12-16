"""Cross-slice Q1 summary (CSV only). python -m research.databento_mbo.resting_orders.q1_summary -> prints markdown"""
import numpy as np, pandas as pd
from .report_tables import md

A = "E:/Trading Research/results/databento_mbo/resting_orders/artifacts"
SL = [("2020-22 (stage2)", "stage2"), ("2023 (stage3)", "stage3"), ("2024 (stage4)", "stage4"), ("2020-22 first-seen", "stage2_fs"), ("2023 first-seen", "stage3_fs"), ("2024 first-seen", "stage4_fs")]

def rd(stage, name): return pd.read_csv(f"{A}/q1_{stage}/{name}.csv")

def wide(name, fmt="rate"):
    cols = {}
    for lab, st in SL:
        t = rd(st, name); t["bin"] = t["bin"].astype(str)
        cols[lab] = [f"{100*r:.2f} [{100*a:.2f}-{100*b:.2f}] n={int(n):,}/{int(k)}t" if np.isfinite(a) else f"{100*r:.2f} (thin) n={int(n):,}/{int(k)}t" for r, a, b, n, k in zip(t.rate, t.lo, t.hi, t.n_rows, t.n_tickers)]
        idx = list(t["bin"])
    return md(pd.DataFrame(cols, index=idx).rename_axis("bin").reset_index())

def main():
    for name, lab in (("RTH_age_s_y_pull", "pull hazard per 10 s (%) by age (s)"), ("RTH_dist_vol_y_pull", "pull hazard by vol-normalised distance"),
                      ("RTH_rem_usd_over_flow60_y_pull", "pull hazard by remaining USD / traded USD (60 s)"), ("RTH_rem_usd_y_pull", "pull hazard by remaining USD"),
                      ("RTH_round_ladder_y_pull", "pull hazard by round (ladder) flag"), ("RTH_phase_y_pull", "pull hazard by phase"),
                      ("RTH_own_touch_ticks_y_fill", "FILL hazard per 10 s (%) by ticks from own touch"), ("RTH_orders_ahead_at_level_y_pull", "pull hazard by orders ahead at the level")):
        print(f"**{lab}** (rate % [95% ticker-cluster CI], rows / tickers)\n\n" + wide(name) + "\n")
    rows = []
    for lab, st in SL:
        t = rd(st, "RTH_pull_on_approach"); s = t[t.dist_vol_bin == "ALL"]
        for r in s.itertuples():
            rows.append(dict(slice=lab, placebo=r.placebo, contrast=r.approach if r.approach != "ALL" else "large minus other", pp=round(100 * r.rate, 2),
                             ci=(f"{100*r.lo:.2f} to {100*r.hi:.2f}" if np.isfinite(r.lo) else "(thin)"), n_rows=int(r.n_rows), tickers=int(r.n_tickers)))
    print("**pull-on-approach contrasts (pp per 10 s)**\n\n" + md(pd.DataFrame(rows)) + "\n")
    rows = []
    for lab, st in SL:
        t = rd(st, "fate_summary"); g = t[t.table.str.contains("by large")]
        for r in g.itertuples():
            rows.append(dict(slice=lab, table=r.table, large=r.bin, pct=round(100 * r.rate, 1), ci=(f"{100*r.lo:.1f}-{100*r.hi:.1f}" if np.isfinite(r.lo) else "(thin)"), n_orders=int(r.n_rows), tickers=int(r.n_tickers)))
    print("**fate at arrival (25 bp), by large**\n\n" + md(pd.DataFrame(rows)) + "\n")
    rows = []
    for lab, st in SL:
        t = rd(st, "positive_controls")
        rows.append(dict(slice=lab, share_first_fill_at_own_touch=round(float(t.iloc[0].share_at_touch), 4), n_orders_with_fill=int(t.iloc[0].n_orders_with_fill), n_events=int(t.iloc[0].n_events), tickers=int(t.iloc[0].n_tickers)))
    print("**positive control: first fill at own touch**\n\n" + md(pd.DataFrame(rows)) + "\n")
    rows = []
    for lab, st in SL:
        t = rd(st, "RTH_joint_lpm")
        for term in ("age_b=[0.0, 10.0)", "age_b=[600.0, 3600.0)", "rel_b=[4.0, inf)", "dv_b=[0.0, 0.5)", "dv_b=[8.0, inf)", "round_ladder", "phase=open"):
            r = t[t.term == term].iloc[0]; rows.append(dict(slice=lab, term=term, pp=round(100 * r.coef, 2), ci=f"{100*r.lo:.2f} to {100*r.hi:.2f}", n_rows=int(r.n_rows), tickers=int(r.n_tickers)))
    print("**joint LPM (pp per 10 s), selected terms (references: age 10-30 s, rel 0.05-0.25, dist 1-2 sigma, touch 0, mid-session, bid, non-round)**\n\n" + md(pd.DataFrame(rows)) + "\n")

if __name__ == "__main__":
    main()
