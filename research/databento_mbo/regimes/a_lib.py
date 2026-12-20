"""Agent A, stage 2: loading, label codes, per-ticker sufficient statistics and the heterogeneity-test machinery for S1, S2, S3 (see results/databento_mbo/regimes/a_PLAN.md).

Everything is computed from per-ticker sums so that a ticker-cluster bootstrap, a label permutation or a derangement is a matrix product.
Slices: 0 = develop (2020-22), 1 = check (2023). 2024 is never read.
"""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.stats import rankdata

ROOT = Path("E:/Trading Research")
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from research.databento_mbo.regimes import a_extract as AX  # noqa: E402
from research.databento_mbo.resting_orders import q3 as Q3  # noqa: E402

warnings.filterwarnings("ignore", category=RuntimeWarning)
ART = ROOT / "results" / "databento_mbo" / "regimes" / "artifacts"
LABELS = ART / "labels_resting_orders_snapshot.parquet"
NSNAP = 4291
BOOT_B = 2000
SEEDS = (20261217, 20261218)
RTH_PH = (1, 2, 3)

# axis id -> (label column, kind, ordered levels, fold map)
R9_FOLD = {"inside a halt": "earlier halt, not within 5 min of a reopen"}
R9_LEVELS = ["no halt known today", "earlier halt, not within 5 min of a reopen", "within 5 min after a reopen"]
AXES = {
    "R1_session_phase": ("r1_phase", "ordinal", ["pre", "open", "mid", "late"], {}),
    "R2_time_since_tau": ("r2_since_tau", "ordinal", ["<5m", "5-30m", "30-120m", ">=120m"], {}),
    "R3_price_bucket": ("r3_price", "ordinal", ["<2", "2-5", "5-10", "10-20", ">=20"], {}),
    "R4_momentum_bucket": ("r4_momentum", "ordinal", ["30-50", "50-100", "100+"], {}),
    "R5_year": ("r5_year", "nominal", ["2020", "2021", "2022", "2023"], {}),
    "R6_market_attention": ("r6_attention", "ordinal", ["low", "mid", "high"], {}),
    "R7_venue": ("r7_venue", "nominal", ["XNAS primary", "other primary"], {}),
    "R8a_spread_regime": ("r8a_spread", "ordinal", ["low", "mid", "high"], {}),
    "R8b_volatility_regime": ("r8b_vol", "ordinal", ["low", "mid", "high"], {}),
    "R9_halt_context": ("r9_halt", "nominal", R9_LEVELS, R9_FOLD),
    "R10a_first_seen": ("r10a_first_seen", "nominal", ["first-seen ticker", "repeat ticker"], {}),
    "R10b_eth_dominant": ("r10b_eth_dominant", "nominal", ["not ETH-dominant", "ETH-dominant t0"], {}),
}
SENS_AXES = {"R9_halt_context_DAYFLAG": ("r9_halt_dayflag", "nominal", ["no halt that day", "halt day, not within 5 min of a reopen", "within 5 min after a reopen"], {})}
AXES_ALL = {**AXES, **SENS_AXES, "POOLED": ("pooled", "nominal", ["pooled"], {})}
STATS = ("S1", "S2", "S3")
MIN_TICKERS = 20      # eligibility (plan section 2)
MIN_TICKERS_EST = 5   # estimable in the check slice / bootstrap interval (the study's own min_tickers)


