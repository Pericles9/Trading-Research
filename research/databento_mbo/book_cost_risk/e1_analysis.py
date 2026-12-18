"""E1 analysis: out-of-sample change in R2 / MAE from adding the candidate book terms to the baseline, per the plan in results/databento_mbo/book_cost_risk/e1_PLAN.md.

    PYTHONPATH=E:/Trading Research python -m research.databento_mbo.book_cost_risk.e1_analysis
Reads only the per-event caches built by e1_build (2020-2023). Writes tables to results/databento_mbo/book_cost_risk/e1_artifacts/.
"""
from __future__ import annotations

import json
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
sys.dont_write_bytecode = True
ROOT = Path("E:/Trading Research")
OUT = ROOT / "results/databento_mbo/book_cost_risk/e1_artifacts"
CACHE = OUT / "cache"
SEED = 20261216
REPS = 4000
HS = (10, 60)
BASE = ["spread", "sigmin", "logflow", "nas_share", "tod", "tod2"]
CAND = ["aged_near", "young_near", "n_near", "add30", "can30"]
FLOWC = ["add30", "can30"]
POS = ["lndepth2"]
TESTS = [("chalf", 10), ("chalf", 60), ("w5k", 10), ("w5k", 60), ("w20k", 10), ("w20k", 60)]
TNAME = {"chalf": "C_half", "w5k": "C_walk5k", "w20k": "C_walk20k"}


# ------------------------------------------------------------------------------------------------------------------ data
def load() -> pd.DataFrame:
    from research.databento_mbo.book_cost_risk.e1_build import events
    ev = events()
    parts = []
    for e in ev:
        p = CACHE / f'{e["ticker"]}_{e["date"]}.npz'
        if not p.is_file():
            continue
        z = np.load(p)
        d = pd.DataFrame({k: z[k] for k in z.files})
        d["li"] = np.arange(len(d))
        d["ev"] = f'{e["ticker"]}_{e["date"]}'; d["ticker"] = e["ticker"]; d["date"] = e["date"]; d["first_seen"] = e["first_seen"]; d["slice"] = e["slice"]
        parts.append(d)
    D = pd.concat(parts, ignore_index=True)
    assert D["date"].max() < "2024-01-01"
    for c in D.columns:
        if D[c].dtype == np.float64 and c not in ("u",):
            D[c] = D[c].astype(np.float64)
    D["phase"] = np.where(D["u"] < 21600, "open", np.where(D["u"] < 39600, "mid", "late"))
    return D


def add_placebos(D: pd.DataFrame) -> pd.DataFrame:
    """pl_* : candidate terms of the same ticker's OTHER event-day in the same slice (cyclic derangement over that ticker's days, same lattice index; NaN if none).
    px_* : candidate terms of another ticker's event-day (seeded cyclic derangement over all event-days of the slice, same lattice index)."""
    D = D.sort_values(["ev", "li"], kind="stable").reset_index(drop=True)
    cols = CAND + POS
    evs = D.drop_duplicates("ev")[["ev", "ticker", "slice"]].reset_index(drop=True)
    L = D.groupby("ev").size()
    assert L.nunique() == 1, L.value_counts().head()
    nL = int(L.iloc[0])
    arr = {c: D[c].to_numpy().reshape(len(evs), nL) for c in cols}
    rng = np.random.default_rng(SEED)
    same = np.full(len(evs), -1); cross = np.full(len(evs), -1)
    for sl in ("develop", "check"):
        idx = np.flatnonzero(evs["slice"].to_numpy() == sl)
        for tk, g in evs.iloc[idx].groupby("ticker"):
            g = g.index.to_numpy()
            if len(g) >= 2:
                o = rng.permutation(g)
                for i in range(len(o)):
                    same[o[i]] = o[(i + 1) % len(o)]
        o = rng.permutation(idx)
        for i in range(len(o)):
            cross[o[i]] = o[(i + 1) % len(o)]
        # a cross-ticker partner must be a different ticker: re-pair collisions by shifting
        for i in range(len(o)):
            if evs["ticker"].iloc[o[i]] == evs["ticker"].iloc[o[(i + 1) % len(o)]]:
                cross[o[i]] = o[(i + 2) % len(o)]
    for pref, mp in (("pl_", same), ("px_", cross)):
        for c in cols:
            a = np.where((mp >= 0)[:, None], arr[c][np.maximum(mp, 0)], np.nan)
            D[pref + c] = a.reshape(-1)
    D["has_pl"] = np.repeat(same >= 0, nL)
    return D


