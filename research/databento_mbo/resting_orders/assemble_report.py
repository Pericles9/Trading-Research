"""Assemble REPORT.md from the prose parts and the generated tables (every table is read from the artifacts). python -m research.databento_mbo.resting_orders.assemble_report PART1 PART2 PART3"""
import glob, json, re, shutil, sys
import numpy as np, pandas as pd
from .report_tables import md

R = "E:/Trading Research/results/databento_mbo/resting_orders"
A = f"{R}/artifacts"
SL3 = [("2020-22", "stage2"), ("2023", "stage3"), ("2024", "stage4")]
SLALL = SL3 + [("2020-22 first-seen", "stage2_fs"), ("2023 first-seen", "stage3_fs"), ("2024 first-seen", "stage4_fs")]


def blocks(path):
    txt = open(path, encoding="utf-8").read()
    return [b.strip() for b in re.split(r"\n(?=\*\*)", txt) if b.strip().startswith("**")]


def pick(bl, prefix):
    for b in bl:
        if b.startswith("**" + prefix):
            return b
    raise KeyError(prefix)


def gate_table():
    rows = []
    for lab, st in SL3:
        g = json.load(open(f"{A}/q3_{st}/gate_report.json"))
        for ph in ("RTH", "premarket"):
            x = g[ph]
            rows.append({"slice": lab, "session": "regular (09:30-16:00)" if ph == "RTH" else "premarket (04:05-09:30)", "snapshots": f"{x['n_snapshots']:,}", "valid for Q3": f"{x['n_valid']:,}",
                         "no mid or sigma": f"{x['n_no_mid_or_sigma']:,}", "no touch on a side": f"{x['n_no_touch']:,}", "abs(Nasdaq mid - consolidated mid) > 100 bp": f"{x['n_qdev_gt_gate']:,}",
                         "event-days": x["n_events"], "tickers": x["n_tickers"]})
    return ("**Q3 snapshot gate (10 s snapshots; the exclusion counts overlap, a snapshot can fail more than one).** Q1 keeps every order; the gate applies to Q3 only.\n\n" + md(pd.DataFrame(rows)))


def q3_controls():
    rows = []
    for lab, st in SL3:
        c = pd.read_csv(f"{A}/q3_{st}/controls_RTH.csv")
        for r in c.itertuples():
            rows.append({"slice": lab, "control": r.control, "horizon s": r.horizon, "coef (bp |y| per SD log sigma)": f"{r.coef:.2f} [{r.lo:.2f}, {r.hi:.2f}]", "n snapshots": f"{int(r.n):,}", "tickers": int(r.tickers)})
    return "**Q3 controls (regular session; baselines without log sigma, event-day fixed effects).**\n\n" + md(pd.DataFrame(rows))


def keycells():
    cols = {}
    idx = None
    for lab, st in SLALL:
        t = pd.read_csv(f"{A}/q3_{st}/cells_RTH.csv")
        g = t[(t.horizon == 60) & (t.outcome == "y") & (~t.placebo) & (t.band.isin(["<0.5", "1-2", ">=8"]))].copy()
        g["k"] = g.side + " " + g.band + " " + g.feature
        g = g.sort_values(["feature", "side", "band"])
        cols[lab] = [f"{r.coef:.1f} [{r.lo:.1f}, {r.hi:.1f}] n={int(r.n):,}/{int(r.tickers)}t" for r in g.itertuples()]
        idx = list(g.k)
    df = pd.DataFrame(cols, index=idx).rename_axis("cell (side band feature)").reset_index()
    return "**Key cells, 60 s forward return, bp per SD of feature [95% ticker-cluster CI], snapshots / tickers** (all 108 cells per slice: `artifacts/q3_<slice>/cells_RTH.csv`, charts `06_q3_forest_*`).\n\n" + md(df)


def robust():
    rows = []
    for lab, st in SL3:
        t = pd.read_csv(f"{A}/q3_{st}/robust_h60.csv")
        for r in t.itertuples():
            rows.append({"slice": lab, "side": r.side, "band": r.band, "feature": r.feature, "variant": r.variant, "coef [CI]": f"{r.coef:.2f} [{r.lo:.2f}, {r.hi:.2f}]", "n": f"{int(r.n):,}", "tickers": int(r.tickers)})
    return "**Post-hoc robustness of the near-band cells (60 s).**\n\n" + md(pd.DataFrame(rows))