# ------------------------------------------------------------------------------------------------ data
class Data:
    """All extracted rows and snapshots, with event-day index, ticker index (global and per-slice) and label codes."""

    def __init__(self, load_labels=True):
        ev = AX.events()
        evs = []
        for e in ev:
            if (AX.CACHE / f"{e['ticker']}_{e['date']}.v{AX.VERSION}.npz").is_file():
                evs.append(e)
        self.events = pd.DataFrame(evs)
        self.events["ev"] = np.arange(len(self.events))
        self.events["slice_i"] = (self.events["slice"] == "check").astype(int)
        tick = sorted(self.events["ticker"].unique())
        self.tickers = tick
        tid = {t: i for i, t in enumerate(tick)}
        self.events["tid"] = self.events["ticker"].map(tid)
        # per-slice ticker universes
        self.univ = []
        self.tloc = np.full(len(self.events), -1)
        for s in (0, 1):
            m = self.events["slice_i"] == s
            u = sorted(self.events.loc[m, "tid"].unique())
            self.univ.append(u)
            pos = {g: i for i, g in enumerate(u)}
            self.tloc[m.to_numpy()] = self.events.loc[m, "tid"].map(pos).to_numpy()
        self.events["tloc"] = self.tloc
        self.n_ev = len(self.events)
        # first-seen flag per slice ticker (the study's event flag; a ticker is first-seen if any of its events in the slice is flagged, as in the studies' filtered event lists)
        rows = {k: [] for k in ("r_snap", "r_ph", "r_age", "r_dv", "r_y", "r_w", "r_ap", "r_usd", "r_rel", "r_large", "r_ev")}
        srows = {k: [] for k in ("s_snap", "s_ph", "s_y60", "s_Z", "s_f", "s_ev")}
        agg, touch, nsnap, sha = [], [], [], []
        for e in self.events.itertuples():
            z = np.load(AX.CACHE / f"{e.ticker}_{e.date}.v{AX.VERSION}.npz")
            for k in ("r_snap", "r_ph", "r_age", "r_dv", "r_y", "r_w", "r_ap", "r_usd", "r_rel", "r_large"):
                rows[k].append(z[k])
            rows["r_ev"].append(np.full(len(z["r_w"]), e.ev, dtype=np.int32))
            for k in ("s_snap", "s_ph", "s_y60", "s_Z", "s_f"):
                srows[k].append(z[k])
            srows["s_ev"].append(np.full(len(z["s_snap"]), e.ev, dtype=np.int32))
            a = z["agg"]
            agg.append(np.column_stack([np.full(len(a), e.ev), a]))
            touch.append(z["touch"]); nsnap.append(int(z["n_snap_total"][0])); sha.append(str(z["sha1"][0]))
        for k, v in rows.items():
            setattr(self, k, np.concatenate(v))
        for k, v in srows.items():
            setattr(self, k, np.concatenate(v))
        self.agg = pd.DataFrame(np.concatenate(agg), columns=["ev", "ph", "ab", "db", "wy", "w", "n"])
        self.touch = np.array(touch)
        self.nsnap = np.array(nsnap)
        self.sha1 = sha
        assert (self.nsnap == NSNAP).all(), "snapshot table length differs from the label grid"
        self.r_slice = self.events["slice_i"].to_numpy()[self.r_ev]
        self.r_tl = self.tloc[self.r_ev]
        self.r_fs = self.events["first_seen"].to_numpy()[self.r_ev]
        self.s_slice = self.events["slice_i"].to_numpy()[self.s_ev]
        self.s_tl = self.tloc[self.s_ev]
        self.s_fs = self.events["first_seen"].to_numpy()[self.s_ev]
        self.r_gs = self.r_ev.astype(np.int64) * NSNAP + self.r_snap
        self.s_gs = self.s_ev.astype(np.int64) * NSNAP + self.s_snap
        # winsorisation cut points per slice: valid regular-session snapshots with a finite outcome (the committed robustness definition)
        self.cut = []
        self.y_w = np.full(len(self.s_y60), np.nan)
        for s in (0, 1):
            m = (self.s_slice == s) & np.isin(self.s_ph, RTH_PH) & np.isfinite(self.s_y60)
            lo, hi = np.quantile(self.s_y60[m], [0.01, 0.99])
            self.cut.append((float(lo), float(hi)))
            ms = self.s_slice == s
            self.y_w[ms] = np.clip(self.s_y60[ms], lo, hi)
        if load_labels:
            self.load_labels()

    # ---- labels
    def load_labels(self):
        lab = pd.read_parquet(LABELS)
        evmap = {(t, d): i for i, (t, d) in enumerate(zip(self.events["ticker"], self.events["date"]))}
        key = pd.Series(list(zip(lab["ticker"], lab["date"])))
        lab["ev"] = key.map(evmap)
        self.lab_missing = int(lab["ev"].isna().sum())                      # event-days in labels but not in my lists (should be 0)
        lab = lab[lab["ev"].notna()].copy(); lab["ev"] = lab["ev"].astype(int)
        # staleness: label src_sha1 vs the sha1 of the npz I extracted from
        sh = lab.groupby("ev")["src_sha1"].first()
        self.sha_mismatch = [int(i) for i in sh.index if sh.loc[i] != self.sha1[i]]
        self.n_lab_events = int(lab["ev"].nunique())
        self.lab_cols = lab
        self.codes = {}
        self.unlab = {}
        for ax, (col, kind, levels, fold) in {**AXES, **SENS_AXES}.items():
            m = {lv: i for i, lv in enumerate(levels)}
            vals = lab[col].map(lambda v: fold.get(v, v) if isinstance(v, str) else v)
            c = vals.map(lambda v: m.get(v, -1) if isinstance(v, str) else -1).to_numpy().astype(np.int8)
            arr = np.full((self.n_ev, NSNAP), -1, dtype=np.int8)
            arr[lab["ev"].to_numpy(), lab["snap"].to_numpy()] = c
            self.codes[ax] = arr
        # first-seen ticker flag per (slice, tloc) for fs-only bootstraps
        self.fs_t = []
        for s in (0, 1):
            ev = self.events[self.events["slice_i"] == s]
            fs = ev.groupby("tloc")["first_seen"].max()
            a = np.zeros(len(self.univ[s]), dtype=bool); a[fs.index.to_numpy()] = fs.to_numpy()
            self.fs_t.append(a)