# ------------------------------------------------------------------------------------------------------------------ models
def fit_predict(Xtr, ytr, Xte):
    mu = Xtr.mean(0); sd = Xtr.std(0); sd[sd == 0] = 1.0
    A = np.column_stack([np.ones(len(Xtr)), (Xtr - mu) / sd])
    beta, *_ = np.linalg.lstsq(A, ytr, rcond=None)
    return np.column_stack([np.ones(len(Xte)), (Xte - mu) / sd]) @ beta


def fold_ids(tickers_dev):
    u = np.array(sorted(set(tickers_dev)))
    rng = np.random.default_rng(SEED)
    p = rng.permutation(len(u))
    m = {u[p[i]]: i % 5 for i in range(len(u))}
    return m


def oof(dev: pd.DataFrame, y: np.ndarray, cols: list, fmap: dict):
    X = dev[cols].to_numpy(); f = dev["ticker"].map(fmap).to_numpy()
    pr = np.full(len(dev), np.nan)
    for k in range(5):
        te = f == k
        if te.any() and (~te).any():
            pr[te] = fit_predict(X[~te], y[~te], X[te])
    return pr


def cluster_stats(y, pb, pf, tick, reps=REPS, seed=SEED, boot=True):
    """dR2 = (SSE_B - SSE_F) / SST, dMAE = MAE_B - MAE_F with a ticker-cluster bootstrap; one-sided p for 'dR2 > 0' = (1 + #{boot <= 0}) / (reps + 1)."""
    ok = np.isfinite(y) & np.isfinite(pb) & np.isfinite(pf)
    y, pb, pf, tick = y[ok], pb[ok], pf[ok], tick[ok]
    n = len(y)
    if n == 0:
        return {}
    tc, tu = pd.factorize(tick, sort=True); T = len(tu)
    M = np.zeros((T, 7))
    for j, v in enumerate((np.ones(n), y, y * y, (y - pb) ** 2, (y - pf) ** 2, np.abs(y - pb), np.abs(y - pf))):
        np.add.at(M[:, j], tc, v)
    def stat(c):
        s = c @ M
        sst = s[2] - s[1] ** 2 / s[0]
        return np.array([1 - s[3] / sst, 1 - s[4] / sst, (s[3] - s[4]) / sst, s[5] / s[0], s[6] / s[0], (s[5] - s[6]) / s[0]])
    full = stat(np.ones(T))
    out = dict(n=int(n), tickers=int(T), r2_base=full[0], r2_full=full[1], dr2=full[2], mae_base=full[3], mae_full=full[4], dmae=full[5])
    if boot and T >= 5:
        rng = np.random.default_rng(seed)
        cnt = rng.multinomial(T, np.ones(T) / T, size=reps).astype(np.float64)
        s = cnt @ M
        sst = s[:, 2] - s[:, 1] ** 2 / s[:, 0]
        d = (s[:, 3] - s[:, 4]) / sst
        dm = (s[:, 5] - s[:, 6]) / s[:, 0]
        out.update(dr2_lo=np.percentile(d, 2.5), dr2_hi=np.percentile(d, 97.5), dmae_lo=np.percentile(dm, 2.5), dmae_hi=np.percentile(dm, 97.5),
                   p_one_sided=(1 + np.sum(d <= 0)) / (reps + 1))
    return out


def ols_coefs(dev, y, cols, reps=300):
    from research.databento_mbo.resting_orders import stats as ST
    X = dev[cols].to_numpy(); mu = X.mean(0); sd = X.std(0); sd[sd == 0] = 1.0
    A = np.column_stack([np.ones(len(X)), (X - mu) / sd])
    rows = []
    for j, c in enumerate(cols):
        r = ST.ols_boot(A, y, dev["ticker"].to_numpy(), j + 1, reps=reps, seed=SEED)
        rows.append(dict(term=c, coef_per_sd=r["coef"], lo=r["lo"], hi=r["hi"], n=r["n"], tickers=r["tickers"]))
    return rows