CHARTS = """## 13. Chart contract

All charts are Plotly standalone HTML, one per file, with the shared offline `plotly.min.js` in the same folder, per slice in `charts/stage2` (2020-22), `charts/stage3` (2023), `charts/stage4` (2024). Each carries a caption with sample, filters, intervals and config hash. n per bucket is on the chart (text or hover). No smoothing, no dual axes; log axes for hazards; every per-ticker point is drawn (zero-rate tickers cannot sit on a log axis and are counted in the caption).

| # | File | Question | Encoding | n shown | Looks like this if wrong |
|---|---|---|---|---|---|
| 01 | `01_first_fill_at_touch.html` | Do first fills happen at the order's own touch (positive control)? | bars of orders by ticks from own touch at first fill, log y | n per bar | mass spread across many tick distances |
| 02 / 02b / 02c | `02_pull_hazard_by_age.html`, `02b_pull_hazard_by_dist_vol.html`, `02c_pull_hazard_by_rel_flow.html` | How does the 10 s pull hazard change with age, vol-normalised distance, relative size? | per-ticker strip (grey) plus pooled weighted rate with 95% ticker-cluster CI, log y | rows, orders, tickers per bin | flat across bins; pooled rate far from the strip |
| 03 | `03_pull_hazard_size_by_distance.html` | Does pull hazard depend jointly on relative size and distance? | heatmap, text = rate, rows, tickers | per cell | uniform colour |
| 04 | `04_pull_on_approach.html` | Do large orders get pulled more as price approaches, and does it survive the placebo? | lines with CI, large vs other, real vs placebo distance, facet by approach state | per point in hover | large and other overlap; placebo equals real |
| 05 | `05_fate_at_arrival.html` | Are orders still resting when price arrives? | share present by size bin with CI | orders, tickers per bin | share equal across bins and near 1 |
| 06 | `06_q3_forest_{y,mx,mn}{10,60,300}.html` | Which book features carry partial effects on forward return / max / min excursion beyond baselines? | coefficient with CI per cell, real vs cross-day placebo, facet by feature | n and tickers in hover | real intervals straddle zero like the placebo |
| 07 | `07_q3_quintiles_h60.html` | What is the shape of the mean 60 s return across feature quintiles? | quintile means with CI, real vs placebo | n per bin | flat across quintiles |
| 08 | `08_q3_controls.html` | Do the controls behave? | coefficient with CI per horizon | n in hover | positive control undetected, or negative control detected |

Palette: Okabe-Ito subset (blue #0072B2, orange #E69F00, green #009E73, grey #999999), at most four series per chart; no accessibility validator was available offline, so none was run. Three charts were checked as PNG exports through kaleido during development (02, 03, 04, 06); the rest were not exported.
"""


def main(p1, p2, p3):
    q1 = blocks("E:/Trading Research/results/databento_mbo/resting_orders/artifacts/q1_summary.md") if False else None
    import subprocess, os
    env = dict(os.environ, PYTHONPATH="E:/Trading Research")
    q1md = subprocess.run(["E:/Trading Research/.venv/Scripts/python.exe", "-m", "research.databento_mbo.resting_orders.q1_summary"], capture_output=True, text=True, env=env, cwd="E:/Trading Research").stdout
    q3md = subprocess.run(["E:/Trading Research/.venv/Scripts/python.exe", "-m", "research.databento_mbo.resting_orders.q3_summary"], capture_output=True, text=True, env=env, cwd="E:/Trading Research").stdout
    tb = subprocess.run(["E:/Trading Research/.venv/Scripts/python.exe", "-m", "research.databento_mbo.resting_orders.report_tables", "stage2"], capture_output=True, text=True, env=env, cwd="E:/Trading Research").stdout
    bl = [b.strip() for b in re.split(r"\n(?=\*\*)", q1md) if b.strip().startswith("**")]
    tbl = [b.strip() for b in re.split(r"\n(?=\*\*)", tb) if b.strip().startswith("**")]
    poa_cells = "\n\n".join(pick(tbl, p) for p in ("pull hazard % per 10 s by distance bin, large, approach state (real distance)", "pull hazard % per 10 s by distance bin, large, approach state (PLACEBO distance)"))
    rej = q3md.split("### Replication")[0].replace("### Q3 rejections (CI excludes 0)", "**Q3: cells whose 95% interval excludes 0 (return, max and min excursion; real vs cross-day placebo; 108 cells each)**")
    rep = "**Replication of the cells selected on 2020-22** (cells whose 2020-22 interval excludes 0: same sign in the other slice, and other slice's interval excludes 0 on the same side)\n\n" + q3md.split("### Replication of stage-2-selected cells")[1].strip()
    T = {
        "AGE": pick(bl, "pull hazard per 10 s (%) by age"), "DIST": pick(bl, "pull hazard by vol-normalised distance"), "REL": pick(bl, "pull hazard by remaining USD / traded USD"),
        "USD": pick(bl, "pull hazard by remaining USD**"), "PHASE": pick(bl, "pull hazard by phase"), "TOUCHFILL": pick(bl, "FILL hazard per 10 s"),
        "ORDERS_AHEAD": pick(bl, "pull hazard by orders ahead"), "ROUND": pick(bl, "pull hazard by round (ladder)"), "LPM": pick(bl, "joint LPM"),
        "POA": pick(bl, "pull-on-approach contrasts") + "\n\n" + poa_cells, "FATE": pick(bl, "fate at arrival"), "Q3CONTROLS": q3_controls(), "Q3SUMMARY": rej + "\n\n" + rep,
        "ROBUST": robust(), "KEYCELLS": keycells(), "GATE": "", "GATE_TABLE": gate_table(),
    }
    T["POSCTRL"] = pick(bl, "positive control")
    s1, s2, s3 = (open(p, encoding="utf-8").read() for p in (p1, p2, p3))
    s2 = s2.replace("{{POSCTRL}}", T["POSCTRL"])
    out = s1 + "\n" + s2 + "\n" + s3 + "\n" + CHARTS
    for k, v in T.items():
        out = out.replace("{{" + k + "}}", v)
    left = re.findall(r"\{\{[A-Z_0-9]+\}\}", out)
    assert not left, left
    open(f"{R}/REPORT.md", "w", encoding="utf-8").write(out)
    shutil.copy(f"{R}/REPORT.md", "E:/Trading Research/results/reports/databento_mbo_resting_orders_report.md")
    print("REPORT.md written,", len(out), "chars")

if __name__ == "__main__":
    main(*sys.argv[1:4])
