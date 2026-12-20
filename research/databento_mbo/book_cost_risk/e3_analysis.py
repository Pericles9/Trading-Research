"""E3 analysis: the 2 pre-registered tests (OOS change in R-squared and rank-correlation increment, ticker-blocked), controls, partial effects.
Plan: results/databento_mbo/book_cost_risk/e3_PLAN.md. OLS with the named terms only. Output: e3_artifacts/e3_results.json and e3_frame.parquet."""
import sys, json, time
import numpy as np, pandas as pd
from scipy.stats import rankdata
sys.path.insert(0, "E:/Trading Research")
from research.databento_mbo.book_cost_risk import e3_common as C

SEED = 20261216
B_BOOT = 2000
R_PLACEBO = 500
K_FOLDS = 5
BASE = ["b1", "b2", "b3"]
CAND = ["c1", "c2", "c3", "c4"]
OUTS = {"P_range5": "y_range", "P_opencost": "y_cost"}


def frame():
    f = pd.read_parquet(C.ART / "e3_features.parquet")
    f = f[f.status == "ok"].copy()
    rows = []
    for r in f.itertuples():
        o = C.load_json(C.CACHE_O / f"{r.ticker}_{r.date}.json")
        rows.append({k: o.get(k, np.nan) for k in ("P_range5", "P_opencost", "P_range5_tick")} | {"out_status": o["status"]})
    f = pd.concat([f.reset_index(drop=True), pd.DataFrame(rows)], axis=1)
    f["b1"] = np.log10(f.prev_usd.clip(lower=1.0)); f["b2"] = np.log10(1 + f.pm_usd); f["b3"] = np.log10(f.spread_bp.clip(lower=0.1))
    f["c1"] = np.log10(1 + f.near_usd); f["c2"] = f.near_aged_usd / f.near_usd; f["c3"] = np.log10(1 + f.near_n); f["c4"] = np.log10(1 + f.gap_bp.abs())
    f["y_range"] = np.log10(1 + f.P_range5); f["y_cost"] = np.log10(1 + f.P_opencost)
    return f


def fit(X, y):
    A = np.column_stack([np.ones(len(X)), X])
    beta, *_ = np.linalg.lstsq(A, y, rcond=None)
    return beta


def pred(beta, X):
    return np.column_stack([np.ones(len(X)), X]) @ beta


def assign_folds(tick, rng):
    u, cnt = np.unique(tick, return_counts=True)
    order = rng.permutation(len(u)); u, cnt = u[order], cnt[order]
    o2 = np.argsort(-cnt, kind="stable"); u, cnt = u[o2], cnt[o2]
    load = np.zeros(K_FOLDS); m = {}
    for t, c in zip(u, cnt):
        k = int(np.argmin(load)); m[t] = k; load[k] += c
    return np.array([m[t] for t in tick])


def oof(X1, X2, y, fold):
    """Out-of-fold predictions of the baseline (X1) and full (X2) models; bm = training-fold mean of y."""
    pB, pF, bm = np.zeros(len(y)), np.zeros(len(y)), np.zeros(len(y))
    for k in range(K_FOLDS):
        te = fold == k; tr = ~te
        if te.sum() == 0: continue
        pB[te] = pred(fit(X1[tr], y[tr]), X1[te]); pF[te] = pred(fit(X2[tr], y[tr]), X2[te]); bm[te] = y[tr].mean()
    return pB, pF, bm


def sums(y, pB, pF, bm, code, K):
    z = lambda v: np.bincount(code, weights=v, minlength=K)
    return dict(sseB=z((y - pB) ** 2), sseF=z((y - pF) ** 2), sst=z((y - bm) ** 2), aB=z(np.abs(y - pB)), aF=z(np.abs(y - pF)), n=z(np.ones(len(y))))