def evaluate(D, mask, ycol, cols_b, cols_f, tag, keep_pred=False, wins=False, fmap=None):
    """One model comparison on rows `mask`: out-of-fold on develop, fitted-on-develop on check. Returns list of stat rows (slice x subset) and the predictions."""
    d = D[mask]
    y = d[ycol].to_numpy().astype(np.float64)
    dev = (d["slice"] == "develop").to_numpy(); chk = ~dev
    if wins:
        lo, hi = np.percentile(y[dev], [1, 99]); y = np.clip(y, lo, hi)
    dd = d[dev]; dc = d[chk]
    yd, yc = y[dev], y[chk]
    pbd = oof(dd, yd, cols_b, fmap); pfd = oof(dd, yd, cols_f, fmap)
    pbc = fit_predict(dd[cols_b].to_numpy(), yd, dc[cols_b].to_numpy()); pfc = fit_predict(dd[cols_f].to_numpy(), yd, dc[cols_f].to_numpy())
    fsd = dd["first_seen"].to_numpy(); fsc = dc["first_seen"].to_numpy()
    rows = []
    for name, yy, a, b, tk, sel in (("develop_oof", yd, pbd, pfd, dd["ticker"].to_numpy(), np.ones(len(dd), bool)),
                                    ("develop_oof_first_seen", yd, pbd, pfd, dd["ticker"].to_numpy(), fsd),
                                    ("check_2023", yc, pbc, pfc, dc["ticker"].to_numpy(), np.ones(len(dc), bool)),
                                    ("check_2023_first_seen", yc, pbc, pfc, dc["ticker"].to_numpy(), fsc)):
        r = cluster_stats(yy[sel], a[sel], b[sel], tk[sel])
        r.update(tag=tag, slice=name)
        rows.append(r)
    pred = None
    if keep_pred:
        pred = dict(dev=pd.DataFrame(dict(ev=dd["ev"].to_numpy(), ticker=dd["ticker"].to_numpy(), u=dd["u"].to_numpy(), y=yd, pb=pbd, pf=pfd, first_seen=fsd, phase=dd["phase"].to_numpy(), spread=dd["spread"].to_numpy())),
                    chk=pd.DataFrame(dict(ev=dc["ev"].to_numpy(), ticker=dc["ticker"].to_numpy(), u=dc["u"].to_numpy(), y=yc, pb=pbc, pf=pfc, first_seen=fsc, phase=dc["phase"].to_numpy(), spread=dc["spread"].to_numpy())))
    return rows, pred


