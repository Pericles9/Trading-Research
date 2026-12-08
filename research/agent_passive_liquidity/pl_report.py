"""PREREG steps 3-6 on a simulator run over the development set: premise markouts, the config grid, ONE choice on 2020-2021 (TT + F1),
its read on 2022 unseen-ticker events, sensitivities, conditioning (quintiles + the pre-registered xgboost), and the ORACLE positive control.

Usage: python pl_report.py RUN DATASET_DIR > report.txt
"""
from __future__ import annotations

import glob
import os
import sys
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
sys.path.insert(0, os.path.dirname(__file__))
import pl_an as A  # noqa: E402
from pl_sim import ENTRIES, LIVES, MARK_H, OUT_ROOT  # noqa: E402

pd.set_option("display.width", 250)
pd.set_option("display.max_rows", 400)
pd.set_option("display.max_columns", 40)
FEAT_NAMES = ['rth_gap', 'prel', 'own', 'spr', 'depth', 'tod', 'dd', 'vwap', 'since_hod', 'r60', 'r300', 'r1800', 'price', 'dd60', 'rvr120', 'rvr300',
              'qip', 'bimb', 'group', 'breadth', 'leader', 'rel', 'big', 'odd', 'ac1', 'varr', 'up_age', 'dist', 'mult', 'r15']


def load_fills(run, model):
    R = os.path.join(OUT_ROOT, run)
    out = []
    for f in glob.glob(os.path.join(R, "*_fills.parquet")):
        try:
            x = pd.read_parquet(f, filters=[("fill", "=", model)])
        except Exception:                                             # noqa: BLE001 (empty file without the column)
            continue
        if len(x):
            out.append(x)
    return pd.concat(out, ignore_index=True)


def load_rows(run, dataset):
    R = os.path.join(OUT_ROOT, run)
    rows = pd.concat([pd.read_parquet(f) for f in glob.glob(os.path.join(R, "*_rows.parquet"))], ignore_index=True)
    d = pd.read_parquet(os.path.join(dataset, "data.parquet"), columns=["ticker", "date", "t_ms"] + [f"x{i}" for i in range(30)])
    d["date"] = d["date"].astype(str)
    d = d.rename(columns={f"x{i}": n for i, n in enumerate(FEAT_NAMES)})
    rows = rows.merge(d, on=["ticker", "date", "t_ms"], how="left")
    rows["year"] = rows.date.str[:4].astype(int)
    return rows


def split(rows):
    tr_t = set(rows[rows.year <= 2021].ticker)
    rows["split"] = np.where(rows.year <= 2021, "train", np.where((rows.year == 2022) & ~rows.ticker.isin(tr_t), "test", "other"))
    return rows


def hdr(s):
    print("\n" + "=" * 110 + "\n" + s + "\n" + "=" * 110)


def premise(rows, fills_by_model):
    hdr("STEP 3  PREMISE: markouts after fills at the bid (price >= $1, filled within 60 s), event-weighted bp vs our price P")
    key = rows[["ticker", "date", "r", "split", "A"]]
    for sp in ("train", "test"):
        for model, F in fills_by_model.items():
            for ent in ("imp", "j0", "j1", "z05"):
                f = F[(F.entry == ent) & (F.delay_s <= 60) & (F.P >= 1) & (F.v_60 > 0)].merge(key, on=["ticker", "date", "r"])
                f = f[f.split == sp]
                if not len(f):
                    continue
                f["ev"] = f.ticker + f.date
                hs = (f.s0 / 2 / f.P * 1e4).groupby(f.ev).mean().mean()
                save = ((f.A - f.P) / f.P * 1e4).groupby(f.ev).mean().mean()
                mid = {h: ((f[f"mid_{h}"] / f.P - 1) * 1e4).groupby(f.ev).mean() for h in MARK_H}
                bid = {h: ((f[f"bid_{h}"] / f.P - 1) * 1e4).groupby(f.ev).mean() for h in MARK_H}
                print(f"{sp:5s} {model:5s} {ent:4s} fills {len(f):7d} ev {f.ev.nunique():4d} | half-spr {hs:5.1f} saved-vs-ask {save:5.1f} | mid "
                      + " ".join(f"{h}s {v.mean():6.1f}/{v.median():6.1f}" for h, v in mid.items())
                      + " | bid " + " ".join(f"{h}s {v.mean():6.1f}" for h, v in bid.items()))
    print("(mid a/b = event-weighted mean / median of event means. A crossing buyer pays the ask: 'saved-vs-ask' is what resting gained at the fill;"
          " the mid markout says what the position is worth after it.)")