def spear_inc(y, pB, pF):
    ry = rankdata(y)
    c = lambda p: np.corrcoef(rankdata(p), ry)[0, 1]
    return c(pF) - c(pB), c(pB), c(pF)


def point(y, pB, pF, bm):
    sst = ((y - bm) ** 2).sum(); sB = ((y - pB) ** 2).sum(); sF = ((y - pF) ** 2).sum()
    d, rB, rF = spear_inc(y, pB, pF)
    return dict(n=int(len(y)), r2_base=1 - sB / sst, r2_full=1 - sF / sst, d_r2=(sB - sF) / sst, rho_base=rB, rho_full=rF, d_rho=d,
                mae_base=float(np.abs(y - pB).mean()), mae_full=float(np.abs(y - pF).mean()))


def boot_fixed(y, pB, pF, bm, tick, rng, B=B_BOOT, rank=True):
    """Ticker-clustered bootstrap with the predictions fixed (fit variability not included)."""
    u, code = np.unique(tick, return_inverse=True); K = len(u)
    s = sums(y, pB, pF, bm, code, K)
    idx = [np.where(code == k)[0] for k in range(K)]
    dr2, dmae, drho = np.zeros(B), np.zeros(B), np.zeros(B)
    for b in range(B):
        draw = rng.integers(0, K, K); w = np.bincount(draw, minlength=K)
        sst = (w * s["sst"]).sum()
        dr2[b] = ((w * s["sseB"]).sum() - (w * s["sseF"]).sum()) / sst
        dmae[b] = ((w * s["aF"]).sum() - (w * s["aB"]).sum()) / (w * s["n"]).sum()
        if rank:
            ii = np.concatenate([idx[k] for k in draw])
            drho[b] = spear_inc(y[ii], pB[ii], pF[ii])[0]
    return dr2, dmae, drho


def ci(a):
    a = a[np.isfinite(a)]
    return [float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5))]


def pval_le0(d):
    return float((1 + (d <= 0).sum()) / (len(d) + 1))


def boot_refit(Xd1, Xd2, yd, td, Xc1, Xc2, yc, tc, rng, B=B_BOOT):
    """2023 interval including fit variability: resample tickers of develop AND check, refit, evaluate with the training mean."""
    ud, cd = np.unique(td, return_inverse=True); uc, cc = np.unique(tc, return_inverse=True)
    idd = [np.where(cd == k)[0] for k in range(len(ud))]; idc = [np.where(cc == k)[0] for k in range(len(uc))]
    dr2, drho = np.zeros(B), np.zeros(B)
    for b in range(B):
        i = np.concatenate([idd[k] for k in rng.integers(0, len(ud), len(ud))]); j = np.concatenate([idc[k] for k in rng.integers(0, len(uc), len(uc))])
        bB = fit(Xd1[i], yd[i]); bF = fit(Xd2[i], yd[i]); m = yd[i].mean()
        pB = pred(bB, Xc1[j]); pF = pred(bF, Xc2[j]); yy = yc[j]
        sst = ((yy - m) ** 2).sum()
        dr2[b] = (((yy - pB) ** 2).sum() - ((yy - pF) ** 2).sum()) / sst
        drho[b] = spear_inc(yy, pB, pF)[0]
    return dr2, drho


def derange(tick, rng):
    n = len(tick)
    for _ in range(50):
        p = rng.permutation(n)
        for _ in range(20):
            bad = np.where(tick[p] == tick)[0]
            if len(bad) == 0: return p, 0
            for i in bad:
                j = rng.integers(0, n)
                if tick[p[j]] != tick[i] and tick[p[i]] != tick[j]:
                    p[i], p[j] = p[j], p[i]
        if (tick[p] == tick).sum() == 0: return p, 0
    return p, int((tick[p] == tick).sum())


