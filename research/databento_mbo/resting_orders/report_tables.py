"""Render the report's tables (markdown) straight from the artifact CSVs. python -m research.databento_mbo.resting_orders.report_tables STAGE [--fs] -> prints markdown"""
import json, sys
import numpy as np, pandas as pd

A = "E:/Trading Research/results/databento_mbo/resting_orders/artifacts"

def md(df, floatfmt="{:.4g}"):
    cols = list(df.columns); out = ["| " + " | ".join(cols) + " |", "|" + "|".join(["---"] * len(cols)) + "|"]
    for r in df.itertuples(index=False):
        out.append("| " + " | ".join(floatfmt.format(v) if isinstance(v, (float, np.floating)) and np.isfinite(v) else ("" if (isinstance(v, float) and not np.isfinite(v)) else str(v)) for v in r) + " |")
    return "\n".join(out)

def rate_tbl(stage, name, fs=False):
    t = pd.read_csv(f"{A}/q1_{stage}{'_fs' if fs else ''}/{name}.csv")
    t["rate %"] = (100 * t["rate"]).round(2); t["95% CI %"] = [f"{100*a:.2f}-{100*b:.2f}" if np.isfinite(a) else "(thin)" for a, b in zip(t["lo"], t["hi"])]
    return md(t[["bin", "rate %", "95% CI %", "n_rows", "n_orders", "n_events", "n_tickers"]].fillna(""), "{:.4g}")

def main(stage, fs=False):
    sfx = "_fs" if fs else ""
    print(f"### Q1 tables, {stage}{' first-seen only' if fs else ''}\n")
    for n, lab in (("RTH_age_s_y_pull", "pull hazard per 10 s by age (s)"), ("RTH_rem_usd_over_flow60_y_pull", "by remaining $ / traded $ (60 s)"), ("RTH_rem_usd_y_pull", "by remaining $"),
                   ("RTH_dist_vol_y_pull", "by vol-normalised distance"), ("RTH_own_touch_ticks_y_pull", "by ticks from own touch (pull)"), ("RTH_own_touch_ticks_y_fill", "by ticks from own touch (fill)"),
                   ("RTH_orders_ahead_at_level_y_pull", "by orders ahead at level"), ("RTH_round_ladder_y_pull", "by round (ladder)"), ("RTH_round_whole_y_pull", "by whole dollar"),
                   ("RTH_phase_y_pull", "by phase"), ("RTH_side_y_pull", "by side")):
        try: print(f"**{lab}**\n\n{rate_tbl(stage, n, fs)}\n")
        except Exception as e: print("missing", n, e)
    try:
        t = pd.read_csv(f"{A}/q1_{stage}{sfx}/RTH_joint_lpm.csv"); t["coef (pp)"] = (100 * t["coef"]).round(2); t["CI (pp)"] = [f"{100*a:.2f} to {100*b:.2f}" for a, b in zip(t["lo"], t["hi"])]
        print("**joint linear-probability model, pull per 10 s (percentage points)**\n\n" + md(t[["term", "coef (pp)", "CI (pp)", "n_rows", "n_tickers"]]) + "\n")
    except Exception as e: print("missing lpm", e)
    try:
        t = pd.read_csv(f"{A}/q1_{stage}{sfx}/RTH_pull_on_approach.csv")
        s = t[t["dist_vol_bin"] == "ALL"].copy(); s["diff pp"] = (100 * s["rate"]).round(2); s["CI pp"] = [f"{100*a:.2f} to {100*b:.2f}" if np.isfinite(a) else "(thin)" for a, b in zip(s["lo"], s["hi"])]
        s["contrast"] = s["approach"].where(s["approach"] != "ALL", "large minus other (standardised over phase x dist x approach)")
        print("**pull on approach: standardised contrasts (pp per 10 s)**\n\n" + md(s[["placebo", "contrast", "diff pp", "CI pp", "n_rows", "n_tickers"]]) + "\n")
        c = t[t["dist_vol_bin"] != "ALL"].copy(); c["rate %"] = (100 * c["rate"]).round(2)
        c["cell"] = [f"{r:.1f} (n={int(n):,}, {int(k)}t)" for r, n, k in zip(c["rate %"], c["n_rows"], c["n_tickers"])]
        for pl in (False, True):
            p = c[c["placebo"] == pl].pivot_table(index=["dist_vol_bin", "large"], columns="approach", values="cell", aggfunc="first").reset_index()
            print(f"**pull hazard % per 10 s by distance bin, large, approach state ({'PLACEBO distance' if pl else 'real distance'})**\n\n" + md(p) + "\n")
    except Exception as e: print("missing approach", e)
    try:
        t = pd.read_csv(f"{A}/q1_{stage}{sfx}/fate_summary.csv"); t["rate %"] = (100 * t["rate"]).round(1); t["CI %"] = [f"{100*a:.1f}-{100*b:.1f}" if np.isfinite(a) else "(thin)" for a, b in zip(t["lo"], t["hi"])]
        print("**fate at arrival**\n\n" + md(t[["table", "bin", "rate %", "CI %", "n_rows", "n_events", "n_tickers"]]) + "\n")
    except Exception as e: print("missing fate", e)
    try: print("**positive control (first fill at own touch)**\n\n" + md(pd.read_csv(f"{A}/q1_{stage}{sfx}/positive_controls.csv")) + "\n")
    except Exception as e: print("missing pc", e)

if __name__ == "__main__":
    main(sys.argv[1], "--fs" in sys.argv)