def grid(rows, F, fee, sp, lives=LIVES, entries=ENTRIES, exits=None, ci_q=(5, 95), n_boot=400):
    exits = exits or A.EXITS
    key = rows[["ticker", "date", "r", "split"]]
    F = F[F.P >= 1].merge(key, on=["ticker", "date", "r"])
    F = F[F.split == sp]
    res = []
    for ent in entries:
        Fe = F[F.entry == ent]
        for L in lives:
            for ex in exits:
                o = A.outcomes(Fe, Fe.fill.iloc[0] if len(Fe) else "TT", L, ex, fee, entries=(ent,))
                s = A.summarize(o, ci=True, n_boot=n_boot, q=ci_q) if len(o) else {"n_fill": 0}
                res.append(dict(entry=ent, L=L, exit=ex, **s))
    return pd.DataFrame(res)


def postings(rows, F, ent, L, ex, fee):
    """Per-posting table for one config: every eligible posting (price >= $1, gated, priced) with its net (0 when unfilled)."""
    o = A.outcomes(F[F.P >= 1], F.fill.iloc[0], L, ex, fee, entries=(ent,))
    p = rows[(rows.status == "ok") & (rows.B >= 1)].copy()
    if ent.startswith("z"):
        p = p[np.isfinite(p.sigma)]
    p = p.merge(o[["ticker", "date", "r", "usd", "net_bp", "q", "P", "shares", "hold_s"]], on=["ticker", "date", "r"], how="left")
    p["filled"] = p.usd.notna()
    notional = (p.shares * p.P).fillna(5000.0)
    p["post_bp"] = np.where(p.filled, p.usd / notional * 1e4, 0.0)
    return p


def post_summary(p, label):
    p = p.assign(ev=p.ticker + ":" + p.date)
    e = p.groupby("ev").agg(bp=("post_bp", "mean"), tk=("ticker", "first"), usd=("usd", "sum"))
    lo, hi = A.boot_ci(e.bp, e.tk, n=1000)
    fe = p[p.filled].groupby("ev").net_bp.mean()
    print(f"  {label:42s} posts {len(p):7d} ev {len(e):4d} tk {e.tk.nunique():4d} fill {p.filled.mean():.3f} | per-post ev-mean {e.bp.mean():7.2f} bp "
          f"med {e.bp.median():6.2f} CI95 [{lo:6.2f},{hi:6.2f}] | per-fill ev-mean {fe.mean():7.1f} med {fe.median():7.1f} | $ total {p.usd.sum():10.0f}")