def run_test(d, dv, ck, ycol, rng, label):
    """d: sample frame; dv / ck: develop and check rows. Returns the result dict of one outcome on one sample."""
    res = dict(label=label)
    y_d = dv[ycol].to_numpy(); y_c = ck[ycol].to_numpy()
    X1d, X2d = dv[BASE].to_numpy(), dv[BASE + CAND].to_numpy(); X1c, X2c = ck[BASE].to_numpy(), ck[BASE + CAND].to_numpy()
    td, tc = dv.ticker.to_numpy(), ck.ticker.to_numpy()
    fold = assign_folds(td, np.random.default_rng(SEED))
    pB, pF, bm = oof(X1d, X2d, y_d, fold)
    res["dev"] = point(y_d, pB, pF, bm); res["dev"]["tickers"] = int(len(np.unique(td)))
    dr2, dmae, drho = boot_fixed(y_d, pB, pF, bm, td, rng)
    res["dev"].update(d_r2_ci=ci(dr2), d_rho_ci=ci(drho), d_mae_ci=ci(dmae), p_le0=pval_le0(dr2), p_rho_le0=pval_le0(drho))
    fs = dv.first_seen.to_numpy()
    if fs.sum() >= 10:
        res["dev_fs"] = point(y_d[fs], pB[fs], pF[fs], bm[fs]); res["dev_fs"]["tickers"] = int(len(np.unique(td[fs])))
        a, _, c = boot_fixed(y_d[fs], pB[fs], pF[fs], bm[fs], td[fs], rng, rank=False); res["dev_fs"]["d_r2_ci"] = ci(a)
    # check slice: fit on all develop rows
    bB, bF = fit(X1d, y_d), fit(X2d, y_d)
    cB, cF = pred(bB, X1c), pred(bF, X2c); cm = np.full(len(y_c), y_d.mean())
    res["chk"] = point(y_c, cB, cF, cm); res["chk"]["tickers"] = int(len(np.unique(tc)))
    a, m_, r_ = boot_fixed(y_c, cB, cF, cm, tc, rng)
    res["chk"].update(d_r2_ci_testonly=ci(a), d_rho_ci_testonly=ci(r_), d_mae_ci_testonly=ci(m_), p_le0_testonly=pval_le0(a))
    a2, r2_ = boot_refit(X1d, X2d, y_d, td, X1c, X2c, y_c, tc, rng)
    res["chk"].update(d_r2_ci=ci(a2), d_rho_ci=ci(r2_), p_le0=pval_le0(a2))
    fc = ck.first_seen.to_numpy()
    if fc.sum() >= 10:
        res["chk_fs"] = point(y_c[fc], cB[fc], cF[fc], cm[fc]); res["chk_fs"]["tickers"] = int(len(np.unique(tc[fc])))
        a, _, _ = boot_fixed(y_c[fc], cB[fc], cF[fc], cm[fc], tc[fc], rng, rank=False); res["chk_fs"]["d_r2_ci_testonly"] = ci(a)
    else:
        res["chk_fs"] = dict(n=int(fc.sum()), note="fewer than 10 first-seen event-days: not evaluated")
    # raw-bp scale (registered scale): back-transformed predictions and a direct OLS
    raw = ck[ycol].map(lambda v: 10 ** v - 1).to_numpy(); rawd = dv[ycol].map(lambda v: 10 ** v - 1).to_numpy()
    bt = lambda p: np.clip(10 ** p - 1, 0, None)
    rb_oofB, rb_oofF = bt(pB), bt(pF)
    bmr = np.zeros(len(y_d))
    for k in range(K_FOLDS): bmr[fold == k] = rawd[fold != k].mean()
    res["raw_backtransformed_dev"] = point(rawd, rb_oofB, rb_oofF, bmr)
    res["raw_backtransformed_chk"] = point(raw, bt(cB), bt(cF), np.full(len(raw), rawd.mean()))
    pBd, pFd, bmd = oof(X1d, X2d, rawd, fold)
    res["raw_direct_dev"] = point(rawd, pBd, pFd, bmd)
    res["raw_direct_chk"] = point(raw, pred(fit(X1d, rawd), X1c), pred(fit(X2d, rawd), X2c), np.full(len(raw), rawd.mean()))
    a, m_, _ = boot_fixed(rawd, pBd, pFd, bmd, td, rng, rank=False); res["raw_direct_dev"].update(d_r2_ci=ci(a), d_mae_ci=ci(m_))
    # negative control: cross-day derangement of the candidate block
    pl_d, pl_c, nfail = [], [], 0
    rng2 = np.random.default_rng(SEED + 1)
    for r in range(R_PLACEBO):
        pd_, f1 = derange(td, rng2); pc_, f2 = derange(tc, rng2); nfail += f1 + f2
        X2dp = np.column_stack([X1d, X2d[:, 3:][pd_]]); X2cp = np.column_stack([X1c, X2c[:, 3:][pc_]])
        a, b_, c_ = oof(X1d, X2dp, y_d, fold); pl_d.append(point_d_r2(y_d, a, b_, c_))
        pl_c.append(point_d_r2(y_c, pred(fit(X1d, y_d), X1c), pred(fit(X2dp, y_d), X2cp), cm))
    pl_d, pl_c = np.array(pl_d), np.array(pl_c)
    res["placebo"] = dict(R=R_PLACEBO, n_same_ticker_pairs_left=int(nfail),
                          dev=dict(mean=float(pl_d.mean()), q025=float(np.percentile(pl_d, 2.5)), q975=float(np.percentile(pl_d, 97.5)), share_ge_real=float((pl_d >= res["dev"]["d_r2"]).mean())),
                          chk=dict(mean=float(pl_c.mean()), q025=float(np.percentile(pl_c, 2.5)), q975=float(np.percentile(pl_c, 97.5)), share_ge_real=float((pl_c >= res["chk"]["d_r2"]).mean())))
    res["_placebo_arrays"] = (pl_d, pl_c)
    # partial effects (descriptive): full-model coefficients per SD, develop slice, ticker bootstrap refit
    b = fit(X2d, y_d); sd = X2d.std(axis=0)
    ud, cd = np.unique(td, return_inverse=True); idd = [np.where(cd == k)[0] for k in range(len(ud))]
    bs = np.zeros((1000, X2d.shape[1]))
    for i in range(1000):
        ii = np.concatenate([idd[k] for k in rng.integers(0, len(ud), len(ud))]); bs[i] = fit(X2d[ii], y_d[ii])[1:] * sd
    names = BASE + CAND
    res["partial"] = {nm: dict(per_sd=float(b[1 + j] * sd[j]), ci=ci(bs[:, j]), sd=float(sd[j])) for j, nm in enumerate(names)}
    return res


