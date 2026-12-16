"""Q1: fate and persistence of resting orders. All tables are weighted (inverse inclusion probability), ticker-clustered, and carry n.

    from research.databento_mbo.resting_orders import data, q1
    D = data.load("stage1"); T = q1.tables(D)          # dict name -> DataFrame
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import stats as ST

AGE_B = [0, 10, 30, 120, 600, 3600, np.inf]
USD_B = [0, 250, 1000, 5000, 25000, np.inf]
REL_B = [0, 0.05, 0.25, 1, 4, np.inf]
DV_B = [-np.inf, 0, 0.5, 1, 2, 4, 8, np.inf]
DBP_B = [-np.inf, 0, 25, 50, 100, 200, 500]
TT_B = [-0.5, 0.5, 1.5, 4.5, 20.5, np.inf]
QN_B = [-0.5, 0.5, 1.5, 4.5, np.inf]
RTH = ("open", "mid", "late")


def cut(x, edges, prefix=""):
    return pd.cut(x, edges, right=False, include_lowest=True)


def prep(R: pd.DataFrame) -> pd.DataFrame:
    R = R.copy()
    R["age_b"] = cut(R["age"], AGE_B); R["usd_b"] = cut(R["rem_usd"], USD_B)
    R["rel_b"] = cut(R["rel_flow"].replace(np.inf, 1e9), REL_B)
    R["dv_b"] = cut(R["dist_vol"], DV_B); R["dbp_b"] = cut(R["dist_bp"], DBP_B)
    R["dv_pl_b"] = cut(R["dist_vol_pl"], DV_B)
    R["tt_b"] = cut(R["d_touch_ticks"], TT_B); R["qn_b"] = cut(R["q_n"], QN_B)
    R["appr"] = np.where(R["approach_vol"] >= 0.5, "approaching", np.where(R["approach_vol"] <= -0.5, "receding", "flat"))
    R.loc[R["approach_vol"].isna(), "appr"] = None
    R["appr_pl"] = np.where(R["approach_vol_pl"] >= 0.5, "approaching", np.where(R["approach_vol_pl"] <= -0.5, "receding", "flat"))
    R.loc[R["approach_vol_pl"].isna(), "appr_pl"] = None
    R["round_l"] = np.where(R["ladder"], "ladder", "other"); R["round_w"] = np.where(R["whole"], "whole$", "other")
    R["sidel"] = np.where(R["side"] > 0, "bid", "ask")
    R["one"] = 1.0
    return R


def one_way(R, col, y, label):
    t = ST.rate_by(R, col, y)
    t.insert(0, "table", label); t.insert(1, "outcome", y)
    return t


def tables(D: dict, phases=RTH, tag="RTH") -> dict:
    R = prep(D["R"]); R = R[R["phase"].isin(phases)]
    out = {}
    for y in ("y_pull", "y_fill", "y_mod"):
        for col, lab in (("age_b", "age_s"), ("usd_b", "rem_usd"), ("rel_b", "rem_usd_over_flow60"), ("dv_b", "dist_vol"), ("dbp_b", "dist_bp"),
                         ("tt_b", "own_touch_ticks"), ("qn_b", "orders_ahead_at_level"), ("round_l", "round_ladder"), ("round_w", "round_whole"),
                         ("sidel", "side"), ("phase", "phase")):
            out[f"{tag}_{lab}_{y}"] = one_way(R, col, y, lab)
    # two-way: pull hazard by relative size x vol-normalised distance, and by age x relative size
    for (a, b, lab) in (("rel_b", "dv_b", "rel_flow_x_dist_vol"), ("age_b", "rel_b", "age_x_rel_flow"), ("age_b", "dv_b", "age_x_dist_vol")):
        R["_c"] = R[a].astype(str) + " | " + R[b].astype(str)
        t = ST.rate_by(R, "_c", "y_pull"); t.insert(0, "table", lab); out[f"{tag}_2way_{lab}"] = t
    for col, lab in (("age_b", "age"), ("dv_b", "dist_vol"), ("rel_b", "rel_flow")):          # per-ticker hazards: the distribution behind each pooled rate (charts)
        out[f"{tag}_per_ticker_{lab}_y_pull"] = per_ticker(R, col, "y_pull")
    out[f"{tag}_joint_lpm"] = joint_lpm(R)
    out[f"{tag}_pull_on_approach"] = pull_on_approach(R)
    return out


def per_ticker(R: pd.DataFrame, col: str, y: str) -> pd.DataFrame:
    d = R.dropna(subset=[col, y])
    g = d.assign(_wy=d["w"] * d[y]).groupby(["ticker", col], observed=True).agg(wy=("_wy", "sum"), w=("w", "sum"), n_rows=("w", "size"), n_events=("ev", "nunique")).reset_index()
    g["rate"] = g["wy"] / g["w"]; g = g.rename(columns={col: "bin"}); g["bin"] = g["bin"].astype(str)
    return g[["ticker", "bin", "rate", "n_rows", "n_events"]]


def joint_lpm(R: pd.DataFrame) -> pd.DataFrame:
    """Linear probability model of y_pull (10 s window) on named dummies, weighted, ticker-clustered. Reference levels in the term names (ref)."""
    d = R.dropna(subset=["dist_vol", "rel_flow", "age", "d_touch_ticks"]).copy()
    cols, names = [np.ones(len(d))], ["const"]
    for col, ref in (("age_b", 1), ("rel_b", 1), ("dv_b", 3), ("tt_b", 0), ("phase", "mid"), ("sidel", "bid")):
        cats = list(d[col].cat.categories) if str(d[col].dtype) == "category" else sorted(d[col].unique())
        for c in cats:
            if (c == ref) if isinstance(ref, str) else (cats.index(c) == ref):
                continue
            cols.append((d[col] == c).to_numpy().astype(float)); names.append(f"{col}={c}")
    cols.append((d["round_l"] == "ladder").to_numpy().astype(float)); names.append("round_ladder")
    X = np.column_stack(cols)
    t = ST.wls_boot_all(X, d["y_pull"].to_numpy(), d["w"].to_numpy(), d["ticker"].to_numpy(), names)
    t.insert(0, "table", "joint_lpm_pull_10s"); return t


def pull_on_approach(R: pd.DataFrame) -> pd.DataFrame:
    """Hazard of full cancel (no fill, no replace) per 10 s for LARGE vs non-large orders by approach state, in each vol-distance bin (real distance, then the
    time-shifted placebo distance), and the standardised large-minus-other difference."""
    rows = []
    d = R[R["dist_vol"].notna() & R["appr"].notna()]
    d = d[d["dist_vol"] >= 0]
    for pl in (False, True):
        e = d.copy()
        if pl:
            e = e[e["dv_pl_b"].notna() & e["appr_pl"].notna()].copy()
            e["dvb"] = e["dv_pl_b"].astype(str); e["ap"] = e["appr_pl"]
        else:
            e["dvb"] = e["dv_b"].astype(str); e["ap"] = e["appr"]
        for (dv, ap), g in e.groupby(["dvb", "ap"], observed=True):
            for lg in (True, False):
                h = g[g["large"] == lg]
                if len(h) == 0: continue
                r = ST.rate_by(h.assign(_b="x"), "_b", "y_pull")
                rows.append(dict(placebo=pl, dist_vol_bin=dv, approach=ap, large=lg, rate=r.rate[0], lo=r.lo[0], hi=r.hi[0], n_rows=r.n_rows[0],
                                 n_orders=r.n_orders[0], n_events=r.n_events[0], n_tickers=r.n_tickers[0]))
        sd = ST.stratified_diff(e, "large", ["phase", "dvb", "ap"], "y_pull")
        rows.append(dict(placebo=pl, dist_vol_bin="ALL", approach="ALL", large="large-minus-other (standardised over phase x dist x approach)", rate=sd["diff"], lo=sd["lo"], hi=sd["hi"],
                         n_rows=sd["n1"] + sd["n0"], n_orders=np.nan, n_events=np.nan, n_tickers=min(sd["tickers1"], sd["tickers0"])))
        for ap2 in ("approaching", "receding"):                      # large orders only: approach state vs flat, standardised over distance bin and phase
            h = e[e["large"] & e["ap"].isin([ap2, "flat"])].copy(); h["isap"] = h["ap"] == ap2
            sd = ST.stratified_diff(h, "isap", ["phase", "dvb"], "y_pull")
            rows.append(dict(placebo=pl, dist_vol_bin="ALL", approach=f"LARGE only: {ap2} minus flat (standardised over phase x dist)", large=True, rate=sd["diff"], lo=sd["lo"], hi=sd["hi"],
                             n_rows=sd["n1"] + sd["n0"], n_orders=np.nan, n_events=np.nan, n_tickers=min(sd["tickers1"], sd["tickers0"])))
    return pd.DataFrame(rows)


def positive_controls(D: dict) -> pd.DataFrame:
    """Book mechanics that must hold: (1) first fill happens at the order's own touch (touch_ticks_at_fill == 0); (2) pull / fill hazards differ by distance from the touch."""
    O = D["O"]; f = O[O["n_fill_msgs"] > 0]
    rows = []
    for fs in (False, True):
        g = f[f["first_seen"]] if fs else f
        rows.append(dict(control="first fill at own touch", first_seen_only=fs, share_at_touch=float((g["touch_ticks_at_fill"] == 0).mean()),
                         share_within_1_tick=float((g["touch_ticks_at_fill"] <= 1).mean()), n_orders_with_fill=int(len(g)), n_events=int(g["ev"].nunique()), n_tickers=int(g["ticker"].nunique())))
    return pd.DataFrame(rows)