def main():
    t0 = time.time()
    D = load()
    D = add_placebos(D)
    fmap = fold_ids(D.loc[D["slice"] == "develop", "ticker"])
    OUT.mkdir(parents=True, exist_ok=True)
    allrows, funnel, coefs, preds = [], [], [], {}
    # ---- gating funnel (by slice and h)
    for sl in ("develop", "check"):
        s = D[D["slice"] == sl]
        for h in HS:
            g1 = s["g1"] == 1; g2 = s[f"g2_{h}"] == 1
            funnel.append(dict(slice=sl, h=h, lattice_rows=len(s), event_days=s["ev"].nunique(), tickers=s["ticker"].nunique(), fail_g1=int((~g1).sum()),
                               pass_g1=int(g1.sum()), fail_g2_among_g1=int((g1 & ~g2).sum()), pass_g1_g2=int((g1 & g2).sum()),
                               chalf_finite=int((g1 & g2 & s[f"chalf{h}"].notna()).sum()), w5k_finite=int((g1 & g2 & s[f"w5k{h}"].notna()).sum()),
                               w20k_finite=int((g1 & g2 & s[f"w20k{h}"].notna()).sum()), w5k_blank=int((g1 & g2 & s[f"w5k{h}"].isna()).sum()), w20k_blank=int((g1 & g2 & s[f"w20k{h}"].isna()).sum()),
                               g1_only_chalf=int((g1 & s[f"chalf{h}"].notna()).sum()),
                               pass_g1_g2_event_days=int(s.loc[g1 & g2, "ev"].nunique()), pass_g1_g2_tickers=int(s.loc[g1 & g2, "ticker"].nunique()),
                               pass_g1_g2_first_seen_tickers=int(s.loc[g1 & g2 & s["first_seen"], "ticker"].nunique())))
    pd.DataFrame(funnel).to_csv(OUT / "e1_gating_funnel.csv", index=False)
    # ---- outcome distributions (descriptive, gated rows)
    dist = []
    for oc, h in TESTS:
        ycol = f"{oc}{h}"
        m = (D["g1"] == 1) & (D[f"g2_{h}"] == 1) & D[ycol].notna()
        for sl in ("develop", "check"):
            y = D.loc[m & (D["slice"] == sl), ycol]
            q = y.quantile([.01, .1, .25, .5, .75, .9, .99])
            dist.append(dict(test=f"{TNAME[oc]}_h{h}", slice=sl, n=int(len(y)), mean=y.mean(), sd=y.std(), **{f"q{int(p*100):02d}": v for p, v in q.items()}))
    pd.DataFrame(dist).to_csv(OUT / "e1_outcome_distribution.csv", index=False)
    # ---- the 6 declared tests + secondaries
    for oc, h in TESTS:
        ycol = f"{oc}{h}"; tn = f"{TNAME[oc]}_h{h}"
        m = ((D["g1"] == 1) & (D[f"g2_{h}"] == 1) & D[ycol].notna()).to_numpy()
        rows, pred = evaluate(D, m, ycol, BASE, BASE + CAND, f"{tn}|primary", keep_pred=True, fmap=fmap)
        allrows += rows; preds[tn] = pred
        d = D[m]; dev = d[d["slice"] == "develop"]
        for r in ols_coefs(dev, dev[ycol].to_numpy(), BASE + CAND):
            coefs.append(dict(test=tn, **r))
        # secondary a: winsorised outcome
        rows, _ = evaluate(D, m, ycol, BASE, BASE + CAND, f"{tn}|sec_winsorised_1_99", wins=True, fmap=fmap); allrows += rows
        # secondary b: C_half with G1 only
        if oc == "chalf":
            m1 = ((D["g1"] == 1) & D[ycol].notna()).to_numpy()
            rows, _ = evaluate(D, m1, ycol, BASE, BASE + CAND, f"{tn}|sec_G1_only", fmap=fmap); allrows += rows
        # tautology (ii): flows only for the walk tests
        if oc != "chalf":
            rows, _ = evaluate(D, m, ycol, BASE, BASE + FLOWC, f"{tn}|sec_flows_only", fmap=fmap); allrows += rows
        # positive control: baseline + raw total bid depth within 2%
        if oc != "chalf":
            rows, _ = evaluate(D, m, ycol, BASE, BASE + POS, f"{tn}|positive_control_lndepth2", fmap=fmap); allrows += rows
            for r in ols_coefs(dev, dev[ycol].to_numpy(), BASE + POS):
                if r["term"] == "lndepth2":
                    coefs.append(dict(test=tn + "|positive_control_model", **r))
        # negative controls: same-ticker other-day placebo (rows with a partner, real and placebo on the same rows), cross-ticker placebo (all rows)
        for pref, lab, extra in (("pl_", "negctl_same_ticker_other_day", (D["has_pl"]).to_numpy()), ("px_", "negctl_cross_ticker", np.ones(len(D), bool))):
            pc = [pref + c for c in CAND]
            mm = m & extra & D[pc].notna().all(axis=1).to_numpy()
            rows_r, _ = evaluate(D, mm, ycol, BASE, BASE + CAND, f"{tn}|{lab}|real_terms_same_rows", fmap=fmap)
            rows_p, _ = evaluate(D, mm, ycol, BASE, BASE + pc, f"{tn}|{lab}|placebo_terms", fmap=fmap)
            allrows += rows_r + rows_p
        print(tn, "done", round(time.time() - t0), "s", flush=True)
    pd.DataFrame(allrows).to_csv(OUT / "e1_results_all.csv", index=False)
    pd.DataFrame(coefs).to_csv(OUT / "e1_coefficients_develop.csv", index=False)
    for tn, p in preds.items():
        p["chk"].to_parquet(OUT / f"e1_pred_check_{tn}.parquet"); p["dev"].to_parquet(OUT / f"e1_pred_dev_{tn}.parquet")
    # ---- 2023 splits (descriptive): by phase and by spread tercile (terciles of the develop spread distribution among gated rows)
    sp = []
    for tn, p in preds.items():
        c = p["chk"]; dv = p["dev"]
        qs = np.percentile(dv["spread"], [33.3, 66.7])
        for lab, sel in (("phase=open", c["phase"] == "open"), ("phase=mid", c["phase"] == "mid"), ("phase=late", c["phase"] == "late"),
                         ("spread<=T1", c["spread"] <= qs[0]), ("T1<spread<=T2", (c["spread"] > qs[0]) & (c["spread"] <= qs[1])), ("spread>T2", c["spread"] > qs[1])):
            s = c[sel.to_numpy()]
            r = cluster_stats(s["y"].to_numpy(), s["pb"].to_numpy(), s["pf"].to_numpy(), s["ticker"].to_numpy())
            sp.append(dict(test=tn, subset=lab, spread_T1=qs[0], spread_T2=qs[1], **r))
    pd.DataFrame(sp).to_csv(OUT / "e1_check_2023_splits.csv", index=False)
    # ---- kernel fidelity over every built event-day (lattice rows)
    fid = []
    for a in ("bid1", "ask1", "bq1"):
        k, s = D[a + "_k"].to_numpy(), D[a + "_s"].to_numpy()
        both = np.isfinite(k) & np.isfinite(s)
        fid.append(dict(field=a, rows=len(D), nan_pattern_mismatch=int((np.isfinite(k) != np.isfinite(s)).sum()), value_mismatch=int((~np.isclose(k[both], s[both], rtol=1e-9, atol=1e-9)).sum()), compared=int(both.sum())))
    pd.DataFrame(fid).to_csv(OUT / "e1_kernel_fidelity.csv", index=False)
    json.dump(dict(events=int(D["ev"].nunique()), rows=int(len(D)), secs=round(time.time() - t0)), open(OUT / "e1_analysis_meta.json", "w"))
    print("done", round(time.time() - t0), "s")


if __name__ == "__main__":
    main()
