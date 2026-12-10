"""VOLBOUND.md steps 4-5: every policy (entry x lifetime x exit x gate) under TT/QJ x F1/F0, the kill rule on ORACLE policies, the non-oracle
comparator, the random-gate negative control, and for the best policies the direction-leak diagnostic and year splits.

Usage: python vol_bound_an.py RUN > report.txt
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
import pl_sim as S  # noqa: E402
from vol_bound import VENTRIES, VX  # noqa: E402

pd.set_option("display.width", 250)
pd.set_option("display.max_rows", 200)
EXITS = A.EXITS + [f"xp_v{kx:g}_300_0" for kx in VX]
ENTRIES = S.ENTRIES + VENTRIES
MIN_EV, MIN_FILL = 30, 300


def load(run):
    R = os.path.join(S.OUT_ROOT, run)
    rows = pd.concat([pd.read_parquet(f) for f in glob.glob(os.path.join(R, "*_rows.parquet"))], ignore_index=True)
    rows = rows[rows.status == "ok"].copy()
    rows = rows[rows.B >= 1.0]                                        # primary universe: price >= $1 (PREREG 'Gate')
    rows["vr"] = rows.fsig_300 / rows.sigma
    for c, g in (("fsig_300", "fq"), ("vr", "rq"), ("sigma", "pq")):
        ok = rows[c].notna() & np.isfinite(rows[c])
        rows[g] = 0
        rows.loc[ok, g] = pd.qcut(rows.loc[ok, c], 5, labels=False) + 1
    rows["rnd"] = np.where(np.random.default_rng(7).random(len(rows)) < 0.2, 1, 0)
    keep = ["ticker", "date", "r", "fq", "rq", "pq", "rnd", "fret_300", "sigma", "fsig_300", "vr"]
    cols = None
    fills = {}
    for model in ("TT", "QJ"):
        out = []
        for f in glob.glob(os.path.join(R, "*_fills.parquet")):
            try:
                x = pd.read_parquet(f, filters=[("fill", "=", model)])
            except Exception:                                         # noqa: BLE001
                continue
            if not len(x):
                continue
            if cols is None:
                cols = [c for c in x.columns if c in ("ticker", "date", "r", "entry", "fill", "P", "shares", "delay_s", "tick", "s0")
                        or c.startswith("v_") or any(c.startswith(e + "_") for e in EXITS)]
            out.append(x[cols])
        f = pd.concat(out, ignore_index=True)
        for c in f.columns:
            if f[c].dtype == np.float64 and c not in ("P", "s0", "tick") and not c.endswith("_A") and not c.endswith("_px"):
                f[c] = f[c].astype(np.float32)
        f = f.merge(rows[["ticker", "date", "r"]], on=["ticker", "date", "r"], how="inner")
        fills[model] = {e: g.reset_index(drop=True) for e, g in f.groupby("entry")}
    return rows[keep], fills


def is_oracle(entry, ex, gate):
    return entry in VENTRIES or ex.startswith("xp_v") or gate[:2] in ("fq", "rq")


def grid(rows, fills, model, fee):
    gk = rows.set_index(["ticker", "date", "r"])[["fq", "rq", "pq", "rnd"]]
    res = []
    for entry in ENTRIES:
        fe = fills[model].get(entry)
        if fe is None:
            continue
        for L in S.LIVES:
            for ex in EXITS:
                o = A.outcomes(fe, model, L, ex, fee, entries=[entry])
                if not len(o):
                    continue
                o = o.join(gk, on=["ticker", "date", "r"])
                o["ev"] = o.ticker + ":" + o.date
                gates = [("all", None)] + [(f"{g}{q}", (g, q)) for g in ("fq", "rq", "pq") for q in range(1, 6)] + [("rnd20", ("rnd", 1))]
                for name, sel in gates:
                    x = o if sel is None else o[o[sel[0]] == sel[1]]
                    if not len(x):
                        continue
                    e = x.groupby("ev").net_bp.mean()
                    res.append({"entry": entry, "L": L, "exit": ex, "gate": name, "n_fill": len(x), "n_ev": len(e), "ev_mean": e.mean(),
                                "ev_med": e.median(), "fill_med": x.net_bp.median(), "oracle": is_oracle(entry, ex, name)})
    return pd.DataFrame(res)


def detail(rows, fills, model, fee, p):
    o = A.outcomes(fills[model][p.entry], model, int(p.L), p.exit, fee, entries=[p.entry])
    o = o.merge(rows, on=["ticker", "date", "r"], how="left")
    if p.gate not in ("all",):
        g, q = (p.gate[:2], int(p.gate[2:])) if p.gate != "rnd20" else ("rnd", 1)
        o = o[o[g] == q]
    s = A.summarize(o, n_boot=500, q=(5, 95))
    d = pd.to_datetime(o.date)
    crash = (d >= "2020-02-01") & (d < "2020-05-01")
    yr = {}
    for lab, m in (("2020", d.dt.year == 2020), ("2020x", (d.dt.year == 2020) & ~crash), ("2021", d.dt.year == 2021)):
        z = o[m]
        yr[lab] = (round(z.groupby(z.ticker + z.date).net_bp.mean().mean(), 1), int((z.ticker + z.date).nunique())) if len(z) else (np.nan, 0)
    if p.gate == "all":
        post = rows
    else:
        g, q = (p.gate[:2], int(p.gate[2:])) if p.gate != "rnd20" else ("rnd", 1)
        post = rows[rows[g] == q]
    return {**{k: (round(v, 1) if isinstance(v, float) else v) for k, v in s.items() if k in ("n_fill", "n_ev", "ev_mean_bp", "ev_med_bp", "ci_lo", "ci_hi",
                                                                                              "fill_med_bp", "win")},
            "years(mean,n_ev)": yr, "fret300_filled_bp": round(o.fret_300.mean() * 1e4, 1), "fret300_postings_bp": round(post.fret_300.mean() * 1e4, 1),
            "fret300_all_bp": round(rows.fret_300.mean() * 1e4, 1)}


def main():
    run = sys.argv[1]
    rows, fills = load(run)
    print(f"postings (price >= $1, 2020-21): {len(rows)} in {rows.ticker.add(rows.date).nunique()} events; "
          f"fills TT {sum(len(v) for v in fills['TT'].values())}, QJ {sum(len(v) for v in fills['QJ'].values())}")
    print("quintile edges fsig_300:", np.round(rows.fsig_300.quantile([.2, .4, .6, .8]).to_numpy(), 4),
          " vr:", np.round(rows.vr.quantile([.2, .4, .6, .8]).to_numpy(), 3), " sigma:", np.round(rows.sigma.quantile([.2, .4, .6, .8]).to_numpy(), 4))
    for model, fee in (("TT", "F1"), ("TT", "F0"), ("QJ", "F1"), ("QJ", "F0")):
        g = grid(rows, fills, model, fee)
        g.to_parquet(os.path.join(S.OUT_ROOT, run, f"grid_{model}_{fee}.parquet"))
        el = g[(g.n_ev >= MIN_EV) & (g.n_fill >= MIN_FILL)]
        print("\n" + "=" * 100 + f"\n{model} + {fee}: {len(g)} policies, {len(el)} eligible (>= {MIN_EV} events, >= {MIN_FILL} fills)\n" + "=" * 100)
        for lab, m in (("ORACLE", el.oracle), ("comparator (no look-ahead)", ~el.oracle & (el.gate != "rnd20"))):
            x = el[m]
            print(f"{lab}: {len(x)} policies; positive mean {int((x.ev_mean > 0).sum())}; positive mean AND median {int(((x.ev_mean > 0) & (x.ev_med > 0)).sum())}; "
                  f"best mean {x.ev_mean.max():.1f}")
            print(x.sort_values("ev_mean", ascending=False).head(8).round(1).to_string(index=False))
        # family view: best per oracle ingredient
        fam = {"v-entry only": el.entry.isin(VENTRIES) & ~el.exit.str.startswith("xp_v") & ~el.gate.str[:2].isin(["fq", "rq"]),
               "v-exit only": ~el.entry.isin(VENTRIES) & el.exit.str.startswith("xp_v") & ~el.gate.str[:2].isin(["fq", "rq"]),
               "fq gate only": ~el.entry.isin(VENTRIES) & ~el.exit.str.startswith("xp_v") & el.gate.str.startswith("fq"),
               "rq gate only (persistence)": ~el.entry.isin(VENTRIES) & ~el.exit.str.startswith("xp_v") & el.gate.str.startswith("rq"),
               "pq gate (past sigma)": ~el.oracle & el.gate.str.startswith("pq"), "random 20% gate": ~el.oracle & (el.gate == "rnd20"),
               "ungated, no oracle": ~el.oracle & (el.gate == "all")}
        print("best mean by ingredient:", {k: round(el[v].ev_mean.max(), 1) if v.any() else None for k, v in fam.items()})
        # quintile profile of the ungated-best comparator config, gated by each family
        q = el[(el.gate.str[:2].isin(["fq", "rq", "pq"]))].copy()
        q["fam"] = q.gate.str[:2]; q["qq"] = q.gate.str[2:].astype(int)
        print("mean over configs of ev_mean, by gate quintile:\n", q.groupby(["fam", "qq"]).ev_mean.median().unstack().round(1).to_string())
        if model == "TT":
            for lab, m in (("best ORACLE", el.oracle), ("best comparator", ~el.oracle & (el.gate != "rnd20"))):
                p = el[m].sort_values("ev_mean", ascending=False).iloc[0]
                print(f"{lab} detail [{p.entry} / {p.L} / {p.exit} / {p.gate}]:", detail(rows, fills, model, fee, p))
    print("\nControls: the random 20% gate should track 'ungated, no oracle'; the direction ORACLE (REPORT.md s6) is +151.6 bp.")


if __name__ == "__main__":
    main()