# ------------------------------------------------------------------------------------------------ resampling
def make_cnt(T: int, B: int, seed: int, fs_mask: np.ndarray | None = None) -> np.ndarray:
    """(B+1, T) multinomial ticker counts, row 0 = all ones (the point estimate). With fs_mask, resample only within the masked tickers (others get 0)."""
    rng = np.random.default_rng(seed)
    if fs_mask is None:
        cnt = rng.multinomial(T, np.ones(T) / T, size=B).astype(np.float64)
        return np.vstack([np.ones(T), cnt])
    idx = np.flatnonzero(fs_mask); k = len(idx)
    cnt = np.zeros((B, T)); cnt[:, idx] = rng.multinomial(k, np.ones(k) / k, size=B)
    base = np.zeros(T); base[idx] = 1
    return np.vstack([base, cnt])


def tl_sum(tl, lev, wts, T, L):
    m = lev >= 0
    return np.bincount(tl[m] * L + lev[m], weights=None if wts is None else wts[m], minlength=T * L).reshape(T, L)


# ------------------------------------------------------------------------------------------------ S1 / S2
def _ratio(cnt, A, W):
    with np.errstate(invalid="ignore", divide="ignore"):
        return (cnt @ A) / (cnt @ W)


def q1_est(D: Data, ax: str, stat: str, s: int, codes=None, fs_only=False, cnt=None, large=(5000.0, 0.25), pop_all_phases=None, B=BOOT_B, seed=None):
    """Estimate matrix E (B+1, L) of S1 or S2 (percentage points) for slice s over the levels of axis `ax`, plus a counts dict. `codes` overrides the label arrays."""
    codes = (np.zeros((D.n_ev, NSNAP), dtype=np.int8) if ax == "POOLED" else D.codes[ax]) if codes is None else codes
    col, kind, levels, _ = AXES_ALL[ax]
    L = len(levels); T = len(D.univ[s])
    allph = (ax == "R1_session_phase") if pop_all_phases is None else pop_all_phases
    m = (D.r_slice == s) & (D.r_ph < 4)
    if not allph:
        m &= np.isin(D.r_ph, RTH_PH)
    if fs_only:
        m &= D.r_fs
    m &= (D.r_dv >= 0) & (D.r_dv < 0.5)
    lev_all = codes.reshape(-1)[D.r_gs]
    if cnt is None:
        cnt = make_cnt(T, B, seed or SEEDS[s], D.fs_t[s] if fs_only else None)
    info = {}
    if stat == "S1":
        young = m & (D.r_age < 10); aged = m & (D.r_age >= 3600)
        parts = {}
        for nm, mm in (("y", young), ("a", aged)):
            lv = np.where(mm, lev_all, -1)
            parts[nm] = (tl_sum(D.r_tl[mm], lv[mm], D.r_w[mm] * D.r_y[mm], T, L), tl_sum(D.r_tl[mm], lv[mm], D.r_w[mm], T, L), tl_sum(D.r_tl[mm], lv[mm], None, T, L))
        Ey = _ratio(cnt, parts["y"][0], parts["y"][1]); Ea = _ratio(cnt, parts["a"][0], parts["a"][1])
        E = 100.0 * (Ey - Ea)
        ta = (parts["y"][2] > 0).sum(0); tb = (parts["a"][2] > 0).sum(0)
        info = dict(arm_a="young", arm_b="aged", tick_a=ta, tick_b=tb, n_a=parts["y"][2].sum(0), n_b=parts["a"][2].sum(0))
        sel = m & ((D.r_age < 10) | (D.r_age >= 3600))
    else:
        usd_thr, rel_thr = large
        lg = (D.r_usd >= usd_thr) & (D.r_rel >= rel_thr)
        mm = m & lg & ((D.r_ap == 0) | (D.r_ap == 1))
        lv = np.where(mm, lev_all, -1)
        P = 4
        grp = lv * P + D.r_ph.astype(np.int64)
        isap = D.r_ap == 1
        sums = {}
        for nm, g in (("1", mm & isap), ("0", mm & ~isap)):
            gg = np.where(g, grp, -1)
            sums[nm] = (tl_sum(D.r_tl[g], gg[g], D.r_w[g] * D.r_y[g], T, L * P), tl_sum(D.r_tl[g], gg[g], D.r_w[g], T, L * P), tl_sum(D.r_tl[g], gg[g], None, T, L * P))
        r1 = _ratio(cnt, sums["1"][0], sums["1"][1]).reshape(len(cnt), L, P); r0 = _ratio(cnt, sums["0"][0], sums["0"][1]).reshape(len(cnt), L, P)
        W1 = sums["1"][1].sum(0).reshape(L, P); W0 = sums["0"][1].sum(0).reshape(L, P)
        ok = (W1 > 0) & (W0 > 0)
        om = W1 * ok
        with np.errstate(invalid="ignore", divide="ignore"):
            om = om / om.sum(1, keepdims=True)
        dd = r1 - r0
        fin = ok[None] & np.isfinite(dd)
        omz = np.nan_to_num(om)
        E = 100.0 * np.where(fin, dd, 0.0).__mul__(omz[None]).sum(2)
        E = np.where(ok.any(1)[None] & (fin * omz[None]).sum(2).astype(bool), E, np.nan)
        ta = (sums["1"][2].sum(0).reshape(L, P) > 0)  # placeholder, replaced below by ticker counts per level
        t1 = tl_sum(D.r_tl[mm & isap], lv[mm & isap], None, T, L); t0 = tl_sum(D.r_tl[mm & ~isap], lv[mm & ~isap], None, T, L)
        info = dict(arm_a="approaching", arm_b="flat", tick_a=(t1 > 0).sum(0), tick_b=(t0 > 0).sum(0), n_a=t1.sum(0), n_b=t0.sum(0))
        sel = mm
    # row / event / ticker counts of the rows that enter the statistic (level-wise)
    lvs = lev_all[sel]; evs = D.r_ev[sel]; tls = D.r_tl[sel]
    n_rows = np.bincount(lvs[lvs >= 0], minlength=L)
    ne = np.zeros(L, dtype=int); nt = np.zeros(L, dtype=int); es, ts = [], []
    for l in range(L):
        mk = lvs == l
        es.append(np.unique(evs[mk])); ts.append(np.unique(tls[mk]))
        ne[l] = len(es[-1]); nt[l] = len(ts[-1])
    info.update(n_rows=n_rows, n_events=ne, n_tickers=nt, ev_sets=es, tk_sets=ts, unlab_rows=int((lvs < 0).sum()), total_rows=int(len(lvs)))
    return E, info