def touch_hist(D: dict) -> pd.DataFrame:
    O = D["O"]; f = O[O["n_fill_msgs"] > 0]
    v = f["touch_ticks_at_fill"].clip(upper=21).fillna(-1)
    t = v.value_counts().sort_index().rename_axis("ticks_from_own_touch_at_first_fill").reset_index(name="n_orders")
    t["n_events"] = f["ev"].nunique(); t["n_tickers"] = f["ticker"].nunique(); return t


def fate_at_arrival(D: dict, k_arrive_bp: float = 25.0, big_usd: float = 5000.0, big_rel: float = 0.25) -> pd.DataFrame:
    """Bookkeeping only. For each order entry priced more than k_arrive_bp from the consolidated mid when added, find the first second after the add when the mid is
    within k_arrive_bp of its price ('arrival', from the price path alone). Report whether the order was still resting at arrival, by how it had left if not,
    and (if resting) how it left in the 10 s / 60 s after arrival. Entries whose price never came within k_arrive_bp are not in the table (no arrival)."""
    O, S, M1 = D["O"], D["S"], D["M1"]
    rows = []
    for ev, o in O.groupby("ev", sort=False):
        m1 = M1[ev]; s = S[S["ev"] == ev]
        flow = s["flow60"].to_numpy(); n = len(m1)
        side = o["side"].to_numpy(); p = o["price"].to_numpy(); sz = o["size0"].to_numpy() * p
        ta = o["t_add"].to_numpy(); te = o["t_end"].to_numpy(); ex = o["exit"].to_numpy()
        gi = np.clip(((ta - 300.0) // 10).astype(int), 0, len(flow) - 1)
        fl = flow[gi]; ok0 = (ta >= 300) & np.isfinite(fl)
        with np.errstate(invalid="ignore", divide="ignore"):
            relf = np.where(fl > 0, sz / fl, np.inf)
        for i in np.flatnonzero(ok0 & (sz >= 250.0)):
            j0 = int(np.ceil(ta[i]))
            if j0 >= n - 1: continue
            mid = m1[j0:]
            with np.errstate(invalid="ignore"):
                dist = (p[i] - mid) / mid * 1e4 if side[i] < 0 else (mid - p[i]) / mid * 1e4
            if not np.isfinite(dist[0]) or dist[0] <= k_arrive_bp: continue
            hit = np.flatnonzero(dist <= k_arrive_bp)
            if hit.size == 0: continue
            tarr = j0 + hit[0]
            gone_before = np.isfinite(te[i]) and te[i] <= tarr
            rec = dict(ev=ev, ticker=o["ticker"].iat[0], first_seen=bool(o["first_seen"].iat[0]), year=int(o["year"].iat[0]), usd=sz[i], rel_flow=relf[i],
                       large=bool(sz[i] >= big_usd and relf[i] >= big_rel), dist_add_bp=float(dist[0]), t_add=ta[i], t_arr=float(tarr), t_end=te[i], exit=int(ex[i]),
                       present_at_arrival=not gone_before)
            if gone_before:
                rec["left_by"] = {1: "filled", 2: "pulled", 3: "pulled", 4: "replaced", 5: "cleared"}.get(int(ex[i]), "other")
            else:
                for h in (10, 60):
                    rec[f"left_{h}s"] = bool(np.isfinite(te[i]) and te[i] <= tarr + h)
                    rec[f"how_{h}s"] = ({1: "filled", 2: "pulled", 3: "pulled", 4: "replaced", 5: "cleared"}.get(int(ex[i]), "other") if rec[f"left_{h}s"] else "stayed")
            rows.append(rec)
    return pd.DataFrame(rows)


def fate_summary(F: pd.DataFrame) -> pd.DataFrame:
    F = F.copy()
    F["usd_b"] = cut(F["usd"], USD_B); F["dadd_b"] = cut(F["dist_add_bp"], [25, 50, 100, 200, 500, np.inf]); F["w"] = 1.0
    F["k"] = np.arange(len(F)); F["pres"] = F["present_at_arrival"].astype(float)
    out = []
    for col in ("usd_b", "dadd_b", "large"):
        t = ST.rate_by(F, col, "pres"); t.insert(0, "table", f"present_at_arrival by {col}"); out.append(t)
    G = F[F["present_at_arrival"]].copy(); G["pull60"] = (G["how_60s"] == "pulled").astype(float); G["fill60"] = (G["how_60s"] == "filled").astype(float)
    for y in ("pull60", "fill60"):
        t = ST.rate_by(G, "usd_b", y); t.insert(0, "table", f"{y} after arrival by usd_b (present only)"); out.append(t)
        t = ST.rate_by(G, "large", y); t.insert(0, "table", f"{y} after arrival by large (present only)"); out.append(t)
    return pd.concat(out, ignore_index=True)
