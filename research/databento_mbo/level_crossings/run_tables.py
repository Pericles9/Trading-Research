"""run_tables.py TAG SLICES [subset]    e.g.  run_tables.py s1dev S1 dev   |   run_tables.py s1 S1   |   run_tables.py s1s2 S1,S2
Builds every pre-specified table (markdown + json) and the eight charts of the contract for the rows of the named slices.
Charts: results/databento_mbo/level_crossings/charts/<TAG>/NN_name.html (standalone Plotly, one shared plotly.min.js per folder).
S3 (2024) is read only with LC_ALLOW_2024=1 and only once the code and config are frozen."""
import hashlib
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, "E:/Trading Research")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

import lc_analysis as A
import lc_lib as L

REPO = Path("E:/Trading Research")
CH = REPO / "results/databento_mbo/level_crossings/charts"
ART = REPO / "results/databento_mbo/level_crossings/artifacts"
CFGHASH = hashlib.sha1((REPO / "config/level_crossings.json").read_bytes()).hexdigest()[:10]
COL = {"empty": "#0072B2", "light": "#E69F00", "heavy": "#D55E00", "held": "#009E73", "failed": "#F0E442", "reject": "#CC79A7", "stall": "#999999"}   # Okabe-Ito: 4 slots per chart


def grp(d):
    return np.where(d.S_c_05.values <= 0, "empty", np.where(d.H1.values >= 1.0, "heavy", "light"))


def write(fig, tag, name, caption):
    out = CH / tag
    out.mkdir(parents=True, exist_ok=True)
    import textwrap
    caption = caption.replace("$", " USD")
    wrapped = "<br>".join(textwrap.wrap(caption, 170))
    fig.update_layout(template="plotly_white", margin=dict(l=70, r=30, t=70, b=170))
    fig.add_annotation(text=wrapped, xref="paper", yref="paper", x=0, y=-0.16, showarrow=False, align="left", font=dict(size=10), xanchor="left", yanchor="top")
    fig.write_html(out / f"{name}.html", include_plotlyjs="directory", full_html=True)
    (out / "png").mkdir(exist_ok=True)
    try:
        fig.write_image(out / "png" / f"{name}.png", width=1200, height=int(fig.layout.height or 700), scale=1)       # kaleido render check (skill rule)
    except Exception as ex:  # noqa: BLE001
        print("PNG render FAILED for", name, repr(ex)[:160])