# ------------------------------------------------------------------------------------------------ S3
class S3Pop:
    """Snapshot-level design for S3 within a slice: demeaned cross-product sufficient statistics per (event-day, level) -> per (ticker, level)."""

    def __init__(self, D: Data, s: int, allph: bool, fs_only=False):
        m = (D.s_slice == s)
        if not allph:
            m &= np.isin(D.s_ph, RTH_PH)
        if fs_only:
            m &= D.s_fs
        m &= np.isfinite(D.s_f) & np.isfinite(D.s_y60)
        self.idx = np.flatnonzero(m)
        self.ev = D.s_ev[m]; self.tl = D.s_tl[m]; self.gs = D.s_gs[m]
        Z = np.column_stack([D.s_Z[m], D.s_f[m], D.y_w[m], D.s_y60[m]])       # 8 baselines, feature, y_winsorized, y_raw
        self.mu = Z.mean(0)
        Z = Z - self.mu
        self.p = Z.shape[1]
        iu = np.triu_indices(self.p)
        self.iu = iu
        self.P = np.column_stack([Z[:, i] * Z[:, j] for i, j in zip(*iu)])      # (n, p(p+1)/2) cross-products, float64
        self.Z = Z
        self.n = len(Z)

    def stats(self, lev: np.ndarray, L: int, T: int, n_ev: int):
        """lev: level code per row (-1 excluded). Returns C (T, L, p, p) demeaned cross-product sums (within event-day x level) and counts."""
        ok = lev >= 0
        g = (self.ev[ok].astype(np.int64) * L + lev[ok])
        ug, gi = np.unique(g, return_inverse=True)
        M = sparse.csr_matrix((np.ones(ok.sum()), (gi, np.arange(ok.sum()))), shape=(len(ug), ok.sum()))
        ss = M @ self.P[ok]
        s1 = M @ self.Z[ok]
        ng = np.asarray(M.sum(1)).ravel()
        iu = self.iu; p = self.p
        outer = s1[:, iu[0]] * s1[:, iu[1]] / ng[:, None]
        Cg = ss - outer
        tl_g = np.zeros(len(ug), dtype=np.int64)
        tl_row = self.tl[ok]
        tl_g[gi] = tl_row
        lv_g = ug % L
        Cfull = np.zeros((T, L, p * (p + 1) // 2))
        np.add.at(Cfull, (tl_g, lv_g), Cg)
        n_tl = np.zeros((T, L)); np.add.at(n_tl, (tl_g, lv_g), ng)
        # unpack to symmetric matrices
        C = np.zeros((T, L, p, p))
        C[:, :, iu[0], iu[1]] = Cfull; C[:, :, iu[1], iu[0]] = Cfull
        ev_g = ug // L
        n_events = np.bincount(lv_g, minlength=L)
        ev_sets = [np.unique(ev_g[lv_g == l]) for l in range(L)]
        return C, n_tl, n_events, ev_sets


def s3_est(pop: S3Pop, lev: np.ndarray, L: int, T: int, cnt: np.ndarray, n_ev: int, yi=9):
    """Coefficient of the feature (bp per SD of the within-event-day feature) for each level, point (row 0 of cnt) and bootstrap. yi = 9 winsorized, 10 raw."""
    C, n_tl, n_events, ev_sets = pop.stats(lev, L, T, n_ev)
    E = np.full((len(cnt), L), np.nan)
    fi = 8
    for l in range(L):
        n = n_tl[:, l].sum()
        tk = (n_tl[:, l] > 0).sum()
        Cl = C[:, l]
        sd2 = Cl[:, fi, fi].sum() / max(n, 1)
        if n < 200 or tk < 5 or not sd2 > 0:
            continue
        sd = np.sqrt(sd2)
        idx = list(range(9))
        XtX = Cl[:, :9, :9].copy(); XtX[:, fi, :] /= sd; XtX[:, :, fi] /= sd
        Xty = Cl[:, :9, yi].copy(); Xty[:, fi] /= sd
        A = (cnt @ XtX.reshape(T, 81)).reshape(-1, 9, 9) + 1e-9 * np.eye(9)
        b = cnt @ Xty
        try:
            sol = np.linalg.solve(A, b[:, :, None])[:, :, 0]
            E[:, l] = sol[:, fi]
        except np.linalg.LinAlgError:
            pass
    info = dict(n_rows=n_tl.sum(0).astype(int), n_tickers=(n_tl > 0).sum(0), n_events=n_events, ev_sets=ev_sets,
                tk_sets=[np.flatnonzero(n_tl[:, l] > 0) for l in range(L)], unlab_rows=int((lev < 0).sum()), total_rows=int(len(lev)))
    return E, info


# ------------------------------------------------------------------------------------------------ heterogeneity tests
def trend_stat(E: np.ndarray, use: list[int]) -> np.ndarray:
    """Spearman rank correlation of the level order with the estimates over levels `use` (ordered), per row of E; NaN where any level is NaN."""
    X = E[:, use]
    ok = np.isfinite(X).all(1)
    out = np.full(len(X), np.nan)
    if ok.any() and len(use) >= 2:
        R = rankdata(X[ok], axis=1)
        k = len(use); r = np.arange(1, k + 1, dtype=float)
        Rc = R - R.mean(1, keepdims=True); rc = r - r.mean()
        den = np.sqrt((Rc ** 2).sum(1) * (rc ** 2).sum())
        with np.errstate(invalid="ignore", divide="ignore"):
            out[ok] = (Rc @ rc) / den
    return out


def boot_p(draws: np.ndarray) -> tuple[float, int]:
    d = draws[np.isfinite(draws)]
    B = len(d)
    if B == 0:
        return np.nan, 0
    c = min(int((d <= 0).sum()), int((d >= 0).sum()))
    return min(1.0, (2 * c + 1) / (B + 1)), B


def ci(draws: np.ndarray):
    d = draws[np.isfinite(draws)]
    if len(d) < 20:
        return np.nan, np.nan
    return float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))


def sign(x):
    return "" if not np.isfinite(x) else ("+" if x > 0 else ("-" if x < 0 else "0"))