def point_d_r2(y, pB, pF, bm):
    sst = ((y - bm) ** 2).sum()
    return (((y - pB) ** 2).sum() - ((y - pF) ** 2).sum()) / sst


def positive_control(dv, ck, rng):
    out = {}
    for nm, d in (("dev", dv), ("chk", ck)):
        x, y, t = d.b3.to_numpy(), d.y_cost.to_numpy(), d.ticker.to_numpy()
        rho = np.corrcoef(rankdata(x), rankdata(y))[0, 1]
        u, code = np.unique(t, return_inverse=True); idx = [np.where(code == k)[0] for k in range(len(u))]
        bs = []
        for _ in range(B_BOOT):
            ii = np.concatenate([idx[k] for k in rng.integers(0, len(u), len(u))]); bs.append(np.corrcoef(rankdata(x[ii]), rankdata(y[ii]))[0, 1])
        out[nm] = dict(n=int(len(x)), tickers=int(len(u)), spearman=float(rho), ci=ci(np.array(bs)))
    # OOS delta R2 of adding b3 to {b1, b2} for P_opencost
    y_d, y_c = dv.y_cost.to_numpy(), ck.y_cost.to_numpy()
    X1d, X2d = dv[["b1", "b2"]].to_numpy(), dv[["b1", "b2", "b3"]].to_numpy(); X1c, X2c = ck[["b1", "b2"]].to_numpy(), ck[["b1", "b2", "b3"]].to_numpy()
    fold = assign_folds(dv.ticker.to_numpy(), np.random.default_rng(SEED))
    pB, pF, bm = oof(X1d, X2d, y_d, fold)
    a, _, _ = boot_fixed(y_d, pB, pF, bm, dv.ticker.to_numpy(), rng, rank=False)
    out["dev_dr2"] = dict(**point(y_d, pB, pF, bm), ci=ci(a))
    cB, cF = pred(fit(X1d, y_d), X1c), pred(fit(X2d, y_d), X2c); cm = np.full(len(y_c), y_d.mean())
    a, _, _ = boot_fixed(y_c, cB, cF, cm, ck.ticker.to_numpy(), rng, rank=False)
    out["chk_dr2"] = dict(**point(y_c, cB, cF, cm), ci=ci(a))
    return out