def run(tag, slices, subset=None):
    CH.joinpath(tag).mkdir(parents=True, exist_ok=True)
    raw = A.load(slices, subset=subset)
    df = A.prep(raw)
    res = {"tag": tag, "slices": slices, "subset": subset, "config_hash": CFGHASH}
    md = [f"# Tables {tag} (slices {','.join(slices)}, subset {subset or 'all'}, config {CFGHASH})\n"]
    cap = f"Sample: slices {','.join(slices)} ({subset or 'all'} events), ask-side levels unless stated, primary exclusions applied; Nasdaq book only; config hash {CFGHASH}."
    ev = df.drop_duplicates(["ticker", "date"])
    # ---------------------------------------------------------------- S0 accounting
    md.append("## S0. Sample accounting\n")
    acc = []
    for sl in slices:
        for sd, nm in ((1, "ask"), (0, "bid")):
            d = df[(df.slice == sl) & (df.side == sd)]
            e = A.excl_counts(d)
            e.update({"slice": sl, "side": nm, "events": int(d.drop_duplicates(['ticker', 'date']).shape[0]), "tickers": int(d.ticker.nunique()),
                      "first_seen_events": int(d[d.first_seen].drop_duplicates(['ticker', 'date']).shape[0])})
            acc.append(e)
    acc = pd.DataFrame(acc)
    md.append(A.md_table(acc, ["slice", "side", "events", "tickers", "first_seen_events", "samples", "contacts", "contacts_distinct", "x_halt", "x_spread", "x_qdev", "x_inv", "prim"],
                         ["slice", "side", "events", "tickers", "first-seen events", "samples", "contacts", "distinct contacts", "halt", "spread>1u", "|qdev|>100bp", "Nasdaq touch beyond level", "primary"]))
    res["accounting"] = acc.to_dict("records")
    ask = df[df.side == 1]
    P = ask[ask.prim].copy()
    P["grp"] = grp(P)
    md.append(f"\nPrimary ask sample: {len(P)} samples, {int(P.distinct.sum())} distinct contacts, {P.drop_duplicates(['ticker','date']).shape[0]} events, {P.ticker.nunique()} tickers; first-seen {P[P.first_seen].drop_duplicates(['ticker','date']).shape[0]} events.\n")
    # ---------------------------------------------------------------- A. heavy definitions side by side
    md.append("\n## A. Outcomes by heaviness definition (ask levels, primary sample)\n")
    for nm, col, labels in (("H1 (resting $ / 60 s traded $), state = contact - 0.5 s", "H1_bin", A.H1_LABELS),):
        t, m = A.table_by_bin(ask, col, labels)
        md.append(f"### {nm}\n" + m)
        res["H1_table"] = t.drop(columns=[c for c in t.columns if c in ("held", "failed", "reject", "stall")]).to_dict("records")
        t2, m2 = A.table_by_bin(ask[ask.first_seen], col, labels)
        md.append(f"### {nm} - first-seen tickers only\n" + m2)
    for sl in slices:
        t, m = A.table_by_bin(ask[ask.slice == sl], "H1_bin", A.H1_LABELS)
        md.append(f"### H1 - slice {sl}\n" + m)
    for tag2, col in (("0", "H1_0"), ("2", "H1_2")):
        ask = ask.assign(**{f"{col}_bin": pd.cut(ask[col], A.H1_EDGES, labels=A.H1_LABELS[1:], right=True).astype(object)})
        ask.loc[ask[col] == 0, f"{col}_bin"] = "empty"
        t, m = A.table_by_bin(ask, f"{col}_bin", A.H1_LABELS)
        md.append(f"### H1 with latency {'0 s' if tag2 == '0' else '2 s'} (state = contact - latency)\n" + m)
    for nm, col, edges, labs in (("H1 +/- 1 tick (resting size of P and its two neighbours)", "H1pm", A.H1_EDGES, A.H1_LABELS), ("H2 (resting $ / ask $ within 2%)", "H2", [0, 0.02, 0.05, 0.1, 0.2, 0.4, np.inf], ["empty", "(0,.02]", "(.02,.05]", "(.05,.1]", "(.1,.2]", "(.2,.4]", ">.4"]),
                                 ("H2b (resting $ / ask $ within 1%)", "H2b", [0, 0.02, 0.05, 0.1, 0.2, 0.4, np.inf], ["empty", "(0,.02]", "(.02,.05]", "(.05,.1]", "(.1,.2]", "(.2,.4]", ">.4"]),
                                 ("H3 (causal within-day percentile of the level's $)", "H3", [-1e-9, 0.5, 0.75, 0.9, 0.97, 1.0001], ["<.5", ".5-.75", ".75-.9", ".9-.97", ">=.97"])):
        c2 = f"{col}_bin"
        x = ask.copy()
        if col == "H3":
            x[c2] = pd.cut(x[col], edges, labels=labs, right=False).astype(object)
        else:
            x[c2] = pd.cut(x[col], edges, labels=labs[1:], right=True).astype(object)
            x.loc[x[col] == 0, c2] = "empty"
        t, m = A.table_by_bin(x, c2, labs)
        md.append(f"### {nm}\n" + m)
    x = ask.copy()
    t, m = A.table_by_bin(x, "Nbin", ["0", "1", "2", "3-5", "6+"])
    md.append("### H4 order count at the level (state = contact - 0.5 s)\n" + m)
    x["round_s"] = np.where(x["round"], "round", "not round")
    t, m = A.table_by_bin(x, "round_s", ["round", "not round"])
    md.append("### H5 round price (all levels incl. empty)\n" + m)
    xo = x[x.S_c_05 > 0]
    t, m = A.table_by_bin(xo, "round_s", ["round", "not round"])
    md.append("### H5 round price (occupied levels only)\n" + m)
    x["hod_s"] = np.where(x.above_hod.fillna(False).astype(bool), "at/above day high", "below day high")
    t, m = A.table_by_bin(x, "hod_s", ["at/above day high", "below day high"])
    md.append("### H6 level at or above the confirmed day high (all levels)\n" + m)
    t, m = A.table_by_bin(x, "phase_c", ["pre", "open", "mid"])
    md.append("### Phase of the contact (all levels)\n" + m)
    t, m = A.table_by_bin(x, "bucket", ["lt1", "1to3", "3to10", "10to50", "ge50"])
    md.append("### Price bucket (all levels)\n" + m)
    # random-frame-only sensitivity
    r_ = ask[ask.kind == "random"]
    t, m = A.table_by_bin(r_, "H1_bin", A.H1_LABELS)
    md.append("### H1 on the random frame only (peaks removed)\n" + m)
    # ---------------------------------------------------------------- D. controls: matched difference
    md.append("\n## D. Controls\n")
    md.append("### D1 matched difference, heavy (H1 >= 1) minus empty (no resting size), within strata phase x price bucket x design distance, weights = heavy counts\n")
    cls = P.cls.values
    vals = {"p_held": (cls == 0).astype(float), "p_reject": (cls == 2).astype(float), "p_stall": (cls == 3).astype(float), "p_break": np.isin(cls, (0, 1)).astype(float),
            "t_res_s": P.t_res_ms.values / 1000.0, "yx10_bp": P.yx10_bp.values, "yx60_bp": P.yx60_bp.values, "yx300_bp": P.yx300_bp.values}
    heavy = (P.S_c_05.values > 0) & (P.H1.values >= 1.0)
    empty = P.S_c_05.values <= 0
    real = A.matched_diff(P, heavy, empty, vals)
    hp = (P.S_c_placebo.values > 0) & (P.H1_placebo.values >= 1.0)
    ep = P.S_c_placebo.values <= 0
    plc = A.matched_diff(P, hp, ep, vals)
    rows = []
    for k in vals:
        rows.append({"outcome": k, "real_diff": f"{real[k][0]:.4g} [{real[k][1]:.4g}, {real[k][2]:.4g}]", "strata_used": int(real[k][3]),
                     "placebo_diff": f"{plc[k][0]:.4g} [{plc[k][1]:.4g}, {plc[k][2]:.4g}]"})
    rt = pd.DataFrame(rows)
    md.append(f"n heavy = {real['n_heavy']}, n empty = {real['n_empty']}; placebo (heaviness of the same price level 900 s before the state time): n heavy = {plc['n_heavy']}, n empty = {plc['n_empty']}\n\n")
    md.append(A.md_table(rt, ["outcome", "real_diff", "strata_used", "placebo_diff"], ["outcome", "heavy minus empty (95% ticker-clustered)", "strata", "placebo: same, heaviness from 900 s earlier"]))
    res["matched"] = {k: list(map(float, real[k])) for k in vals}
    res["placebo"] = {k: list(map(float, plc[k])) for k in vals}
    res["matched_n"] = {"heavy": real["n_heavy"], "empty": real["n_empty"], "placebo_heavy": plc["n_heavy"], "placebo_empty": plc["n_empty"]}
    # first-seen matched
    Pf = P[P.first_seen]
    if len(Pf) > 50:
        vf = {k: v[P.first_seen.values] for k, v in vals.items()}
        rf = A.matched_diff(Pf, heavy[P.first_seen.values], empty[P.first_seen.values], vf)
        md.append(f"\nFirst-seen tickers only (n heavy {rf['n_heavy']}, n empty {rf['n_empty']}):\n\n" + A.md_table(pd.DataFrame([{"outcome": k, "diff": f"{rf[k][0]:.4g} [{rf[k][1]:.4g}, {rf[k][2]:.4g}]"} for k in vals]), ["outcome", "diff"]))
    md.append("\n### D1c post-hoc (added after the dev read showed the H1 gradient may be driven by its traded-$ denominator): the same difference with an extra stratum for ACTIVITY (traded $ in the last 60 s relative to the prior 15 min: quiet < 0.5, normal, busy > 1.5)\n")
    realA = A.matched_diff(P, heavy, empty, vals, act=True)
    plcA = A.matched_diff(P, hp, ep, vals, act=True)
    md.append(f"n heavy = {realA['n_heavy']}, n empty = {realA['n_empty']}; placebo n heavy {plcA['n_heavy']}, n empty {plcA['n_empty']}\n\n" +
              A.md_table(pd.DataFrame([{"outcome": k, "real": f"{realA[k][0]:.4g} [{realA[k][1]:.4g}, {realA[k][2]:.4g}]", "strata": int(realA[k][3]), "placebo": f"{plcA[k][0]:.4g} [{plcA[k][1]:.4g}, {plcA[k][2]:.4g}]"} for k in vals]),
                         ["outcome", "real", "strata", "placebo"], ["outcome", "heavy minus empty, activity-matched", "strata", "placebo (900 s earlier), activity-matched"]))
    res["matched_act"] = {k: list(map(float, realA[k])) for k in vals}
    res["placebo_act"] = {k: list(map(float, plcA[k])) for k in vals}
    # 2x2: heavy now vs heavy 900 s ago
    hn, hth = heavy, hp
    cells = {"heavy now, heavy then": hn & hth, "heavy now, not heavy then": hn & ~hth & ~ep, "not heavy now (occupied or empty), heavy then": (~hn) & hth, "empty now, empty then": empty & ep}
    t22 = []
    for nm, m in cells.items():
        d = P[m]
        if len(d) == 0:
            continue
        t22.append({"cell": nm, "n": len(d), "events": d.drop_duplicates(["ticker", "date"]).shape[0], "tickers": d.ticker.nunique(), "held": f"{(d.cls == 0).mean() * 100:.1f}%", "reject": f"{(d.cls == 2).mean() * 100:.1f}%", "stall": f"{(d.cls == 3).mean() * 100:.1f}%",
                    "dwell s": f"{d.t_res_ms.mean() / 1000:.0f}", "cross 60 s bp": f"{d.yx60_bp.mean():.1f}", "cross 300 s bp": f"{d.yx300_bp.mean():.1f}", "median act_rel": f"{d.act_rel.median():.2f}"})
    md.append("\n### D1d 2 x 2: is the effect carried by what rests there NOW, or by the level having been heavy before? (raw cell means, no matching; ticker-clustered intervals are in D1/D1c)\n" + A.md_table(pd.DataFrame(t22), list(t22[0].keys())))
    # absolute resting $ bins
    t, m = A.table_by_bin(ask, "Sbin", ["empty", "(0,1k]", "(1k,5k]", "(5k,20k]", "(20k,100k]", ">100k"])
    md.append("\n### H7 resting $ at the level in absolute dollars (no traded-$ denominator)\n" + m)
    for ab in ("quiet<0.5", "normal", "busy>1.5"):
        dd = ask[ask.act_bin == ab]
        t, m = A.table_by_bin(dd, "H1_bin", A.H1_LABELS)
        md.append(f"\n### H1 within activity = {ab}\n" + m)
    # ticker-equal-weighted difference
    tk_codes = P.ticker.values
    per = {k: [] for k in ("p_held", "p_reject", "p_stall", "yx60_bp", "yx300_bp")}
    n_tk = 0
    for tk in np.unique(tk_codes):
        m_ = tk_codes == tk
        h_, e_ = heavy & m_, empty & m_
        if h_.sum() >= 10 and e_.sum() >= 10:
            n_tk += 1
            for k in per:
                v_ = vals[k]
                per[k].append(np.nanmean(v_[h_]) - np.nanmean(v_[e_]))
    rngE = np.random.default_rng(A.SEED + 11)
    rowsE = []
    for k, lst in per.items():
        a_ = np.array(lst)
        if len(a_) < 5:
            continue
        bs = np.array([rngE.choice(a_, len(a_), replace=True).mean() for _ in range(1000)])
        rowsE.append({"outcome": k, "mean of per-ticker differences": f"{a_.mean():.4g} [{np.percentile(bs, 2.5):.4g}, {np.percentile(bs, 97.5):.4g}]", "tickers": len(a_)})
    md.append("\n### D1e ticker-equal-weighted: heavy (H1 >= 1) minus empty within each ticker (tickers with >= 10 of each), raw means, then averaged across tickers; bootstrap over tickers\n" + (A.md_table(pd.DataFrame(rowsE), ["outcome", "mean of per-ticker differences", "tickers"]) if rowsE else "too few tickers\n"))
    res["ticker_equal"] = {r_["outcome"]: r_["mean of per-ticker differences"] for r_ in rowsE}
    # null-parameter sweep
    md.append("\n### D2 null-parameter sweep: heavy threshold on H1 (heavy = H1 >= tau, vs empty), same strata\n")
    sweep = []
    for tau in CFG_SWEEP:
        h = (P.S_c_05.values > 0) & (P.H1.values >= tau)
        r = A.matched_diff(P, h, empty, {k: vals[k] for k in ("p_held", "p_reject", "p_stall", "yx60_bp", "t_res_s")}, reps=400)
        sweep.append({"tau": tau, "n_heavy": r["n_heavy"], **{k: r[k] for k in ("p_held", "p_reject", "p_stall", "yx60_bp", "t_res_s")}})
    md.append(A.md_table(pd.DataFrame([{"tau": s["tau"], "n heavy": s["n_heavy"], **{k: f"{s[k][0]:.4g} [{s[k][1]:.4g}, {s[k][2]:.4g}]" for k in ("p_held", "p_reject", "p_stall", "yx60_bp", "t_res_s")}} for s in sweep]),
                         ["tau", "n heavy", "p_held", "p_reject", "p_stall", "yx60_bp", "t_res_s"], ["tau", "n heavy", "d held share", "d reject share", "d stall share", "d cross 60 s bp", "d dwell s"]))
    res["sweep"] = [{"tau": s["tau"], "n_heavy": s["n_heavy"], **{k: list(map(float, s[k])) for k in ("p_held", "p_reject", "p_stall", "yx60_bp", "t_res_s")}} for s in sweep]
    # blindness
    md.append("\n### D3 blindness: heaviness permuted across samples within strata (500 permutations), heavy (H1 >= 1) minus empty\n")
    perm = {}
    for k in ("p_held", "p_reject", "p_stall", "yx60_bp"):
        pr = A.matched_perm(P, P.H1.values.copy() * (P.S_c_05.values > 0), 1.0, vals[k], perms=500)
        perm[k] = pr
    md.append(A.md_table(pd.DataFrame([{"outcome": k, "observed": f"{v['obs']:.4g}", "perm mean": f"{v['perm_mean']:.4g}", "perm sd": f"{v['perm_sd']:.4g}", "p": f"{v['p_two_sided']:.3f}"} for k, v in perm.items()]),
                         ["outcome", "observed", "perm mean", "perm sd", "p"], ["outcome", "observed diff", "permuted mean", "permuted sd", "two-sided p (permutation, within strata; rows are dependent so read as a ranking of effect vs shuffle)"]))
    res["perm"] = {k: {kk: float(vv) for kk, vv in v.items() if kk != "perm"} for k, v in perm.items()}
    # positive controls
    md.append("\n### D4 positive controls\n")
    pc = P[P.S_c_05 > 0]
    from scipy.stats import spearmanr
    r1 = spearmanr(pc.S_usd_c, pc.nvol_c60 * pc.P, nan_policy="omit")
    r1b = spearmanr(P.S_usd_c, P.nvol_c60 * P.P, nan_policy="omit")
    bk = P[np.isin(P.cls, (0, 1)) & (P.S_c_05 >= 0)]
    r2 = spearmanr(bk.H1.replace(np.inf, 1e6), bk.t_res_ms, nan_policy="omit")
    r2b = spearmanr(bk[bk.S_c_05 > 0].H1.replace(np.inf, 1e6), bk[bk.S_c_05 > 0].t_res_ms, nan_policy="omit")
    md.append(f"- (a) Spearman between resting $ at the level at the state time and Nasdaq print $ executed at that exact price in the 60 s after contact: occupied levels rho = {r1.correlation:.3f} (n = {int(pc.nvol_c60.notna().sum())}); all levels incl. empty rho = {r1b.correlation:.3f} (n = {int(P.nvol_c60.notna().sum())}). Expected positive.\n"
              f"- (b) Spearman between H1 and the time from contact to break, among breaks: all levels rho = {r2.correlation:.3f} (n = {len(bk)}); occupied only rho = {r2b.correlation:.3f} (n = {int((bk.S_c_05 > 0).sum())}). Expected positive (a heavier level takes longer to go through).\n")
    res["positive"] = {"a_occ": [float(r1.correlation), int(pc.nvol_c60.notna().sum())], "a_all": [float(r1b.correlation), int(P.nvol_c60.notna().sum())], "b_all": [float(r2.correlation), len(bk)], "b_occ": [float(r2b.correlation), int((bk.S_c_05 > 0).sum())]}
    # random-contact baseline: cross return at empty levels
    emp = P[P.S_c_05 <= 0]
    md.append(f"- Random-entry zero point: the forward cross return from a contact at an EMPTY level (n = {len(emp)}): mean 10 s {emp.yx10_bp.mean():.1f} bp, 60 s {emp.yx60_bp.mean():.1f} bp, 300 s {emp.yx300_bp.mean():.1f} bp (the quoted spread is crossed both ways; fees and impact are NOT in these figures, and the 71 bp stack of record is a separate, larger reading).\n")
    # ---------------------------------------------------------------- B. anatomy
    md.append("\n## B. Anatomy of approach, contact and post-break (ask levels, primary sample, occupied levels)\n")
    pc = P[P.S_c_05 > 0].copy()
    pc["grp"] = np.where(pc.H1 >= 1.0, "heavy (H1>=1)", "light (0<H1<1)")
    q = lambda s: f"{np.nanmedian(s):.3g} [{np.nanpercentile(s, 25):.3g}, {np.nanpercentile(s, 75):.3g}]"
    rows = []
    for g, d in list(pc.groupby("grp")) + [("all occupied", pc)]:
        sh = d.S_c_05
        rows.append({"group": g, "n": len(d), "events": d.drop_duplicates(["ticker", "date"]).shape[0], "tickers": d.ticker.nunique(),
                     "Nasdaq shares at P in 10 s after contact / resting (median [IQR])": q(d.nvol_c10 / sh), "added in 60 s / resting": q(d.inc_c60 / sh),
                     "share with S(t+60) < 0.5 S_c": f"{np.mean(d['S_t+60'] < 0.5 * sh) * 100:.1f}%", "share with S(t+60) > S_c": f"{np.mean(d['S_t+60'] > sh) * 100:.1f}%",
                     "pulled before contact: share S_c < 0.5 S_g (S_g>0)": f"{np.mean(d[d.S_g > 0].S_c_05 < 0.5 * d[d.S_g > 0].S_g) * 100:.1f}%"})
    md.append(A.md_table(pd.DataFrame(rows), list(rows[0].keys())))
    # pre-contact pull for all designations occupied at g that reached contact (before filters of H1)
    og = ask[ask.contact & (ask.S_g > 0)]
    pull = A.cl_means(og, pd.cut(og.H1_g, A.H1_EDGES, labels=A.H1_LABELS[1:], right=True).astype(object).values, {"pulled_half": (og.S_c_05 < 0.5 * og.S_g).astype(float).values, "gone": (og.S_c_05 <= 0).astype(float).values}, A.H1_LABELS[1:])
    pull = pull[pull.n > 0]
    md.append("\nPulled before arrival: of the contacts at levels that were occupied at designation (all contacts, any exclusion status), by H1 at designation (S_g$ / traded $ at g - 0.5 s):\n\n" +
              A.md_table(pd.DataFrame([{"H1 at designation": r["bin"], "n": r["n"], "tickers": r["n_tickers"], "S_c < half of S_g": A.fmt_ci(r, "pulled_half", pct=True), "level empty at contact": A.fmt_ci(r, "gone", pct=True)} for _, r in pull.iterrows()]),
                         ["H1 at designation", "n", "tickers", "S_c < half of S_g", "level empty at contact"]))
    # post-break by group
    hb = P[P.cls == 0].copy()
    hb["g3"] = grp(hb)
    tb = []
    for g in ("empty", "light", "heavy"):
        d = hb[hb.g3 == g]
        if len(d) == 0:
            continue
        tb.append({"group": g, "n held breaks": len(d), "events": d.drop_duplicates(['ticker', 'date']).shape[0], "tickers": d.ticker.nunique(), "ft10 u": q(d.ft10_u), "ft60 u": q(d.ft60_u), "ft300 u": q(d.ft300_u),
                   "ft60 bp": q(d.ft60_bp), "retest": f"{d.retest.mean() * 100:.1f}%", "air pocket (ask $ in (P, P e^u] / 60 s $)": q(d.air_x),
                   "distance to next heavy level, u (n with one)": f"{np.nanmedian(d.ft_next_heavy_u):.2f} ({int(d.ft_next_heavy_u.notna().sum())})" if d.ft_next_heavy_u.notna().any() else "none"})
    md.append("\n### B-post. After a held break (median [IQR]); follow-through = signed log mid(t_break + h) minus contact, in u\n" + A.md_table(pd.DataFrame(tb), list(tb[0].keys())) if tb else "")
    # bid side description
    bid = df[df.side == 0]
    t, m = A.table_by_bin(bid, "H1_bin", A.H1_LABELS, ) if False else (None, "")
    bp = bid[bid.prim].copy()
    if len(bp):
        clsb = bp.cls.values
        v = {"p_held": (clsb == 0).astype(float), "p_failed": (clsb == 1).astype(float), "p_reject": (clsb == 2).astype(float), "p_stall": (clsb == 3).astype(float), "ft60_u": np.where(clsb == 0, bp.ft60_u.values, np.nan), "t_res_s": bp.t_res_ms.values / 1000}
        tbid = A.cl_means(bp, bp.H1_bin.values.astype(object), v, A.H1_LABELS)
        tbid = tbid[tbid.n > 0]
        md.append("\n### B-bid. Bid-side levels crossed downward (description only; no trade is simulated; follow-through in u of the mid moving away from the level)\n" +
                  A.md_table(pd.DataFrame([{"H1": r["bin"], "n": r["n"], "events": r["n_events"], "tickers": r["n_tickers"], "BREAK_HELD": A.fmt_ci(r, "p_held", pct=True), "BREAK_FAILED": A.fmt_ci(r, "p_failed", pct=True),
                                           "REJECT": A.fmt_ci(r, "p_reject", pct=True), "STALL": A.fmt_ci(r, "p_stall", pct=True), "held ft60 u": A.fmt_ci(r, "ft60_u", nd=2)} for _, r in tbid.iterrows()]),
                             ["H1", "n", "events", "tickers", "BREAK_HELD", "BREAK_FAILED", "REJECT", "STALL", "held ft60 u"]))
        bpp = bp.copy()
        resb = A.matched_diff(bpp, (bpp.S_c_05.values > 0) & (bpp.H1.values >= 1.0), bpp.S_c_05.values <= 0, {k: v[k] for k in ("p_held", "p_reject", "p_stall")}, reps=400)
        md.append(f"\nBid side matched difference heavy (H1 >= 1) minus empty: n heavy {resb['n_heavy']}, n empty {resb['n_empty']}: " + ", ".join(f"{k} {resb[k][0]:.3g} [{resb[k][1]:.3g}, {resb[k][2]:.3g}]" for k in ("p_held", "p_reject", "p_stall")) + "\n")
        res["bid_matched"] = {k: list(map(float, resb[k])) for k in ("p_held", "p_reject", "p_stall")}
    # arrival rate
    md.append("\n### B-arrival. Does the price reach a level more or less often by its heaviness at designation (all samples, ask side, 600 s window)?\n")
    a_ = ask.copy()
    a_["H1g_bin"] = pd.cut(a_.H1_g, A.H1_EDGES, labels=A.H1_LABELS[1:], right=True).astype(object)
    a_.loc[a_.H1_g == 0, "H1g_bin"] = "empty"
    arr = []
    for db in ("0.5-1u", "1-2u", "2-3u"):
        d = a_[a_.dbin == db]
        t = A.cl_means(d, d.H1g_bin.values.astype(object), {"reach": d.contact.astype(float).values}, A.H1_LABELS)
        t = t[t.n > 0]
        for _, r in t.iterrows():
            arr.append({"dist": db, "H1 at designation": r["bin"], "n": r["n"], "events": r["n_events"], "tickers": r["n_tickers"], "P(reach within 600 s)": A.fmt_ci(r, "reach", pct=True), "_m": r["reach"], "_lo": r["reach_lo"], "_hi": r["reach_hi"]})
    arr = pd.DataFrame(arr)
    md.append(A.md_table(arr, ["dist", "H1 at designation", "n", "events", "tickers", "P(reach within 600 s)"]))
    # ---------------------------------------------------------------- C-bins
    md.append("\n## C-bins. Break share among resolved contacts (BREAK held or failed / (BREAK + REJECT)) and stall share, by tercile of each pre-named condition (ask levels, primary sample; terciles from this sample). Occupied levels with H1 >= 0.5 shown beside all levels.\n")
    cb = []
    for nm, col in (("approach speed (30 s, u, signed toward the level)", "approach30_u"), ("trade intensity ratio (10 s vs 300 s pace)", "tir"), ("bid support (Nasdaq bid $ within 1% / 60 s $)", "support_x"),
                    ("depth beyond the level (ask $ in (P, P e^u] / 60 s $)", "beyond_x"), ("design distance d/u", "d_u"), ("resting ask USD between the touch and the level at designation / 60 s USD", "path_x_g"), ("spread at contact (bp)", "spread_c_bp"), ("activity (60 s $ vs prior 15 min)", "act_rel")):
        for subn, dd in (("all levels", P), ("H1 >= 0.5", P[P.H1 >= 0.5])):
            v = dd[col]
            if v.notna().sum() < 60:
                continue
            q3 = v.quantile([1 / 3, 2 / 3]).values
            b = np.where(v.isna(), "nan", np.where(v <= q3[0], "T1 low", np.where(v <= q3[1], "T2", "T3 high")))
            cc = dd.cls.values
            res_ = np.isin(cc, (0, 1, 2))
            vals_b = {"break_share": np.where(res_, np.isin(cc, (0, 1)).astype(float), np.nan), "stall": (cc == 3).astype(float)}
            t = A.cl_means(dd, b.astype(object), vals_b, ["T1 low", "T2", "T3 high"])
            for _, rr in t.iterrows():
                cb.append({"condition": nm, "sample": subn, "tercile": rr["bin"], "edges": f"<= {q3[0]:.3g} | <= {q3[1]:.3g}", "n": rr["n"], "tickers": rr["n_tickers"],
                           "break share of resolved": A.fmt_ci(rr, "break_share", pct=True), "stall share": A.fmt_ci(rr, "stall", pct=True)})
    md.append(A.md_table(pd.DataFrame(cb), ["condition", "sample", "tercile", "edges", "n", "tickers", "break share of resolved", "stall share"]))
    # absorption
    occ = P[P.S_c_05 > 0]
    ab = []
    for g, dd in (("heavy H1>=1", occ[occ.H1 >= 1.0]), ("light 0<H1<1", occ[occ.H1 < 1.0])):
        if len(dd) == 0:
            continue
        ab.append({"group": g, "n": len(dd), "tickers": dd.ticker.nunique(), "any Nasdaq print at P within 10 s": f"{(dd.nvol_c10 > 0).mean() * 100:.1f}%", "within 60 s": f"{(dd.nvol_c60 > 0).mean() * 100:.1f}%",
                   "Nasdaq shares at P in 60 s >= half of resting": f"{(dd.nvol_c60 >= 0.5 * dd.S_c_05).mean() * 100:.1f}%", "size cut to < half by cancels/moves (no print) within +/-10 s": f"{(((dd.dec_w - dd.nvol_w).clip(lower=0)) >= 0.5 * dd.S_c_05).mean() * 100:.1f}%"})
    md.append("\n### B-absorb. Does contact execute against the level on Nasdaq, or does the size leave without prints? (occupied ask levels, primary sample; Nasdaq prints at the exact price; 'cut without print' = decrease of the level's size in +/-10 s around contact minus Nasdaq print shares at that price in the same window)\n" + A.md_table(pd.DataFrame(ab), list(ab[0].keys())) if ab else "")
    pa = ask[np.isfinite(ask.path_x_g)].copy()
    pa["pbin"] = pd.cut(pa.path_x_g, [-1e-9, 0.0, 0.1, 0.5, 2.0, np.inf], labels=["none", "(0,.1]", "(.1,.5]", "(.5,2]", ">2"]).astype(object)
    arr2 = []
    for db in ("0.5-1u", "1-2u", "2-3u"):
        d = pa[pa.dbin == db]
        t = A.cl_means(d, d.pbin.values.astype(object), {"reach": d.contact.astype(float).values}, ["none", "(0,.1]", "(.1,.5]", "(.5,2]", ">2"])
        for _, rr in t[t.n > 0].iterrows():
            arr2.append({"design distance": db, "resting USD between touch and level / 60 s USD": rr["bin"], "n": rr["n"], "events": rr["n_events"], "tickers": rr["n_tickers"], "P(reach within 600 s)": A.fmt_ci(rr, "reach", pct=True)})
    md.append("\n### B-path. The resting ask size lying between the touch and the level at designation: does a thin path make the level easier to reach? (all samples, ask side)\n" + A.md_table(pd.DataFrame(arr2), list(arr2[0].keys())))
    # ---------------------------------------------------------------- C. conditioning
    md.append("\n## C. What goes with break vs reject? (descriptive logistic, pre-named terms; resolved ask contacts, BREAK (held or failed) = 1, REJECT = 0; stall excluded)\n")
    try:
        C = _logit(P, md, res)
    except Exception as ex:  # noqa: BLE001
        md.append(f"logistic failed: {ex!r}\n")
    # ---------------------------------------------------------------- charts
    _charts(tag, P, ask, sweep, perm, real, plc, arr, cap, res)
    out = ART / f"tables_{tag}.md"
    out.write_text("\n".join(md), encoding="utf-8")
    (ART / f"tables_{tag}.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    print("wrote", out)


CFG_SWEEP = L.CFG["heaviness"]["H1"]["sweep"]


def _logit(P, md, res):
    from sklearn.linear_model import LogisticRegression
    d = P[np.isin(P.cls, (0, 1, 2))].copy()
    d["y"] = np.isin(d.cls, (0, 1)).astype(int)
    X = pd.DataFrame({"log1p_H1": np.log1p(np.minimum(d.H1.values, 1e3)), "orders>=3": (d.N_c >= 3).astype(float), "round": d["round"].astype(float),
                      "at_or_above_day_high": d.above_hod.fillna(False).astype(float), "approach30_u": d.approach30_u, "log_tir": np.log(d.tir.clip(lower=1e-3)),
                      "log1p_support_x": np.log1p(d.support_x.clip(lower=0)), "log1p_beyond_x": np.log1p(d.beyond_x.clip(lower=0)), "d_u": d.d_u,
                      "phase_open": (d.phase_c == "open").astype(float), "phase_pre": (d.phase_c == "pre").astype(float),
                      "bucket_lt1": (d.bucket == "lt1").astype(float), "bucket_1to3": (d.bucket == "1to3").astype(float), "bucket_10to50": (d.bucket == "10to50").astype(float), "bucket_ge50": (d.bucket == "ge50").astype(float)})
    ok = np.isfinite(X.values).all(1)
    X, y, tk = X[ok], d.y.values[ok], d.ticker.values[ok]
    cont = ["log1p_H1", "approach30_u", "log_tir", "log1p_support_x", "log1p_beyond_x", "d_u"]
    mu, sd = X[cont].mean(), X[cont].std().replace(0, 1)
    Xs = X.copy()
    Xs[cont] = (X[cont] - mu) / sd

    def fit(idx):
        m = LogisticRegression(penalty=None, max_iter=300)
        m.fit(Xs.values[idx], y[idx])
        return m.coef_[0]

    allidx = np.arange(len(y))
    b0 = fit(allidx)
    ut = np.unique(tk)
    rng = np.random.default_rng(A.SEED)
    byt = {t: np.flatnonzero(tk == t) for t in ut}
    boots = []
    for _ in range(200):
        pick = rng.choice(ut, len(ut), replace=True)
        idx = np.concatenate([byt[t] for t in pick])
        try:
            boots.append(fit(idx))
        except Exception:  # noqa: BLE001
            continue
    boots = np.array(boots)
    lo, hi = np.percentile(boots, 2.5, axis=0), np.percentile(boots, 97.5, axis=0)
    tab = pd.DataFrame({"term": X.columns, "coef (per sd for continuous)": [f"{b:.3f}" for b in b0], "95% ticker-clustered": [f"[{l:.3f}, {h:.3f}]" for l, h in zip(lo, hi)]})
    md.append(f"n = {len(y)} resolved contacts (break share {y.mean() * 100:.1f}%), {len(ut)} tickers; rows with a missing term dropped ({int((~ok).sum())}). Baselines: phase mid, bucket 3-10. Descriptive: no selection of terms, no out-of-sample claim.\n\n" +
              A.md_table(tab, ["term", "coef (per sd for continuous)", "95% ticker-clustered"]))
    res["logit"] = {"n": int(len(y)), "terms": list(X.columns), "coef": list(map(float, b0)), "lo": list(map(float, lo)), "hi": list(map(float, hi))}


def _charts(tag, P, ask, sweep, perm, real, plc, arr, cap, res):
    P = P.copy()
    P["H1_bin"] = P.H1_bin.astype(object)
    labs = [b for b in A.H1_LABELS if (P.H1_bin == b).any()]
    n_ = {b: int((P.H1_bin == b).sum()) for b in labs}
    xl = [f"{b}<br>n={n_[b]}" for b in labs]
    # 01 class shares
    t = A.outcome_by_bin(ask, "H1_bin", A.H1_LABELS)
    t = t[t.n > 0]
    f = go.Figure()
    for k, nm in (("p_held", "BREAK_HELD"), ("p_failed", "BREAK_FAILED"), ("p_reject", "REJECT"), ("p_stall", "STALL")):
        f.add_bar(x=[f"{r['bin']}<br>n={r['n']}" for _, r in t.iterrows()], y=t[k], name=nm, marker_color=COL[nm.split('_')[-1].lower() if nm != "BREAK_HELD" else "held"] if False else {"p_held": COL["held"], "p_failed": COL["failed"], "p_reject": COL["reject"], "p_stall": COL["stall"]}[k])
    for k, nm, sym in (("p_held", "held 95% CI", "line-ns-open"), ("p_reject", "reject 95% CI", "line-ns-open")):
        base = t["p_held"] if k == "p_held" else t["p_held"] + t["p_failed"] + t["p_reject"]
        f.add_trace(go.Scatter(x=[f"{r['bin']}<br>n={r['n']}" for _, r in t.iterrows()], y=base, mode="markers", marker_symbol="line-ew-open", marker_size=1, showlegend=False,
                               error_y=dict(type="data", symmetric=False, array=(t[k + "_hi"] - t[k]).values, arrayminus=(t[k] - t[k + "_lo"]).values, thickness=1.4, color="#222"), hoverinfo="skip"))
    f.update_layout(barmode="stack", title="01 Resolution mix by resting- USD heaviness at the level (ask levels, contact + 0.5 s state)", xaxis_title="H1 = resting  USD at the level / traded  USD in the prior 60 s (n samples per bin)", yaxis_title="share of contacts")
    write(f, tag, "01_class_shares_by_H1", cap + " Whiskers: 95% ticker-clustered interval of the held share (top of held+failed stack not shown separately) and the reject share. Samples overlap in time; n is samples, not independent trades.")
    # 02 cross return distributions
    f = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.05, subplot_titles=("10 s", "60 s", "300 s"))
    oov = {}
    for i, h in enumerate(("yx10_bp", "yx60_bp", "yx300_bp"), 1):
        for b in labs:
            d = P[P.H1_bin == b][h].dropna()
            f.add_trace(go.Box(y=d, name=f"{b}<br>n={len(d)}", boxpoints="outliers", marker_color=COL["heavy"] if b not in ("empty",) else COL["empty"], showlegend=False, boxmean=True), row=i, col=1)
        lim = {1: 400, 2: 600, 3: 1500}[i]
        f.update_yaxes(range=[-lim, lim], row=i, col=i - i + 1, title_text="bp")
        oov[h] = int((P[h].abs() > lim).sum())
        f.add_hline(y=-71, line_dash="dot", line_color="#555", row=i, col=1)
    f.update_layout(height=900, title="02 Forward cross return after contact (buy ask at contact + 1 s, sell bid after h), by H1 bin (ask levels)")
    write(f, tag, "02_cross_return_by_H1", cap + f" Return already crosses the quoted spread both ways; dotted line = -71 bp (stack of record, for scale only). Axes open on a zoomed range; every point is in the figure (double-click autoranges). Out-of-view counts: 10 s {oov['yx10_bp']}, 60 s {oov['yx60_bp']}, 300 s {oov['yx300_bp']}.")
    # 03 event-time paths
    offs = list(L.PATH_OFFS)
    f = go.Figure()
    for g, nm in (("empty", "empty"), ("light", "light 0<H1<1"), ("heavy", "heavy H1>=1")):
        d = P[P.grp == g] if "grp" in P else P[grp(P) == g]
        if len(d) == 0:
            continue
        cols = [f"path{o:+d}" for o in offs]
        M = d[cols].values
        q = np.nanpercentile(M, [5, 25, 50, 75, 95], axis=0)
        f.add_trace(go.Scatter(x=offs, y=q[2], mode="markers+lines", line=dict(width=1, dash="dot"), marker=dict(size=7), name=f"{nm} (n={len(d)}, tickers={d.ticker.nunique()})", marker_color=COL[g],
                               error_y=dict(type="data", symmetric=False, array=q[3] - q[2], arrayminus=q[2] - q[1], thickness=1.5, color=COL[g])))
        f.add_trace(go.Scatter(x=offs, y=q[4], mode="markers", marker=dict(symbol="triangle-up", size=5, color=COL[g]), showlegend=False, name=f"{nm} 95th"))
        f.add_trace(go.Scatter(x=offs, y=q[0], mode="markers", marker=dict(symbol="triangle-down", size=5, color=COL[g]), showlegend=False, name=f"{nm} 5th"))
    f.update_layout(title="03 Event time around contact: signed log mid minus its contact value, in vol units u (ask levels)", xaxis_title="seconds from contact (0 = first lattice second with best ask >= level)", yaxis_title="signed log mid change / u (up = through the level)")
    write(f, tag, "03_event_time_paths", cap + " Markers are medians at the sampled offsets with IQR bars; triangles are 5th / 95th percentiles; the line joins the sampled offsets only (no smoothing). Negative offsets show the approach.")
    # 04 sweep
    f = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.06, subplot_titles=("held share minus empty", "reject share minus empty", "cross return 60 s minus empty (bp)"))
    xs = [f"{s['tau']}<br>n={s['n_heavy']}" for s in sweep]
    for i, k in enumerate(("p_held", "p_reject", "yx60_bp"), 1):
        y = [s[k][0] for s in sweep]
        f.add_trace(go.Scatter(x=xs, y=y, mode="markers+lines", marker_color=COL["heavy"], showlegend=False, error_y=dict(type="data", symmetric=False, array=[s[k][2] - s[k][0] for s in sweep], arrayminus=[s[k][0] - s[k][1] for s in sweep])), row=i, col=1)
        f.add_hline(y=0, line_dash="dot", line_color="#555", row=i, col=1)
    f.update_layout(height=900, title="04 Null-parameter sweep: heavy threshold tau on H1 (matched within strata, ask levels)", xaxis3_title="tau (n heavy samples)")
    write(f, tag, "04_threshold_sweep", cap + " Heavy samples are nested (tau up = subset), so points are dependent. Matched = within phase x price bucket x design-distance strata, weights = heavy counts; 95% ticker-clustered bootstrap (400 reps).")
    # 05 permutation null
    f = make_subplots(rows=1, cols=2, subplot_titles=("held share: permuted vs observed", "cross return 60 s (bp)"))
    for i, k in enumerate(("p_held", "yx60_bp"), 1):
        arrp = perm[k]["perm"]
        f.add_trace(go.Histogram(x=arrp, nbinsx=40, marker_color=COL["empty"], showlegend=False), row=1, col=i)
        f.add_vline(x=perm[k]["obs"], line_color=COL["heavy"], line_width=3, row=1, col=i)
    f.update_layout(title="05 Blindness: heavy-minus-empty difference with heaviness permuted within strata (500 permutations); observed = vertical line")
    write(f, tag, "05_permutation_null", cap + f" n heavy = {real['n_heavy']}, n empty = {real['n_empty']} samples (dependent). Strata as in 04.")
    # 06 size trajectory: what happens to the level's size around contact (categories, so a size of zero is drawable)
    pc = P[P.S_c_05 > 0]
    n_l, n_h = int((grp(pc) == "light").sum()), int((grp(pc) == "heavy").sum())
    f = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.08, subplot_titles=(f"light 0<H1<1 (n={n_l} samples)", f"heavy H1>=1 (n={n_h} samples)"))
    offs6 = (-30, -10, -2, 2, 10, 60)
    cats = (("size gone (0)", COL["empty"], lambda r_: r_ <= 0), ("under half of S_c", COL["light"], lambda r_: (r_ > 0) & (r_ < 0.5)), ("half to 1.0 x S_c", COL["stall"], lambda r_: (r_ >= 0.5) & (r_ <= 1.0)), ("larger than S_c", COL["held"], lambda r_: r_ > 1.0))
    for i, (g, nm) in enumerate((("light", "light"), ("heavy", "heavy")), 1):
        d = pc[grp(pc) == g]
        if len(d) == 0:
            continue
        for cn, cc, fn in cats:
            f.add_bar(x=[f"{o:+d} s" for o in offs6], y=[float(fn((d[f"S_t{o:+d}"] / d.S_c_05).values).mean()) for o in offs6], name=cn, marker_color=cc, showlegend=(i == 1), row=i, col=1)
    f.update_layout(barmode="stack", height=800, title="06 What happens to the level's resting size around contact (S(t) relative to its size 0.5 s before contact; occupied ask levels)")
    f.update_yaxes(title_text="share of levels", row=1, col=1)
    f.update_yaxes(title_text="share of levels", row=2, col=1)
    write(f, tag, "06_level_size_trajectory", cap + " Replaces a log-axis box plot, which cannot draw levels whose size is zero. Offsets before contact show how the level changed on the way in (relative to S_c).")
    # 07 arrival
    f = go.Figure()
    cmap = {"0.5-1u": "#0072B2", "1-2u": "#E69F00", "2-3u": "#D55E00"}
    for db, d in arr.groupby("dist"):
        f.add_trace(go.Scatter(x=[f"{r['H1 at designation']}" for _, r in d.iterrows()], y=d._m, mode="markers", marker_color=cmap[db], name=f"design distance {db}", text=[f"n={r['n']}" for _, r in d.iterrows()],
                               error_y=dict(type="data", symmetric=False, array=(d._hi - d._m).values, arrayminus=(d._m - d._lo).values)))
    f.update_layout(title="07 Chance the price reaches an ask level within 600 s, by the level's heaviness at designation", xaxis_title="H1 at designation (S_g USD / traded  USD, 60 s)", yaxis_title="P(contact within 600 s)")
    write(f, tag, "07_arrival_rate", cap + " All sampled ask levels (peaks and random). Hover shows n per point; per-point n is in the report table. Intervals ticker-clustered.")
    # 08 controls forest
    ks = ["p_held", "p_reject", "p_stall", "yx10_bp", "yx60_bp", "yx300_bp", "t_res_s"]
    f = make_subplots(rows=1, cols=len(ks), subplot_titles=ks, horizontal_spacing=0.05)
    for i, k in enumerate(ks, 1):
        for nm, rr, c, yy in (("real heaviness", real, COL["heavy"], 1.0), ("placebo: heaviness of the same level 900 s earlier", plc, COL["empty"], 0.0)):
            f.add_trace(go.Scatter(x=[rr[k][0]], y=[yy], mode="markers", marker_color=c, showlegend=(i == 1), name=nm, error_x=dict(type="data", symmetric=False, array=[rr[k][2] - rr[k][0]], arrayminus=[rr[k][0] - rr[k][1]])), row=1, col=i)
        f.add_vline(x=0, line_dash="dot", line_color="#555", row=1, col=i)
        f.update_yaxes(range=[-0.6, 1.6], showticklabels=False, row=1, col=i)
    f.update_layout(title="08 Heavy minus empty: real heaviness vs the same level's heaviness 900 s earlier (matched within strata)", height=460, legend=dict(orientation="h", y=1.18, x=0))
    write(f, tag, "08_controls_forest", cap + f" n heavy {real['n_heavy']} / empty {real['n_empty']} (real); {plc['n_heavy']} / {plc['n_empty']} (placebo). Points are differences (share, bp or s); bars are 95% ticker-clustered intervals; dotted line = no difference.")


if __name__ == "__main__":
    tag, sl = sys.argv[1], sys.argv[2].split(",")
    sub = sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] != "all" else None
    if "S3" in sl and os.environ.get("LC_ALLOW_2024") != "1":
        raise SystemExit("S3 = 2024: LC_ALLOW_2024=1 for the single frozen read")
    run(tag, sl, sub)