def main():
    run, dataset = sys.argv[1], sys.argv[2]
    rows = split(load_rows(run, dataset))
    ok = rows[(rows.status == "ok")]
    hdr(f"RUN {run}: rows {len(rows)} ok {len(ok)} events {rows.groupby(['ticker', 'date']).ngroups}; price>=1 share {(ok.B >= 1).mean():.3f}")
    for sp in ("train", "test", "other"):
        s = ok[ok.split == sp]
        print(f"  {sp:5s}: postings {len(s):7d} (>=$1: {(s.B >= 1).sum():7d}) events {s.groupby(['ticker', 'date']).ngroups:4d} tickers {s.ticker.nunique():4d}"
              f" | spread ticks p10/50/90 {np.nanpercentile(s.spread_ticks[s.B >= 1], [10, 50, 90]).round(1)} price p10/50/90 {np.nanpercentile(s.B, [10, 50, 90]).round(2)}")
    FB = {m: load_fills(run, m) for m in ("TT", "QJ", "TOUCH")}
    premise(rows, FB)

    hdr("STEP 4  CONFIG GRID on TRAIN (2020-2021), TT + F1, price >= $1: event-weighted mean net bp per fill, 90% ticker-clustered CI")
    g = grid(rows, FB["TT"], "F1", "train")
    g = g.sort_values("ci_lo", ascending=False)
    print(g.head(25)[["entry", "L", "exit", "n_fill", "n_ev", "n_tk", "ev_mean_bp", "ev_med_bp", "ci_lo", "ci_hi", "ev_gross_bp", "win", "passive_exit", "hold_s_med"]].round(1).to_string(index=False))
    print(f"\n  all {len(g)} configs: ev_mean_bp quantiles {np.nanpercentile(g.ev_mean_bp, [0, 10, 25, 50, 75, 90, 100]).round(1)}; ev_mean>0: {(g.ev_mean_bp > 0).sum()}; "
          f"median>0: {(g.ev_med_bp > 0).sum()}; ci_lo>0: {(g.ci_lo > 0).sum()}")
    g.to_csv(os.path.join(OUT_ROOT, run, "grid_train_TT_F1.csv"), index=False)
    elig = g[g.n_ev >= 30]
    if not len(elig):
        print("  (no config reaches 30 events: dev-size run, choosing among all)")
        elig = g
    best = elig.iloc[0]
    print(f"\n  CHOSEN (max ci_lo among n_ev>=30): entry={best.entry} L={best.L} exit={best.exit}  train ev_mean {best.ev_mean_bp:.1f} med {best.ev_med_bp:.1f} 90%CI [{best.ci_lo:.1f},{best.ci_hi:.1f}]")
    g0 = grid(rows, FB["TT"], "F0", "train")
    print(f"\n  reference, same grid with NO fees (F0): ev_mean_bp quantiles {np.nanpercentile(g0.ev_mean_bp, [0, 25, 50, 75, 100]).round(1)}; ev_mean>0: {(g0.ev_mean_bp > 0).sum()}; "
          f"median>0: {(g0.ev_med_bp > 0).sum()}")
    print(g0.sort_values("ci_lo", ascending=False).head(8)[["entry", "L", "exit", "n_ev", "ev_mean_bp", "ev_med_bp", "ci_lo", "ev_gross_bp"]].round(1).to_string(index=False))
    gq = grid(rows, FB["QJ"], "F1", "train")
    print(f"\n  reference, QJ (optimistic) + F1: ev_mean_bp quantiles {np.nanpercentile(gq.ev_mean_bp, [0, 25, 50, 75, 100]).round(1)}; ev_mean>0: {(gq.ev_mean_bp > 0).sum()}; median>0: {(gq.ev_med_bp > 0).sum()}")
    print(gq.sort_values("ci_lo", ascending=False).head(8)[["entry", "L", "exit", "n_ev", "ev_mean_bp", "ev_med_bp", "ci_lo", "ev_gross_bp"]].round(1).to_string(index=False))

    ent, L, ex = best.entry, int(best.L), best.exit
    hdr(f"STEP 6  CHOSEN CONFIG {ent} / L={L}s / {ex}: read on TEST (2022, tickers unseen in 2020-2021), and sensitivities (never used to rescue)")
    for model in ("TT", "QJ", "TOUCH"):
        for fee in ("F1", "F0", "F2"):
            P = postings(rows, FB[model], ent, L, ex, fee)
            for sp in ("train", "test"):
                post_summary(P[P.split == sp], f"{sp} {model} {fee}")
    P = postings(rows, FB["TT"], ent, L, ex, "F1")
    for y in (2020, 2021, 2022):
        post_summary(P[P.year == y], f"by year {y} (all tickers) TT F1")
    t = P[(P.split == "test") & P.filled]
    if len(t):
        e = t.assign(ev=t.ticker + t.date).groupby("ev").agg(bp=("net_bp", "mean"), tk=("ticker", "first"))
        lo, hi = A.boot_ci(e.bp, e.tk, n=1000)
        print(f"\n  TEST per-fill (TT F1): ev-mean {e.bp.mean():.1f} median {e.bp.median():.1f} CI95 [{lo:.1f},{hi:.1f}] n_ev {len(e)} n_tk {e.tk.nunique()}  "
              f"CANDIDATE rule (mean>0 & median>0 & per-post>0): {bool(e.bp.mean() > 0 and e.bp.median() > 0)}")

    hdr("STEP 5  CONDITIONING on TRAIN: chosen config, per-posting net bp (0 if unfilled) by feature quintile (event-clustered means)")
    P["sig_bp"] = P.sigma * 1e4
    tr = P[P.split == "train"]
    for c in ["sig_bp", "spread_ticks", "B", "rate60", "r300", "vwap", "dd", "tod", "own", "prel", "r60", "dd60", "qip", "bimb"]:
        x = tr[[c, "post_bp", "filled", "ticker", "date", "net_bp"]].dropna(subset=[c])
        if x[c].nunique() < 5:
            continue
        x["qq"] = pd.qcut(x[c].rank(method="first"), 5, labels=False)
        cells = []
        for k, gq_ in x.groupby("qq"):
            em = gq_.groupby(gq_.ticker + gq_.date).post_bp.mean()
            fm = gq_[gq_.filled].groupby(gq_.ticker + gq_.date).net_bp.mean()
            cells.append(f"Q{k + 1}[{gq_[c].min():.3g},{gq_[c].max():.3g}] post {em.mean():6.2f} fill {gq_.filled.mean():.2f} perfill {fm.mean():6.1f}/{fm.median():6.1f}")
        print(f"  {c:12s} " + " | ".join(cells))

    hdr("STEP 5b  PRE-REGISTERED MODEL: xgboost of per-posting net bp; post only where prediction > 0 (fit on train, read on test)")
    try:
        import xgboost as xgb
        feats = FEAT_NAMES + ["sigma", "spread_ticks", "rate60"]
        trm = P[P.split == "train"].dropna(subset=["prel"])
        y = trm.post_bp.clip(*np.percentile(trm.post_bp, [1, 99]))
        mdl = xgb.XGBRegressor(max_depth=2, n_estimators=150, learning_rate=0.05, min_child_weight=200, subsample=0.8, random_state=0)
        mdl.fit(trm[feats], y)
        te = P[P.split == "test"].dropna(subset=["prel"]).copy()
        te["pred"] = mdl.predict(te[feats])
        trm = trm.assign(pred=mdl.predict(trm[feats]))
        post_summary(trm, "train all postings (in-sample)")
        post_summary(trm[trm.pred > 0], "train pred>0 (in-sample)")
        post_summary(te, "TEST all postings")
        post_summary(te[te.pred > 0], "TEST pred>0")
        from scipy.stats import spearmanr
        print(f"  test Spearman(pred, post_bp) {spearmanr(te.pred, te.post_bp).correlation:.3f}; share of test postings with pred>0 {(te.pred > 0).mean():.3f}")
        te.assign(dec=pd.qcut(te.pred.rank(method="first"), 10, labels=False)).groupby("dec").apply(
            lambda d: pd.Series({"n": len(d), "post_bp": d.post_bp.mean(), "fill": d.filled.mean(), "perfill": d.net_bp.mean()})).round(2).pipe(print)
    except Exception as e:                                            # noqa: BLE001
        print("  model failed:", e)

    hdr("CONTROL  ORACLE (positive control): TT j0 L=60 fills kept only when the bid 300 s after the fill is above P (look-ahead), exit xt300, F1")
    o = A.outcomes(FB["TT"][FB["TT"].P >= 1], "TT", 60, "xt300", "F1", entries=("j0",))
    oo = o[o.bid_300 > o.P]
    print("  all fills:", {k: round(v, 1) if isinstance(v, float) else v for k, v in A.summarize(o, ci=False).items() if k in ("n_fill", "n_ev", "ev_mean_bp", "ev_med_bp")})
    print("  oracle   :", {k: round(v, 1) if isinstance(v, float) else v for k, v in A.summarize(oo, ci=False).items() if k in ("n_fill", "n_ev", "ev_mean_bp", "ev_med_bp")})

    hdr("STRATUM  sub-$1 rows (tick $0.0001), chosen config, TT, F0 and F1 (reported, not chosen on)")
    for fee in ("F0", "F1"):
        o = A.outcomes(FB["TT"][FB["TT"].P < 1], "TT", L, ex, fee, entries=(ent,))
        print(f"  {fee}:", {k: round(v, 1) if isinstance(v, float) else v for k, v in A.summarize(o, ci=False).items() if k in ("n_fill", "n_ev", "ev_mean_bp", "ev_med_bp", "ev_gross_bp")})


if __name__ == "__main__":
    main()