def main():
    t0 = time.time()
    f = frame()
    f.to_parquet(C.ART / "e3_frame.parquet")
    f = f[f.out_status == "ok"].copy()
    f = f[np.isfinite(f[BASE + CAND + ["y_range", "y_cost"]]).all(axis=1)]
    rng = np.random.default_rng(SEED)
    R = {}
    for samp in ("primary", "enlarged"):
        d = f if samp == "enlarged" else f[f["sample"] == "primary"]
        dv, ck = d[d.slice == "dev"].reset_index(drop=True), d[d.slice == "chk"].reset_index(drop=True)
        R[samp] = dict(n_dev=int(len(dv)), n_chk=int(len(ck)), tickers_dev=int(dv.ticker.nunique()), tickers_chk=int(ck.ticker.nunique()),
                       n_dev_fs=int(dv.first_seen.sum()), n_chk_fs=int(ck.first_seen.sum()))
        for out, yc in OUTS.items():
            r = run_test(d, dv, ck, yc, rng, f"{samp}/{out}")
            arrs = r.pop("_placebo_arrays"); np.save(C.ART / f"e3_placebo_{samp}_{out}_dev.npy", arrs[0]); np.save(C.ART / f"e3_placebo_{samp}_{out}_chk.npy", arrs[1])
            R[samp][out] = r
            print(samp, out, "dev dR2", round(r["dev"]["d_r2"], 4), r["dev"]["d_r2_ci"], "chk dR2", round(r["chk"]["d_r2"], 4), r["chk"]["d_r2_ci"], f"{time.time()-t0:.0f}s", flush=True)
        R[samp]["positive_control"] = positive_control(dv, ck, rng)
        # sensitivity: tick-resolution range outcome (point estimates only), same fits
        dv2 = dv.assign(y_range=np.log10(1 + dv.P_range5_tick)); ck2 = ck.assign(y_range=np.log10(1 + ck.P_range5_tick))
        X1d, X2d = dv[BASE].to_numpy(), dv[BASE + CAND].to_numpy(); X1c, X2c = ck[BASE].to_numpy(), ck[BASE + CAND].to_numpy()
        fold = assign_folds(dv.ticker.to_numpy(), np.random.default_rng(SEED)); yd, yc_ = dv2.y_range.to_numpy(), ck2.y_range.to_numpy()
        pB, pF, bm = oof(X1d, X2d, yd, fold)
        R[samp]["sens_tick_range"] = dict(dev=point(yd, pB, pF, bm), chk=point(yc_, pred(fit(X1d, yd), X1c), pred(fit(X2d, yd), X2c), np.full(len(yc_), yd.mean())))
    json.dump(R, open(C.ART / "e3_results.json", "w"), indent=1)
    print("done", time.time() - t0)


if __name__ == "__main__":
    main()
